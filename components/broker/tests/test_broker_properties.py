"""Property tests for the broker's local boundary and MCP relay (rules P-LOCAL-1 to P-INLINE-1).

The rules are in workflow/verification/properties/rules.md. Each test restates its
rule as a plain model and compares the real function with it.
"""

import asyncio
import base64
import hashlib
import json
import math
import secrets
import string
import time
from types import SimpleNamespace
from unittest.mock import patch

import httpx
import jwt
import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as st
from starlette.requests import Request

import broker
import gateway
from foundation import MCP_RESOURCE
from gateway import Failure
from lab_fixtures import Bytes

AUTH_LIMIT = 16 * 1024
TOKEN_CHARS = string.ascii_letters + string.digits + "_.-"
URLSAFE = string.ascii_letters + string.digits + "_-"
LATIN1 = st.characters(min_codepoint=0x20, max_codepoint=0xFF, exclude_characters="\x7f")
NAME = st.text(string.ascii_lowercase + string.digits + "-", min_size=1, max_size=20)
JSON_TEXT = st.text(st.characters(exclude_categories=("Cs",)), max_size=20)


def json_values(overflowing=False):
    """JSON values; with `overflowing`, also numbers too large for a float, which `raw_json` writes as 1e999."""
    leaves = st.one_of(st.none(), st.booleans(), st.integers(), st.floats(allow_nan=False, allow_infinity=False),
                       JSON_TEXT, st.sampled_from([math.inf, -math.inf]) if overflowing else st.nothing())
    return st.recursive(leaves, lambda inner: st.one_of(
        st.lists(inner, max_size=4), st.dictionaries(JSON_TEXT, inner, max_size=4)), max_leaves=12)


def encodings():
    return st.fixed_dictionaries({
        "ensure_ascii": st.booleans(),
        "indent": st.sampled_from([None, 0, 2]),
        "sort_keys": st.booleans(),
    })


# ---------------------------------------------------------------- P-LOCAL-1


def credential_model(values, names, query_keys):
    """P-CRED-1 for Bearer: ("refused", status) or ("token", token)."""
    if any(len(value) > AUTH_LIMIT for value in values):
        return "refused", 431
    if (len(values) > 1 or (values and "," in values[0]) or "cookie" in names or "x-api-key" in names
            or "access_token" in query_keys):
        return "refused", 400
    if not values:
        return "refused", 401
    value = values[0]
    if value[:6].lower() != "bearer":
        return "refused", 401
    rest = value[6:]
    token = rest.lstrip(" ")
    if token == rest or not token or any(char not in TOKEN_CHARS for char in token):
        return "refused", 401
    return "token", token


@st.composite
def authorization_values(draw, secret):
    """The right value with one part changed, or any text."""
    if draw(st.integers(0, 9)) == 0:
        return draw(st.text(LATIN1, max_size=30))
    parts = {"prefix": "", "scheme": "Bearer", "separator": " ", "credential": secret, "suffix": ""}
    part = draw(st.sampled_from(sorted(parts)))
    changed = secret[:-1] + ("A" if secret[-1] != "A" else "B")
    parts[part] = draw({
        "prefix": st.sampled_from([" ", "\t", "x"]),
        "scheme": st.sampled_from(["bearer", "BEARER", "bEaReR", "DPoP", "Basic", "Bearerx",
                                   "Bearer:", "Bear", ""]),
        "separator": st.sampled_from(["  ", "   ", "\t", "", " \t", "\xa0"]),
        "credential": st.one_of(
            st.sampled_from([changed, secret[:-1], secret + "x", secret.upper(), secret + ".",
                             secret + ",x"]),
            st.text(TOKEN_CHARS, min_size=1, max_size=20), st.text(LATIN1, max_size=20)),
        "suffix": st.sampled_from([" ", ",", ", x", "\t", "\xa0", "x", "="]),
    }[part])
    return "".join(parts[name] for name in ("prefix", "scheme", "separator", "credential", "suffix"))


HARMLESS = NAME.filter(lambda name: name not in (
    "host", "authorization", "cookie", "x-api-key", "origin", "forwarded", "dpop")
    and not name.startswith("x-forwarded-"))


@st.composite
def local_requests(draw):
    """A request that passes, then up to two changes, so most cases sit next to the line."""
    port = draw(st.integers(1024, 65535))
    host = f"127.0.0.1:{port}"
    secret = draw(st.one_of(
        st.text(URLSAFE, min_size=1, max_size=64),
        st.builds(lambda char, size: char * size, st.sampled_from(URLSAFE),
                  st.integers(AUTH_LIMIT - 9, AUTH_LIMIT - 5))))
    hosts, authorizations, headers = [host], [f"Bearer {secret}"], []
    query = [("a", "=1")] if draw(st.booleans()) else []
    now = draw(st.integers(1_700_000_000, 1_800_000_000)) + draw(st.sampled_from([0.0, 0.0, 0.25, 0.999]))
    active, expiry = True, int(now) + 60
    changes = st.sampled_from(["host", "boundary", "authorization", "authorization", "authorization",
                               "ambiguous", "query", "inactive", "expiry"])
    for change in [draw(changes) for _ in range(draw(st.sampled_from([0, 1, 1, 1, 2])))]:
        if change == "host":
            hosts = draw(st.lists(st.sampled_from([
                host, f"localhost:{port}", "127.0.0.1", f"127.0.0.1:{port}0", f" {host}", f"{host} ",
                f"127.0.0.2:{port}", f"{host}.", f"[::1]:{port}", host.upper()]), max_size=3))
        elif change == "boundary":
            headers.append((draw(st.sampled_from(["origin", "forwarded", "dpop", "x-forwarded-for",
                                                  "x-forwarded-host", "x-forwarded-", "x-forwarded-proto"])),
                            draw(st.text(LATIN1, max_size=10))))
        elif change == "authorization":
            authorizations = draw(st.one_of(authorization_values(secret).map(lambda value: [value]),
                                            st.lists(authorization_values(secret), max_size=2)))
        elif change == "ambiguous":
            headers.append((draw(st.sampled_from(["cookie", "x-api-key"])), draw(st.text(LATIN1, max_size=10))))
        elif change == "query":
            query = draw(st.lists(st.tuples(
                st.sampled_from(["a", "access_token", "access_tokens", "Access_token", "x_access_token"]),
                st.sampled_from(["", "=", "=1", "=access_token"])), max_size=3))
        elif change == "inactive":
            active = False
        else:
            expiry = int(now) + draw(st.integers(-2, 2))
    near_misses = st.sampled_from(["originx", "x-origin", "forwarded-for", "x-forwardedfor", "x-forwarde",
                                   "dpop-nonce", "x-dpop", "cookies", "x-api-keys", "hosts"])
    for name in draw(st.lists(st.one_of(HARMLESS, near_misses), max_size=4)):
        headers.append((name, draw(st.text(LATIN1, max_size=20))))
    headers += [("host", value) for value in hosts] + [("authorization", value) for value in authorizations]
    headers = draw(st.permutations(headers))
    return host, secret, headers, query, active, now, expiry


def local_boundary_model(host, secret, headers, query, active, now, expiry):
    names = [name for name, _ in headers]
    if [value for name, value in headers if name == "host"] != [host]:
        return False
    if any(name in ("origin", "forwarded", "dpop") or name.startswith("x-forwarded-") for name in names):
        return False
    kind, token = credential_model([value for name, value in headers if name == "authorization"], names,
                                   [key for key, _ in query])
    if kind != "token" or token != secret:
        return False
    return active and now < expiry


def run_local(host, secret, headers, query, active, now, expiry):
    """The status `check_local_request` refuses with, or None when it accepts."""
    scope = {
        "type": "http", "http_version": "1.1", "method": "POST", "scheme": "http", "path": "/mcp",
        "raw_path": b"/mcp", "root_path": "", "query_string": "&".join(key + value for key, value in query).encode(),
        "headers": [(name.encode("latin-1"), value.encode("latin-1")) for name, value in headers],
        "server": ("127.0.0.1", 1), "client": ("127.0.0.1", 2),
    }
    session = broker.Session("unused", None, expiry, secret=secret, active=active)
    with patch.object(broker, "time", SimpleNamespace(time=lambda: now)):
        try:
            broker.check_local_request(Request(scope), session, host)
        except Failure as failure:
            return failure.status
    return None


def test_p_local_1_pinned_secrets_and_empty_boundary_headers():
    host, now = "127.0.0.1:54321", 1_750_000_000.5
    secret = secrets.token_urlsafe(32)
    while secret == secret.swapcase():
        secret = secrets.token_urlsafe(32)
    base = [("host", host)]
    right = ("authorization", f"Bearer {secret}")
    assert run_local(host, secret, [*base, right], [], True, now, int(now) + 60) is None
    changes = {"swapped case": secret.swapcase(), "upper case": secret.upper(), "lower case": secret.lower(),
               "appended": secret + "x", "prefix": secret[:-1], "first character": secret[:1],
               "trailing space": secret + " "}
    for change, credential in changes.items():
        if credential == secret:
            continue
        headers = [*base, ("authorization", f"Bearer {credential}")]
        assert not local_boundary_model(host, secret, headers, [], True, now, int(now) + 60)
        assert run_local(host, secret, headers, [], True, now, int(now) + 60) == 401, change
    # A second Host header, whichever comes first. Generated examples do not reliably include this.
    for hosts in ([("host", host), ("host", "other.example")], [("host", "other.example"), ("host", host)]):
        assert not local_boundary_model(host, secret, [*hosts, right], [], True, now, int(now) + 60)
        assert run_local(host, secret, [*hosts, right], [], True, now, int(now) + 60) == 400, hosts
    for name in ("x-forwarded-for", "x-forwarded-host", "x-forwarded-proto", "origin", "forwarded", "dpop"):
        for value in ("", "x"):
            headers = [*base, right, (name, value)]
            assert not local_boundary_model(host, secret, headers, [], True, now, int(now) + 60)
            assert run_local(host, secret, headers, [], True, now, int(now) + 60) == 400, (name, value)


@settings(max_examples=1000)
@given(local_requests())
def test_p_local_1_accepts_exactly_a_local_request_with_the_session_secret(case):
    assert (run_local(*case) is None) == local_boundary_model(*case)


# ------------------------------------------------------- P-RELAY-1 and P-RELAY-2

MCP_HEADER_NAMES = ("mcp-protocol-version", "mcp-method", "mcp-name")
FIXED = {"host", "authorization", "dpop", "content-type", "accept", "accept-encoding", "content-length"}
ASCII_VISIBLE = st.characters(min_codepoint=0x20, max_codepoint=0x7E)
PRINTABLE = st.one_of(st.text(ASCII_VISIBLE, min_size=1, max_size=40),
                      st.text(ASCII_VISIBLE, min_size=1000, max_size=1024))
CLIENT_RESERVED = {"host", "content-length", "content-type", "content-encoding", "transfer-encoding",
                   "authorization", "cookie", "x-api-key", "origin", "forwarded", "dpop", *MCP_HEADER_NAMES}
CLIENT_EXTRA = NAME.filter(lambda name: name not in CLIENT_RESERVED and not name.startswith("x-forwarded-"))
CHALLENGES = ['DPoP error="invalid_token"', 'Bearer realm="lab"', "DPoP", 'DPoP error="invalid_dpop_proof"',
              'DPoP error="insufficient_scope", scope="mcp:invoke"']
MEDIA = [None, "application/json", "application/json; charset=utf-8", "Application/JSON", " application/json ",
         "text/plain", "text/event-stream", "application/jsonx", "application/json-seq"]


def token_hash_model(token):
    return base64.urlsafe_b64encode(hashlib.sha256(token.encode("ascii")).digest()).rstrip(b"=").decode()


@st.composite
def mcp_header_choice(draw):
    """Each MCP header absent or with one valid value; in one case of ten, one the broker must refuse."""
    chosen = [(name, draw(PRINTABLE)) for name in MCP_HEADER_NAMES if draw(st.integers(0, 3))]
    if draw(st.integers(0, 9)) == 0:
        name = draw(st.sampled_from(MCP_HEADER_NAMES))
        bad = draw(st.sampled_from(["", "a\tb", "x" * 1025, "\x7f", "twice"]))
        chosen = [item for item in chosen if item[0] != name]
        chosen += [(name, "a"), (name, "b")] if bad == "twice" else [(name, bad)]
    return chosen


@st.composite
def gateway_replies(draw):
    status = draw(st.one_of(st.sampled_from([200, 201, 202, 204, 400, 401, 403, 403, 404, 409, 429, 500, 502, 503]),
                            st.integers(200, 599)))
    body = draw(st.one_of(st.binary(max_size=200), json_values().map(lambda value: json.dumps(value).encode()),
                          st.just(b""), st.binary(max_size=20).map(lambda value: b" " + value + b"\n")))
    media = draw(st.sampled_from(MEDIA))
    encoding = draw(st.sampled_from([None, None, "identity", "IDENTITY", "gzip", "br"]))
    extras = draw(st.lists(st.sampled_from(["x-upstream", "set-cookie", "www-authenticate", "dpop-nonce",
                                            "request-id", "authorization", "x-echo-model", "x-echo-mcp"]),
                           max_size=5, unique=True))
    challenge = draw(st.sampled_from(CHALLENGES))
    hex_id = draw(st.booleans())
    return status, body, media, encoding, extras, challenge, hex_id


def gateway_headers(reply, canary, mcp_token, model_token):
    _, _, media, encoding, extras, challenge, hex_id = reply
    headers = []
    if media is not None:
        headers.append(("content-type", media))
    if encoding is not None:
        headers.append(("content-encoding", encoding))
    for name in extras:
        value = {"www-authenticate": challenge, "x-echo-model": model_token, "x-echo-mcp": mcp_token,
                 "authorization": f"DPoP {mcp_token}", "request-id": secrets.token_hex(16) if hex_id else canary,
                 "dpop-nonce": (canary * 8)[:75]}.get(name, canary)
        headers.append((name, value))
    return headers


def passes_through_model(status, body, media, encoding):
    """The broker relays the gateway's answer unless it is a refusal of the broker's
    credential (401, 403) or a non-empty body that is not plain JSON."""
    if status in (401, 403):
        return False
    if not body:
        return True
    media_type = "" if media is None else media.split(";")[0].strip().lower()
    return media_type == "application/json" and (encoding is None or encoding.lower() == "identity")


@settings(max_examples=400)
@given(extras=st.lists(CLIENT_EXTRA, max_size=6), mcp_headers=mcp_header_choice(),
       body=st.one_of(st.binary(max_size=300), json_values().map(lambda value: json.dumps(value).encode())),
       reply=gateway_replies(), nonce_first=st.booleans())
def test_p_relay_1_and_2_relay_carries_only_named_parts_both_ways(extras, mcp_headers, body, reply, nonce_first):
    model_token, mcp_token = secrets.token_urlsafe(24), secrets.token_urlsafe(24)
    canary = secrets.token_hex(8)
    nonce = "".join(secrets.choice(URLSAFE) for _ in range(75))
    status, gateway_body = reply[0], reply[1]
    upstream_headers = gateway_headers(reply, canary, mcp_token, model_token)
    seen = []

    def upstream(request):
        seen.append(request)
        if nonce_first and len(seen) == 1:
            return httpx.Response(401, stream=Bytes(b""), headers={
                "www-authenticate": 'DPoP error="use_dpop_nonce"', "dpop-nonce": nonce,
                "x-upstream": canary})
        return httpx.Response(status, stream=Bytes(gateway_body), headers=upstream_headers)

    sent_headers = [(name, f"{canary}-{index}") for index, name in enumerate(extras)] + mcp_headers
    outcome = {}

    async def run():
        session = broker.Session(model_token, broker.ProofClient(), int(time.time()) + 120, mcp_token=mcp_token)
        async with (httpx.AsyncClient(transport=httpx.MockTransport(lambda request: None)) as llm,
                    httpx.AsyncClient(transport=httpx.MockTransport(upstream)) as tools):
            app = broker.create_app(session, llm, "127.0.0.1:54321", tools)
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                         base_url="http://127.0.0.1:54321") as client:
                headers = [("authorization", f"Bearer {session.secret}"),
                           ("content-type", "application/json"), *sent_headers]
                outcome["response"] = await client.post("/mcp", content=body, headers=headers)
                outcome["secret"] = session.secret

    asyncio.run(run())
    response, secret = outcome["response"], outcome["secret"]

    mcp_values = {}
    for name, value in mcp_headers:
        mcp_values.setdefault(name, []).append(value)
    locally_valid = all(len(values) == 1 and 1 <= len(values[0]) <= 1024
                        and all(0x20 <= ord(char) <= 0x7E for char in values[0])
                        for values in mcp_values.values())
    if not locally_valid:
        assert response.status_code == 400 and not seen
        return

    # P-RELAY-1: what reached the MCP gateway.
    assert len(seen) == (2 if nonce_first else 1)
    for attempt, request in enumerate(seen):
        assert request.method == "POST" and str(request.url) == MCP_RESOURCE
        assert set(request.headers.keys()) == FIXED | set(mcp_values)
        assert request.headers["authorization"] == f"DPoP {mcp_token}"
        assert request.headers["content-type"] == "application/json"
        assert request.headers["accept"] == "application/json"
        assert request.headers["accept-encoding"] == "identity"
        for name, values in mcp_values.items():
            assert request.headers.get_list(name) == values
        assert request.content == body
        claims = jwt.decode(request.headers["dpop"], options={"verify_signature": False})
        assert claims["htm"] == "POST" and claims["htu"] == MCP_RESOURCE
        assert claims["ath"] == token_hash_model(mcp_token)
        assert claims.get("nonce") == (nonce if nonce_first and attempt == 1 else None)
        everything = json.dumps(request.headers.multi_items()) + json.dumps(claims)
        for forbidden in (secret, model_token, canary):
            assert forbidden not in everything

    # P-RELAY-2: what Claude Code got back.
    names = set(response.headers.keys())
    assert {"request-id", "cache-control"} <= names <= {"request-id", "cache-control", "content-type",
                                                        "content-length"}
    assert response.headers["cache-control"] == "no-store"
    assert len(response.headers["request-id"]) == 32 and all(c in "0123456789abcdef"
                                                             for c in response.headers["request-id"])
    assert response.headers.get("content-type") in (None, "application/json")
    for _, value in upstream_headers:
        if value not in ("application/json",):
            assert value not in response.headers.values()
    shown = json.dumps(response.headers.multi_items()).encode() + response.content
    assert canary.encode() not in json.dumps(response.headers.multi_items()).encode()
    for token in (mcp_token, model_token, secret):
        assert token.encode() not in shown
    if passes_through_model(status, gateway_body, reply[2], reply[3]):
        assert response.status_code == status
        assert response.content == gateway_body
    else:
        assert response.status_code == 502
        assert response.json()["type"] == "error"


def relay_once(status, body, media="application/json"):
    """One request through the /mcp route to a stand-in gateway with a fixed answer."""
    seen, outcome = [], {}

    def upstream(request):
        seen.append(request)
        return httpx.Response(status, stream=Bytes(body), headers={"content-type": media})

    async def run():
        session = broker.Session(secrets.token_urlsafe(24), broker.ProofClient(), int(time.time()) + 120,
                                 mcp_token=secrets.token_urlsafe(24))
        async with (httpx.AsyncClient(transport=httpx.MockTransport(lambda request: None)) as llm,
                    httpx.AsyncClient(transport=httpx.MockTransport(upstream)) as tools):
            app = broker.create_app(session, llm, "127.0.0.1:54321", tools)
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                         base_url="http://127.0.0.1:54321") as client:
                outcome["response"] = await client.post("/mcp", content=b"{}", headers={
                    "authorization": f"Bearer {session.secret}", "content-type": "application/json"})

    asyncio.run(run())
    assert len(seen) == 1
    return outcome["response"]


def test_p_relay_1_and_2_only_401_and_403_become_the_brokers_502():
    body = b'{"jsonrpc":"2.0","id":1,"error":{"code":-1}}'
    for status in (200, 400, 402, 404, 407, 409, 429, 500, 502, 503, 504):
        response = relay_once(status, body)
        assert (response.status_code, response.content) == (status, body), status
    for status in (401, 403):
        response = relay_once(status, body)
        assert response.status_code == 502 and response.json()["type"] == "error", status
    response = relay_once(200, body, "text/plain")
    assert response.status_code == 502


def forward_with(session_change, *, nonce_first):
    """Run `forward_mcp` against a stand-in gateway; `session_change` runs on the session
    before the call (attempt None) or inside the gateway at the first attempt (attempt 0)."""
    seen = []
    nonce = "".join(secrets.choice(URLSAFE) for _ in range(75))

    async def run():
        session = broker.Session(secrets.token_urlsafe(24), broker.ProofClient(), int(time.time()) + 120,
                                 mcp_token=secrets.token_urlsafe(24))

        def upstream(request):
            seen.append(request)
            if len(seen) == 1:
                session_change(session, 0)
                if nonce_first:
                    return httpx.Response(401, stream=Bytes(b""), headers={
                        "www-authenticate": 'DPoP error="use_dpop_nonce"', "dpop-nonce": nonce})
            return httpx.Response(200, stream=Bytes(b"{}"), headers={"content-type": "application/json"})

        session_change(session, None)
        async with httpx.AsyncClient(transport=httpx.MockTransport(upstream)) as client:
            return await broker.forward_mcp(client, session, b"{}", {}, "0" * 32)

    try:
        return asyncio.run(run()), seen
    except Failure as failure:
        return failure, seen


def test_p_relay_1_nothing_is_sent_once_the_session_is_inactive_or_expired():
    def inactive(session, attempt):
        if attempt is None:
            session.active = False

    def expired(session, attempt):
        if attempt is None:
            session.expiry = int(time.time()) - 1

    def deactivated_after_first(session, attempt):
        if attempt == 0:
            session.active = False

    def expired_after_first(session, attempt):
        if attempt == 0:
            session.expiry = int(time.time()) - 1

    for change in (inactive, expired):
        for nonce_first in (False, True):
            outcome, seen = forward_with(change, nonce_first=nonce_first)
            assert isinstance(outcome, Failure) and seen == [], change.__name__
    for change in (deactivated_after_first, expired_after_first):
        outcome, seen = forward_with(change, nonce_first=True)
        assert isinstance(outcome, Failure) and len(seen) == 1, change.__name__
    outcome, seen = forward_with(lambda session, attempt: None, nonce_first=True)
    assert outcome == (200, b"{}") and len(seen) == 2


# ---------------------------------------------------------------- P-TOOLOK-1


def tool_ok_model(status, answer):
    """The rule, on the value Python read."""
    if status != 200 or type(answer) is not dict or "error" in answer:
        return False
    result = answer.get("result")
    if type(result) is not dict:
        return False
    return "isError" not in result or (type(result["isError"]) is bool and result["isError"] is False)


def tool_ok_expected(status, reply):
    """The rule is defined by what Python's reader makes of the bytes; unreadable counts as failed."""
    try:
        answer = json.loads(reply)
    except (ValueError, RecursionError):
        return False
    return tool_ok_model(status, answer)


ERROR_FLAGS = st.sampled_from([False, True, 0, 1, None, "false", 0.0, [], {}])
STATUSES = st.one_of(st.just(200), st.sampled_from([0, 199, 201, 204, 400, 500]), st.integers(-10, 1000))


def tool_answers():
    values = json_values()
    result = st.one_of(values, st.builds(
        lambda extra, flag: {**extra, **flag}, st.dictionaries(JSON_TEXT, values, max_size=3),
        st.one_of(st.just({}), ERROR_FLAGS.map(lambda flag: {"isError": flag}))))
    structured = st.builds(
        lambda extra, parts: {**extra, **parts}, st.dictionaries(JSON_TEXT, values, max_size=3),
        st.fixed_dictionaries({}, optional={"jsonrpc": st.just("2.0"), "id": st.integers(0, 9),
                                            "error": values, "result": result}))
    succeeding = st.builds(
        lambda extra, result: {**extra, "jsonrpc": "2.0", "id": 1, "result": result},
        st.dictionaries(st.sampled_from(["id", "x"]), values, max_size=1),
        st.one_of(st.just({}), st.just({"isError": False}),
                  st.dictionaries(st.sampled_from(["content", "structuredContent"]), values, max_size=2)))
    return st.one_of(values, structured, succeeding)


# Extra fields written as JSON text: repeats of a field already there, and integers at and past
# the 4300 digits Python reads (json.dumps cannot write the longer ones).
REPEATS = st.lists(st.tuples(
    st.sampled_from(["answer", "result"]), st.sampled_from(["error", "result", "isError", "id", "n"]),
    st.one_of(st.one_of(ERROR_FLAGS, st.just({"isError": False}), st.just({}), json_values()).map(json.dumps),
              st.sampled_from([4299, 4300, 4301, 5000]).map(lambda digits: "9" * digits)),
    st.booleans()), max_size=3)


def object_text(pairs):
    return "{" + ",".join(json.dumps(name) + ":" + text for name, text in pairs) + "}"


def answer_text(answer, repeats, style):
    """The answer as JSON text, with each repeat written once more in the object it names,
    before or after the field it repeats, so the same field appears twice."""
    if type(answer) is not dict:
        return json.dumps(answer, **style)

    def with_repeats(value, where):
        pairs = [(name, json.dumps(item, **style)) for name, item in value.items()]
        for place, name, text, first in repeats:
            if place == where:
                pairs.insert(0 if first else len(pairs), (name, text))
        return pairs

    pairs = with_repeats(answer, "answer")
    if type(answer.get("result")) is dict:
        pairs = [(name, object_text(with_repeats(answer["result"], "result")) if name == "result"
                  and text == json.dumps(answer["result"], **style) else text) for name, text in pairs]
    return object_text(pairs)


DEEP = b"[" * 100_000 + b"]" * 100_000


@settings(max_examples=500)
@given(status=STATUSES, answer=tool_answers(), repeats=REPEATS, style=encodings())
@example(status=200, answer={"jsonrpc": "2.0", "result": {}}, repeats=[("answer", "id", "9" * 4301, True)],
         style={"ensure_ascii": True, "indent": None, "sort_keys": False})
@example(status=200, answer={"result": {}}, repeats=[("answer", "error", "1", True)],
         style={"ensure_ascii": True, "indent": None, "sort_keys": False})
@example(status=200, answer={"result": {"isError": True}}, repeats=[("result", "isError", "false", False)],
         style={"ensure_ascii": True, "indent": None, "sort_keys": False})
def test_p_toolok_1_true_exactly_for_a_result_without_error(status, answer, repeats, style):
    reply = answer_text(answer, repeats, style).encode("utf-8")
    assert broker.tool_call_succeeded(status, reply) is tool_ok_expected(status, reply)


@settings(max_examples=400)
@given(status=st.one_of(st.just(200), st.integers()),
       reply=st.one_of(st.binary(max_size=200), st.binary(max_size=50).map(lambda tail: b'{"result":{}' + tail)))
@example(status=200, reply=b"\xff\xfe\xfd")
@example(status=200, reply=b'{"result":{"isError":false},"x":"\xc3\x28"}')
@example(status=200, reply=DEEP)
@example(status=200, reply=b'{"result":{},"x":' + DEEP + b"}")
@example(status=200, reply=b'{"result":{},"n":' + b"9" * 4300 + b"}")
@example(status=200, reply=b'{"result":{},"n":' + b"9" * 4301 + b"}")
@example(status=200, reply=b'{"result":{},"n":NaN}')
@example(status=200, reply=b"\xef\xbb\xbf{}")
@example(status=200, reply=b"")
def test_p_toolok_1_answers_the_rule_for_any_bytes(status, reply):
    answer = broker.tool_call_succeeded(status, reply)
    assert type(answer) is bool
    assert answer is tool_ok_expected(status, reply)


def test_p_toolok_1_unreadable_replies_count_as_failed():
    huge = b'{"result":{},"n":' + b"9" * 4301 + b"}"
    assert broker.tool_call_succeeded(200, huge) is False
    deep = b'{"result":{},"x":' + DEEP + b"}"
    assert broker.tool_call_succeeded(200, deep) is tool_ok_expected(200, deep)
    assert broker.tool_call_succeeded(200, b'{"result":{},"n":' + b"9" * 4300 + b"}") is True


def test_p_toolok_1_only_false_itself_is_no_error():
    for flag, expected in ((False, True), (0, False), (None, False), ("", False), ([], False), ({}, False),
                           (0.0, False), ("false", False), (True, False)):
        reply = json.dumps({"jsonrpc": "2.0", "id": 1, "result": {"isError": flag}}).encode()
        assert broker.tool_call_succeeded(200, reply) is expected, flag
    assert broker.tool_call_succeeded(200, b'{"jsonrpc":"2.0","id":1,"result":{}}') is True


def test_p_toolok_1_any_error_field_is_a_failure():
    for error in (None, False, 0, "", {}, [], {"code": -1}):
        reply = json.dumps({"jsonrpc": "2.0", "id": 1, "error": error, "result": {}}).encode()
        assert broker.tool_call_succeeded(200, reply) is False, error


def test_p_toolok_1_numbers_python_reads_as_infinity_or_nan():
    for reply, expected in ((b'{"result":{},"x":1e999}', True), (b'{"result":{},"x":-1e999}', True),
                            (b'{"result":{},"x":NaN}', True), (b'{"result":{"isError":NaN}}', False),
                            (b'{"result":{"isError":1e999}}', False), (b'{"result":{},"error":NaN}', False)):
        assert tool_ok_expected(200, reply) is expected
        assert broker.tool_call_succeeded(200, reply) is expected, reply


# ---------------------------------------------------------------- P-INLINE-1

ROLES = st.sampled_from(["user", "assistant", "System", "SYSTEM", "tool", ""])


def contents(values):
    text_block = st.builds(lambda text, extra: {**extra, "type": "text", "text": text}, JSON_TEXT,
                           st.dictionaries(st.sampled_from(["cache_control", "x"]), values, max_size=1))
    other_block = st.one_of(
        st.fixed_dictionaries({"type": st.sampled_from(["image", "tool_use", "Text"]), "text": JSON_TEXT}),
        st.fixed_dictionaries({"type": st.just("text")}, optional={"text": values.filter(
            lambda value: not isinstance(value, str))}),
        values)
    text = st.one_of(JSON_TEXT, st.lists(text_block, max_size=3))
    return st.one_of(text, text, st.lists(st.one_of(text_block, other_block), min_size=1, max_size=3), values)


@st.composite
def messages(draw, values):
    """Other messages and other values, with zero to three inline system messages placed anywhere."""
    def message(roles):
        return st.builds(lambda role, content, extra: {**extra, "role": role, **content}, roles,
                         st.one_of(contents(values).map(lambda value: {"content": value}), st.just({})),
                         st.dictionaries(st.sampled_from(["id", "name"]), values, max_size=1))
    listed = draw(st.lists(st.one_of(message(ROLES), message(ROLES), values), max_size=5))
    for _ in range(draw(st.sampled_from([0, 1, 1, 1, 2, 3]))):
        listed.insert(draw(st.integers(0, len(listed))), draw(message(st.just("system"))))
    return listed


def raw_json(value, style):
    """JSON text as a client could write it: an infinity is written as 1e999, which the reader accepts."""
    item, pair = (", ", ": ") if style["indent"] is not None else (",", ":")
    if isinstance(value, float) and math.isinf(value):
        return "1e999" if value > 0 else "-1e999"
    if isinstance(value, dict):
        names = sorted(value) if style["sort_keys"] else list(value)
        return "{" + item.join(json.dumps(name, ensure_ascii=style["ensure_ascii"]) + pair
                               + raw_json(value[name], style) for name in names) + "}"
    if isinstance(value, list):
        return "[" + item.join(raw_json(element, style) for element in value) + "]"
    return json.dumps(value, ensure_ascii=style["ensure_ascii"])


def bodies(overflowing=False):
    values = json_values(overflowing)
    return st.builds(
        lambda extra, parts: {**extra, **parts}, st.dictionaries(JSON_TEXT, values, max_size=3),
        st.fixed_dictionaries({}, optional={"messages": st.one_of(messages(values), messages(values), values),
                                            "system": st.one_of(contents(values), st.none())}))


def text_blocks(content):
    """The text blocks a value stands for, or None when it is not text."""
    if isinstance(content, str):
        return [{"type": "text", "text": content}]
    if isinstance(content, list) and all(
            isinstance(block, dict) and block.get("type") == "text" and isinstance(block.get("text"), str)
            for block in content):
        return list(content)
    return None


def has_infinity(value):
    if isinstance(value, dict):
        return any(has_infinity(item) for item in value.values())
    if isinstance(value, list):
        return any(has_infinity(item) for item in value)
    return isinstance(value, float) and math.isinf(value)


class OutputUnreadable(AssertionError):
    """The body `mock_compatible_body` gave is one the gateway's reader refuses."""


def check_inline(data, style, pad):
    body = (pad + raw_json(data, style) + pad).encode("utf-8")
    gateway.strict_json(body)  # the generator makes only bodies the reader accepts
    try:
        adapted = broker.mock_compatible_body(body)
    except Failure:
        adapted = None
    if adapted is not None:
        try:
            gateway.strict_json(adapted)
        except ValueError as error:
            raise OutputUnreadable(f"{error}: {adapted[:200]!r}") from None
    listed = data.get("messages")
    inline = [index for index, message in enumerate(listed) if isinstance(message, dict)
              and message.get("role") == "system"] if isinstance(listed, list) else []
    if not inline:
        assert adapted == body
        return
    if len(inline) > 1:
        assert adapted is None, "more than one inline system message must be refused"
        return
    message = listed[inline[0]]
    moved = text_blocks(message["content"]) if "content" in message else None
    if moved is None:
        assert adapted is None, "an inline system message whose content is absent or not text must be refused"
        return
    existing = [] if data.get("system") is None else text_blocks(data["system"])
    if existing is None:
        # The rule names no answer for an existing system that is not text, beyond a body or a Failure.
        return
    others = [item for index, item in enumerate(listed) if index != inline[0]]
    expected = {**data, "system": existing + moved, "messages": others}
    if has_infinity(expected):
        assert adapted is None, "a body that cannot be written back as JSON must be refused"
        return
    assert adapted is not None
    assert json.loads(adapted) == expected


PADS = st.sampled_from(["", "", " ", "\n", "\t "])


PLAIN = {"ensure_ascii": True, "indent": None, "sort_keys": False}


OVERFLOWING = {"messages": [{"role": "system", "content": "s"}], "x": math.inf}


@settings(max_examples=300)
@given(data=bodies(overflowing=True), style=encodings(), pad=PADS)
@example(data=OVERFLOWING, style=PLAIN, pad="")
@example(data={"messages": [{"role": "system", "content": "s"}], "temperature": 0.5, "x": [1.5e300, -0.0]},
         style=PLAIN, pad="")
def test_p_inline_1_moves_one_inline_system_message_and_refuses_the_rest(data, style, pad):
    check_inline(data, style, pad)


@pytest.mark.parametrize("number", [b"1e999", b"-1e999"])
def test_f_inline_overflowing_number_is_refused_and_not_written_back_as_infinity(number):
    """Finding F-5. Read as infinity, the number has no JSON form to be written in."""
    raw = b'{"messages":[{"role":"system","content":"s"}],"x":[{"y":' + number + b'}]}'
    gateway.strict_json(raw)
    with pytest.raises(Failure) as refused:
        broker.mock_compatible_body(raw)
    assert (refused.value.status, refused.value.event) == (400, "unsupported_number")


NESTINGS = {"lists": (b"[", b"]", 400000), "objects": (b'{"a":', b"}", 149000)}


def deep_inline(nesting, depth):
    opening, closing, _ = NESTINGS[nesting]
    return (b'{"messages":[{"role":"system","content":"s"},{"role":"user","content":"u"}],"x":'
            + opening * depth + b"1" + closing * depth + b"}")


@pytest.mark.parametrize("nesting", NESTINGS)
def test_f_inline_body_nested_too_deeply_to_write_back_is_refused(nesting):
    """Just under the reader's limit a body can be read and not written again. Whether a
    Python has such depths depends on its build and on what is nested: every 3.14 build
    measured has them for objects, some for lists, and 3.12 has none. Each is a planned
    refusal."""
    def rewritten(depth):
        try:
            gateway.strict_json(deep_inline(nesting, depth))
        except ValueError:
            return False
        try:
            adapted = broker.mock_compatible_body(deep_inline(nesting, depth))
        except Failure as refused:
            assert (refused.status, refused.event) == (400, "invalid_json")
            return False
        assert json.loads(adapted)["messages"] == [{"role": "user", "content": "u"}]
        return True

    low, high = 10, NESTINGS[nesting][2]
    assert rewritten(low) and not rewritten(high)
    while high - low > 1:
        middle = (low + high) // 2
        low, high = (middle, high) if rewritten(middle) else (low, middle)
    assert not any(rewritten(depth) for depth in range(high, high + 40))


def test_p_inline_1_overflowing_number_without_inline_message_is_relayed_unchanged():
    raw = b'{"messages":[{"role":"user","content":"s"}],"x":1e999}'
    assert broker.mock_compatible_body(raw) is raw
    gateway.strict_json(raw)


@settings(max_examples=500)
@given(data=bodies(), style=encodings(), pad=PADS)
@example(data={"messages": [{"role": "system", "content": [{"type": "text", "text": 1}]}]}, style=PLAIN, pad="")
@example(data={"messages": [{"role": "system", "content": [{"type": "text", "text": None}]}]}, style=PLAIN, pad="")
@example(data={"messages": [{"role": "system", "content": [{"type": "text"}]}]}, style=PLAIN, pad="")
@example(data={"messages": [{"role": "user", "content": "a"},
                            {"role": "system", "content": [{"type": "text", "text": "b"}, {"type": "text", "text": []}]}]},
         style=PLAIN, pad="")
def test_p_inline_1_moves_one_inline_system_message_and_refuses_the_rest_apart_from_overflowing_numbers(
        data, style, pad):
    check_inline(data, style, pad)
