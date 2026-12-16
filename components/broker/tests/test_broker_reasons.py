"""What the broker says when it stops: one fixed line for each cause, and nothing else."""

import asyncio
import contextlib
import logging
import os
import re
import shutil
import signal
import socket
import ssl
import sys
import threading
import types
import webbrowser

import httpx
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa

import broker
import broker_reasons
import lab_invoke
import login as login_module
import oidc
from test_broker import certificate

# In every error, path, option and reply below; never to be printed.
CANARY = "CANARY-do-not-print"
UNIX = pytest.mark.skipif(sys.platform == "win32", reason="modes and a shell script; the same code runs on Windows")
WHICH = shutil.which
SERVER_STAGES = ["keycloak", "authority", "gateway", "mcp_gateway"]
NAMES = {"keycloak": "Keycloak", "authority": "the authorization server", "gateway": "the model gateway",
         "mcp_gateway": "the MCP gateway"}


def every_phrase():
    return ({*broker_reasons.REASONS.values()}
            | {text.format(name) for text in broker_reasons.SERVER_REASONS.values()
               for name in broker_reasons.SERVERS.values()}
            | {broker_reasons.UNEXPECTED.format(doing) for doing in broker_reasons.DOING.values()})


def write_key(folder, key):
    folder.mkdir(mode=0o700, exist_ok=True)
    path = folder / "assertion.key"
    path.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                       serialization.NoEncryption()))
    path.chmod(0o600)


class Broker:
    """The real `main`, with everything in front of the stage under test replaced."""

    def __init__(self, monkeypatch, tmp_path, capfd, caplog):
        caplog.set_level(logging.DEBUG)
        self.patch, self.capfd, self.caplog = monkeypatch, capfd, caplog
        self.folder = tmp_path / CANARY
        self.folder.mkdir()
        self.good = certificate(tmp_path, "good")
        self.cas = dict.fromkeys(SERVER_STAGES, self.good)
        self.options = []
        monkeypatch.setattr(broker.shutil, "which", lambda name: sys.executable)

    def signed_in(self):
        """The key is read and the sign-in is done."""
        self.patch.setattr(broker, "read_exchange_key",
                           lambda _: rsa.generate_private_key(public_exponent=65537, key_size=2048))

        def login(identity):
            identity.subject_token, identity.refresh_token, identity.session = CANARY, CANARY, CANARY
        self.patch.setattr(broker, "login", login)

    def with_tokens(self, mcp=False):
        """The tokens are there and have been checked."""
        self.patch.setattr(broker, "acquire", lambda args, proof: (CANARY, CANARY if mcp else None,
                                                                   broker.ProofClient(), None))

        async def verified(*_):
            return 2 ** 31
        self.patch.setattr(broker, "verified", verified)

    def in_session(self, body):
        """Everything before Claude Code is done; `body` runs in the session's place."""
        self.with_tokens()
        self.patch.setattr(broker, "https_client", lambda ca: httpx.AsyncClient(
            transport=httpx.MockTransport(lambda request: httpx.Response(200))))
        if body is not None:
            self.patch.setattr(broker, "serve_claude", body)

    def stops(self):
        """Run `main`. Returns the one reason it printed, or None."""
        mcp = ["--mcp-gateway-ca", str(self.cas["mcp_gateway"])] if self.cas["mcp_gateway"] else []
        self.patch.setattr(sys, "argv", [
            "broker.py", str(self.folder), "--keycloak-ca", str(self.cas["keycloak"]),
            "--as-ca", str(self.cas["authority"]), "--gateway-ca", str(self.cas["gateway"]), *mcp, *self.options])
        self.caplog.clear()
        self.capfd.readouterr()
        assert broker.main() == 1
        printed = self.capfd.readouterr()
        assert CANARY not in printed.out + printed.err + self.caplog.text
        assert "Traceback" not in printed.err
        assert [line.split()[1] for line in self.caplog.messages if line.startswith("broker event=")][-1] \
            == "event=session_failed"
        lines = [line for line in printed.err.splitlines() if line.startswith("The broker stopped: ")]
        if not lines:
            return None
        line, = lines
        phrase = line.removeprefix("The broker stopped: ")
        assert phrase in every_phrase()
        return phrase


@pytest.fixture
def started(monkeypatch, tmp_path, capfd, caplog):
    return Broker(monkeypatch, tmp_path, capfd, caplog)


@contextlib.contextmanager
def https_server(shown, status=200, body=b"{}"):
    """A real HTTPS server on loopback that gives every request the same answer. Yields its address.

    With None as the certificate it speaks plain HTTP, and with None as the status it
    leaves without an answer."""
    tls = None
    if shown is not None:
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.load_cert_chain(shown)
    reply = (f"HTTP/1.1 {status} {CANARY}\r\nContent-Length: {len(body)}\r\nX-Note: {CANARY}\r\n"
             "Connection: close\r\n\r\n").encode() + body

    def serve():
        while True:
            try:
                connection, _ = listener.accept()
            except OSError:
                return
            connection.settimeout(5)
            try:
                with connection, (tls.wrap_socket(connection, server_side=True) if tls else connection) as secured:
                    # Read the whole request: Linux throws the answer away if the rest arrives after the close.
                    head, _, rest = secured.recv(65536).partition(b"\r\n\r\n")
                    length = re.search(rb"content-length: (\d+)", head.lower())
                    while length and len(rest) < int(length[1]) and (more := secured.recv(65536)):
                        rest += more
                    if status is not None:
                        secured.sendall(reply)
            except OSError:
                pass  # The client refused the certificate.

    with socket.create_server(("127.0.0.1", 0)) as listener:
        listener.settimeout(20)
        thread = threading.Thread(target=serve, daemon=True)
        thread.start()
        try:
            yield f"https://127.0.0.1:{listener.getsockname()[1]}"
        finally:
            with contextlib.suppress(OSError):
                listener.shutdown(socket.SHUT_RDWR)


def point_at(started, which, address, other):
    """Make the broker reach the server `which` at `address`, and have what comes before it done."""
    if which == "keycloak":
        started.patch.setattr(broker, "read_exchange_key", lambda _: None)
        started.patch.setattr(oidc, "ISSUER", address)
    elif which == "authority":
        started.signed_in()
        started.patch.setattr(lab_invoke, "ISSUER", address)
    else:
        started.with_tokens(mcp=which == "mcp_gateway")
        started.patch.setattr(broker, "GATEWAY", (address if which == "gateway" else other) + "/v1/messages")
        started.patch.setattr(broker, "MCP_RESOURCE", address + "/mcp")


# --- The four servers ---

@pytest.mark.parametrize("which", SERVER_STAGES)
def test_a_server_that_is_silent_or_shows_a_wrong_certificate_is_named(started, tmp_path, which):
    name = NAMES[which]
    expired = certificate(tmp_path, "expired", days=-1)
    elsewhere = certificate(tmp_path, "elsewhere", address="127.0.0.2")
    stranger = certificate(tmp_path, "stranger")
    untrusted = f"the certificate of {name} is not one the given authority file vouches for, or is for another address."
    with https_server(started.good) as other:
        for shown, trusted, phrase in [
                (expired, expired, f"the certificate of {name} has expired. "
                                   "Lab certificates last seven days: make new ones."),
                (elsewhere, elsewhere, untrusted), (stranger, started.good, untrusted)]:
            started.cas[which] = trusted
            with https_server(shown) as address:
                point_at(started, which, address, other)
                assert started.stops() == phrase
        started.cas[which] = started.good
        with socket.create_server(("127.0.0.1", 0)) as free:
            address = f"https://127.0.0.1:{free.getsockname()[1]}"
        point_at(started, which, address, other)
        assert started.stops() == f"{name} gave no answer. Is it running?"


@pytest.mark.parametrize("which", SERVER_STAGES)
@pytest.mark.parametrize("status", [302, 404, 429, 503])
def test_a_server_that_answers_with_an_error_is_named(started, which, status):
    with (https_server(started.good) as other,
          https_server(started.good, status, CANARY.encode()) as address):
        point_at(started, which, address, other)
        # Below 500 the authorization server has refused the exchange.
        assert started.stops() == (broker_reasons.REASONS["tokens"] if which == "authority" and status < 500
                                   else f"{NAMES[which]} answered with an error.")


@pytest.mark.parametrize("which", SERVER_STAGES)
def test_a_certificate_of_tomorrow_and_a_port_without_https_are_named(started, tmp_path, which):
    tomorrow = certificate(tmp_path, "tomorrow", since=1, days=2)
    with https_server(started.good) as other:
        started.cas[which] = tomorrow
        with https_server(tomorrow) as address:
            point_at(started, which, address, other)
            assert started.stops() == f"the certificate of {NAMES[which]} is not valid yet. Check this computer's clock."
        started.cas[which] = started.good
        with https_server(None) as address:
            point_at(started, which, address, other)
            assert started.stops() == f"{NAMES[which]} did not answer as an HTTPS server. Is another program on its port?"


@pytest.mark.parametrize("which", SERVER_STAGES)
@pytest.mark.parametrize("content", [None, "", CANARY, "a folder", "not readable", "under a file", "a loop"])
def test_an_authority_file_that_cannot_be_used_is_named(started, tmp_path, which, content):
    if content == "not readable" and (sys.platform == "win32" or os.getuid() == 0):
        pytest.skip("this user can read every file, or the file has no mode")
    path = tmp_path / f"{CANARY}.pem"
    if content == "a folder":
        path.mkdir()
    elif content == "under a file":
        path.write_text("")
        path = path / "ca.pem"
    elif content == "a loop":
        if sys.platform == "win32":
            pytest.skip("making a link needs a right the user may not have")
        path.symlink_to(path)
    elif content is not None:
        path.write_text(content)
        if content == "not readable":
            path.chmod(0)
    started.cas[which] = path
    with https_server(started.good) as other:
        point_at(started, which, other, other)
        assert started.stops() == (f"the certificate authority file given for {NAMES[which]} is missing or "
                                   "is not a certificate.")


@pytest.mark.parametrize("which", SERVER_STAGES)
def test_a_server_that_leaves_without_an_answer_gave_none(started, which):
    with https_server(started.good) as other, https_server(started.good, None) as address:
        point_at(started, which, address, other)
        assert started.stops() == f"{NAMES[which]} gave no answer. Is it running?"


@pytest.mark.parametrize("name", NAMES)
def test_a_connection_lost_on_the_way_is_not_called_a_server_without_https(name):
    with pytest.raises(httpx.ReadError) as caught:
        with broker_reasons.stage("sign_in" if name == "keycloak" else name):
            raise httpx.ReadError(CANARY) from ssl.SSLEOFError(8, CANARY)
    assert broker_reasons.reason(caught.value) == f"{NAMES[name]} gave no answer. Is it running?"


# --- Before the sign-in ---

def test_a_claude_code_that_is_not_there_is_named(started):
    started.patch.setattr(broker.shutil, "which", WHICH)
    started.options = ["--claude", CANARY]
    assert started.stops() == broker_reasons.REASONS["claude_missing"]


@UNIX
def test_every_way_a_client_key_is_refused_gives_the_same_reason(started):
    phrase = broker_reasons.REASONS["key"]
    good = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    assert started.stops() == phrase  # There is no key file.
    started.folder.rmdir()
    assert started.stops() == phrase
    write_key(started.folder, good)
    started.folder.chmod(0o755)
    assert started.stops() == phrase
    started.folder.chmod(0o700)
    (started.folder / "assertion.key").chmod(0o644)
    assert started.stops() == phrase
    write_key(started.folder, rsa.generate_private_key(public_exponent=65537, key_size=1024))
    assert started.stops() == phrase
    (started.folder / "assertion.key").write_text(CANARY)
    assert started.stops() == phrase
    write_key(started.folder, ec.generate_private_key(ec.SECP256R1()))
    assert started.stops() == phrase


def test_a_client_key_the_library_does_not_know_gives_the_reason_and_no_traceback(started):
    from cryptography.exceptions import UnsupportedAlgorithm

    def refuse(_):
        raise UnsupportedAlgorithm(CANARY)
    started.patch.setattr(broker, "read_exchange_key", refuse)
    assert started.stops() == broker_reasons.REASONS["key"]


def test_a_signing_helper_that_is_missing_or_gives_no_key_is_named(started, tmp_path):
    phrase = broker_reasons.REASONS["helper"]
    started.options = ["--secure-signer", str(tmp_path / CANARY / "none")]
    assert started.stops() == phrase
    # A program that is no helper: it ends without an answer.
    started.options = ["--secure-signer", sys.executable]
    import hardware_signer
    real = hardware_signer.subprocess.Popen
    started.patch.setattr(hardware_signer.subprocess, "Popen", lambda _, **options: real(
        [sys.executable, "-c", f"import sys; print({CANARY!r}); print({CANARY!r}, file=sys.stderr)"], **options))
    assert started.stops() == phrase


def test_advice_that_was_printed_is_not_followed_by_a_second_reason(started):
    import hardware_signer

    def refuse(_):
        raise hardware_signer.OtherAddresses(CANARY)
    started.patch.setattr(hardware_signer, "HardwareProofClient", refuse)
    started.options = ["--secure-signer", sys.executable]
    assert started.stops() is None
    started.options = ["--interactive"]
    started.patch.setattr(sys, "stdin", types.SimpleNamespace(isatty=lambda: True, fileno=lambda: 0))
    started.patch.setattr(sys.stdout, "isatty", lambda: True, raising=False)
    started.signed_in()
    started.patch.setattr(broker, "login", lambda identity: None)
    assert started.stops() is None


# --- The sign-in and the exchange ---

def signing_in(started, *, discover=lambda self: None, open_browser=lambda url: True):
    """The real `login`, up to Keycloak's description of itself and the browser."""
    started.patch.setattr(broker, "read_exchange_key", lambda _: None)
    started.patch.setattr(oidc.Keycloak, "discover", discover)
    started.patch.setattr(broker, "login", lambda keycloak: login_module.login(keycloak, open_browser))


def test_a_keycloak_that_is_not_as_the_lab_expects_is_named(started):
    started.patch.setattr(broker, "read_exchange_key", lambda _: None)
    with https_server(started.good, body=b'{"issuer": "%s"}' % CANARY.encode()) as address:
        started.patch.setattr(oidc, "ISSUER", address)
        assert started.stops() == broker_reasons.REASONS["issuer"]


def test_the_ways_a_browser_sign_in_fails_are_told_apart(started):
    started.patch.setattr(login_module, "CALLBACK_PORT", 0)
    signing_in(started, open_browser=lambda url: False)
    assert started.stops() == broker_reasons.REASONS["browser"]

    def no_browser(url):
        raise webbrowser.Error(CANARY)
    signing_in(started, open_browser=no_browser)
    assert started.stops() == broker_reasons.REASONS["browser"]

    signing_in(started)
    with started.patch.context() as patch:
        patch.setattr(oidc, "TRANSACTION_LIFETIME", 0)
        assert started.stops() == broker_reasons.REASONS["late"]

    with socket.create_server(("127.0.0.1", 0)) as taken:
        started.patch.setattr(login_module, "CALLBACK_PORT", taken.getsockname()[1])
        started.patch.setattr(login_module.CallbackServer, "allow_reuse_address", False)
        assert started.stops() == broker_reasons.REASONS["port"]


@pytest.mark.parametrize("failure, phrase", [
    (None, "denied"), (oidc.LoginError(CANARY), "denied"), (oidc.SignerFailed(CANARY), "signer"),
    (oidc.LoginUnavailable(CANARY), "silent")])
def test_why_the_code_was_not_redeemed_is_kept(started, failure, phrase):
    """The browser comes back, and what goes wrong then is what the broker says."""
    def handle_request(server):
        server.consumed, server.failure = True, failure
    started.patch.setattr(login_module, "CALLBACK_PORT", 0)
    started.patch.setattr(login_module.CallbackServer, "handle_request", handle_request)
    signing_in(started)
    expected = (broker_reasons.SERVER_REASONS[phrase].format("Keycloak") if phrase == "silent"
                else broker_reasons.REASONS[phrase])
    assert started.stops() == expected


@pytest.mark.parametrize("status, body", [(400, b'{"error": "x"}'), (401, CANARY.encode()), (200, b"{}"),
                                          (200, CANARY.encode()), (200, b'{"access_token": "x"}')])
def test_an_exchange_that_is_refused_or_gives_no_good_token_is_named(started, status, body):
    started.signed_in()
    with https_server(started.good, status, body) as address:
        started.patch.setattr(lab_invoke, "ISSUER", address)
        assert started.stops() == broker_reasons.REASONS["tokens"]


def test_a_helper_that_ends_before_the_exchange_is_named_and_not_the_server(started):
    class Helper(broker.ProofClient):
        process = types.SimpleNamespace(poll=lambda: 1)

        def sign(self, endpoint, token=None):
            raise ValueError(CANARY)

        def close(self):
            pass

    import hardware_signer
    started.signed_in()
    started.patch.setattr(hardware_signer, "HardwareProofClient", lambda _: Helper())
    started.options = ["--secure-signer", sys.executable]
    assert started.stops() == broker_reasons.REASONS["signer"]
    # A helper that has ended is not blamed for what a server did.
    started.patch.setattr(Helper, "sign", lambda *_: "proof")
    with https_server(started.good, 503) as address:
        started.patch.setattr(lab_invoke, "ISSUER", address)
        assert started.stops() == "the authorization server answered with an error."


def test_tokens_that_fail_the_gateways_own_checks_are_named(started):
    started.patch.setattr(broker, "acquire", lambda *_: (CANARY, None, broker.ProofClient(), None))
    assert started.stops() == broker_reasons.REASONS["tokens"]

    async def no_keys(*_):
        raise broker.Failure(503, "trust_unavailable")
    started.patch.setattr(broker, "validate_access_token", no_keys)
    assert started.stops() == broker_reasons.REASONS["trust"]


# --- The session ---

def claude(started, script):
    program = started.folder / "claude"
    program.write_text(f"#!/bin/sh\n{script}\n")
    program.chmod(0o700)
    started.patch.setattr(broker.shutil, "which", lambda name: str(program))
    return program


@UNIX
def test_the_stages_of_a_session_are_told_apart(started):
    started.cas["mcp_gateway"] = None
    started.in_session(None)
    claude(started, "exit 0").chmod(0o600)
    assert started.stops() == broker_reasons.REASONS["claude_start"]

    claude(started, "sleep 60")
    with started.patch.context() as patch:
        # Tokens that have ended leave a fixed prompt its last minute, made half a second here.
        patch.setattr(broker.Session, "check_active", lambda self: None)

        async def verified(*_):
            return 0
        patch.setattr(broker, "verified", verified)
        real = asyncio.timeout
        patch.setattr(broker.asyncio, "timeout", lambda seconds: real(0.5 if seconds > 60 else seconds))
        assert started.stops() == broker_reasons.REASONS["claude_late"]

    async def verified_late(*_):
        return 0
    with started.patch.context() as patch:
        patch.setattr(broker, "verified", verified_late)
        assert started.stops() == broker_reasons.REASONS["ended"]

    with started.patch.context() as patch:
        def no_folder(**_):
            raise PermissionError(CANARY)
        patch.setattr(broker.tempfile, "TemporaryDirectory", no_folder)
        assert started.stops() == broker_reasons.REASONS["set_up"]

    async def no_start(self, sockets=None):
        raise OSError(CANARY)
    with started.patch.context() as patch:
        patch.setattr(broker.BrokerServer, "serve", no_start)
        assert started.stops() == broker_reasons.REASONS["listener"]


@UNIX
def test_a_listener_that_stops_or_does_not_end_is_named(started):
    started.cas["mcp_gateway"] = None
    started.in_session(None)
    real = broker.BrokerServer.serve

    async def stops_early(self, sockets=None):
        self.started = True
        await asyncio.sleep(0.5)

    async def crashes(self, sockets=None):
        await stops_early(self)
        raise OSError(CANARY)
    claude(started, "sleep 60")
    for serve in (stops_early, crashes):
        with started.patch.context() as patch:
            patch.setattr(broker.BrokerServer, "serve", serve)
            assert started.stops() == broker_reasons.REASONS["listener"]

    async def ends_badly(self, sockets=None):
        await real(self, sockets=sockets)
        raise OSError(CANARY)
    claude(started, "exit 0")
    with started.patch.context() as patch:
        patch.setattr(broker.BrokerServer, "serve", ends_badly)
        assert started.stops() == broker_reasons.REASONS["clear_up"]


@UNIX
def test_an_error_in_the_session_keeps_its_stage_while_the_session_is_cleared_up(started):
    """The clearing-up runs after the error; the reason is still where the error came from."""
    started.cas["mcp_gateway"] = None
    started.in_session(None)
    claude(started, "sleep 60")

    async def wait(*_, **__):
        raise RuntimeError(CANARY)
    with started.patch.context() as patch:
        patch.setattr(broker.asyncio, "wait", wait)
        assert started.stops() == "the broker met an error it does not expect, during the session."

        # Also when the clearing-up fails too.
        real = broker.BrokerServer.serve

        async def ends_badly(self, sockets=None):
            await real(self, sockets=sockets)
            raise OSError(CANARY)
        patch.setattr(broker.BrokerServer, "serve", ends_badly)
        assert started.stops() == "the broker met an error it does not expect, during the session."


# --- Errors nobody foresaw, and the list itself ---

@pytest.mark.parametrize("error", [RuntimeError(CANARY), RecursionError(CANARY), ExceptionGroup(CANARY, [OSError()])])
def test_an_unexpected_error_says_where_and_prints_no_traceback(started, error):
    def fail(*_, **__):
        raise error
    started.patch.setattr(broker, "acquire", fail)
    assert started.stops() == "the broker met an error it does not expect, between two stages."


@pytest.mark.parametrize("kind", [RuntimeError, OSError, ValueError, KeyError, TimeoutError, httpx.ReadTimeout,
                                  httpx.InvalidURL, oidc.LoginError, oidc.LoginUnavailable, UnicodeError,
                                  ssl.SSLError, MemoryError, webbrowser.Error])
def test_every_stage_and_kind_of_error_has_a_reason_from_the_fixed_list(kind):
    for name in {*broker_reasons.DOING, *broker_reasons.REASONS, *broker_reasons.SERVERS, "unknown"}:
        error = kind(CANARY)
        if name is not None:
            broker_reasons.mark(error, name)
        assert broker_reasons.reason(error) in every_phrase(), name


def test_the_innermost_stage_stays():
    with pytest.raises(OSError) as caught:
        with broker_reasons.stage("gateway"):
            with broker_reasons.stage("key"):
                raise OSError
    assert broker_reasons.reason(caught.value) == broker_reasons.REASONS["key"]


@UNIX
def test_a_broker_that_is_told_to_stop_prints_no_reason(started, capfd, caplog):
    started.patch.setattr(sys, "argv", ["broker.py", "dir", "--keycloak-ca", "a", "--as-ca", "b", "--gateway-ca", "c"])

    async def told_to_stop(*_, **__):
        os.kill(os.getpid(), signal.SIGTERM)
        await asyncio.sleep(5)
    started.in_session(told_to_stop)
    assert broker.main() == 130
    assert "The broker stopped" not in capfd.readouterr().err
    assert "event=session_cancelled" in caplog.text
