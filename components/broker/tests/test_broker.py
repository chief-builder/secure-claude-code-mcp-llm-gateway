import asyncio
import datetime
import ipaddress
import logging
import socket
import ssl
import sys
import threading
import time

import httpx
import jwt
import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa

import broker
from claude_stand_in import windows_stand_in
from dpop import Verifier, token_hash

HOST = "127.0.0.1:54321"
PAYLOAD = {"model": "lab", "messages": [{"role": "user", "content": "prompt-canary"}]}


class Chunks(httpx.AsyncByteStream):
    def __init__(self, *chunks):
        self.chunks = chunks
        self.closed = False

    async def __aiter__(self):
        for chunk in self.chunks:
            yield chunk

    async def aclose(self):
        self.closed = True


def run_app(check, upstream):
    async def run():
        session = broker.Session("upstream-token-canary", broker.ProofClient(), int(time.time()) + 120)
        async with httpx.AsyncClient(transport=httpx.MockTransport(upstream)) as gateway:
            app = broker.create_app(session, gateway, HOST)
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                         base_url=f"http://{HOST}") as client:
                await check(client, session)
    asyncio.run(run())


def test_nonce_retry_json_sse_and_audit(caplog):
    caplog.set_level(logging.INFO, logger="uvicorn.error")
    seen = []
    challenge_body = Chunks(b"challenge")
    verifier = Verifier(broker.GATEWAY, b"k" * 32)
    state = {}

    def upstream(request):
        proof = request.headers["dpop"]
        claims = jwt.decode(proof, options={"verify_signature": False})
        assert request.headers["authorization"] == "DPoP upstream-token-canary"
        assert claims["ath"] == token_hash("upstream-token-canary")
        assert claims["htu"] == broker.GATEWAY
        assert set(request.headers) == {"host", "authorization", "dpop", "content-type",
                                        "accept", "accept-encoding", "content-length"}
        seen.append(claims)
        request_id = f"{len(seen):032x}"
        if len(seen) == 1:
            assert "nonce" not in claims
            nonce = verifier.new_nonce(state["jkt"], int(time.time()))
            return httpx.Response(401, stream=challenge_body,
                                  headers={"www-authenticate": 'DPoP error="use_dpop_nonce"',
                                           "dpop-nonce": nonce, "request-id": request_id})
        verifier.validate([proof], token="upstream-token-canary", binding=state["jkt"])
        if request.headers["accept"] == "text/event-stream":
            return httpx.Response(200, stream=Chunks(b"event: message_start\n\n",
                                                   b"event: message_stop\n\n"),
                                  headers={"content-type": "text/event-stream", "request-id": request_id})
        return httpx.Response(200, stream=Chunks(b'{"answer":"MOCK_OK"}'),
                              headers={"content-type": "application/json", "request-id": request_id})

    async def check(client, session):
        state["jkt"] = session.proof.jkt
        headers = {"authorization": f"Bearer {session.secret}", "request-id": "caller-canary"}
        reply = await client.post("/v1/messages", json=PAYLOAD, headers=headers)
        streamed = await client.post("/v1/messages?beta=true", json={**PAYLOAD, "stream": True},
                                     headers=headers)
        assert reply.json() == {"answer": "MOCK_OK"}
        assert streamed.text.endswith("event: message_stop\n\n")
        assert challenge_body.closed
        assert len({claims["jti"] for claims in seen}) == 3
        for number in (1, 2):
            assert f"broker_request_id={reply.headers['request-id']} gateway_request_id={number:032x}" in caplog.text
        assert streamed.headers["request-id"] != reply.headers["request-id"]
        for canary in ("upstream-token-canary", "caller-canary", "prompt-canary", session.secret,
                       session.proof.nonces[broker.GATEWAY]):
            assert canary not in caplog.text

    run_app(check, upstream)


def test_rejects_local_requests_and_expiry_before_forwarding():
    def unexpected(_request):
        pytest.fail("Rejected request was forwarded")

    async def check(client, session):
        auth = ("authorization", f"Bearer {session.secret}")
        for headers, status in [
            ([], 401), ([("authorization", "Bearer wrong")], 401),
            ([auth, auth], 400), ([auth, ("host", "other")], 400),
            ([auth, ("origin", "https://browser.invalid")], 400),
            ([auth, ("x-forwarded-host", "untrusted")], 400),
            ([auth, ("dpop", "unexpected")], 400),
            ([auth, ("cookie", "token=canary")], 400),
        ]:
            assert (await client.post("/v1/messages", json=PAYLOAD, headers=headers)).status_code == status
        assert (await client.post("/token", json=PAYLOAD, headers=[auth])).status_code == 404
        assert (await client.post("/v1/messages?url=https://example.invalid", json=PAYLOAD,
                                  headers=[auth])).status_code == 400
        assert (await client.post("/v1/messages", json={"x": "a" * (1024 * 1024)},
                                  headers=[auth])).status_code == 413
        session.expiry = 0
        assert (await client.post("/v1/messages", json=PAYLOAD, headers=[auth])).status_code == 401

    run_app(check, unexpected)


@pytest.mark.parametrize("body", [{**PAYLOAD, "access_token": "synthetic"}, {**PAYLOAD, "api_key": "synthetic"},
                                  {**PAYLOAD, "stream": "true"}],
                         ids=["access_token", "api_key", "stream that is not a boolean"])
def test_a_credential_in_the_body_or_a_stream_that_is_not_a_boolean_is_refused_and_nothing_is_sent(caplog, body):
    caplog.set_level(logging.INFO, logger="uvicorn.error")
    sent = []

    def upstream(request):
        sent.append(request)
        return httpx.Response(200, stream=Chunks(b"{}"), headers={"content-type": "application/json"})

    async def check(client, session):
        response = await client.post("/v1/messages", json=body, headers={"authorization": f"Bearer {session.secret}"})
        assert response.status_code == 400
        assert [line.split()[1] for line in caplog.messages if line.startswith("broker event=")] == ["event=invalid_body"]

    run_app(check, upstream)
    assert not sent


@pytest.mark.parametrize("event", ["transport", "bad_nonce", "repeated_nonce"])
def test_only_retries_explicit_well_formed_nonce_challenge(event):
    calls = []
    nonce = "a" * 75

    def upstream(request):
        calls.append(request)
        if event == "transport":
            raise httpx.ReadTimeout("unsafe upstream text")
        return httpx.Response(401, stream=Chunks(), headers={
            "www-authenticate": 'DPoP error="use_dpop_nonce"',
            "dpop-nonce": nonce if event == "repeated_nonce" else "bad",
        })

    async def check(client, session):
        response = await client.post("/v1/messages", json=PAYLOAD,
                                     headers={"authorization": f"Bearer {session.secret}"})
        assert response.status_code == (504 if event == "transport" else 502)
        assert len(calls) == (2 if event == "repeated_nonce" else 1)
        assert nonce not in response.text and "unsafe upstream text" not in response.text

    run_app(check, upstream)


def test_a_session_that_ends_between_the_challenge_and_the_retry_asks_for_no_second_proof(caplog):
    caplog.set_level(logging.INFO, logger="uvicorn.error")
    sent, asked, sessions = [], [], []

    def upstream(request):
        sent.append(request)
        sessions[0].active = False
        return httpx.Response(401, stream=Chunks(), headers={
            "www-authenticate": 'DPoP error="use_dpop_nonce"', "dpop-nonce": "a" * 75})

    async def check(client, session):
        sessions.append(session)
        real = session.proof.sign

        def sign(endpoint, token=None):
            asked.append(endpoint)
            return real(endpoint, token)
        session.proof.sign = sign
        response = await client.post("/v1/messages", json=PAYLOAD,
                                     headers={"authorization": f"Bearer {session.secret}"})
        assert response.status_code == 401
        events = [line.split()[1] for line in caplog.messages if line.startswith("broker event=")]
        assert events == ["event=gateway_nonce_required", "event=session_expired"]

    run_app(check, upstream)
    assert len(sent) == len(asked) == 1


def certificate(folder, name, *, address="127.0.0.1", days=1, since=-10):
    """A certificate that vouches for itself, so it is its own authority. Returns its file, which holds its key too."""
    key = ec.generate_private_key(ec.SECP256R1())
    now = datetime.datetime.now(datetime.timezone.utc)
    subject = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, name)])
    made = (x509.CertificateBuilder().subject_name(subject).issuer_name(subject).public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now + datetime.timedelta(days=since)).not_valid_after(now + datetime.timedelta(days=days))
            .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address(address))]), False)
            .add_extension(x509.BasicConstraints(ca=True, path_length=None), True)
            .sign(key, hashes.SHA256()))
    path = folder / f"{name}.pem"
    path.write_bytes(made.public_bytes(serialization.Encoding.PEM) + key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    return path


def asked_over_tls(make_client, server_certificate, trusted):
    """Ask a server on loopback that shows `server_certificate`, with the broker's own client. Returns the status."""
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain(server_certificate)

    def serve():
        try:
            connection, _ = listener.accept()
            connection.settimeout(5)
            with connection, tls.wrap_socket(connection, server_side=True) as secured:
                secured.recv(65536)
                secured.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
        except OSError:
            pass  # The client refused the certificate.

    async def ask(client, url):
        async with client:
            return (await client.get(url)).status_code

    with socket.create_server(("127.0.0.1", 0)) as listener:
        listener.settimeout(5)
        thread = threading.Thread(target=serve)
        thread.start()
        try:
            url, client = f"https://127.0.0.1:{listener.getsockname()[1]}/", make_client(trusted)
            if isinstance(client, httpx.AsyncClient):
                return asyncio.run(ask(client, url))
            with client:
                return client.get(url).status_code
        finally:
            thread.join()


@pytest.mark.parametrize("make_client", [broker.tls_client, broker.https_client], ids=["sign-in", "session"])
def test_a_server_is_asked_only_with_a_certificate_that_holds(tmp_path, make_client):
    good, other = certificate(tmp_path, "good"), certificate(tmp_path, "other")
    elsewhere = certificate(tmp_path, "elsewhere", address="127.0.0.2")
    expired = certificate(tmp_path, "expired", days=-1)
    assert asked_over_tls(make_client, good, good) == 200
    for shown, trusted, reason in [(good, other, "self.signed certificate"), (elsewhere, elsewhere, "IP address mismatch"),
                                   (expired, expired, "certificate has expired")]:
        with pytest.raises(httpx.ConnectError, match=reason):
            asked_over_tls(make_client, shown, trusted)


def test_child_environment_has_only_local_credential(tmp_path, monkeypatch):
    for key in ("AWS_SECRET_ACCESS_KEY", "ANTHROPIC_API_KEY", "HTTPS_PROXY", "ANTHROPIC_CUSTOM_HEADERS"):
        monkeypatch.setenv(key, "untrusted-canary")
    env = broker.child_env("http://127.0.0.1:43210", "local-only", tmp_path)
    assert env["ANTHROPIC_AUTH_TOKEN"] == "local-only"
    assert env["ANTHROPIC_BASE_URL"] == "http://127.0.0.1:43210"
    assert env["CLAUDE_CONFIG_DIR"] == str(tmp_path)
    assert "untrusted-canary" not in env.values()
    # In every mode: Claude Code is not to fetch its plugin list from the internet.
    assert env["CLAUDE_CODE_DISABLE_OFFICIAL_MARKETPLACE_AUTOINSTALL"] == "1"


@pytest.mark.parametrize("names", [broker.UNIX_CHILD_ENV, broker.WINDOWS_CHILD_ENV], ids=["unix", "windows"])
def test_the_variables_claude_code_is_given_are_a_fixed_list_that_names_no_credential(tmp_path, monkeypatch, names):
    assert broker.CHILD_ENV in (broker.UNIX_CHILD_ENV, broker.WINDOWS_CHILD_ENV)
    assert "PATH" in names and len(set(names)) == len(names)
    for name in names:
        assert not any(word in name for word in ("TOKEN", "KEY", "SECRET", "AWS", "ANTHROPIC", "CLAUDE", "PROXY"))
        monkeypatch.setenv(name, "from-the-person")
    monkeypatch.setenv("LAB_NOT_LISTED", "untrusted-canary")
    monkeypatch.setattr(broker, "CHILD_ENV", names)
    env = broker.child_env("http://127.0.0.1:43210", "local-only", tmp_path)
    assert {name for name, value in env.items() if value == "from-the-person"} == set(names)
    assert "untrusted-canary" not in env.values()


def test_claude_code_on_windows_is_given_the_variable_it_cannot_start_without():
    assert "SYSTEMROOT" in broker.WINDOWS_CHILD_ENV


@pytest.mark.skipif(sys.platform == "win32", reason="an owner and a mode; Windows has a test of its own below")
def test_lab_exchange_key_requires_safe_path_and_permissions(tmp_path):
    tmp_path.chmod(0o700)
    key_path = tmp_path / "assertion.key"
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    key_path.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                          serialization.NoEncryption()))
    key_path.chmod(0o600)
    assert broker.read_exchange_key(tmp_path).public_key().public_numbers() == key.public_key().public_numbers()
    key_path.chmod(0o644)
    with pytest.raises(ValueError):
        broker.read_exchange_key(tmp_path)


NOT_WINDOWS = pytest.mark.skipif(sys.platform == "win32", reason="an owner, a mode and links; Windows has tests of its own")


def key_folder(tmp_path, key=None):
    """A folder and a client key as the lab makes them: the user's alone."""
    folder = tmp_path / "exchanger"
    folder.mkdir(mode=0o700)
    key = key or rsa.generate_private_key(public_exponent=65537, key_size=2048)
    path = folder / "assertion.key"
    path.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                       serialization.NoEncryption()))
    path.chmod(0o600)
    return folder, path


@NOT_WINDOWS
def test_a_client_key_folder_that_is_a_link_is_refused(tmp_path):
    folder, _ = key_folder(tmp_path)
    assert broker.read_exchange_key(folder).key_size == 2048
    link = tmp_path / "link"
    link.symlink_to(folder, target_is_directory=True)
    with pytest.raises(ValueError, match="owner-only lab key directory"):
        broker.read_exchange_key(link)
    # The reader itself does not follow a link either, whoever calls it.
    with pytest.raises(OSError):
        broker.read_owner_only(link)


@NOT_WINDOWS
def test_a_client_key_folder_that_others_can_enter_is_refused(tmp_path):
    folder, _ = key_folder(tmp_path)
    folder.chmod(0o750)
    with pytest.raises(ValueError, match="owner-only lab key directory"):
        broker.read_exchange_key(folder)


@NOT_WINDOWS
@pytest.mark.parametrize("asked, message", [(1, "owner-only lab key directory"), (2, "owner-only lab assertion key")])
def test_a_client_key_folder_or_file_of_another_owner_is_refused(tmp_path, monkeypatch, asked, message):
    # Nobody but root can give a file away, so the user is changed and not the file:
    # the folder's owner is compared first and the file's second.
    folder, _ = key_folder(tmp_path)
    real, calls = broker.os.getuid(), []

    def getuid():
        calls.append(None)
        return real + 1 if len(calls) == asked else real

    monkeypatch.setattr(broker.os, "getuid", getuid)
    with pytest.raises(ValueError, match=message):
        broker.read_exchange_key(folder)


@NOT_WINDOWS
def test_a_client_key_file_that_is_a_link_is_refused(tmp_path):
    folder, path = key_folder(tmp_path)
    real = tmp_path / "real.key"
    path.rename(real)
    path.symlink_to(real)
    with pytest.raises(OSError) as refused:
        broker.read_exchange_key(folder)
    assert not isinstance(refused.value, ValueError)


@NOT_WINDOWS
def test_a_client_key_file_with_a_second_name_is_refused(tmp_path):
    import os
    folder, path = key_folder(tmp_path)
    os.link(path, tmp_path / "second-name")
    with pytest.raises(ValueError, match="owner-only lab assertion key"):
        broker.read_exchange_key(folder)


@NOT_WINDOWS
def test_a_client_key_that_is_not_a_file_is_refused(tmp_path):
    import os
    folder, path = key_folder(tmp_path)
    path.unlink()
    os.mkfifo(path, 0o600)
    with pytest.raises(ValueError, match="owner-only lab assertion key"):
        broker.read_exchange_key(folder)


@NOT_WINDOWS
def test_a_client_key_file_that_is_too_long_is_refused(tmp_path):
    folder, path = key_folder(tmp_path)
    path.write_bytes(path.read_bytes() + b"\n" * 65536)
    with pytest.raises(ValueError, match="Oversized assertion key"):
        broker.read_exchange_key(folder)


@NOT_WINDOWS
def test_a_client_key_that_is_short_or_not_rsa_is_refused(tmp_path):
    from cryptography.hazmat.primitives.asymmetric import dsa
    short = tmp_path / "short"
    short.mkdir()
    folder, _ = key_folder(short, rsa.generate_private_key(public_exponent=65537, key_size=1024))
    with pytest.raises(ValueError, match="Expected RSA lab assertion key"):
        broker.read_exchange_key(folder)
    # Long enough, and not RSA.
    other = tmp_path / "other"
    other.mkdir()
    folder, _ = key_folder(other, dsa.generate_private_key(key_size=2048))
    with pytest.raises(ValueError, match="Expected RSA lab assertion key"):
        broker.read_exchange_key(folder)


@pytest.mark.skipif(sys.platform != "win32", reason="asks Windows about real files")
def test_on_windows_the_client_key_is_read_only_from_a_folder_private_to_the_user(tmp_path):
    import subprocess

    import lab_exchange
    public = tmp_path / "public"
    public.mkdir()
    lab_exchange.provision(tmp_path / "exchanger", public)
    key = broker.read_exchange_key(tmp_path / "exchanger")
    assert key.key_size == 2048
    # Reached through a junction, the same folder is refused.
    subprocess.run(["cmd", "/c", "mklink", "/J", str(tmp_path / "link"), str(tmp_path / "exchanger")],
                   check=True, capture_output=True)
    with pytest.raises(ValueError):
        broker.read_exchange_key(tmp_path / "link")
    # So is one that lists anyone else.
    subprocess.run(["icacls", str(tmp_path / "exchanger" / "assertion.key"), "/grant", "*S-1-1-0:R"],
                   check=True, capture_output=True)
    with pytest.raises(ValueError):
        broker.read_exchange_key(tmp_path / "exchanger")


def test_a_client_key_inside_the_repository_is_refused():
    with pytest.raises(ValueError, match="outside the repository"):
        broker.read_exchange_key(broker.REPO / "components" / "broker")


def test_software_key_custody_baseline():
    signer = broker.ProofClient()
    exported = signer.key.private_bytes(serialization.Encoding.DER, serialization.PrivateFormat.PKCS8,
                                        serialization.NoEncryption())
    second = serialization.load_der_private_key(exported, None)
    assert isinstance(second, ec.EllipticCurvePrivateKey)
    signature = jwt.encode({"synthetic": True}, second, algorithm="ES256")
    assert jwt.decode(signature, signer.key.public_key(), algorithms=["ES256"]) == {"synthetic": True}


def test_second_local_client_with_secret_can_invoke_until_shutdown():
    def upstream(_request):
        return httpx.Response(200, stream=Chunks(b"{}"), headers={"content-type": "application/json"})

    async def check(client, session):
        second = {"authorization": f"Bearer {session.secret}"}
        assert (await client.post("/v1/messages", json=PAYLOAD, headers=second)).status_code == 200
        session.active = False
        assert (await client.post("/v1/messages", json=PAYLOAD, headers=second)).status_code == 401

    run_app(check, upstream)


@pytest.mark.parametrize("cancel", [False, True])
def test_child_exit_or_cancellation_releases_listener(tmp_path, monkeypatch, cancel):
    import os
    import shlex
    import sys

    script = tmp_path / "client"
    report = tmp_path / "port"
    program = f"""
import json, os, time, urllib.request
from pathlib import Path
url = os.environ["ANTHROPIC_BASE_URL"]
request = urllib.request.Request(url + "/v1/messages", data=b'{{}}', headers={{
    "Content-Type": "application/json",
    "Authorization": "Bearer " + os.environ["ANTHROPIC_AUTH_TOKEN"],
}})
assert json.load(urllib.request.urlopen(request, timeout=3)) == {{"ok": True}}
Path({str(report)!r}).write_text(url)
if {cancel!r}:
    time.sleep(30)
"""
    if sys.platform == "win32":
        script = windows_stand_in(tmp_path, program)
    else:
        script.write_text(f"#!/bin/sh\nexec {shlex.quote(sys.executable)} - <<'PYTHON'{program}PYTHON\n")
        script.chmod(0o700)
    monkeypatch.setenv("PATH", os.environ["PATH"])

    def upstream(_request):
        return httpx.Response(200, stream=Chunks(b'{"ok":true}'), headers={"content-type": "application/json"})

    async def check():
        session = broker.Session("token", broker.ProofClient(), int(time.time()) + 120)
        async with httpx.AsyncClient(transport=httpx.MockTransport(upstream)) as gateway:
            task = asyncio.create_task(broker.launch(str(script), "sonnet", session, gateway))
            if cancel:
                async with asyncio.timeout(5):
                    while not report.exists():
                        if task.done():
                            await task
                            pytest.fail("Synthetic child exited before reporting its listener")
                        await asyncio.sleep(0.01)
                task.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await task
            else:
                assert await task == 0
            assert not session.active
        port = int(report.read_text().rsplit(":", 1)[1])
        with socket.socket() as check_listener:
            check_listener.settimeout(1)
            assert check_listener.connect_ex(("127.0.0.1", port)) != 0

    asyncio.run(check())


@pytest.mark.parametrize(("opening", "closing", "deepest"), [(b"[", b"]", 400000), (b'{"a":', b"}", 149000)])
def test_a_body_that_is_read_but_cannot_be_rewritten_is_refused_and_nothing_is_sent(caplog, opening, closing, deepest):
    """Through the endpoint: every depth is either sent on without its inline system
    message, or a 400 logged as invalid JSON."""
    caplog.set_level(logging.INFO, logger="uvicorn.error")
    sent, seen = [], {}

    def upstream(request):
        assert b'"role":"system"' not in request.content
        sent.append(request)
        return httpx.Response(200, stream=Chunks(b"{}"),
                              headers={"content-type": "application/json", "request-id": "0" * 32})

    async def check(client, session):
        async def outcome(depth):
            body = (b'{"model":"lab","messages":[{"role":"system","content":"s"},{"role":"user","content":"u"}],"x":'
                    + opening * depth + b"1" + closing * depth + b"}")
            caplog.clear()
            sent.clear()
            response = await client.post("/v1/messages", content=body, headers={
                "authorization": f"Bearer {session.secret}", "content-type": "application/json"})
            events = [line.split()[1] for line in caplog.messages if line.startswith("broker event=")]
            seen[depth] = (response.status_code, events[-1], len(sent))
            return seen[depth]

        low, high = 10, deepest
        forwarded, refused = (200, "event=invocation_succeeded", 1), (400, "event=invalid_json", 0)
        assert await outcome(low) == forwarded and await outcome(high) == refused
        while high - low > 1:
            middle = (low + high) // 2
            low, high = (middle, high) if (await outcome(middle))[0] == 200 else (low, middle)
        for depth in range(high, high + 40):
            await outcome(depth)
        assert set(seen.values()) == {forwarded, refused}

    run_app(check, upstream)


def test_adapts_single_inline_system_message_for_text_mock():
    import json

    user = {"role": "user", "content": "synthetic prompt"}
    system = {"role": "system", "content": [{"type": "text", "text": "synthetic context"}]}
    payload = {"messages": [user, system], "system": "existing context"}
    adapted = json.loads(broker.mock_compatible_body(json.dumps(payload).encode()))
    assert adapted["messages"] == [user]
    assert adapted["system"] == [{"type": "text", "text": "existing context"}, *system["content"]]
    # The follow-up after a tool call, as Claude Code 2.1.332 sent it (probe, 2026-11-29).
    asked = {"role": "assistant", "content": [{"type": "tool_use", "id": "t", "name": "n", "input": {}}]}
    result = {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t", "content": "r"}]}
    adapted = json.loads(broker.mock_compatible_body(json.dumps({"messages": [user, system, asked, result]}).encode()))
    assert adapted["messages"] == [user, asked, result] and adapted["system"] == system["content"]
    untouched = json.dumps({"messages": [user, asked, result]}).encode()
    assert broker.mock_compatible_body(untouched) is untouched
    for refused in ([user, system, system], [system, asked, system],
                    [user, {"role": "system", "content": [{"type": "image", "text": "x"}]}],
                    [user, {"role": "system", "content": [{"type": "text"}]}],
                    [user, {"role": "system", "content": None}], [user, {"role": "system"}]):
        with pytest.raises(broker.Failure) as failure:
            broker.mock_compatible_body(json.dumps({"messages": refused}).encode())
        assert failure.value.status == 400
    for existing in ({"type": "text"}, 5, [{"type": "image", "text": "x"}]):
        with pytest.raises(broker.Failure) as failure:
            broker.mock_compatible_body(json.dumps({"messages": [user, system], "system": existing}).encode())
        assert failure.value.status == 400
    # What is sent on is written in ASCII, so it can be longer than what arrived; the limit applies to it.
    grows = json.dumps({"messages": [user, system], "padding": "é" * (broker.BODY_LIMIT // 3)},
                       ensure_ascii=False).encode()
    assert len(grows) < broker.BODY_LIMIT
    with pytest.raises(broker.Failure) as failure:
        broker.mock_compatible_body(grows)
    assert failure.value.status == 413


def test_every_route_the_lab_writes_allows_what_the_text_only_profile_asks_for():
    import json
    import re
    from pathlib import Path
    import bedrock
    from lab_fixtures import routes
    repo = Path(broker.__file__).resolve().parents[2]
    example = json.loads((repo / "components/gateway/bedrock-routes.example.json").read_text())
    written = [route["max_output_tokens"] for route in example.values()]
    written += map(int, re.findall(r'"max_output_tokens": (\d+)', (repo / "deploy/aws/use-bedrock.sh").read_text()))
    assert len(written) == 2 and all(limit >= broker.PROFILE_OUTPUT_TOKENS for limit in written)
    # Each is a limit a route may have, and so is what the profile asks for.
    for limit in (*written, broker.PROFILE_OUTPUT_TOKENS):
        bedrock.validate_routes(routes(max_output_tokens=limit))
    # The checks with the installed Claude Code: every route they build allows exactly that.
    built = re.findall(r"\broutes\(([^()]*)\)", (repo / "components/gateway/manual_claude_check.py").read_text())
    assert len(built) == 2
    assert all(re.search(r"max_output_tokens=broker\.PROFILE_OUTPUT_TOKENS$", call) for call in built)


def test_text_only_profile_is_explicit_and_bounded(tmp_path):
    normal = broker.child_env("http://127.0.0.1:12345", "local", tmp_path)
    assert "CLAUDE_CODE_MAX_OUTPUT_TOKENS" not in normal
    restricted = broker.child_env("http://127.0.0.1:12345", "local", tmp_path, text_only=True)
    assert restricted["CLAUDE_CODE_MAX_OUTPUT_TOKENS"] == str(broker.PROFILE_OUTPUT_TOKENS)
    assert restricted["CLAUDE_CODE_DISABLE_THINKING"] == "1"
    assert restricted["MAX_THINKING_TOKENS"] == "0"
    assert restricted["CLAUDE_CODE_EFFORT_LEVEL"] == "unset"
    assert restricted["DISABLE_PROMPT_CACHING"] == "1"
    assert restricted["CLAUDE_CODE_DISABLE_STRUCTURED_OUTPUTS"] == "1"
    assert restricted["CLAUDE_CODE_MAX_RETRIES"] == "0"


def test_the_session_folder_is_named_to_claude_code_the_way_it_looks_it_up():
    assert broker.project_names("/private/tmp/llm-broker-x", windows=False) == ["/private/tmp/llm-broker-x"]
    # Seen in the configuration Claude Code 2.1.341 wrote on Windows: forward slashes, either case of the drive.
    assert broker.project_names("C:\\Users\\someone\\Temp\\llm-broker-x\\session", windows=True) == [
        "C:/Users/someone/Temp/llm-broker-x/session", "c:/Users/someone/Temp/llm-broker-x/session"]
