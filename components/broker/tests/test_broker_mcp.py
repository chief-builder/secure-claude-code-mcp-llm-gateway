"""The broker's MCP mode: a second local path that relays to the MCP gateway."""

import argparse
import asyncio
import json
import logging
import os
import secrets
import shlex
import stat
import sys
import time
from pathlib import Path

import certifi
import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

import broker
import gateway
import mcp_gateway
import mock_mcp
from dpop import token_hash
from foundation import MCP_RESOURCE, MCP_SCOPE, public_jwk
from lab_fixtures import Bytes, reply
import lab_addresses
from lab_address_sets import MINE
from claude_stand_in import windows_stand_in

HOST = "127.0.0.1:54321"
MODEL_TOKEN, MCP_TOKEN = "model-token-canary", "mcp-token-canary"
VERSION = "2026-07-28"
META = {"io.modelcontextprotocol/protocolVersion": VERSION, "io.modelcontextprotocol/clientCapabilities": {}}
LIST = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {"_meta": META}}
MCP = {"MCP-Protocol-Version": VERSION, "Mcp-Method": "tools/list"}
NONCE = "N" * 75
CHALLENGE = 'DPoP error="use_dpop_nonce", scope="mcp:invoke", resource_metadata="' + mcp_gateway.METADATA + '"'


def json_reply(data, status=200, **headers):
    return raw_reply(status, json.dumps(data).encode(), "application/json", **headers)


def raw_reply(status, body, media, **headers):
    # A stream, as a live reply is.
    return httpx.Response(status, stream=Bytes(body), headers={"content-type": media, **headers})


def run_app(check, mcp_upstream, model_upstream=None, *, mcp=True):
    """A broker app whose two gateways are stand-ins; `check` gets a local client."""
    async def run():
        session = broker.Session(MODEL_TOKEN, broker.ProofClient(), int(time.time()) + 120,
                                 mcp_token=MCP_TOKEN if mcp else None)
        model = model_upstream or (lambda request: json_reply({"ok": True}))
        async with (httpx.AsyncClient(transport=httpx.MockTransport(model)) as llm,
                    httpx.AsyncClient(transport=httpx.MockTransport(mcp_upstream)) as tools):
            app = broker.create_app(session, llm, HOST, tools if mcp else None)
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                         base_url=f"http://{HOST}") as client:
                await check(client, session)
    asyncio.run(run())


def local(session, **extra):
    return {"authorization": f"Bearer {session.secret}", **MCP, **extra}


def test_relays_to_the_mcp_gateway_with_the_mcp_token_and_a_fresh_proof(caplog):
    caplog.set_level(logging.INFO, logger="uvicorn.error")
    seen = []
    raw = json.dumps({**LIST, "params": {**LIST["params"], "note": "body-canary"}}, indent=3).encode()

    def upstream(request):
        claims = jwt.decode(request.headers["dpop"], options={"verify_signature": False})
        seen.append((request, claims))
        if len(seen) == 1:
            return httpx.Response(401, headers={"www-authenticate": CHALLENGE, "dpop-nonce": NONCE,
                                                "request-id": "1" * 32})
        return json_reply({"jsonrpc": "2.0", "id": 1, "result": {"tools": []}}, 200, **{
            "request-id": "2" * 32, "www-authenticate": "DPoP", "dpop-nonce": NONCE, "set-cookie": "a=b",
            "x-upstream": "detail"})

    def hostile_id(request):
        # A gateway's request ID is written to the log only if it has the expected form.
        return json_reply({"jsonrpc": "2.0", "id": 1, "result": {}}, 200, **{"request-id": "forged event=canary"})

    async def check(client, session):
        response = await client.post("/mcp", content=raw, headers={
            **local(session), "content-type": "application/json", "mcp-name": "lab_echo",
            "x-extra": "caller-header-canary", "user-agent": "caller-agent-canary", "accept": "text/event-stream",
            "mcp-session-id": "caller-header-canary", "last-event-id": "caller-header-canary",
            "mcp-param-region": "caller-header-canary", "mcp_method": "caller-header-canary"})
        assert response.status_code == 200
        assert response.json() == {"jsonrpc": "2.0", "id": 1, "result": {"tools": []}}
        # Only the broker's own headers come back: no challenge, nonce, cookie or upstream detail.
        assert set(response.headers) == {"request-id", "cache-control", "content-type", "content-length"}
        assert response.headers["cache-control"] == "no-store"
        assert response.headers["request-id"] not in ("1" * 32, "2" * 32)
        for request, claims in seen:
            assert str(request.url) == MCP_RESOURCE and request.method == "POST"
            assert request.headers["authorization"] == f"DPoP {MCP_TOKEN}"
            assert claims["htu"] == MCP_RESOURCE and claims["ath"] == token_hash(MCP_TOKEN)
            # The body as received, the three MCP headers, and nothing else of the caller's.
            assert request.content == raw
            assert set(request.headers) == {
                "host", "authorization", "dpop", "content-type", "accept", "accept-encoding",
                "content-length", "mcp-protocol-version", "mcp-method", "mcp-name"}
            assert (request.headers["mcp-method"], request.headers["mcp-name"]) == ("tools/list", "lab_echo")
            assert request.headers["accept"] == "application/json"
            for canary in (session.secret, MODEL_TOKEN, "caller-header-canary", "caller-agent-canary"):
                assert canary not in str(request.headers)
        assert "nonce" not in seen[0][1] and seen[1][1]["nonce"] == NONCE
        assert seen[0][1]["jti"] != seen[1][1]["jti"]

    run_app(check, upstream)
    assert len(seen) == 2
    assert "event=mcp_gateway_nonce_required" in caplog.text and "gateway_request_id=" + "2" * 32 in caplog.text

    async def once(client, session):
        assert (await client.post("/mcp", json=LIST, headers=local(session))).status_code == 200

    run_app(once, hostile_id)
    assert "forged" not in caplog.text and "canary" not in caplog.text
    assert "event=mcp_request_relayed" in caplog.text
    for canary in (MCP_TOKEN, MODEL_TOKEN, "body-canary", "tools/list", "lab_echo", NONCE):
        assert canary not in caplog.text


def test_each_gateway_gets_only_its_own_token():
    sent = {"model": [], "mcp": []}

    def model(request):
        sent["model"].append(request)
        return json_reply({"ok": True})

    def tools(request):
        sent["mcp"].append(request)
        return json_reply({"jsonrpc": "2.0", "id": 1, "result": {}})

    async def check(client, session):
        assert (await client.post("/mcp", json=LIST, headers=local(session))).status_code == 200
        assert (await client.post("/v1/messages", headers={"authorization": f"Bearer {session.secret}"}, json={
            "model": "lab", "messages": [{"role": "user", "content": "x"}]})).status_code == 200

    run_app(check, tools, model)
    (model_request,), (mcp_request,) = sent["model"], sent["mcp"]
    assert model_request.headers["authorization"] == f"DPoP {MODEL_TOKEN}" and MCP_TOKEN not in str(model_request.headers)
    assert mcp_request.headers["authorization"] == f"DPoP {MCP_TOKEN}" and MODEL_TOKEN not in str(mcp_request.headers)
    assert jwt.decode(model_request.headers["dpop"], options={"verify_signature": False})["htu"] == broker.GATEWAY
    assert jwt.decode(mcp_request.headers["dpop"], options={"verify_signature": False})["htu"] == MCP_RESOURCE


@pytest.mark.parametrize("change", [
    {"authorization": None}, {"authorization": "Bearer wrong-secret-wrong-secret-wrong"},
    {"authorization": "DPoP {secret}"}, {"host": "127.0.0.1:1"}, {"host": "localhost:54321"},
    {"origin": "http://127.0.0.1:54321"}, {"forwarded": "for=1.2.3.4"}, {"x-forwarded-for": "1.2.3.4"},
    {"x-forwarded-host": "elsewhere"}, {"dpop": "proof"}, {"cookie": "a=b"}, {"x-api-key": "k"},
    {"content-type": "text/plain"}, {"content-encoding": "gzip"}, {"mcp-method": "tools/list\x7f"},
    {"mcp-name": "x" * 1025}, {"mcp-method": ""},
])
def test_refuses_locally_and_sends_nothing(change):
    sent = []

    async def check(client, session):
        headers = {**local(session), "content-type": "application/json"}
        for name, value in change.items():
            headers.pop(name, None)
            headers = {key: value_ for key, value_ in headers.items() if key.lower() != name}
            if value is not None:
                headers[name] = value.replace("{secret}", session.secret)
        response = await client.post("/mcp", content=json.dumps(LIST).encode(), headers=headers)
        assert response.status_code in (400, 401, 415)
        assert "dpop" not in response.headers.get("www-authenticate", "").lower()

    run_app(check, lambda request: sent.append(request) or json_reply({}))
    assert not sent


def test_refuses_other_local_requests_and_sends_nothing():
    sent = []

    async def check(client, session):
        headers = {**local(session), "content-type": "application/json"}
        body = json.dumps(LIST).encode()
        duplicate = [*headers.items(), ("mcp-method", "tools/call")]
        assert (await client.post("/mcp", content=body, headers=duplicate)).status_code == 400
        twice = [*headers.items(), ("content-type", "application/json")]
        assert (await client.post("/mcp", content=body, headers=twice)).status_code == 415
        assert (await client.post("/mcp?x=1", content=body, headers=headers)).status_code == 400
        assert (await client.post("/mcp", content=b"x" * (broker.BODY_LIMIT + 1), headers=headers)).status_code == 413
        for method in ("GET", "DELETE", "PUT"):
            assert (await client.request(method, "/mcp", headers=headers)).status_code == 405
        assert (await client.post("/mcp/", content=body, headers=headers)).status_code == 404
        session.expiry = int(time.time()) - 1
        assert (await client.post("/mcp", content=body, headers=headers)).status_code == 401
        session.expiry = int(time.time()) + 120
        session.active = False
        assert (await client.post("/mcp", content=body, headers=headers)).status_code == 401

    run_app(check, lambda request: sent.append(request) or json_reply({}))
    assert not sent


def test_an_ended_session_is_refused_at_the_door_and_again_before_signing(monkeypatch):
    """Two separate checks: one when the request arrives, one each time a proof is about to be made."""
    forwarded = []

    async def recorded(*arguments):
        forwarded.append(arguments)
        return 200, b"{}"

    async def at_the_door(client, session):
        monkeypatch.setattr(broker, "forward_mcp", recorded)
        session.active = False
        assert (await client.post("/mcp", json=LIST, headers=local(session))).status_code == 401

    run_app(at_the_door, lambda request: pytest.fail("reached the gateway"))
    assert not forwarded
    monkeypatch.undo()

    async def before_signing():
        session = broker.Session(MODEL_TOKEN, broker.ProofClient(), int(time.time()) + 120, mcp_token=MCP_TOKEN)
        session.active = False
        async with httpx.AsyncClient(transport=httpx.MockTransport(
                lambda request: pytest.fail("reached the gateway"))) as client:
            with pytest.raises(broker.Failure) as refused:
                await broker.forward_mcp(client, session, b"{}", {}, "0" * 32)
        assert refused.value.status == 401

    asyncio.run(before_signing())


def test_without_mcp_mode_the_path_does_not_exist():
    sent = []

    async def check(client, session):
        assert (await client.post("/mcp", json=LIST, headers=local(session))).status_code == 404
        assert session.mcp_token is None

    run_app(check, lambda request: sent.append(request) or json_reply({}), mcp=False)
    assert not sent


def nonce_challenge(**headers):
    return httpx.Response(401, headers={"www-authenticate": CHALLENGE, "dpop-nonce": NONCE, **headers})


@pytest.mark.parametrize(("respond", "status", "calls"), [
    # A refusal of the broker's own credential is not passed on as one.
    (lambda n: httpx.Response(401, headers={"www-authenticate": 'DPoP error="invalid_token"'}), 502, 1),
    (lambda n: httpx.Response(403, headers={"www-authenticate": 'DPoP error="insufficient_scope"'}), 502, 1),
    (lambda n: nonce_challenge(), 502, 2),
    # Only a well-formed nonce challenge is retried.
    (lambda n: nonce_challenge(**{"dpop-nonce": "short"}), 502, 1),
    (lambda n: httpx.Response(401, headers={"www-authenticate": CHALLENGE}), 502, 1),
    (lambda n: httpx.Response(401, headers=[("www-authenticate", CHALLENGE), ("www-authenticate", "Bearer"),
                                             ("dpop-nonce", NONCE)]), 502, 1),
    (lambda n: httpx.Response(401, headers={"www-authenticate": 'Bearer error="use_dpop_nonce"', "dpop-nonce": NONCE}), 502, 1),
    (lambda n: raw_reply(200, b"<html>", "text/html"), 502, 1),
    (lambda n: raw_reply(200, b"x" * (broker.BODY_LIMIT + 1), "application/json"), 502, 1),
    (lambda n: raw_reply(200, b"{}", "application/json", **{"content-encoding": "gzip"}), 502, 1),
    (lambda n: (_ for _ in ()).throw(httpx.ConnectError("refused")), 502, 1),
    (lambda n: (_ for _ in ()).throw(httpx.ReadTimeout("slow")), 504, 1),
    # The gateway's own answers to the request are passed on as they are.
    (lambda n: json_reply({"jsonrpc": "2.0", "id": 1, "error": {"code": -32601, "message": "Method not found"}}, 404), 404, 1),
    (lambda n: json_reply({"jsonrpc": "2.0", "id": 1, "error": {"code": -32020, "message": "mismatch"}}, 400), 400, 1),
    (lambda n: httpx.Response(413, stream=Bytes()), 413, 1),
    (lambda n: httpx.Response(502, stream=Bytes()), 502, 1),
])
def test_gateway_replies(respond, status, calls):
    sent = []

    def upstream(request):
        sent.append(request)
        return respond(len(sent))

    async def check(client, session):
        response = await client.post("/mcp", json=LIST, headers=local(session))
        assert response.status_code == status
        assert "www-authenticate" not in response.headers and "dpop-nonce" not in response.headers
        if status in (404, 400):
            assert response.json()["jsonrpc"] == "2.0"

    run_app(check, upstream)
    assert len(sent) == calls


def test_a_body_that_does_not_arrive_is_given_up_on(monkeypatch):
    monkeypatch.setattr(broker, "MCP_BODY_TIMEOUT", 0.05)
    sent = []

    async def trickle():
        yield b'{"jsonrpc":'
        await asyncio.sleep(5)
        yield b'"2.0"}'

    async def check(client, session):
        response = await client.post("/mcp", content=trickle(), headers={
            **local(session), "content-type": "application/json"})
        assert response.status_code == 400

    run_app(check, lambda request: sent.append(request) or json_reply({}))
    assert not sent


def test_a_session_that_ends_between_the_challenge_and_the_retry_sends_no_second_proof():
    sent = []
    holder = {}

    def upstream(request):
        sent.append(request)
        holder["session"].active = False
        return nonce_challenge()

    async def check(client, session):
        holder["session"] = session
        assert (await client.post("/mcp", json=LIST, headers=local(session))).status_code == 401

    run_app(check, upstream)
    assert len(sent) == 1


def test_mcp_requests_wait_for_the_session_lock(monkeypatch):
    """One proof at a time: the signer and its nonces are shared with the model path."""
    monkeypatch.setattr(broker, "MCP_DEADLINE", 0.1)
    sent = []

    async def check(client, session):
        async with session.lock:
            assert (await client.post("/mcp", json=LIST, headers=local(session))).status_code == 504
        assert not sent
        assert (await client.post("/mcp", json=LIST, headers=local(session))).status_code == 200

    run_app(check, lambda request: sent.append(request) or json_reply({}))
    assert len(sent) == 1


def test_the_deadline_bounds_a_slow_gateway(monkeypatch):
    monkeypatch.setattr(broker, "MCP_DEADLINE", 0.05)

    async def slow(request):
        await asyncio.sleep(5)
        return json_reply({})

    async def check(client, session):
        assert (await client.post("/mcp", json=LIST, headers=local(session))).status_code == 504

    run_app(check, slow)


# --- the whole MCP path, with the real MCP gateway and the SDK-built mock tool server ---

SUBJECT = "synthetic-gateway-subject-01"
UPSTREAM_SECRET = "synthetic_tool_server_secret_canary"
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
JWK = public_jwk(KEY.public_key())


def signed(proof, audience, scope, **claims):
    now = int(time.time())
    return jwt.encode({"iss": gateway.ISSUER, "aud": audience, "sub": SUBJECT, "jti": secrets.token_urlsafe(16),
                       "iat": now, "exp": now + 120, "client_id": gateway.CLIENT, "scope": scope,
                       "cnf": {"jkt": proof.jkt}, **claims},
                      KEY, algorithm="RS256", headers={"typ": "at+jwt", "kid": JWK["kid"]})


def trust(request):
    if str(request.url) == gateway.DISCOVERY:
        return reply({"issuer": gateway.ISSUER, "jwks_uri": gateway.JWKS,
                      "dpop_signing_alg_values_supported": ["ES256"]})
    return reply({"keys": [JWK]})


@pytest.mark.skipif(sys.platform == "win32", reason="runs the gateways' own code, which Windows does not run")
def test_through_the_real_mcp_gateway_claude_code_would_see_only_its_allowed_tool(tmp_path):
    tmp_path.chmod(0o700)
    nonce = tmp_path / "nonce.key"
    nonce.write_bytes(secrets.token_bytes(32))
    nonce.chmod(0o600)
    tool_server = mock_mcp.create_app(UPSTREAM_SECRET)
    gateway_app = mcp_gateway.create_app(
        certifi.where(), UPSTREAM_SECRET,
        mcp_gateway.ToolPolicy({"lab_echo": "mock"}, {SUBJECT: frozenset({"lab_echo"})}), dpop_nonce_key=nonce,
        dpop_replay_dir=tmp_path, trust_transport=httpx.MockTransport(trust),
        upstream_transport=httpx.ASGITransport(app=tool_server))

    async def check():
        proof = broker.ProofClient()
        session = broker.Session(MODEL_TOKEN, proof, int(time.time()) + 120,
                                 mcp_token=signed(proof, MCP_RESOURCE, MCP_SCOPE))
        async with (tool_server.router.lifespan_context(tool_server), gateway_app.router.lifespan_context(gateway_app),
                    httpx.AsyncClient(transport=httpx.MockTransport(lambda request: json_reply({}))) as llm,
                    httpx.AsyncClient(transport=httpx.ASGITransport(app=gateway_app)) as tools):
            app = broker.create_app(session, llm, HOST, tools)
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=f"http://{HOST}") as client:
                # What Claude Code sends: its capabilities, and headers that mirror the body.
                meta = {**META, "io.modelcontextprotocol/clientCapabilities": {"elicitation": {"form": {}}, "roots": {}}}
                def request(method, params=None, name=None):
                    return {"json": {"jsonrpc": "2.0", "id": 4, "method": method, "params": {**(params or {}), "_meta": meta}},
                            "headers": {"authorization": f"Bearer {session.secret}", "MCP-Protocol-Version": VERSION,
                                        "Mcp-Method": method, **({"Mcp-Name": name} if name else {})}}
                discovered = (await client.post("/mcp", **request("server/discover"))).json()["result"]
                assert discovered["capabilities"] == {"tools": {"listChanged": False}}
                listed = (await client.post("/mcp", **request("tools/list"))).json()["result"]
                assert [tool["name"] for tool in listed["tools"]] == ["lab_echo"]
                called = await client.post("/mcp", **request("tools/call", {"name": "lab_echo", "arguments": {"text": "hi"}}, "lab_echo"))
                assert called.json()["result"]["content"] == [{"type": "text", "text": "hi"}]
                # A real successful call does not mark the session; a real refusal does.
                assert session.tool_failed is False
                hidden = await client.post("/mcp", **request("tools/call", {"name": "lab_add", "arguments": {"a": 1, "b": 2}}, "lab_add"))
                assert hidden.json()["error"] == {"code": -32602, "message": "Unknown tool"}
                assert session.tool_failed is True
                # Headers that disagree with the body are passed on and refused by the gateway, not the broker.
                mismatch = request("tools/call", {"name": "lab_add", "arguments": {"a": 1, "b": 2}}, "lab_echo")
                refused = await client.post("/mcp", **mismatch)
                assert (refused.status_code, refused.json()["error"]["code"]) == (400, -32020)

    asyncio.run(check())


# --- tokens at startup ---

def arguments(**values):
    return argparse.Namespace(as_ca="as", gateway_ca="gw", mcp_gateway_ca="mcp", model="sonnet", text_only=False, **values)


def start(monkeypatch, tokens, *, health=200, renewal=None, launch=None, **options):
    """Run `broker.run` with stand-in services; return the session `launch` was given, or raise."""
    launched = {}

    def service(request):
        if request.url.path == "/health":
            return httpx.Response(health if request.url.port == lab_addresses.port(MINE["mcp_gateway"]) else 200, json={"status": "ok"})
        return trust(request)

    async def fake_launch(claude, model, session, llm, *, text_only=False, mcp_gateway=None, terminal=None,
                          renew=None, ends=None, watch=None):
        launched.update(session=session, mcp_gateway=mcp_gateway, terminal=terminal, renew=renew, ends=ends)
        return 0

    monkeypatch.setattr(broker, "https_client", lambda ca: httpx.AsyncClient(transport=httpx.MockTransport(service)))
    monkeypatch.setattr(broker, "launch", launch or fake_launch)
    proof = broker.ProofClient()
    model, mcp = tokens(proof)
    assert asyncio.run(broker.run(arguments(**options), "claude", model, proof, mcp, renewal)) == 0
    return launched


def test_verifies_both_tokens_before_starting_claude_code(monkeypatch):
    now = int(time.time())
    launched = start(monkeypatch, lambda proof: (
        signed(proof, gateway.TARGET, gateway.SCOPE, exp=now + 200),
        signed(proof, MCP_RESOURCE, MCP_SCOPE, exp=now + 90)))
    # The session ends when the first of the two tokens does.
    assert launched["session"].expiry == now + 90 and launched["mcp_gateway"] is not None
    launched = start(monkeypatch, lambda proof: (
        signed(proof, gateway.TARGET, gateway.SCOPE, exp=now + 80), signed(proof, MCP_RESOURCE, MCP_SCOPE, exp=now + 90)))
    assert launched["session"].expiry == now + 80
    launched = start(monkeypatch, lambda proof: (signed(proof, gateway.TARGET, gateway.SCOPE), None))
    assert launched["session"].mcp_token is None and launched["mcp_gateway"] is None
    # Without --interactive, Claude Code is not given the terminal.
    assert launched["terminal"] is None
    # With it, the broker's own input. The test runner's stand-in for input has no file behind it.
    with open(os.devnull) as source:
        monkeypatch.setattr(sys, "stdin", source)
        launched = start(monkeypatch, lambda proof: (signed(proof, gateway.TARGET, gateway.SCOPE), None),
                         interactive=True)
        assert launched["terminal"] == source.fileno()


@pytest.mark.parametrize(("mcp_token", "health"), [
    (lambda proof: signed(proof, gateway.TARGET, gateway.SCOPE), 200),
    (lambda proof: signed(proof, MCP_RESOURCE, gateway.SCOPE), 200),
    (lambda proof: signed(proof, MCP_RESOURCE, MCP_SCOPE, client_id="another"), 200),
    (lambda proof: signed(broker.ProofClient(), MCP_RESOURCE, MCP_SCOPE), 200),
    (lambda proof: signed(proof, MCP_RESOURCE, MCP_SCOPE, iat=int(time.time()) - 400, exp=int(time.time()) - 100), 200),
    (lambda proof: "not-a-token", 200),
    (lambda proof: signed(proof, MCP_RESOURCE, MCP_SCOPE), 503),
])
def test_a_bad_mcp_token_or_a_gateway_that_is_down_stops_the_session(monkeypatch, mcp_token, health):
    with pytest.raises((broker.Failure, ValueError, httpx.HTTPError, jwt.PyJWTError)):
        start(monkeypatch, lambda proof: (signed(proof, gateway.TARGET, gateway.SCOPE), mcp_token(proof)), health=health)


def test_a_model_token_bound_to_another_key_stops_the_session(monkeypatch):
    with pytest.raises(ValueError, match="Gateway token has wrong key binding"):
        start(monkeypatch, lambda proof: (signed(broker.ProofClient(), gateway.TARGET, gateway.SCOPE), None))


def test_one_sign_in_is_exchanged_for_both_tokens(monkeypatch, tmp_path):
    exchanges = []

    signers = []

    class Login:
        subject_token = "id-token-canary"

        def __init__(self, client, proof):
            signers.append(proof)

    def exchange(args, subject, proof, *, signing_key=None, mcp=False):
        exchanges.append((subject, mcp, proof))
        return "mcp" if mcp else "model"

    monkeypatch.setattr(broker, "read_exchange_key", lambda directory: "key")
    monkeypatch.setattr(broker, "ExchangeLogin", Login)
    monkeypatch.setattr(broker, "login", lambda identity: None)
    monkeypatch.setattr(broker, "exchange_token", exchange)
    args = argparse.Namespace(client_dir=tmp_path, keycloak_ca=certifi.where(), mcp_gateway_ca="ca")
    token, mcp_token, proof, renewal = broker.acquire(args)
    # A session with a fixed prompt keeps nothing to renew with.
    assert (token, mcp_token, renewal) == ("model", "mcp", None)
    # The model token first, then the MCP token, from the same sign-in and for the same key.
    assert exchanges == [("id-token-canary", False, proof), ("id-token-canary", True, proof)]
    # The sign-in at Keycloak is signed by that key as well: one key for the whole session.
    assert signers == [proof] and isinstance(proof, broker.ProofClient)
    hardware = object()
    assert broker.acquire(args, hardware)[2] is hardware and signers[1] is hardware
    assert [used for _, _, used in exchanges[2:]] == [hardware, hardware]
    exchanges.clear()
    args.mcp_gateway_ca = None
    assert broker.acquire(args)[:2] == ("model", None) and len(exchanges) == 1


def test_mcp_mode_starts_with_the_bedrock_profile(monkeypatch):
    """The command line takes both options, and both reach the launch."""
    seen = {}

    async def fake_run(args, claude, token, proof, mcp_token=None, renewal=None):
        seen.update(text_only=args.text_only, mcp_gateway_ca=args.mcp_gateway_ca, model=args.model,
                    mcp_token=mcp_token)
        return 0

    monkeypatch.setattr(broker, "acquire", lambda args, proof: ("model", "mcp", object(), None))
    monkeypatch.setattr(broker, "run", fake_run)
    monkeypatch.setattr(broker.shutil, "which", lambda name: "/synthetic/claude")
    monkeypatch.setattr("sys.argv", ["broker.py", "dir", "--keycloak-ca", "a", "--as-ca", "b", "--gateway-ca", "c",
                                     "--mcp-gateway-ca", "d", "--text-only", "--model", "lab-claude-text"])
    assert broker.main() == 0
    assert seen == {"text_only": True, "mcp_gateway_ca": "d", "model": "lab-claude-text", "mcp_token": "mcp"}


def test_mcp_mode_runs_with_the_hardware_signer(monkeypatch, tmp_path):
    """Both tokens are asked for with the hardware signer, which is closed when the session ends."""
    import hardware_signer

    class Signer:
        closed = False

        def __init__(self, executable):
            assert executable == helper.resolve()

        def close(self):
            self.closed = True

    helper = tmp_path / "secure-signer"
    helper.touch()
    seen = {}

    async def run(args, claude, token, proof, mcp_token, renewal):
        seen.update(proof=proof, tokens=(token, mcp_token))
        return 0

    monkeypatch.setattr(hardware_signer, "HardwareProofClient", Signer)
    monkeypatch.setattr(broker, "acquire", lambda args, proof: ("model", "mcp", proof, None))
    monkeypatch.setattr(broker, "run", run)
    monkeypatch.setattr("sys.argv", ["broker.py", "dir", "--keycloak-ca", "a", "--as-ca", "b", "--gateway-ca", "c",
                                     "--mcp-gateway-ca", "d", "--secure-signer", str(helper),
                                     "--claude", sys.executable])
    assert broker.main() == 0
    assert isinstance(seen["proof"], Signer) and seen["proof"].closed and seen["tokens"] == ("model", "mcp")


# --- launching Claude Code ---

def stand_in(tmp_path, body):
    """A program in place of `claude` that records how it was started."""
    if sys.platform == "win32":
        return windows_stand_in(tmp_path, body)
    script = tmp_path / "client"
    script.write_text(f"#!/bin/sh\nexec {shlex.quote(sys.executable)} - \"$@\" <<'PYTHON'\n{body}\nPYTHON\n")
    script.chmod(0o700)
    return str(script)


RECORD = """
import json, os, stat, sys, urllib.request
from pathlib import Path
arguments = sys.argv[1:]
path = Path(arguments[arguments.index("--mcp-config") + 1])
config = json.loads(path.read_text())
server = config["mcpServers"]["lab"]
def mode(what, folder):
    if sys.platform != "win32":
        return stat.S_IMODE(what.stat().st_mode)
    # Windows has no mode: say the Mac's, if Windows calls it private to this user.
    import windows_private
    return (0o700 if folder else 0o600) if windows_private.is_private(what, folder) else 0
request = urllib.request.Request(server["url"], data=b'{}', headers={
    **server["headers"], "Content-Type": "application/json", "Mcp-Method": "tools/list"})
listed = json.load(urllib.request.urlopen(request, timeout=3))
Path(%(record)r).write_text(json.dumps({
    "arguments": arguments, "environment": dict(os.environ), "config": config, "path": str(path),
    "mode": mode(path, False), "folder_mode": mode(path.parent, True),
    "listed": listed}))
print("not json")
print(json.dumps(["not", "an", "event"]))
print(json.dumps({"type": "system", "subtype": "init", "tools": [
    "mcp__lab__lab_echo", "Bash", "mcp__lab__second", "mcp__bad name", 5], "mcp_servers": []}))
print(json.dumps({"type": "assistant", "message": {"content": "x" * 200000}}))
print(json.dumps({"type": "result", "result": "MOCK_OK", "is_error": False}))
"""


@pytest.mark.parametrize("text_only", [False, True], ids=["mock model", "Bedrock profile"])
def test_claude_code_is_given_a_private_configuration_file_and_no_token(tmp_path, capsys, text_only):
    record = tmp_path / "record.json"
    claude = stand_in(tmp_path, RECORD % {"record": str(record)})

    async def check():
        session = broker.Session(MODEL_TOKEN, broker.ProofClient(), int(time.time()) + 120, mcp_token=MCP_TOKEN)
        tools = lambda request: json_reply({"jsonrpc": "2.0", "id": 1, "result": {"tools": []}})  # noqa: E731
        async with (httpx.AsyncClient(transport=httpx.MockTransport(lambda request: json_reply({}))) as llm,
                    httpx.AsyncClient(transport=httpx.MockTransport(tools)) as mcp):
            # Well inside the five seconds the broker would wait if the report never ended.
            async with asyncio.timeout(4):
                assert await broker.launch(claude, "sonnet", session, llm, text_only=text_only,
                                           mcp_gateway=mcp) == 0
        return session

    # With a permissive umask, so the file's own mode is what protects it.
    previous = os.umask(0)
    try:
        session = asyncio.run(check())
    finally:
        os.umask(previous)
    seen = json.loads(record.read_text())
    assert capsys.readouterr().out == "MCP tools: mcp__lab__lab_echo, mcp__lab__second\nMOCK_OK\n"
    assert seen["listed"]["result"] == {"tools": []}
    # The Bedrock profile changes Claude Code's settings and nothing about what it may reach.
    assert (seen["environment"].get("CLAUDE_CODE_MAX_OUTPUT_TOKENS") == str(broker.PROFILE_OUTPUT_TOKENS)) is text_only
    assert ("DISABLE_PROMPT_CACHING" in seen["environment"]) is text_only
    # One server, this broker, with the session secret and nothing else.
    base = seen["environment"]["ANTHROPIC_BASE_URL"]
    assert seen["config"] == {"mcpServers": {"lab": {
        "type": "http", "url": base + "/mcp", "headers": {"Authorization": f"Bearer {session.secret}"}}}}
    assert base.startswith("http://127.0.0.1:")
    assert seen["mode"] == 0o600 and seen["folder_mode"] == 0o700
    assert not Path(seen["path"]).exists() and not Path(seen["path"]).parent.exists()
    arguments = seen["arguments"]
    assert arguments[arguments.index("--tools") + 1] == "" and "--strict-mcp-config" in arguments
    assert arguments[arguments.index("--output-format") + 1] == "stream-json"
    # Claude Code may call the tools of the one server in the file, and nothing wider:
    # the whole command line is pinned, so no second permission option can ride along.
    assert arguments == [
        "--print", "--no-session-persistence", "--tools", "", "--setting-sources", "", "--strict-mcp-config",
        "--disable-slash-commands", "--settings", '{"disableAllHooks":true}', "--mcp-config", seen["path"],
        "--allowedTools", "mcp__lab", "--output-format", "stream-json", "--verbose",
        "--model", "sonnet", "--", broker.MCP_PROMPT]
    # Something a tool can answer, and no tool's name: the model chooses.
    assert "LAB_TOOL_CALL" in broker.MCP_PROMPT and "lab_echo" not in broker.MCP_PROMPT
    everything = json.dumps([arguments, seen["environment"], seen["config"]])
    for canary in (MODEL_TOKEN, MCP_TOKEN, "DPoP", *(str(lab_addresses.port(MINE[name]))
                                                    for name in ("mcp_gateway", "gateway"))):
        assert canary not in everything
    # The secret is in the environment and the file, as before, but not on the command line.
    assert session.secret not in json.dumps(arguments)


@pytest.mark.parametrize(("output", "code"), [
    ('print("plain text, no report")', 1),
    ('import json; print(json.dumps({"type": "result", "result": "MOCK_OK"}))', 1),
    ('import json; print(json.dumps({"type": "system", "subtype": "init", "tools": []}))', 1),
    ('import json, sys; print(json.dumps({"type": "system", "subtype": "init", "tools": []})); '
     'print(json.dumps({"type": "result", "result": "ok"})); sys.exit(3)', 3),
    ('print("x" * (5 * 1024 * 1024))', 1),
    ('import sys; print("no report"); sys.exit(3)', 3),
    # After a line over the limit nothing more is interpreted, so the reply is missing.
    ('import json; print(json.dumps({"type": "system", "subtype": "init", "tools": []})); '
     'print("x" * (5 * 1024 * 1024)); print(json.dumps({"type": "result", "result": "ok"}))', 1),
    # Nesting too deep to parse, then enough output to fill the pipe: skipped, not fatal.
    ('import json\nprint(json.dumps({"type": "system", "subtype": "init", "tools": []}))\n'
     'print("[" * 200000)\nfor _ in range(200): print("y" * 65536)\n'
     'print(json.dumps({"type": "result", "result": "ok"}))', 0),
    # A reply Claude Code itself marks as an error is a failure even with exit code 0.
    ('import json; print(json.dumps({"type": "system", "subtype": "init", "tools": []})); '
     'print(json.dumps({"type": "result", "result": "API error", "is_error": True}))', 1),
])
def test_an_unreadable_report_is_a_failure(tmp_path, capsys, output, code):
    claude = stand_in(tmp_path, output)

    async def check():
        session = broker.Session(MODEL_TOKEN, broker.ProofClient(), int(time.time()) + 120, mcp_token=MCP_TOKEN)
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda request: json_reply({}))) as client:
            return await broker.launch(claude, "sonnet", session, client, mcp_gateway=client)

    assert asyncio.run(check()) == code
    printed = capsys.readouterr()
    assert ("could not be read" in printed.err) == ("MCP tools:" not in printed.out)


def test_the_first_tool_list_is_the_one_reported_and_a_lingering_grandchild_does_not_lose_it(tmp_path, capsys):
    claude = stand_in(tmp_path, """
import json, subprocess, sys
print(json.dumps({"type": "system", "subtype": "init", "tools": ["mcp__lab__lab_echo"]}))
print(json.dumps({"type": "system", "subtype": "init", "tools": []}))
print(json.dumps({"type": "result", "result": "MOCK_OK"}), flush=True)
subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
""")

    async def check():
        session = broker.Session(MODEL_TOKEN, broker.ProofClient(), int(time.time()) + 120, mcp_token=MCP_TOKEN)
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda request: json_reply({}))) as client:
            async with asyncio.timeout(20):
                return await broker.launch(claude, "sonnet", session, client, mcp_gateway=client)

    assert asyncio.run(check()) == 0
    assert capsys.readouterr().out == "MCP tools: mcp__lab__lab_echo\nMOCK_OK\n"


def test_claude_codes_input_is_closed_so_it_does_not_wait_for_any(tmp_path):
    # The program is run from a file, not fed to the interpreter, so its input is what the broker gave it.
    program = tmp_path / "client.py"
    program.write_text("""
import json, os, sys
print(json.dumps({"type": "system", "subtype": "init", "tools": []}))
print(json.dumps({"type": "result", "result": "ok"}))
sys.exit(0 if os.path.samestat(os.fstat(0), os.stat(os.devnull)) else 7)
""")
    script = tmp_path / "client"
    script.write_text(f"#!/bin/sh\nexec {shlex.quote(sys.executable)} {shlex.quote(str(program))}\n")
    script.chmod(0o700)
    if sys.platform == "win32":
        script = windows_stand_in(tmp_path, program.read_text())

    async def check():
        session = broker.Session(MODEL_TOKEN, broker.ProofClient(), int(time.time()) + 120, mcp_token=MCP_TOKEN)
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda request: json_reply({}))) as client:
            return await broker.launch(str(script), "sonnet", session, client, mcp_gateway=client)

    assert asyncio.run(check()) == 0


def test_the_configuration_file_is_never_written_over_an_existing_one(tmp_path):
    path = broker.write_mcp_config(tmp_path, HOST, "secret")
    assert json.loads(path.read_text())["mcpServers"]["lab"]["url"] == f"http://{HOST}/mcp"
    with pytest.raises(FileExistsError):
        broker.write_mcp_config(tmp_path, HOST, "secret")
    path.unlink()
    try:
        path.symlink_to(tmp_path / "elsewhere")
    except OSError:
        pytest.skip("this user may not make symbolic links")
    with pytest.raises(OSError):
        broker.write_mcp_config(tmp_path, HOST, "secret")
    assert not (tmp_path / "elsewhere").exists()


def test_without_mcp_mode_claude_code_is_started_as_before(tmp_path):
    record = tmp_path / "arguments.json"
    claude = stand_in(tmp_path, f"import json, sys\nopen({str(record)!r}, 'w').write(json.dumps(sys.argv[1:]))")

    async def check():
        session = broker.Session(MODEL_TOKEN, broker.ProofClient(), int(time.time()) + 120)
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda request: json_reply({}))) as llm:
            assert await broker.launch(claude, "sonnet", session, llm) == 0

    asyncio.run(check())
    assert json.loads(record.read_text()) == [
        "--print", "--no-session-persistence", "--tools", "", "--setting-sources", "", "--strict-mcp-config",
        "--disable-slash-commands", "--settings", '{"disableAllHooks":true}', "--model", "sonnet", "--", broker.PROMPT]
    assert stat.S_IMODE(os.stat(tmp_path).st_mode) & 0o700


def test_a_session_that_has_ended_before_claude_code_starts_does_not_start_it(tmp_path):
    record = tmp_path / "started"
    claude = stand_in(tmp_path, f"open({str(record)!r}, 'w').close()")

    async def check():
        session = broker.Session(MODEL_TOKEN, broker.ProofClient(), int(time.time()) - 1)
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda request: json_reply({}))) as llm:
            with pytest.raises(broker.Failure) as failure:
                await broker.launch(claude, "sonnet", session, llm)
        assert (failure.value.status, failure.value.event) == (401, "session_expired")

    asyncio.run(check())
    assert not record.exists()


# --- what offering tools does to the model call ---

@pytest.mark.skipif(sys.platform == "win32", reason="runs the gateways' own code, which Windows does not run")
def test_a_model_request_that_offers_tools_still_reaches_the_mock_model(tmp_path, monkeypatch):
    """Shaped like the request Claude Code 2.1.331 sent when it had MCP tools (probe, 2026-11-27)."""
    import importlib

    secret = "synthetic_mock_model_secret_canary"
    monkeypatch.setenv("MOCK_LLM_TOKEN", secret)
    monkeypatch.syspath_prepend(str(broker.REPO / "components" / "mock-llm"))
    for name in ("app", "app.main"):
        monkeypatch.delitem(sys.modules, name, raising=False)
    mock_model = importlib.import_module("app.main").app
    tmp_path.chmod(0o700)
    nonce = tmp_path / "nonce.key"
    nonce.write_bytes(secrets.token_bytes(32))
    nonce.chmod(0o600)
    llm_gateway = gateway.create_app(
        certifi.where(), secret, trust_transport=httpx.MockTransport(trust),
        mock_transport=httpx.ASGITransport(app=mock_model), dpop_nonce_key=nonce, dpop_replay_dir=tmp_path)
    tool = {"description": "Return the text it is given.",
            "input_schema": {"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"]}}
    body = {"model": "sonnet", "max_tokens": 1024, "stream": True,
            "system": [{"type": "text", "text": "synthetic system"}],
            "messages": [{"role": "user", "content": [{"type": "text", "text": broker.PROMPT}]}],
            "metadata": {"user_id": "synthetic"}, "thinking": {"type": "disabled"},
            "tools": [{"name": "mcp__lab__lab_add", **tool}, {"name": "DeferredToolPlaceholder", **tool},
                      {"name": "mcp__lab__lab_echo", **tool}]}

    async def check():
        proof = broker.ProofClient()
        session = broker.Session(signed(proof, gateway.TARGET, gateway.SCOPE), proof, int(time.time()) + 120)
        async with (llm_gateway.router.lifespan_context(llm_gateway),
                    httpx.AsyncClient(transport=httpx.ASGITransport(app=llm_gateway)) as upstream):
            app = broker.create_app(session, upstream, HOST)
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=f"http://{HOST}") as client:
                headers = {"authorization": f"Bearer {session.secret}"}
                streamed = await client.post("/v1/messages?beta=true", json=body, headers=headers)
                assert streamed.status_code == 200 and "message_stop" in streamed.text
                assert '"stop_reason": "tool_use"' in streamed.text and "mcp__lab__lab_echo" in streamed.text
                plain = await client.post("/v1/messages", json={**body, "stream": False}, headers=headers)
                [asked] = plain.json()["content"]
                assert plain.status_code == 200 and asked["name"] == "mcp__lab__lab_echo"
                # The follow-up, as Claude Code 2.1.332 sent it: its system message second of four.
                follow_up = {**body, "messages": [
                    *body["messages"], {"role": "system", "content": "synthetic environment"},
                    {"role": "assistant", "content": [asked]},
                    {"role": "user", "content": [{"type": "tool_result", "tool_use_id": asked["id"],
                                                  "content": '{"result":"MOCK_TOOL_CALL"}'}]}]}
                for stream in (True, False):
                    reply = await client.post("/v1/messages?beta=true", json={**follow_up, "stream": stream},
                                              headers=headers)
                    assert reply.status_code == 200 and "MOCK_TOOL_OK" in reply.text
                    assert "lab_echo returned: " in reply.text and "MOCK_TOOL_CALL" in reply.text
                without_echo = {**body, "tools": body["tools"][:2]}
                hidden = await client.post("/v1/messages", json={**without_echo, "stream": False}, headers=headers)
                assert hidden.status_code == 200 and "MOCK_OK" in hidden.text

    asyncio.run(check())


@pytest.mark.parametrize("error", [ValueError("Hardware signer unavailable"), RuntimeError("unplanned")])
@pytest.mark.parametrize("fails_on", [1, 2])
@pytest.mark.parametrize("path, payload, extra, challenge, nonce_event", [
    ("/mcp", LIST, MCP, CHALLENGE, "mcp_gateway_nonce_required"),
    ("/v1/messages", {"model": "lab", "messages": [{"role": "user", "content": "x"}]}, {},
     'DPoP error="use_dpop_nonce"', "gateway_nonce_required"),
])
def test_a_failed_signer_is_reported_as_a_failed_request(caplog, path, payload, extra, challenge, nonce_event,
                                                         fails_on, error):
    """The hardware signer can die, refuse or answer badly mid-session, on the first proof of a
    request or on the one after a nonce challenge. The reply and the log say the request failed."""
    caplog.set_level(logging.INFO, logger="uvicorn.error")
    sent = []

    def upstream(request):
        sent.append(request)
        return httpx.Response(401, headers={"www-authenticate": challenge, "dpop-nonce": NONCE})

    async def check(client, session):
        real, asked = session.proof.sign, []

        def sign(endpoint, token=None):
            asked.append(endpoint)
            if len(asked) == fails_on:
                raise error
            return real(endpoint, token)
        session.proof.sign = sign
        headers = {"authorization": f"Bearer {session.secret}", **extra}
        response = await client.post(path, json=payload, headers=headers)
        assert response.status_code == 503
        request_id = response.headers["request-id"]
        assert response.json() == {"type": "error", "request_id": request_id, "error": {
            "type": "api_error", "message": "Authorization service unavailable"}}
        # No challenge: the caller holds no credential that a new attempt could fix.
        assert set(response.headers) == {"request-id", "cache-control", "content-type", "content-length"}
        events = [line.split(" gateway_request_id")[0] for line in caplog.messages
                  if line.startswith("broker event=")]
        expected = [f"broker event=signer_unavailable broker_request_id={request_id}"]
        if fails_on == 2:
            expected.insert(0, f"broker event={nonce_event} broker_request_id={request_id}")
        assert events == expected
        # The session is over: the next request is refused before the signer is asked again.
        assert not session.active
        assert (await client.post(path, json=payload, headers=headers)).status_code == 401
        assert len(asked) == fails_on

    run_app(check, upstream, upstream)
    # Only the challenged attempt, if there was one, reached a gateway.
    assert len(sent) == fails_on - 1


# --- a failed tool call and the broker's exit code ---

CALL_HEADERS = {**MCP, "Mcp-Method": "tools/call", "Mcp-Name": "lab_echo"}
CALL = {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
        "params": {"name": "lab_echo", "arguments": {"text": "x"}, "_meta": META}}
RESULT = {"jsonrpc": "2.0", "id": 2, "result": {"content": [{"type": "text", "text": "x"}], "isError": False}}


def rpc_error(status):
    return lambda: json_reply({"jsonrpc": "2.0", "id": 2, "error": {"code": -32602, "message": "Unknown tool"}},
                              status)


@pytest.mark.parametrize(("respond", "failed"), [
    (lambda: json_reply(RESULT), False),
    (lambda: json_reply({**RESULT, "result": {"content": []}}), False),
    # The tool ran and reported an error of its own.
    (lambda: json_reply({**RESULT, "result": {**RESULT["result"], "isError": True}}), True),
    # The gateway refused the call: a hidden tool, a rule, a malformed request.
    (rpc_error(200), True), (rpc_error(400), True), (rpc_error(404), True),
    (lambda: httpx.Response(403, headers={"www-authenticate": 'DPoP error="insufficient_scope"'}), True),
    (lambda: httpx.Response(502, stream=Bytes()), True),
    # The call did not get an answer the broker could pass on.
    (lambda: (_ for _ in ()).throw(httpx.ConnectError("refused")), True),
    (lambda: (_ for _ in ()).throw(httpx.ReadTimeout("slow")), True),
    (lambda: raw_reply(200, b"<html>", "text/html"), True),
    # An answer that is not a result is not a success.
    (lambda: raw_reply(200, b"not json", "application/json"), True),
    (lambda: json_reply([RESULT]), True),
    (lambda: json_reply({"jsonrpc": "2.0", "id": 2}), True),
    (lambda: json_reply({**RESULT, "result": "text"}), True),
    (lambda: json_reply({**RESULT, "result": {**RESULT["result"], "isError": "false"}}), True),
    (lambda: httpx.Response(202, stream=Bytes()), True),
    (lambda: json_reply({**RESULT, "result": {**RESULT["result"], "isError": None}}), True),
    (lambda: json_reply({**RESULT, "result": {**RESULT["result"], "isError": 0}}), True),
    # A result is believed only with status 200, and never alongside an error.
    (lambda: json_reply(RESULT, 400), True),
    (lambda: json_reply(RESULT, 201), True),
    # An error nobody planned for.
    (lambda: (_ for _ in ()).throw(RuntimeError("unplanned")), True),
    (lambda: json_reply({**RESULT, "error": {"code": -32602, "message": "Unknown tool"}}), True),
])
def test_the_session_remembers_a_tool_call_that_did_not_succeed(respond, failed):
    async def check(client, session):
        assert session.tool_failed is False
        try:
            await client.post("/mcp", json=CALL, headers={**local(session), **CALL_HEADERS})
        except RuntimeError:
            pass
        assert session.tool_failed is failed

    run_app(check, lambda request: respond())


@pytest.mark.parametrize(("change", "failed"), [
    # Refused by the broker itself, after the caller showed the session secret.
    ({"content": b"x" * (broker.BODY_LIMIT + 1)}, True),
    ({"headers": {"content-type": "text/plain"}}, True),
    ({"url": "/mcp?a=1"}, True),
    ({"expired": True}, True),
    # A spelling of the header that the gateway refuses is still a tool call that failed.
    ({"headers": {"Mcp-Method": " Tools/Call "}, "refuse": True}, True),
    # Without the secret, or with a header no caller of ours sends, nothing is marked.
    ({"headers": {"authorization": "Bearer wrong"}}, False),
    ({"headers": {"origin": "https://browser.invalid"}}, False),
    ({"headers": {"authorization": "Bearer wrong"}, "expired": True}, False),
])
def test_a_tool_call_the_broker_refuses_is_remembered_only_from_the_session_holder(change, failed):
    sent = []

    def upstream(request):
        sent.append(request)
        return rpc_error(400)() if change.get("refuse") else json_reply(RESULT)

    async def check(client, session):
        if change.get("expired"):
            session.active = False
        headers = {**local(session), **CALL_HEADERS, "content-type": "application/json", **change.get("headers", {})}
        await client.post(change.get("url", "/mcp"), content=change.get("content", json.dumps(CALL).encode()),
                          headers=headers)
        assert session.tool_failed is failed

    run_app(check, upstream)
    assert len(sent) == (1 if change.get("refuse") else 0)


def test_a_tool_call_whose_caller_disconnects_is_remembered():
    async def run():
        session = broker.Session(MODEL_TOKEN, broker.ProofClient(), int(time.time()) + 120, mcp_token=MCP_TOKEN)
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda request: json_reply(RESULT))) as tools:
            app = broker.create_app(session, tools, HOST, tools)
            messages = [{"type": "http.request", "body": b'{"jsonrpc"', "more_body": True},
                        {"type": "http.disconnect"}]
            sent = []

            async def receive():
                return messages.pop(0)

            async def send(message):
                sent.append(message)

            headers = {"host": HOST, "authorization": f"Bearer {session.secret}",
                       "content-type": "application/json", "mcp-method": "tools/call"}
            await app({"type": "http", "method": "POST", "path": "/mcp", "raw_path": b"/mcp", "query_string": b"",
                       "headers": [(name.encode(), value.encode()) for name, value in headers.items()],
                       "scheme": "http", "server": ("127.0.0.1", 54321), "client": ("127.0.0.1", 1),
                       "http_version": "1.1", "asgi": {"version": "3.0"}}, receive, send)
            assert sent[0]["status"] == 400
        return session

    assert asyncio.run(run()).tool_failed is True


def test_only_tool_calls_count_and_one_failure_is_not_forgotten():
    replies = []

    async def check(client, session):
        # Any other request may fail without marking the session: a tool list, or a request
        # refused at the broker's own door before it is known what it is.
        replies.append(rpc_error(404)())
        await client.post("/mcp", json=LIST, headers=local(session))
        await client.post("/mcp", json=CALL, headers={**CALL_HEADERS, "authorization": "Bearer wrong"})
        assert session.tool_failed is False
        replies.append(rpc_error(200)())
        await client.post("/mcp", json=CALL, headers={**local(session), **CALL_HEADERS})
        # Neither a later success nor a later refusal of something else clears it.
        replies.append(json_reply(RESULT))
        await client.post("/mcp", json=CALL, headers={**local(session), **CALL_HEADERS})
        await client.post("/mcp", json=LIST, headers={**local(session), "content-type": "text/plain"})
        await client.post("/mcp", json=CALL, headers={**CALL_HEADERS, "authorization": "Bearer wrong"})
        assert session.tool_failed is True

    run_app(check, lambda request: replies.pop())


CALLER = """
import json, sys, urllib.error, urllib.request
arguments = sys.argv[1:]
server = json.load(open(arguments[arguments.index("--mcp-config") + 1]))["mcpServers"]["lab"]
request = urllib.request.Request(server["url"], data=b'{}', headers={
    **server["headers"], "Content-Type": "application/json", "Mcp-Method": "tools/call", "Mcp-Name": "lab_echo"})
try:
    urllib.request.urlopen(request, timeout=3).read()
except urllib.error.HTTPError:
    pass
print(json.dumps({"type": "system", "subtype": "init", "tools": ["mcp__lab__lab_echo"]}))
# Claude Code reports the turn as a success even when the tool call was refused.
print(json.dumps({"type": "result", "result": "MOCK_TOOL_REPLY", "is_error": False}))
"""


@pytest.mark.parametrize(("respond", "code", "said"), [
    (lambda: json_reply(RESULT), 0, ""),
    (rpc_error(200), 1, "A tool call failed or was refused\n"),
    (lambda: json_reply({**RESULT, "result": {**RESULT["result"], "isError": True}}), 1,
     "A tool call failed or was refused\n"),
])
def test_the_broker_exits_with_a_failure_when_a_tool_call_did_not_succeed(tmp_path, capsys, respond, code, said):
    claude = stand_in(tmp_path, CALLER)

    async def check():
        session = broker.Session(MODEL_TOKEN, broker.ProofClient(), int(time.time()) + 120, mcp_token=MCP_TOKEN)
        async with (httpx.AsyncClient(transport=httpx.MockTransport(lambda request: json_reply({}))) as llm,
                    httpx.AsyncClient(transport=httpx.MockTransport(lambda request: respond())) as mcp):
            async with asyncio.timeout(4):
                return await broker.launch(claude, "sonnet", session, llm, mcp_gateway=mcp)

    assert asyncio.run(check()) == code
    printed = capsys.readouterr()
    # What Claude Code said is still printed; the failure is said on standard error.
    assert printed.out == "MCP tools: mcp__lab__lab_echo\nMOCK_TOOL_REPLY\n"
    assert printed.err == said


def test_a_failed_tool_call_is_said_even_when_the_report_cannot_be_read(tmp_path, capsys):
    silent = CALLER.replace('print(json.dumps({"type": "system"', '0 and print(json.dumps({"type": "system"')
    claude = stand_in(tmp_path, silent)

    async def check():
        session = broker.Session(MODEL_TOKEN, broker.ProofClient(), int(time.time()) + 120, mcp_token=MCP_TOKEN)
        async with (httpx.AsyncClient(transport=httpx.MockTransport(lambda request: json_reply({}))) as llm,
                    httpx.AsyncClient(transport=httpx.MockTransport(lambda request: rpc_error(200)())) as mcp):
            async with asyncio.timeout(4):
                return await broker.launch(claude, "sonnet", session, llm, mcp_gateway=mcp)

    assert asyncio.run(check()) == 1
    assert capsys.readouterr().err == ("A tool call failed or was refused\n"
                                       "Claude Code's session report could not be read\n")


@pytest.mark.parametrize("error", [RuntimeError("unplanned"), KeyError("unplanned")])
@pytest.mark.parametrize(("path", "patched", "event"), [
    ("/mcp", "forward_mcp", "mcp_request_failed"),
    ("/v1/messages", "mock_compatible_body", "invocation_failed"),
])
def test_an_unexpected_error_is_logged_once_and_passed_on(caplog, monkeypatch, error, path, patched, event):
    caplog.set_level(logging.INFO, logger="uvicorn.error")
    sent = []

    def broken(*arguments, **options):
        raise error

    async def check(client, session):
        monkeypatch.setattr(broker, patched, broken)
        body = LIST if path == "/mcp" else {"model": "lab", "messages": [], "max_tokens": 1}
        with pytest.raises(type(error)):
            await client.post(path, json=body, headers=local(session))

    run_app(check, lambda request: sent.append(request) or json_reply({}),
            lambda request: sent.append(request) or json_reply({}))
    lines = [line for line in caplog.messages if line.startswith("broker event=")]
    assert len(lines) == 1 and lines[0].split()[1] == f"event={event}"
    assert not sent


def test_a_body_that_cannot_be_written_back_as_json_is_refused_by_the_broker(caplog):
    """Finding F-5: the gateway is not sent a body it would refuse."""
    caplog.set_level(logging.INFO, logger="uvicorn.error")
    sent = []

    async def check(client, session):
        refused = await client.post(
            "/v1/messages", headers={**local(session), "content-type": "application/json"},
            content=b'{"model":"lab","max_tokens":1,"messages":[{"role":"system","content":"s"}],"x":1e999}')
        assert refused.status_code == 400

    run_app(check, lambda request: sent.append(request) or json_reply({}),
            lambda request: sent.append(request) or json_reply({}))
    lines = [line for line in caplog.messages if line.startswith("broker event=")]
    assert len(lines) == 1 and lines[0].split()[1] == "event=unsupported_number"
    assert not sent


@pytest.mark.parametrize("error", [ConnectionResetError("gateway-canary"), OSError("gateway-canary")])
@pytest.mark.parametrize(("path", "event"), [("/mcp", "mcp_gateway_failed"), ("/v1/messages", "gateway_failed")])
def test_a_broken_connection_to_a_gateway_is_a_named_refusal(caplog, error, path, event):
    """Also when the HTTP library did not wrap the error."""
    caplog.set_level(logging.INFO, logger="uvicorn.error")

    def broken(request):
        raise error

    async def check(client, session):
        body = LIST if path == "/mcp" else {"model": "lab", "messages": [], "max_tokens": 1}
        refused = await client.post(path, json=body, headers=local(session))
        assert refused.status_code == 502 and "gateway-canary" not in refused.text

    run_app(check, broken, broken)
    assert [line.split()[1] for line in caplog.messages if line.startswith("broker event=")] == [f"event={event}"]


class StandInHardware(broker.ProofClient):
    """Stands in for the helper's client: a proof maker the broker did not make itself."""


@pytest.mark.parametrize("hardware", [False, True])
def test_the_request_to_keycloak_is_signed_by_the_key_the_tokens_are_bound_to(monkeypatch, tmp_path, hardware):
    """The real sign-in class, with Keycloak replaced by a stand-in that keeps the request."""
    from oidc import CLIENT_ID, ENDPOINTS, Transaction
    from oidc import ISSUER as KEYCLOAK_ISSUER

    issuer_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    transaction = Transaction()
    requests, exchanged = [], []

    def keycloak(request):
        requests.append(request)
        now = int(time.time())
        token = jwt.encode({"iss": KEYCLOAK_ISSUER, "sub": "synthetic", "aud": [CLIENT_ID], "azp": CLIENT_ID,
                            "nonce": transaction.nonce, "iat": now, "exp": now + 299},
                           issuer_key, algorithm="RS256", headers={"kid": "test"})
        return httpx.Response(200, stream=httpx.ByteStream(json.dumps({
            "id_token": token, "access_token": "opaque", "token_type": "DPoP", "expires_in": 300}).encode()))

    def browser(identity):
        identity.keys = {"test": issuer_key.public_key()}
        identity.keys_loaded_at = time.monotonic()
        identity.redeem("synthetic-code", transaction)

    def exchange(args, subject, proof, *, signing_key=None, mcp=False):
        exchanged.append(proof)
        return "model"

    monkeypatch.setattr(broker, "read_exchange_key", lambda directory: "key")
    monkeypatch.setattr(broker, "tls_client", lambda ca: httpx.Client(transport=httpx.MockTransport(keycloak)))
    monkeypatch.setattr(broker, "login", browser)
    monkeypatch.setattr(broker, "exchange_token", exchange)
    given = StandInHardware() if hardware else None
    args = argparse.Namespace(client_dir=tmp_path, keycloak_ca="ca", mcp_gateway_ca=None)
    _, _, session_key, _ = broker.acquire(args, given)

    assert (session_key is given) == hardware and exchanged == [session_key]
    request, = requests
    assert str(request.url) == ENDPOINTS["token_endpoint"]
    proof, = request.headers.get_list("dpop")
    # The proof Keycloak received was made by the key the gateway tokens are then bound to.
    assert jwt.get_unverified_header(proof)["jwk"] == session_key.jwk
    claims = jwt.decode(proof, session_key.key.public_key(), algorithms=["ES256"])
    assert (claims["htm"], claims["htu"]) == ("POST", ENDPOINTS["token_endpoint"]) and "ath" not in claims
