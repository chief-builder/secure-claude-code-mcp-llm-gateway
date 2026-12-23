"""The MCP gateway, tested against the SDK-built mock tool server and hand-made fakes."""

import asyncio
import base64
import json
import logging
import secrets
import sqlite3
import time

import certifi
import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

import gateway
import mcp_gateway
import mock_mcp
from foundation import MCP_RESOURCE, MCP_SCOPE, public_jwk
from lab_fixtures import Bytes, github_misses_header, github_refuses_token, reply
from lab_invoke import GATEWAY, ProofClient, mcp_probe
from starlette.testclient import TestClient
from lab_address_sets import FOREIGN, MINE

UPSTREAM_SECRET = "synthetic_tool_server_secret_canary"
SUBJECT, SECOND = "synthetic-gateway-subject-01", "synthetic-gateway-subject-02"
# Made-up tokens in the form of GitHub's fine-grained ones, one for each user.
GITHUB_TOKENS = {SUBJECT: "github_pat_synthetic_canary_of_the_first_user_0001",
                 SECOND: "github_pat_synthetic_canary_of_the_second_user_002"}
SECRETS = (UPSTREAM_SECRET, *GITHUB_TOKENS.values())
# Filled when a stand-in tool server is sent anything that was meant for the other one.
MISPLACED = []
VERSION = "2026-07-28"
META = {mcp_gateway.PROTOCOL_VERSION: VERSION,
        mcp_gateway.CAPABILITIES: {"elicitation": {"form": {}, "url": {}}, "roots": {}}}
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
JWK = public_jwk(KEY.public_key())
HINT = f'scope="mcp:invoke", resource_metadata="{mcp_gateway.METADATA}"'
NONCE = f'DPoP error="use_dpop_nonce", {HINT}'


def everything_in(request):
    return str(request.url) + " " + str(request.headers.raw) + " " + request.content.decode("utf-8", "replace")


class Upstream(httpx.AsyncBaseTransport):
    """The mock's side. Records what the gateway sends, then answers with a fake or the real mock server."""

    def __init__(self, lab):
        self.lab = lab
        self.real = httpx.ASGITransport(app=lab.tool_server)

    async def handle_async_request(self, request):
        await request.aread()
        self.lab.sent.append(request)
        if (str(request.url) != mcp_gateway.UPSTREAM or request.headers.get_list("authorization") != [
                f"Bearer {UPSTREAM_SECRET}"] or any(token in everything_in(request) for token in GITHUB_TOKENS.values())):
            MISPLACED.append(("to the mock", str(request.url)))
        if self.lab.fake is not None:
            answer = self.lab.fake(request)
            return await answer if asyncio.iscoroutine(answer) else answer
        return await self.real.handle_async_request(request)


GITHUB_TOOLS = ["get_file_contents", "search_repositories", "list_commits"]


def github_stand_in(request):
    """GitHub's server as far as these tests need it: it knows the tokens, lists its tools and answers a call."""
    if request.headers.get("authorization", "").removeprefix("Bearer ") not in GITHUB_TOKENS.values():
        return github_refuses_token()
    sent = json.loads(request.content)
    if github_misses_header(request, sent):
        return github_misses_header(request, sent)
    if sent["method"] == "tools/list":
        # Its own tools, one the policy never names, and one under the name of a tool of the mock.
        result = {"resultType": "complete", "tools": [
            {"name": name, "description": "from GitHub"} for name in [*GITHUB_TOOLS, "get_me", "lab_add"]]}
    else:
        result = {"resultType": "complete", "isError": False,
                  "content": [{"type": "text", "text": "GitHub ran " + sent["params"]["name"]}]}
    return as_stream(event({"jsonrpc": "2.0", "id": 1, "result": result}))


class Outside(httpx.AsyncBaseTransport):
    """GitHub's side. Records what the gateway sends there, then answers as `lab.github` says."""

    def __init__(self, lab):
        self.lab = lab

    async def handle_async_request(self, request):
        await request.aread()
        self.lab.outside.append(request)
        token = request.headers.get("authorization", "").removeprefix("Bearer ")
        if (str(request.url) != "https://api.githubcopilot.com/mcp/readonly" or UPSTREAM_SECRET in everything_in(request)
                or token not in self.lab.tokens.values() or len(request.headers.get_list("authorization")) != 1):
            MISPLACED.append(("to GitHub", str(request.url)))
        answer = self.lab.github(request)
        return await answer if asyncio.iscoroutine(answer) else answer


@pytest.fixture(autouse=True)
def no_secret_is_misplaced_or_logged(caplog):
    """After every test here: each secret went only to its own server, and none is in the log."""
    caplog.set_level(logging.INFO, logger="uvicorn.error")
    MISPLACED.clear()
    yield
    assert MISPLACED == []
    assert not any(secret in caplog.text for secret in SECRETS)


def mock_only(users):
    """A policy in which the mock tool server owns every tool the users are given."""
    return mcp_gateway.ToolPolicy({name: "mock" for names in users.values() for name in names}, users)


def both(users):
    """A policy in which the mock owns its two tools and GitHub three of its own."""
    return mcp_gateway.ToolPolicy({"lab_echo": "mock", "lab_add": "mock", **dict.fromkeys(GITHUB_TOOLS, "github")}, users)


class Lab:
    def __init__(self, directory, policy, tokens=GITHUB_TOKENS):
        if isinstance(policy, dict):
            policy = mock_only(policy)
        self.tokens, self.outside, self.github = tokens, [], github_stand_in
        directory.chmod(0o700)
        nonce = directory / "nonce.key"
        nonce.write_bytes(secrets.token_bytes(32))
        nonce.chmod(0o600)
        self.sent, self.fake = [], None
        self.signer = ProofClient()
        self.tool_server = mock_mcp.create_app(UPSTREAM_SECRET)
        self.app = mcp_gateway.create_app(
            certifi.where(), UPSTREAM_SECRET, policy, dpop_nonce_key=nonce, dpop_replay_dir=directory,
            github_tokens=tokens, trust_transport=httpx.MockTransport(self.trust),
            upstream_transport=Upstream(self), github_transport=Outside(self))

    def trust(self, request):
        if str(request.url) == gateway.DISCOVERY:
            return reply({"issuer": gateway.ISSUER, "jwks_uri": gateway.JWKS,
                          "dpop_signing_alg_values_supported": ["ES256"]})
        return reply({"keys": [JWK]})

    def token(self, **claims):
        now = int(time.time())
        return jwt.encode(
            {"iss": gateway.ISSUER, "aud": MCP_RESOURCE, "sub": SUBJECT, "jti": "synthetic-jti",
             "iat": now, "exp": now + 120, "client_id": gateway.CLIENT, "scope": MCP_SCOPE,
             "cnf": {"jkt": self.signer.jkt}, **claims},
            KEY, algorithm="RS256", headers={"typ": "at+jwt", "kid": JWK["kid"]})

    async def post(self, client, body, headers, *, token=None, proof=None, content=None):
        """Send one request with a fresh proof, answering the first nonce challenge."""
        token = token or self.token()
        for _ in range(2):
            credentials = {"authorization": f"DPoP {token}",
                           "dpop": proof or self.signer.sign(MCP_RESOURCE, token)}
            sent = {key: value for key, value in {**credentials, **headers}.items() if value is not None}
            if content is None:
                response = await client.post("/mcp", json=body, headers=sent)
            else:
                response = await client.post("/mcp", content=content,
                                             headers={"content-type": "application/json", **sent})
            assert not any(secret in response.text + str(response.headers.raw) for secret in SECRETS)
            if response.headers.get("www-authenticate") != NONCE or proof is not None:
                return response
            self.signer.remember_nonce(MCP_RESOURCE, response)
        return response

    def run(self, check):
        async def session():
            async with self.tool_server.router.lifespan_context(self.tool_server):
                async with self.app.router.lifespan_context(self.app):
                    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app),
                                                 base_url="https://127.0.0.1:8083") as client:
                        await check(client)
        asyncio.run(session())


@pytest.fixture
def lab(tmp_path):
    return Lab(tmp_path, {SUBJECT: frozenset({"lab_echo"})})


def rpc(method, params=None, *, name=None, headers=None, meta=META, call_id=7):
    body = {"jsonrpc": "2.0", "id": call_id, "method": method,
            "params": {**(params or {}), **({"_meta": meta} if meta is not None else {})}}
    sent = {"MCP-Protocol-Version": VERSION, "Mcp-Method": method}
    if name is not None:
        sent["Mcp-Name"] = name
    sent.update(headers or {})
    return body, sent


def call(tool, arguments, **options):
    return rpc("tools/call", {"name": tool, "arguments": arguments}, name=tool, **options)


def error_of(response):
    return response.status_code, response.json()["error"]["code"]


def test_discover_list_and_call_an_allowed_tool(lab, caplog):
    caplog.set_level(logging.INFO, logger="uvicorn.error")

    async def check(client):
        discovered = await lab.post(client, *rpc("server/discover"))
        assert discovered.status_code == 200 and discovered.headers["cache-control"] == "no-store"
        result = discovered.json()["result"]
        assert result["capabilities"] == {"tools": {"listChanged": False}}
        assert result["supportedVersions"] == [VERSION] and result["resultType"] == "complete"
        assert result["_meta"][mcp_gateway.SERVER_INFO]["name"] == "lab-mcp-gateway"
        assert (result["cacheScope"], result["ttlMs"]) == ("private", 0)
        assert not lab.sent  # answered by the gateway itself

        listed = (await lab.post(client, *rpc("tools/list"))).json()
        assert listed["id"] == 7
        # The tool server offers two tools and says its list is public; this user may see one.
        assert [tool["name"] for tool in listed["result"]["tools"]] == ["lab_echo"]
        assert (listed["result"]["cacheScope"], listed["result"]["ttlMs"]) == ("private", 0)
        assert listed["result"]["tools"][0]["inputSchema"]["required"] == ["text"]

        called = await lab.post(client, *call("lab_echo", {"text": "argument-canary"}, call_id="abc"))
        assert called.json() == {"jsonrpc": "2.0", "id": "abc", "result": {
            "resultType": "complete", "isError": False,
            "content": [{"type": "text", "text": "argument-canary"}],
            "structuredContent": {"result": "argument-canary"}}}
        encoded = "=?base64?" + base64.b64encode(b"lab_echo").decode() + "?="
        assert (await lab.post(client, *call("lab_echo", {"text": "x"}, headers={"Mcp-Name": encoded}))).status_code == 200

    lab.run(check)
    token, nonce = lab.token(), lab.signer.nonces[MCP_RESOURCE]
    assert [request.headers["mcp-method"] for request in lab.sent] == ["tools/list", "tools/call", "tools/call"]
    for request in lab.sent:
        # Its own credential and the current revision's headers, by POST; nothing of the caller's.
        assert request.method == "POST" and str(request.url) == mcp_gateway.UPSTREAM
        assert request.headers["authorization"] == f"Bearer {UPSTREAM_SECRET}"
        assert request.headers["mcp-protocol-version"] == VERSION
        assert "dpop" not in request.headers and "cookie" not in request.headers
        sent = json.loads(request.content)
        assert sent["params"]["_meta"] == {mcp_gateway.PROTOCOL_VERSION: VERSION, mcp_gateway.CAPABILITIES: {}}
        for canary in (token, nonce, lab.signer.jkt, "elicitation"):
            assert canary.encode() not in request.content and canary not in str(request.headers)
    assert json.loads(lab.sent[1].content)["params"] == {
        "name": "lab_echo", "arguments": {"text": "argument-canary"},
        "_meta": {mcp_gateway.PROTOCOL_VERSION: VERSION, mcp_gateway.CAPABILITIES: {}}}
    lines = [record.getMessage() for record in caplog.records if "mcp_gateway" in record.getMessage()]
    assert any("event=tool_called request_id=" in line and line.endswith(f"subject={SUBJECT} tool=lab_echo")
               for line in lines)
    assert any("event=tools_listed" in line and line.endswith(f"subject={SUBJECT}") for line in lines)
    for canary in ("argument-canary", token, UPSTREAM_SECRET, nonce, lab.signer.jkt):
        assert canary not in caplog.text


def test_a_hidden_tool_and_a_missing_tool_are_refused_identically(lab, caplog):
    caplog.set_level(logging.INFO, logger="uvicorn.error")

    async def check(client):
        hidden = await lab.post(client, *call("lab_add", {"a": 1, "b": 2}))
        missing = await lab.post(client, *call("no_such_tool", {"a": 1, "b": 2}))
        assert hidden.status_code == missing.status_code == 200
        assert hidden.content == missing.content
        assert hidden.json() == {"jsonrpc": "2.0", "id": 7, "error": {"code": -32602, "message": "Unknown tool"}}
        # Filtering the list is not the enforcement: the call itself is refused, and never forwarded.
        assert not lab.sent

    lab.run(check)
    assert "event=tool_refused" in caplog.text
    assert "lab_add" not in caplog.text and "no_such_tool" not in caplog.text


def test_two_users_each_get_their_own_tools(tmp_path, caplog):
    second = "synthetic-gateway-subject-02"
    lab = Lab(tmp_path, {SUBJECT: frozenset({"lab_echo"}), second: frozenset({"lab_echo", "lab_add"})})
    caplog.set_level(logging.INFO, logger="uvicorn.error")

    async def tools_of(client, subject):
        listed = await lab.post(client, *rpc("tools/list"), token=lab.token(sub=subject))
        return sorted(tool["name"] for tool in listed.json()["result"]["tools"])

    async def check(client):
        assert await tools_of(client, SUBJECT) == ["lab_echo"]
        assert await tools_of(client, second) == ["lab_add", "lab_echo"]
        added = await lab.post(client, *call("lab_add", {"a": 1, "b": 2}), token=lab.token(sub=second))
        assert added.status_code == 200 and "error" not in added.json()
        assert error_of(await lab.post(client, *call("lab_add", {"a": 1, "b": 2}))) == (200, -32602)

    lab.run(check)
    lines = [record.getMessage() for record in caplog.records]
    assert any("event=tool_called" in line and line.endswith(f"subject={second} tool=lab_add") for line in lines)
    assert not any("event=tool_called" in line and f"subject={SUBJECT}" in line for line in lines)


def test_a_user_the_policy_does_not_name_has_no_tools(tmp_path):
    lab = Lab(tmp_path, {"someone-else": frozenset({"lab_echo", "lab_add"})})

    async def check(client):
        assert (await lab.post(client, *rpc("tools/list"))).json()["result"]["tools"] == []
        assert error_of(await lab.post(client, *call("lab_echo", {"text": "x"}))) == (200, -32602)
        assert (await lab.post(client, *rpc("server/discover"))).status_code == 200
        # No tool server owns a tool of this user, so none is asked for its list.
        assert lab.sent == [] and lab.outside == []

    lab.run(check)


@pytest.mark.parametrize(("claims", "status", "challenge"), [
    ({"aud": gateway.TARGET}, 401, 'DPoP error="invalid_token"'),
    ({"aud": gateway.TARGET, "scope": gateway.SCOPE}, 401, 'DPoP error="invalid_token"'),
    ({"aud": [MCP_RESOURCE]}, 401, 'DPoP error="invalid_token"'),
    ({"iat": int(time.time()) - 400, "exp": int(time.time()) - 200}, 401, 'DPoP error="invalid_token"'),
    ({"iss": "https://elsewhere.example"}, 401, 'DPoP error="invalid_token"'),
    ({"iss": FOREIGN["authorization_server"]}, 401, 'DPoP error="invalid_token"'),
    ({"aud": FOREIGN["mcp_gateway"] + "/mcp"}, 401, 'DPoP error="invalid_token"'),
    ({"cnf": None}, 401, 'DPoP error="invalid_token"'),
    ({"scope": gateway.SCOPE}, 403, 'DPoP error="insufficient_scope", scope="mcp:invoke"'),
    ({"client_id": "another-client"}, 403, None),
])
def test_refuses_a_token_that_is_not_a_valid_mcp_token(lab, claims, status, challenge, caplog):
    async def check(client):
        # Obtain a nonce with a good token first, so the refusal is for the token alone.
        assert (await lab.post(client, *rpc("server/discover"))).status_code == 200
        caplog.clear()
        caplog.set_level(logging.INFO, logger="uvicorn.error")
        refused = await lab.post(client, *call("lab_echo", {"text": "x"}), token=lab.token(**claims))
        assert refused.status_code == status and refused.content == b""
        expected = challenge and (f"{challenge}, {HINT}" if "scope=" not in challenge else
                                  f'{challenge}, resource_metadata="{mcp_gateway.METADATA}"')
        assert refused.headers.get("www-authenticate") == expected
        assert refused.headers["cache-control"] == "no-store"
        assert not lab.sent

    lab.run(check)
    # A caller refused before its client and scope are accepted is not named in the log.
    assert SUBJECT not in caplog.text


def test_refuses_wrong_or_ambiguous_credentials(lab):
    metadata = HINT

    async def check(client):
        token = lab.token()
        body, headers = call("lab_echo", {"text": "x"})
        missing = await client.post("/mcp", json=body, headers=headers)
        assert (missing.status_code, missing.headers["www-authenticate"]) == (401, f"DPoP {metadata}")
        bearer = await lab.post(client, body, {**headers, "authorization": f"Bearer {token}"})
        assert bearer.status_code == 401
        assert bearer.headers["www-authenticate"] == f'DPoP error="invalid_token", {metadata}'
        for extra in ({"x-api-key": "anything"}, {"cookie": "a=b"}):
            assert (await lab.post(client, body, {**headers, **extra})).status_code == 400
        assert (await client.post("/mcp?access_token=" + token, json=body, headers={
            **headers, "authorization": f"DPoP {token}", "dpop": lab.signer.sign(MCP_RESOURCE, token)})).status_code == 400
        assert not lab.sent

    lab.run(check)


def test_refuses_a_missing_wrong_or_replayed_proof(lab):
    async def check(client):
        token = lab.token()
        body, headers = call("lab_echo", {"text": "x"})
        credential = {**headers, "authorization": f"DPoP {token}"}

        # The first proof has no nonce: it is challenged, and the challenge carries one.
        first = lab.signer.sign(MCP_RESOURCE, token)
        challenged = await client.post("/mcp", json=body, headers={**credential, "dpop": first})
        assert (challenged.status_code, challenged.headers["www-authenticate"]) == (401, NONCE)
        lab.signer.remember_nonce(MCP_RESOURCE, challenged)

        invalid = f'DPoP error="invalid_dpop_proof", {HINT}'
        no_proof = await client.post("/mcp", json=body, headers=credential)
        assert (no_proof.status_code, no_proof.headers["www-authenticate"]) == (401, invalid)

        # A proof made for the model gateway's address, or for no token, or by another key.
        lab.signer.nonces[GATEWAY] = lab.signer.nonces[MCP_RESOURCE]
        other = ProofClient()
        other.nonces = dict(lab.signer.nonces)
        for proof in (lab.signer.sign(GATEWAY, token), lab.signer.sign(MCP_RESOURCE),
                      other.sign(MCP_RESOURCE, token), lab.signer.sign(MCP_RESOURCE, lab.token(jti="another"))):
            refused = await client.post("/mcp", json=body, headers={**credential, "dpop": proof})
            assert (refused.status_code, refused.headers["www-authenticate"]) == (401, invalid)

        # A nonce this gateway did not issue is challenged again.
        lab.signer.nonces[MCP_RESOURCE] = "A" * 75
        stale = await client.post("/mcp", json=body, headers={
            **credential, "dpop": lab.signer.sign(MCP_RESOURCE, token)})
        assert (stale.status_code, stale.headers["www-authenticate"]) == (401, NONCE)
        lab.signer.remember_nonce(MCP_RESOURCE, stale)
        assert not lab.sent

        # A proof works once.
        proof = lab.signer.sign(MCP_RESOURCE, token)
        outcomes = await asyncio.gather(*[
            client.post("/mcp", json=body, headers={**credential, "dpop": proof}) for _ in range(2)])
        assert sorted(response.status_code for response in outcomes) == [200, 401]
        again = await client.post("/mcp", json=body, headers={**credential, "dpop": proof})
        assert (again.status_code, again.headers["www-authenticate"]) == (401, invalid)
        assert len(lab.sent) == 1

    lab.run(check)


@pytest.mark.parametrize("headers", [
    {"MCP-Protocol-Version": None},
    {"MCP-Protocol-Version": "2025-11-25"},
    {"MCP-Protocol-Version": "2026-07-28 "},
    {"Mcp-Method": None},
    {"Mcp-Method": "tools/list"},
    {"Mcp-Name": None},
    {"Mcp-Name": "lab_add"},
    {"Mcp-Name": "LAB_ECHO"},
    {"Mcp-Name": "=?base64?bm90LWJhc2U2NA?="},
    # The attack the headers invite: they name one request, the body makes another.
    {"Mcp-Method": "tools/list", "Mcp-Name": None},
])
def test_headers_must_agree_with_the_body(lab, headers):
    async def check(client):
        refused = await lab.post(client, *call("lab_echo", {"text": "x"}, headers=headers))
        assert error_of(refused) == (400, -32020) and refused.json()["id"] == 7
        assert not lab.sent

    lab.run(check)


def test_headers_naming_an_allowed_tool_do_not_cover_a_call_to_another(tmp_path):
    lab = Lab(tmp_path, {SUBJECT: frozenset({"lab_echo"})})

    async def check(client):
        body, headers = call("lab_add", {"a": 1, "b": 2}, headers={"Mcp-Name": "lab_echo"})
        assert error_of(await lab.post(client, body, headers)) == (400, -32020)
        # A list request must not carry a tool name at all.
        assert error_of(await lab.post(client, *rpc("tools/list", name="lab_echo"))) == (400, -32020)
        # An older revision named consistently in header and body is unsupported, not a mismatch.
        old = {**META, mcp_gateway.PROTOCOL_VERSION: "2025-11-25"}
        unsupported = await lab.post(client, *rpc(
            "tools/list", meta=old, headers={"MCP-Protocol-Version": "2025-11-25"}))
        assert error_of(unsupported) == (400, -32022)
        assert unsupported.json()["error"]["data"] == {"supported": [VERSION], "requested": "2025-11-25"}
        assert not lab.sent

    lab.run(check)


def test_refuses_everything_else(lab):
    async def check(client):
        for method in ("prompts/list", "resources/list", "subscriptions/listen", "initialize", "ping"):
            assert error_of(await lab.post(client, *rpc(method))) == (404, -32601)
        for meta in (None, {mcp_gateway.PROTOCOL_VERSION: VERSION}, "text"):
            assert error_of(await lab.post(client, *rpc("tools/list", meta=meta))) == (400, -32602)
        for cursor in ("page-2", "", 5, None):
            assert error_of(await lab.post(client, *rpc("tools/list", {"cursor": cursor}))) == (400, -32602)
        assert lab.sent == []
        body, headers = call("lab_echo", {"text": "x"})
        body["params"]["arguments"] = ["not", "an", "object"]
        assert error_of(await lab.post(client, body, headers)) == (400, -32602)
        body, headers = rpc("tools/call", {"name": 5}, name="5")
        assert error_of(await lab.post(client, body, headers)) == (400, -32602)

        body, headers = rpc("tools/list")
        notification = {key: value for key, value in body.items() if key != "id"}
        for invalid in (notification, [body], {**body, "id": None}, {**body, "id": True},
                        {**body, "id": 1.5}, {**body, "jsonrpc": "1.0"}, {**body, "extra": 1}):
            refused = await lab.post(client, invalid, headers)
            assert refused.status_code == 400 and refused.content == b""
        duplicate = b'{"jsonrpc":"2.0","id":7,"id":8,"method":"tools/list","params":{}}'
        assert (await lab.post(client, None, headers, content=duplicate)).status_code == 400
        large = json.dumps({**body, "pad": "x" * mcp_gateway.BODY_LIMIT}).encode()
        assert (await lab.post(client, None, headers, content=large)).status_code == 413
        assert (await lab.post(client, body, {**headers, "content-type": "text/plain"})).status_code == 415
        assert (await lab.post(client, body, {**headers, "content-encoding": "gzip"})).status_code == 415
        token = lab.token()
        assert (await client.post("/mcp?x=1", json=body, headers={
            **headers, "authorization": f"DPoP {token}", "dpop": lab.signer.sign(MCP_RESOURCE, token)})).status_code == 400
        # Values Python can read but cannot write back out: refused as malformed, never a crash.
        for unsendable in (b'{"jsonrpc":"2.0","id":"\\ud800","method":"tools/list","params":{}}',
                           b'{"jsonrpc":"2.0","id":7,"method":"tools/call","params":{"name":"lab_echo",'
                           b'"arguments":{"text":1e400},"_meta":{}}}',
                           b'{"jsonrpc":"2.0","id":7,"method":"tools/call","params":{"name":"lab_echo",'
                           b'"arguments":{"text":"\\udc00"},"_meta":{}}}'):
            refused = await lab.post(client, None, headers, content=unsendable)
            assert refused.status_code == 400 and refused.content == b""
        assert (await lab.post(client, body, {**headers, "origin": "https://127.0.0.1:8083"})).status_code == 403
        for method in ("GET", "DELETE", "PUT"):
            assert (await client.request(method, "/mcp")).status_code == 405
        assert not lab.sent

    lab.run(check)


def in_small_chunks(request):
    # Too large only in total: no single piece is over the limit.
    padded = json.dumps({**GOOD, "result": {**GOOD["result"], "content": [
        {"type": "text", "text": "x" * mcp_gateway.REPLY_LIMIT}]}}).encode()
    pieces = [padded[start:start + 65536] for start in range(0, len(padded), 65536)]
    return httpx.Response(200, stream=Bytes(*pieces), headers={"content-type": "application/json"})


def fake(result=None, **overrides):
    def respond(request):
        data = {"jsonrpc": "2.0", "id": 1,
                "result": {"resultType": "complete", "content": [], "isError": False, **(result or {})}}
        data.update(overrides)
        return reply({key: value for key, value in data.items() if value is not None})
    return respond


GOOD = {"jsonrpc": "2.0", "id": 1, "result": {"resultType": "complete", "content": [], "isError": False}}


def stream(request):
    # A reply that would be acceptable as JSON, sent as a stream.
    return httpx.Response(200, stream=Bytes(json.dumps(GOOD).encode()),
                          headers={"content-type": "text/event-stream"})


def as_stream(body, *, kind="text/event-stream", pieces=1):
    """A reply that carries `body`, the bytes of an event stream, in this many pieces."""
    size = max(1, -(-len(body) // pieces))
    return httpx.Response(200, stream=Bytes(*[body[start:start + size] for start in range(0, len(body), size)]),
                          headers={"content-type": kind})


def event(data=GOOD, kind=b"event: message\n", end=b"\n\n"):
    """One event as GitHub's server writes it, around this answer."""
    return kind + b"data: " + (data if isinstance(data, bytes) else json.dumps(data).encode()) + end


INPUT_REQUEST = {"jsonrpc": "2.0", "id": 1, "result": {"resultType": "input_required",
                                                       "inputRequests": {"a": {"method": "elicitation/create"}}}}
PROGRESS = {"jsonrpc": "2.0", "method": "notifications/progress", "params": {"progressToken": 1, "progress": 1}}
REFUSED_STREAMS = {
    "no event": b"",
    "only a blank line": b"\n",
    "an event that is never ended": event(end=b"\n"),
    "an event with no line end": event(end=b""),
    "a second event": event() + event(),
    "a progress message first": event(PROGRESS) + event(),
    "a progress message alone": event(PROGRESS),
    "a blank line first": b"\n" + event(),
    "a blank line more at the end": event() + b"\n",
    "a comment": b": keep-alive\n" + event(),
    "a comment after the event": event() + b": done\n\n",
    "an event name that is not message": event(kind=b"event: progress\n"),
    "two event names": event(kind=b"event: message\nevent: message\n"),
    "an id field": event(kind=b"id: 1\n"),
    "a retry field": event(kind=b"retry: 1000\n"),
    "a field this reader does not know": event(kind=b"tool: lab_echo\n"),
    "a line with no colon": event(kind=b"data\n"),
    "no data": b"event: message\n\n",
    "data that is not JSON": event(b"{not json"),
    "data that is a list": event(b"[]"),
    "data cut short": event(json.dumps(GOOD).encode()[:-5]),
    "a request for the user's input": event(INPUT_REQUEST),
    "an error": event({"jsonrpc": "2.0", "id": 1, "error": {"code": -32603, "message": "Internal error"}}),
    "an answer to another request": event({**GOOD, "id": 2}),
    "a bare carriage return": event(end=b"\r\r"),
    "bytes that are not text": event(b'{"a": "\xff"}'),
    "the JSON answer with no event around it": json.dumps(GOOD).encode(),
    "a number that cannot be sent on": event(b'{"jsonrpc":"2.0","id":1,"result":{"resultType":"complete",'
                                             b'"content":[{"type":"text","text":1e400}]}}'),
}


@pytest.mark.parametrize("name", REFUSED_STREAMS)
def test_refuses_every_stream_that_is_not_one_event_with_one_complete_result(lab, caplog, name):
    caplog.set_level(logging.INFO, logger="uvicorn.error")
    lab.fake = lambda request: as_stream(REFUSED_STREAMS[name])

    async def check(client):
        for request in (call("lab_echo", {"text": "x"}), rpc("tools/list")):
            refused = await lab.post(client, *request)
            assert refused.status_code == 502 and refused.content == b""

    lab.run(check)
    assert caplog.text.count("event=invalid_upstream_response") == 2


@pytest.mark.parametrize("stream_of", [
    lambda data: event(data),
    lambda data: event(data, kind=b""),
    lambda data: event(data).replace(b"\n", b"\r\n"),
    lambda data: event(data).replace(b"data: ", b"data:"),
    lambda data: b"data: " + json.dumps(data, indent=1).encode().replace(b"\n", b"\ndata: ") + b"\nevent: message\n\n",
])
@pytest.mark.parametrize("pieces", [1, 7])
def test_reads_a_stream_of_one_event_with_one_complete_result(lab, stream_of, pieces):
    answer = {"resultType": "complete", "content": [{"type": "text", "text": "from a stream é"}], "isError": False}
    listing = {"resultType": "complete", "tools": [{"name": "lab_echo"}, {"name": "lab_add"}]}

    def respond(request):
        result = answer if json.loads(request.content)["method"] == "tools/call" else listing
        return as_stream(stream_of({**GOOD, "result": result}), kind="text/event-stream; charset=utf-8",
                         pieces=pieces)
    lab.fake = respond

    async def check(client):
        called = await lab.post(client, *call("lab_echo", {"text": "x"}))
        assert called.status_code == 200 and called.json()["result"] == answer
        assert called.headers["content-type"] == "application/json"
        listed = await lab.post(client, *rpc("tools/list"))
        assert listed.json()["result"]["tools"] == [{"name": "lab_echo"}]

    lab.run(check)


def test_a_stream_is_held_to_the_size_limit_of_a_json_reply(lab):
    padded = {**GOOD, "result": {**GOOD["result"], "content": [{"type": "text", "text": "x" * mcp_gateway.REPLY_LIMIT}]}}
    lab.fake = lambda request: as_stream(event(padded), pieces=40)

    async def check(client):
        assert (await lab.post(client, *call("lab_echo", {"text": "x"}))).status_code == 502
        # A list in pages: each page fits and the pages together do not.
        half = "x" * (mcp_gateway.REPLY_LIMIT // 2)
        lab.fake = lambda request: as_stream(event({**GOOD, "result": {
            "resultType": "complete", "tools": [{"name": f"tool_{len(lab.sent)}", "description": half}],
            "nextCursor": "more"}}))
        before = len(lab.sent)
        assert (await lab.post(client, *rpc("tools/list"))).status_code == 502
        assert len(lab.sent) - before == 2

    lab.run(check)


def test_a_stream_that_does_not_end_meets_the_deadline_and_is_closed(lab, monkeypatch):
    monkeypatch.setattr(mcp_gateway, "DEADLINE", 0.2)
    closed = []

    class Endless(httpx.AsyncByteStream):
        """A whole event with a complete result, and then the stream stays open."""
        async def __aiter__(self):
            yield event()
            await asyncio.sleep(5)

        async def aclose(self):
            closed.append(True)

    lab.fake = lambda request: httpx.Response(200, stream=Endless(), headers={"content-type": "text/event-stream"})

    async def check(client):
        late = await lab.post(client, *call("lab_echo", {"text": "x"}))
        assert late.status_code == 504 and late.content == b""

    lab.run(check)
    assert closed == [True]


def oversized(request):
    # A well-formed reply that is only too large.
    padded = {**GOOD, "result": {**GOOD["result"], "content": [{"type": "text", "text": "x" * mcp_gateway.REPLY_LIMIT}]}}
    return httpx.Response(200, stream=Bytes(json.dumps(padded).encode()), headers={"content-type": "application/json"})


@pytest.mark.parametrize(("respond", "status"), [
    (stream, 502),
    (lambda request: as_stream(event(), kind="text/plain"), 502),
    (lambda request: as_stream(event(), kind=""), 502),
    (lambda request: as_stream(event(), kind="text/event-stream-2"), 502),
    (lambda request: httpx.Response(200, stream=Bytes(event()), headers={
        "content-type": "text/event-stream", "content-encoding": "gzip"}), 502),
    (lambda request: httpx.Response(201, stream=Bytes(event()), headers={"content-type": "text/event-stream"}), 502),
    (fake({"resultType": "input_required", "inputRequests": {"a": {"method": "elicitation/create"}}}), 502),
    (fake({"resultType": "task", "task": {"taskId": "1"}}), 502),
    (fake({"resultType": None}), 502),
    (fake({"content": "text"}), 502),
    (fake({"isError": "no"}), 502),
    (fake({"structuredContent": "text"}), 502),
    (fake({"structuredContent": 5}), 502),
    (fake(id=2), 502),
    (fake(id=True), 502),
    (fake(result=None, error={"code": -32603, "message": "Internal error"}), 502),
    (fake(extra="field"), 502),
    (lambda request: httpx.Response(500, json={}), 502),
    (lambda request: httpx.Response(200, stream=Bytes(b"{not json"), headers={"content-type": "application/json"}), 502),
    (lambda request: httpx.Response(200, stream=Bytes(b"[]"), headers={"content-type": "application/json"}), 502),
    (oversized, 502),
    (in_small_chunks, 502),
    (fake(jsonrpc="1.0"), 502),
    (fake({"content": [1, "x", None]}), 502),
    (lambda request: httpx.Response(200, stream=Bytes(
        b'{"jsonrpc":"2.0","id":1,"result":{"resultType":"complete","content":[{"type":"text","text":1e400}]}}'),
        headers={"content-type": "application/json"}), 502),
    (lambda request: httpx.Response(200, stream=Bytes(
        b'{"jsonrpc":"2.0","id":1,"result":{"resultType":"complete","content":[{"type":"text","text":"\\udc00"}]}}'),
        headers={"content-type": "application/json"}), 502),
    (lambda request: httpx.Response(200, stream=Bytes(json.dumps(GOOD).encode()),
                                    headers={"content-type": "application/json", "content-encoding": "gzip"}), 502),
    (lambda request: (_ for _ in ()).throw(httpx.ConnectError("refused")), 502),
    (lambda request: (_ for _ in ()).throw(httpx.ReadTimeout("slow")), 504),
])
def test_refuses_tool_server_replies_it_cannot_vouch_for(lab, respond, status):
    lab.fake = respond

    async def check(client):
        refused = await lab.post(client, *call("lab_echo", {"text": "x"}))
        assert refused.status_code == status and refused.content == b""
        assert len(lab.sent) == 1

    lab.run(check)


def pages(*lists, last=None):
    """A tool server that sends these lists of tool names as pages, ending with the marker `last`."""
    def respond(request):
        cursor = json.loads(request.content)["params"].get("cursor")
        index = 0 if cursor is None else int(cursor.removeprefix("page-"))
        more = f"page-{index + 1}" if index + 1 < len(lists) else last
        return fake({"tools": [{"name": name} for name in lists[index]], "nextCursor": more})(request)
    return respond


def test_a_tool_list_keeps_only_allowed_tools_and_drops_everything_else(lab):
    lab.fake = fake({"tools": [{"name": "lab_add"}, {"name": "lab_echo", "description": "kept"},
                               {"name": "another"}], "cacheScope": "public",
                     "ttlMs": 60000, "_meta": {"upstream": "detail"}})

    async def check(client):
        listed = await lab.post(client, *rpc("tools/list", {"unexpected": "dropped"}))
        assert listed.json()["result"] == {
            "resultType": "complete", "tools": [{"name": "lab_echo", "description": "kept"}],
            "ttlMs": 0, "cacheScope": "private"}
        assert json.loads(lab.sent[0].content)["params"] == {
            "_meta": {mcp_gateway.PROTOCOL_VERSION: VERSION, mcp_gateway.CAPABILITIES: {}}}
        lab.fake = fake({"tools": [{"name": 5}]})
        assert (await lab.post(client, *rpc("tools/list"))).status_code == 502
        lab.fake = fake({"tools": [{"name": "lab_echo"}, {"name": "lab_echo"}]})
        assert (await lab.post(client, *rpc("tools/list"))).status_code == 502
        # A call forwards its name and arguments and nothing else the caller added.
        lab.fake, before = fake(), len(lab.sent)
        body, headers = call("lab_echo", {"text": "x", "name": "lab_add"})
        body["params"].update({"cursor": "c", "task": {"ttl": 1}, "unexpected": "dropped"})
        assert (await lab.post(client, body, headers)).status_code == 200
        assert json.loads(lab.sent[before].content)["params"] == {
            "name": "lab_echo", "arguments": {"text": "x", "name": "lab_add"},
            "_meta": {mcp_gateway.PROTOCOL_VERSION: VERSION, mcp_gateway.CAPABILITIES: {}}}
        lab.fake = fake({"tools": [], "nextCursor": 5})
        assert (await lab.post(client, *rpc("tools/list"))).status_code == 502

    lab.run(check)


def test_a_paged_tool_list_becomes_one_list_that_does_not_show_what_was_hidden(tmp_path, caplog):
    caplog.set_level(logging.INFO, logger="uvicorn.error")
    paged = pages(["lab_add", "lab_echo"], ["hidden_1", "hidden_2"], ["another", "lab_last"])
    replies = {}
    for folder, allowed, respond in (
            ("some", {"lab_echo", "lab_last"}, paged), ("none", {"not_there"}, paged),
            ("empty", {"not_there"}, pages([]))):
        (tmp_path / folder).mkdir()
        lab = Lab(tmp_path / folder, {SUBJECT: frozenset(allowed)})
        lab.fake = respond

        async def check(client):
            replies[folder] = (await lab.post(client, *rpc("tools/list"))).json()["result"]

        lab.run(check)
        if respond is paged:
            assert [json.loads(sent.content)["params"].get("cursor") for sent in lab.sent] == [None, "page-1", "page-2"]
    assert replies["some"] == {"resultType": "complete", "tools": [{"name": "lab_echo"}, {"name": "lab_last"}],
                               "ttlMs": 0, "cacheScope": "private"}
    # One log line per request, however many pages it took.
    assert sum("event=tools_listed" in record.getMessage() for record in caplog.records) == 3
    # Three pages of hidden tools look exactly like a tool server with no tools.
    assert replies["none"] == replies["empty"] == {
        "resultType": "complete", "tools": [], "ttlMs": 0, "cacheScope": "private"}


def test_refuses_a_paged_tool_list_it_cannot_vouch_for(lab, monkeypatch):
    def bad_second_page(respond):
        return lambda request: (respond if b"cursor" in request.content else pages(["lab_echo"], []))(request)

    async def check(client):
        async def refused(respond, requests):
            lab.fake, before = respond, len(lab.sent)
            listed = await lab.post(client, *rpc("tools/list"))
            assert listed.status_code == 502 and listed.content == b""
            assert len(lab.sent) - before == requests

        # A tool server that never stops paging, and one that repeats a marker.
        await refused(pages(*[[f"tool_{number}"] for number in range(21)]), 20)
        await refused(fake({"tools": [], "nextCursor": "again"}), 20)
        await refused(fake({"tools": [], "nextCursor": ""}), 20)
        # Twenty pages are allowed.
        lab.fake = pages(*[[f"tool_{number}"] for number in range(19)], ["lab_echo"])
        assert (await lab.post(client, *rpc("tools/list"))).json()["result"]["tools"] == [{"name": "lab_echo"}]
        # The same name on two pages, including a hidden one.
        await refused(pages(["lab_echo"], ["lab_echo"]), 2)
        await refused(pages(["hidden"], ["lab_echo"], ["hidden"]), 3)
        # A second page that would be refused on its own.
        await refused(bad_second_page(stream), 2)
        await refused(bad_second_page(fake({"tools": "text"})), 2)
        await refused(bad_second_page(fake(result=None, error={"code": -32603, "message": "Internal error"})), 2)
        # Pages that each fit the size limit but together do not.
        monkeypatch.setattr(mcp_gateway, "REPLY_LIMIT", 600)
        lab.fake = pages(["a" * 100], ["b" * 100])
        assert (await lab.post(client, *rpc("tools/list"))).status_code == 200
        await refused(pages(["a" * 100], ["b" * 100], ["c" * 100]), 3)

    lab.run(check)


def test_the_deadline_covers_all_pages_of_a_tool_list(lab, monkeypatch):
    monkeypatch.setattr(mcp_gateway, "DEADLINE", 0.3)

    class Delayed(httpx.AsyncByteStream):
        def __init__(self, body):
            self.body = body

        async def __aiter__(self):
            await asyncio.sleep(0.05)
            yield self.body

    def respond(request):
        number = int(json.loads(request.content)["params"].get("cursor", 0))
        page = {"resultType": "complete", "tools": [{"name": f"tool_{number}"}], "nextCursor": str(number + 1)}
        return httpx.Response(200, stream=Delayed(json.dumps({**GOOD, "result": page}).encode()),
                              headers={"content-type": "application/json"})

    # Each page arrives well inside the deadline; twenty of them do not.
    lab.fake = respond

    async def check(client):
        listed = await lab.post(client, *rpc("tools/list"))
        assert listed.status_code == 504 and listed.content == b""
        assert 1 < len(lab.sent) < 20

    lab.run(check)


def on_page(page, slow):
    """A tool server whose reply number `page` is `slow`; any earlier ones are quick pages of a tool list."""
    quick = pages(*[[f"tool_{number}"] for number in range(page)])

    def respond(request):
        cursor = json.loads(request.content)["params"].get("cursor")
        if (0 if cursor is None else int(cursor.removeprefix("page-"))) + 1 < page:
            return quick(request)
        return httpx.Response(200, stream=slow(), headers={"content-type": "application/json"})
    return respond


def request_reaching(page):
    return call("lab_echo", {"text": "x"}) if page == 1 else rpc("tools/list")


@pytest.mark.parametrize("page", [1, 2, 3])
def test_the_deadline_applies_to_the_tool_server(lab, monkeypatch, page):
    """On whichever reply the deadline falls, that reply is closed."""
    monkeypatch.setattr(mcp_gateway, "DEADLINE", 0.2)
    closed = []

    class Slow(httpx.AsyncByteStream):
        async def __aiter__(self):
            await asyncio.sleep(5)
            yield b"{}"

        async def aclose(self):
            closed.append(True)

    lab.fake = on_page(page, Slow)

    async def check(client):
        assert (await lab.post(client, *request_reaching(page))).status_code == 504
        assert len(lab.sent) == page

    lab.run(check)
    assert closed == [True]


@pytest.mark.parametrize("page", [1, 2, 3])
def test_a_caller_that_disconnects_closes_the_tool_server_request(lab, caplog, page):
    """On whichever reply the caller goes away, that reply is closed."""
    caplog.set_level(logging.INFO, logger="uvicorn.error")
    started, closed = asyncio.Event(), []

    class Waiting(httpx.AsyncByteStream):
        async def __aiter__(self):
            started.set()
            await asyncio.sleep(30)
            yield b"{}"

        async def aclose(self):
            closed.append(True)

    lab.fake = on_page(page, Waiting)

    async def check(client):
        assert (await lab.post(client, *rpc("server/discover"))).status_code == 200
        token = lab.token()
        body, headers = request_reaching(page)
        raw = json.dumps(body).encode()
        headers = {**headers, "host": "127.0.0.1:8083", "content-type": "application/json",
                   "authorization": f"DPoP {token}", "dpop": lab.signer.sign(MCP_RESOURCE, token)}
        scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "POST",
                 "scheme": "https", "path": "/mcp", "raw_path": b"/mcp", "query_string": b"", "root_path": "",
                 "client": ("127.0.0.1", 50000), "server": ("127.0.0.1", 8083),
                 "headers": [(key.lower().encode(), value.encode()) for key, value in headers.items()]}
        events = asyncio.Queue()
        events.put_nowait({"type": "http.request", "body": raw, "more_body": False})
        replies = []

        async def send(event):
            replies.append(event)

        handler = asyncio.create_task(lab.app(scope, events.get, send))
        async with asyncio.timeout(5):
            await started.wait()
            events.put_nowait({"type": "http.disconnect"})
            await handler
        # Closed by the gateway before it answered, not later when the test's loop is torn down.
        assert closed == [True]

    lab.run(check)
    assert closed == [True] and len(lab.sent) == page
    assert "event=client_disconnected" in caplog.text


def test_metadata_is_public_and_says_dpop_is_required(lab):
    async def check(client):
        response = await client.get("/.well-known/oauth-protected-resource/mcp")
        assert response.status_code == 200
        assert response.json() == {
            "resource": MINE["mcp_gateway"] + "/mcp", "authorization_servers": [MINE["authorization_server"]],
            "scopes_supported": ["mcp:invoke"], "bearer_methods_supported": [],
            "dpop_bound_access_tokens_required": True, "dpop_signing_alg_values_supported": ["ES256"]}
        assert mcp_gateway.METADATA == MINE["mcp_gateway"] + "/.well-known/oauth-protected-resource/mcp"

    lab.run(check)


def test_an_unprintable_subject_is_not_written_to_the_log(lab, caplog):
    caplog.set_level(logging.INFO, logger="uvicorn.error")

    async def check(client):
        assert (await lab.post(client, *rpc("server/discover"))).status_code == 200
        token = lab.token(sub="line one\nmcp_gateway event=forged")
        assert (await lab.post(client, *rpc("server/discover"), token=token)).status_code == 200

    lab.run(check)
    assert "subject=unprintable" in caplog.text and "forged" not in caplog.text


def test_tool_policy_file(tmp_path):
    path = tmp_path / "policy.json"
    path.write_text(json.dumps({"servers": {"mock": ["lab_echo", "lab_add"], "github": ["get_file_contents"]},
                                "tools": {SUBJECT: ["lab_echo", "get_file_contents"], "another.user_2": []}}))
    assert mcp_gateway.load_tool_policy(path) == (
        {"lab_echo": "mock", "lab_add": "mock", "get_file_contents": "github"},
        {SUBJECT: frozenset({"lab_echo", "get_file_contents"}), "another.user_2": frozenset()})
    path.write_text('{"servers": {}, "tools": {"user": []}}')
    assert mcp_gateway.load_tool_policy(path) == ({}, {"user": frozenset()})

    def written(tools, servers='{"mock": ["lab_echo"]}'):
        return '{"servers": ' + servers + ', "tools": ' + tools + '}'

    for invalid in ('[]', '{}', written('[]'), '{"servers": {}, "tools": {}, "extra": 1}',
                    written('{"user": "lab_echo"}'), written('{"user": ["lab echo"]}'),
                    written('{"user": ["lab_echo", "lab_echo"]}'), written('{"user": [5]}'),
                    written('{"bad user": []}'), written('{"user": ["a\\nb"]}'),
                    '{"servers": {}, "tools": {"user": []}, "tools": {}}',
                    written('{"user": ["' + "x" * 129 + '"]}', '{"mock": ["' + "x" * 129 + '"]}'), 'not json',
                    # The form before a tool had an owner.
                    '{"tools": {"user": ["lab_echo"]}}', '{"tools": {}}',
                    # A server this gateway does not know, a tool with two owners or with none.
                    written('{}', '{"mock": ["lab_echo"], "another": []}'), written('{}', '[]'),
                    written('{}', '{"mock": "lab_echo"}'), written('{}', '{"mock": ["lab_echo", "lab_echo"]}'),
                    written('{}', '{"mock": ["lab_echo"], "github": ["lab_echo"]}'),
                    written('{"user": ["lab_add"]}'), written('{"user": ["lab_echo", "lab_add"]}'),
                    written('{}', '{"mock": [], "mock": ["lab_echo"]}')):
        path.write_text(invalid)
        with pytest.raises(Exception) as refused:
            mcp_gateway.load_tool_policy(path)
        assert isinstance(refused.value, (ValueError, gateway.FoundationError)), invalid


def test_will_not_start_without_dpop_a_policy_or_a_credential(tmp_path, monkeypatch, capsys):
    nonce = tmp_path / "nonce.key"
    for options in ({"dpop_nonce_key": None, "dpop_replay_dir": tmp_path},
                    {"dpop_nonce_key": nonce, "dpop_replay_dir": None}):
        with pytest.raises(ValueError):
            mcp_gateway.create_app(certifi.where(), UPSTREAM_SECRET, mock_only({}), **options)
    for credential in ("", "x" * 21, "has spaces in it and is long enough"):
        with pytest.raises(ValueError):
            mcp_gateway.create_app(certifi.where(), credential, mock_only({}), dpop_nonce_key=nonce,
                                   dpop_replay_dir=tmp_path)
    policy = tmp_path / "policy.json"
    policy.write_text('{"servers": {}, "tools": {"user": "everything"}}')
    monkeypatch.setenv("MCP_GATEWAY_UPSTREAM_TOKEN", UPSTREAM_SECRET)
    monkeypatch.setattr("sys.argv", [
        "mcp_gateway.py", "--as-ca", certifi.where(), "--tls-cert", "unused", "--tls-key", "unused",
        "--dpop-nonce-key", str(nonce), "--dpop-replay-dir", str(tmp_path), "--tool-policy", str(policy)])
    with pytest.raises(SystemExit) as stopped:
        mcp_gateway.main()
    assert stopped.value.code == 1 and UPSTREAM_SECRET not in capsys.readouterr().err


def tool_server(request):
    sent = json.loads(request.content)
    if sent["method"] == "tools/list":
        return fake({"tools": [{"name": "lab_echo"}, {"name": "lab_add"}]})(request)
    return fake({"content": [{"type": "text", "text": sent["params"]["arguments"]["text"]}]})(request)


def test_the_lab_probe_passes_only_when_the_gateway_hides_the_right_tool(tmp_path):
    for number, (tools, passes) in enumerate(((["lab_echo"], True), (["lab_echo", "lab_add"], False), ([], False))):
        directory = tmp_path / str(number)
        directory.mkdir()
        lab = Lab(directory, {SUBJECT: frozenset(tools)})
        lab.fake = tool_server
        with TestClient(lab.app, base_url="https://127.0.0.1:8083") as client:
            if passes:
                mcp_probe(client, lab.token(), lab.signer)
                assert [json.loads(request.content)["method"] for request in lab.sent] == ["tools/list", "tools/call"]
            else:
                with pytest.raises(ValueError):
                    mcp_probe(client, lab.token(), lab.signer)


def test_refuses_a_request_that_did_not_arrive_over_https(lab):
    async def check(client):
        assert (await lab.post(client, *rpc("server/discover"))).status_code == 200
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=lab.app),
                                     base_url="http://127.0.0.1:8083") as plain:
            refused = await lab.post(plain, *rpc("server/discover"))
        assert refused.status_code == 401 and "invalid_dpop_proof" in refused.headers["www-authenticate"]

    lab.run(check)


class Canned:
    """Stands in for the MCP gateway, to show each of the probe's own checks can fail."""

    def __init__(self, **changes):
        self.replies = {
            "server/discover": {"result": {"capabilities": {"tools": {}}}},
            "tools/list": {"result": {"tools": [{"name": "lab_echo"}], "cacheScope": "private"}},
            "lab_echo": {"result": {"content": [{"type": "text", "text": "MCP_OK"}]}},
            "lab_add": {"error": {"code": -32602, "message": "Unknown tool"}},
            **changes}

    def post(self, url, json, headers):
        assert url == MCP_RESOURCE and headers["Mcp-Method"] == json["method"]
        return httpx.Response(200, json=self.replies[json["params"].get("name", json["method"])],
                              request=httpx.Request("POST", url))


@pytest.mark.parametrize("changes", [
    {"server/discover": {"result": {"capabilities": {"tools": {}, "prompts": {}}}}},
    {"tools/list": {"result": {"tools": [{"name": "lab_echo"}, {"name": "lab_add"}], "cacheScope": "private"}}},
    {"tools/list": {"result": {"tools": [{"name": "lab_echo"}], "cacheScope": "public"}}},
    {"lab_echo": {"result": {"content": [{"type": "text", "text": "something else"}]}}},
    {"lab_add": {"result": {"content": [{"type": "text", "text": "3"}]}}},
    {"lab_add": {"error": {"code": -32602, "message": "Unknown tool: lab_add"}}},
])
def test_each_of_the_probes_checks_can_fail(changes):
    mcp_probe(Canned(), "token", ProofClient())
    with pytest.raises(ValueError):
        mcp_probe(Canned(**changes), "token", ProofClient())


class Breaking(httpx.AsyncByteStream):
    """A reply whose body fails part way with an error httpx does not wrap."""

    def __init__(self, error):
        self.error = error

    async def __aiter__(self):
        yield b'{"jsonrpc":'
        raise self.error


@pytest.mark.parametrize("error", [OSError("connection reset"), ConnectionResetError("reset"),
                                   RuntimeError("transport closed")])
@pytest.mark.parametrize("where", ["connecting", "reading", "second page"])
def test_a_broken_connection_to_the_tool_server_is_reported_as_the_tool_server(lab, caplog, error, where):
    """Not as the replay store, whose clause in the request handler such an error used to reach."""
    caplog.set_level(logging.INFO, logger="uvicorn.error")
    first = pages(["lab_echo"], ["lab_add"])

    def respond(request):
        if where == "second page" and "cursor" not in json.loads(request.content)["params"]:
            return first(request)
        if where == "reading":
            return httpx.Response(200, stream=Breaking(error), headers={"content-type": "application/json"})
        raise error

    lab.fake = respond

    async def check(client):
        request = rpc("tools/list") if where == "second page" else call("lab_echo", {"text": "x"})
        refused = await lab.post(client, *request)
        assert refused.status_code == 502 and refused.content == b""
        assert "www-authenticate" not in refused.headers
        events = [line.split()[1] for line in caplog.messages if line.startswith("mcp_gateway event=")]
        assert events == ["event=dpop_nonce_required", "event=upstream_failed"]
        assert len(lab.sent) == (2 if where == "second page" else 1)

    lab.run(check)


@pytest.mark.parametrize("error", [OSError("disk full"), sqlite3.OperationalError("locked")])
def test_a_replay_store_that_fails_is_still_reported_as_the_replay_store(lab, caplog, monkeypatch, error):
    """The other source of such errors keeps its own name, and nothing reaches the tool server."""
    caplog.set_level(logging.INFO, logger="uvicorn.error")

    def broken(*arguments):
        raise error

    async def check(client):
        # The first request answers the nonce challenge; the store fails from then on.
        assert (await lab.post(client, *rpc("server/discover"))).status_code == 200
        monkeypatch.setattr(mcp_gateway, "record_proof", broken)
        refused = await lab.post(client, *call("lab_echo", {"text": "x"}))
        assert refused.status_code == 503 and refused.content == b""
        assert caplog.messages[-1].split()[1] == "event=replay_unavailable"
        assert lab.sent == []

    lab.run(check)


def test_a_reply_nested_too_deeply_is_a_bad_reply_not_a_broken_connection(lab, caplog):
    """The error it causes is a kind of runtime error, and must not be taken for the connection's."""
    caplog.set_level(logging.INFO, logger="uvicorn.error")
    lab.fake = lambda request: httpx.Response(200, stream=Bytes(b"[" * 200000),
                                              headers={"content-type": "application/json"})

    async def check(client):
        assert (await lab.post(client, *call("lab_echo", {"text": "x"}))).status_code == 502
        assert caplog.messages[-1].split()[1] == "event=invalid_upstream_response"

    lab.run(check)


# Lists and objects: which of them has depths that are read and not written depends on the Python build.
NESTINGS = [(b"[", b"]", 400000), (b'{"a":', b"}", 140000)]


@pytest.mark.parametrize(("opening", "closing", "deepest"), NESTINGS)
def test_a_reply_that_is_read_but_cannot_be_written_out_is_a_bad_reply(lab, caplog, opening, closing, deepest):
    """Writing the answer needs more stack than reading the reply did. Just under the
    reader's limit there are depths that are read and cannot be written: they must be
    refused and logged as a bad reply, not logged as a call and then fail."""
    caplog.set_level(logging.INFO, logger="uvicorn.error")
    called, refused = (200, "event=tool_called"), (502, "event=invalid_upstream_response")
    seen = {}

    async def outcome(client, depth):
        body = (b'{"jsonrpc":"2.0","id":1,"result":{"resultType":"complete","content":[],'
                b'"structuredContent":{"a":' + opening * depth + b"1" + closing * depth + b"}}}")
        lab.fake = lambda request: httpx.Response(200, stream=Bytes(body),
                                                  headers={"content-type": "application/json"})
        caplog.clear()
        response = await lab.post(client, *call("lab_echo", {"text": "x"}))
        seen[depth] = (response.status_code, mcp_events(caplog)[-1])
        return seen[depth]

    async def check(client):
        low, high = 10, deepest
        assert await outcome(client, low) == called and await outcome(client, high) == refused
        try:
            while high - low > 1:
                middle = (low + high) // 2
                low, high = (middle, high) if (await outcome(client, middle))[0] == 200 else (low, middle)
            # The first depths that are not answered: every one is a planned refusal.
            for depth in range(high, high + 40):
                await outcome(client, depth)
        except RecursionError:
            pytest.fail("a reply that was read could not be written out")
        assert set(seen.values()) == {called, refused}

    lab.run(check)


@pytest.mark.parametrize(("opening", "closing", "deepest"), NESTINGS)
def test_arguments_that_are_read_but_cannot_be_sent_on_are_the_callers_mistake(lab, caplog, opening, closing, deepest):
    """The same gap on the way in: just under the reader's limit a caller's arguments are
    read and cannot be written for the tool server. Refused as the caller's bad request,
    not as a bad reply, and nothing is sent."""
    caplog.set_level(logging.INFO, logger="uvicorn.error")
    called, refused = (200, "event=tool_called", 1), (400, "event=invalid_json", 0)
    seen = {}
    # A stand-in tool server: what the real one does with deep arguments is not the question.
    lab.fake = fake()

    async def outcome(client, depth):
        body = (b'{"jsonrpc":"2.0","id":7,"method":"tools/call","params":{"name":"lab_echo","_meta":'
                + json.dumps(META).encode() + b',"arguments":{"text":"x","d":'
                + opening * depth + b"1" + closing * depth + b"}}}")
        caplog.clear()
        lab.sent.clear()
        response = await lab.post(client, None, call("lab_echo", {})[1], content=body)
        seen[depth] = (response.status_code, mcp_events(caplog)[-1], len(lab.sent))
        return seen[depth]

    async def check(client):
        low, high = 10, deepest
        assert await outcome(client, low) == called and await outcome(client, high) == refused
        while high - low > 1:
            middle = (low + high) // 2
            low, high = (middle, high) if (await outcome(client, middle))[0] == 200 else (low, middle)
        for depth in range(high, high + 40):
            await outcome(client, depth)
        assert set(seen.values()) == {called, refused}

    lab.run(check)


def test_a_stand_in_reply_that_cannot_be_read_in_pieces_fails_loudly(lab):
    """Such a stand-in is a mistake in a test. It must not pass for a refusal by the gateway."""
    lab.fake = lambda request: httpx.Response(200, content=json.dumps(GOOD).encode(),
                                              headers={"content-type": "application/json"})

    async def check(client):
        with pytest.raises(httpx.StreamConsumed):
            await lab.post(client, *call("lab_echo", {"text": "x"}))

    lab.run(check)


def mcp_events(caplog):
    return [line.split()[1] for line in caplog.messages if line.startswith("mcp_gateway event=")]


@pytest.mark.parametrize("error", [ConnectionResetError("trust-canary"), OSError("trust-canary")])
def test_a_broken_connection_to_the_authorization_server_is_reported_as_trust(lab, caplog, monkeypatch, error):
    """Not as the replay store: the trust fetch now answers for its own operating-system errors."""
    caplog.set_level(logging.INFO, logger="uvicorn.error")

    def broken(_):
        raise error

    async def check(client):
        monkeypatch.setattr(lab, "trust", broken)
        lab.app.state.trust.client._transport = httpx.MockTransport(broken)
        refused = await lab.post(client, *call("lab_echo", {"text": "x"}))
        assert refused.status_code == 503 and refused.content == b""
        assert lab.sent == []

    lab.run(check)
    assert mcp_events(caplog) == ["event=trust_unavailable"]


@pytest.mark.parametrize("error", [RuntimeError("unplanned"), KeyError("unplanned")])
@pytest.mark.parametrize("where", ["before the user is known", "after the tool is known"])
def test_an_unexpected_error_is_logged_once_and_passed_on(lab, caplog, monkeypatch, error, where):
    caplog.set_level(logging.INFO, logger="uvicorn.error")

    def broken(*arguments, **options):
        raise error

    async def check(client):
        assert (await lab.post(client, *rpc("server/discover"))).status_code == 200
        monkeypatch.setattr(mcp_gateway, "enforce_policy" if where == "before the user is known" else "forward", broken)
        with pytest.raises(type(error)):
            await lab.post(client, *call("lab_echo", {"text": "x"}))

    lab.run(check)
    lines = [line for line in caplog.messages if line.startswith("mcp_gateway event=")][2:]
    known = "" if where == "before the user is known" else f" subject={SUBJECT} tool=lab_echo"
    assert len(lines) == 1 and lines[0].startswith("mcp_gateway event=request_failed request_id=")
    # Who and which tool are written only once the token and the policy have settled them.
    assert lines[0].endswith(known) and (known or (" subject=" not in lines[0] and " tool=" not in lines[0]))
    assert lab.sent == []


def test_checked_keys_keep_serving_while_the_authorization_server_cannot_be_reached(lab, caplog):
    caplog.set_level(logging.INFO, logger="uvicorn.error")

    def broken(_):
        raise ConnectionResetError("trust-canary")

    async def check(client):
        assert (await lab.post(client, *rpc("server/discover"))).status_code == 200
        trust = lab.app.state.trust
        trust.client._transport = httpx.MockTransport(broken)
        trust.refresh_after = 0
        assert (await lab.post(client, *rpc("server/discover"))).status_code == 200
        trust.valid_until = trust.refresh_after = 0
        assert (await lab.post(client, *rpc("server/discover"))).status_code == 503

    lab.run(check)
    assert mcp_events(caplog) == ["event=dpop_nonce_required", "event=discovered", "event=discovered",
                                  "event=trust_unavailable"]
