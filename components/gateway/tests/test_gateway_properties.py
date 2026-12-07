"""Property tests for the gateway rules in workflow/verification/properties/rules.md.

Each test models its rule in plain Python and compares the real function with that
model. The one RSA key is made at run time.
"""

import asyncio
import base64
import json
import math
import string
import tempfile
from pathlib import Path
from urllib.parse import parse_qsl
from unittest.mock import patch

import certifi
import httpx
import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from hypothesis import assume, example, given, settings
from hypothesis import strategies as st
from starlette.requests import Request

import bedrock
import gateway
from bedrock import AdapterError
from foundation import FoundationError, public_jwk
from gateway import CLIENT, ISSUER, SCOPE, TARGET, Failure
from lab_fixtures import Client, routes
from lab_invoke import GATEWAY, ProofClient
from test_gateway import dpop_headers, setup_gateway_dpop

KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
KID = public_jwk(KEY.public_key())["kid"]
TOKEN_CHARACTERS = string.ascii_letters + string.digits + "_.-"
B64URL = string.ascii_letters + string.digits + "-_"
ABSENT = object()
HUGE = 10 ** 400
LONG_DIGITS = 5000

huge_integers = st.integers(min_value=2 ** 1000, max_value=2 ** 1500) | st.sampled_from([HUGE, 2 ** 1024])
# Python writes out integers of at most 4300 digits; Hypothesis can draw longer ones.
integers = (st.integers() | huge_integers | huge_integers.map(lambda n: -n)).filter(lambda n: abs(n) < 10 ** 4300)
json_scalars = (st.none() | st.booleans() | integers | st.text(max_size=20)
                | st.floats(allow_nan=False, allow_infinity=False))
json_values = st.recursive(
    json_scalars,
    lambda inner: st.lists(inner, max_size=4) | st.dictionaries(st.text(max_size=8), inner, max_size=4),
    max_leaves=12,
)
numbers = (integers | st.floats(allow_nan=False, allow_infinity=False) | st.booleans()
           | st.sampled_from([0, 1, -0.0, 1.0, 1.0000000000000002, -5e-324, 5e-324, 1e308, -1e308]))
odd_text = st.text(alphabet=st.characters(exclude_categories=()), max_size=12)


def b64(raw):
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def same(left, right):
    """Equal with JSON kinds kept apart: true is not 1, and 1 is not 1.0."""
    if type(left) is not type(right):
        return False
    if isinstance(left, dict):
        return left.keys() == right.keys() and all(same(left[k], right[k]) for k in left)
    if isinstance(left, list):
        return len(left) == len(right) and all(same(a, b) for a, b in zip(left, right))
    return left == right


def is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


# P-CRED-1 ------------------------------------------------------------------------

def scheme_spellings(scheme):
    return st.lists(st.booleans(), min_size=len(scheme), max_size=len(scheme)).map(
        lambda upper: "".join(c.upper() if u else c.lower() for c, u in zip(scheme, upper)))


@st.composite
def authorization_values(draw, scheme):
    kind = draw(st.sampled_from(["valid", "near", "boundary", "any"]))
    if kind == "any":
        return draw(st.text(alphabet=st.characters(max_codepoint=255), max_size=40))
    spelled = draw(scheme_spellings(draw(st.sampled_from([scheme, "Bearer", "DPoP", "Basic"]))))
    spaces = " " * draw(st.sampled_from([0, 0, 1, 1, 2, 3]))
    token = draw(st.text(alphabet=TOKEN_CHARACTERS, min_size=draw(st.sampled_from([0, 1, 1])), max_size=30))
    if kind == "boundary":
        length = draw(st.sampled_from([16 * 1024 - 1, 16 * 1024, 16 * 1024 + 1, 20000]))
        return (spelled + " " + "a" * length)[:length]
    if kind == "near":
        extra = draw(st.sampled_from([",", "\t", "\n", " ", "=", "+", "/", "\u00e9", "\u00a0", ":"]))
        at = draw(st.integers(0, len(spaces) + len(token)))
        rest = spaces + token
        return spelled + rest[:at] + extra + rest[at:]
    return spelled + spaces + token


@st.composite
def credential_requests(draw):
    scheme = draw(st.sampled_from(["Bearer", "DPoP"]))
    names = ["authorization", "cookie", "x-api-key", "dpop", "content-type", "x-other",
             "authorizations", "cookies", "api-key"]
    headers = [("authorization", draw(authorization_values(scheme)))
               for _ in range(draw(st.sampled_from([0, 1, 1, 1, 2, 3])))]
    for _ in range(draw(st.sampled_from([0, 0, 1, 2]))):
        value = draw(st.text(alphabet=st.characters(max_codepoint=255), max_size=12))
        headers.insert(draw(st.integers(0, len(headers))), (draw(st.sampled_from(names)), value))
    pairs = draw(st.lists(st.tuples(
        st.sampled_from(["access_token", "access%5Ftoken", "access_token2", "token", "a", ""]),
        st.sampled_from(["", "=", "=x", "=access_token"])), max_size=draw(st.sampled_from([0, 3]))))
    query = draw(st.sampled_from(["&", ";"])).join(key + value for key, value in pairs)
    return scheme, headers, query


def credential_model(scheme, headers, query):
    values = [value for name, value in headers if name == "authorization"]
    names = {name for name, _ in headers}
    if any(len(value) > 16 * 1024 for value in values):
        return 431
    if (len(values) > 1 or (values and "," in values[0]) or "cookie" in names or "x-api-key" in names
            or "access_token" in [key for key, _ in parse_qsl(query, keep_blank_values=True)]):
        return 400
    if not values:
        return 401
    value = values[0]
    named, rest = value[:len(scheme)], value[len(scheme):]
    token = rest.lstrip(" ")
    if (not named.isascii() or named.lower() != scheme.lower() or token == rest or not token
            or any(c not in TOKEN_CHARACTERS for c in token)):
        return 401
    return token


@settings(max_examples=400)
@given(credential_requests())
@example(("Bearer", [("authorization", "Bearer abc")], ""))
@example(("DPoP", [("authorization", "dpop   a.b-c_d")], "x=1"))
@example(("Bearer", [("authorization", "Bearer abc")], "access%5Ftoken=1"))
@example(("Bearer", [("authorization", "Bearer abc\n")], ""))
@example(("Bearer", [("authorization", "Bearer " + "a" * (16 * 1024 - 7))], ""))
@example(("Bearer", [("authorization", "Bearer " + "a" * (16 * 1024 - 6))], ""))
@example(("Bearer", [("authorization", "Bearer abc=")], ""))
@example(("DPoP", [("authorization", "DPoP abc==")], ""))
@example(("Bearer", [("authorization", "Bearer abc+def")], ""))
@example(("Bearer", [("authorization", "Bearer abc/def")], ""))
@example(("DPoP", [("authorization", "DPoP abc~")], ""))
@example(("Bearer", [("authorization", "Bearer abc def")], ""))
@example(("Bearer", [("authorization", "Bearer ab\u00e9")], ""))
@example(("DPoP", [("authorization", "DPoP ab\u00b2")], ""))
@example(("Bearer", [("authorization", " Bearer abc")], ""))
@example(("Bearer", [("authorization", "Bearer abc ")], ""))
@example(("DPoP", [("authorization", "DPoP abc\n")], ""))
@example(("Bearer", [("authorization", "Bearerx abc")], ""))
@example(("DPoP", [("authorization", "DPoPx abc")], ""))
@example(("DPoP", [("authorization", "BEARER abc")], ""))
@example(("Bearer", [("authorization", "bEaReR abc")], ""))
def test_p_cred_1_access_credential_follows_the_table(case):
    scheme, headers, query = case
    request = Request({"type": "http", "query_string": query.encode("latin-1"),
                       "headers": [(name.encode(), value.encode("latin-1")) for name, value in headers]})
    expected = credential_model(scheme, headers, query)
    try:
        answer = gateway.access_credential(request, scheme)
    except Failure as failure:
        assert failure.status == expected
    else:
        assert type(answer) is str and answer == expected


# P-AT-1 --------------------------------------------------------------------------

class StandInTrust:
    async def key(self, kid):
        return KEY.public_key() if kid == KID else None


def signed(header, claims, tamper=None):
    head = b64(json.dumps(header).encode()) + "." + b64(json.dumps(claims).encode())
    signature = bytearray(KEY.sign(head.encode(), padding.PKCS1v15(), hashes.SHA256()))
    if tamper is not None:
        index, mask = tamper
        signature[index] ^= mask
    return head + "." + b64(bytes(signature))


def nonblank(value):
    return isinstance(value, str) and any(not c.isspace() for c in value)


def whole(value):
    return isinstance(value, int) and not isinstance(value, bool)


def thumbprint_shaped(value):
    if not isinstance(value, str) or len(value) != 43 or any(c not in B64URL for c in value):
        return False
    raw = base64.urlsafe_b64decode(value + "=")
    return len(raw) == 32 and b64(raw) == value


def token_model(header, claims, signature_intact, scheme, now):
    issued, expiry = claims.get("iat", ABSENT), claims.get("exp", ABSENT)
    if scheme == "DPoP":
        binding = claims.get("cnf", ABSENT)
        bound = (isinstance(binding, dict) and list(binding) == ["jkt"]
                 and thumbprint_shaped(binding["jkt"]))
    else:
        bound = "cnf" not in claims
    return (header.get("typ") == "at+jwt" and header.get("kid") == KID and signature_intact
            and isinstance(claims.get("iss"), str) and claims["iss"] == ISSUER
            and isinstance(claims.get("aud"), str) and claims["aud"] == TARGET
            and nonblank(claims.get("sub")) and nonblank(claims.get("jti"))
            and whole(issued) and whole(expiry) and 0 < expiry - issued <= 300
            and issued <= now + 5 and now < expiry and "nbf" not in claims and bound)


def accepted(token, scheme, now):
    with patch.object(gateway.time, "time", return_value=now):
        try:
            claims = asyncio.run(gateway.validate_access_token(token, StandInTrust(), scheme))
        except Failure as failure:
            assert failure.status == 401
            return False
    assert isinstance(claims, dict)
    return True


blank_texts = st.text(alphabet=" \t\n\r\x0b\x0c\x1c\x85\u00a0\u2003\u3000", max_size=4)
time_values = (st.integers(-400, 400) | st.sampled_from([10 ** 20, -(10 ** 20)])
               | st.floats(allow_nan=False, allow_infinity=False) | st.booleans()
               | st.text(alphabet=string.digits, min_size=1, max_size=12) | st.none())
thumbprint_like = (st.binary(min_size=32, max_size=32).map(b64)
                   | st.text(alphabet=B64URL, min_size=41, max_size=45)
                   | st.binary(min_size=32, max_size=32).map(lambda raw: b64(raw)[:42] + "B")
                   | odd_text)
CHANGES = ["typ", "kid", "signature", "iss", "aud", "sub", "jti", "iat", "exp", "lifetime", "clock",
           "clock", "nbf", "cnf", "cnf"]


def changed_value(draw, field, value, now):
    """One generated change to one field; ABSENT removes it."""
    if field == "typ":
        return draw(st.just(ABSENT) | json_values | st.sampled_from(
            ["AT+JWT", "at+JWT", "jwt", "JWT", "application/at+jwt", "at+jwt ", " at+jwt", "at+jwt\x00"]))
    if field == "kid":
        return draw(st.text(min_size=1, max_size=50) | st.just(KID + "A") | st.just(KID[:-1]))
    if field in ("iss", "aud"):
        return draw(st.just(ABSENT) | json_values | st.sampled_from(
            [value + "/", value.upper(), value[:-1], [value], {"value": value}, " " + value]))
    if field in ("sub", "jti"):
        return draw(st.just(ABSENT) | blank_texts | json_values)
    if field in ("iat", "exp"):
        offset = draw(time_values)
        return value + offset if whole(offset) else offset
    if field == "nbf":
        return draw(json_values | time_values)
    kind = draw(st.sampled_from(["absent", "any", "jkt", "extra", "bare"]))
    if kind == "absent":
        return ABSENT
    if kind == "any":
        return draw(json_values)
    if kind == "bare":
        return draw(thumbprint_like)
    binding = {"jkt": draw(thumbprint_like)}
    if kind == "extra":
        binding[draw(st.text(max_size=8).filter(lambda name: name != "jkt"))] = draw(json_values)
    return binding


@settings(max_examples=300)
@given(st.data())
def test_p_at_1_a_valid_token_changed_in_one_way_is_refused(data):
    draw = data.draw
    scheme = draw(st.sampled_from(["DPoP", "Bearer"]))
    now = draw(st.integers(1_600_000_000, 2_000_000_000)) + draw(st.floats(0, 0.999))
    lifetime = draw(st.integers(1, 300))
    issued = int(now) - draw(st.sampled_from([-5, -1]) | st.integers(-5, lifetime - 1))
    header = {"alg": "RS256", "kid": KID, "typ": "at+jwt"}
    claims = {"iss": ISSUER, "aud": TARGET, "sub": draw(st.text(min_size=1).filter(nonblank)),
              "jti": draw(st.text(min_size=1).filter(nonblank)), "iat": issued,
              "exp": issued + lifetime, "client_id": CLIENT, "scope": SCOPE}
    if scheme == "DPoP":
        claims["cnf"] = {"jkt": b64(draw(st.binary(min_size=32, max_size=32)))}
    assert token_model(header, claims, True, scheme, now)
    assert accepted(signed(header, claims), scheme, now)

    field = draw(st.sampled_from(CHANGES))
    tamper = None
    if field == "signature":
        tamper = (draw(st.integers(0, 255)), draw(st.integers(1, 255)))
    elif field == "clock":
        edge = issued - 5 if draw(st.booleans()) else claims["exp"]
        now = edge + draw(st.sampled_from([-0.001, 0, 0.001]) | st.sampled_from([-1, 1]) | st.floats(-1e6, 1e6))
    elif field == "lifetime":
        length = draw(st.sampled_from([-1, 0, 1, 299, 300, 301]) | st.integers(-400, 400))
        if draw(st.booleans()):
            claims["exp"] = issued + length
        else:
            claims["iat"] = claims["exp"] - length
    else:
        target = header if field in ("typ", "kid") else claims
        value = changed_value(draw, field, target.get(field), now)
        if value is ABSENT:
            target.pop(field, None)
        else:
            target[field] = value
    expected = token_model(header, claims, tamper is None, scheme, now)
    assert accepted(signed(header, claims, tamper), scheme, now) == expected


T0 = 1_800_000_000


def near_misses(value):
    return [value.upper(), value.title(), " " + value, value + " ", value + "\n", value + "x"]


LIMIT_CASES = [
    ("lifetime of 0, issued ahead", "DPoP", {}, {"iat": T0 + 1, "exp": T0 + 1}, T0),
    ("lifetime of 300", "DPoP", {}, {"iat": T0, "exp": T0 + 300}, T0),
    ("lifetime of 301", "DPoP", {}, {"iat": T0, "exp": T0 + 301}, T0),
    ("issued 5 seconds ahead", "DPoP", {}, {"iat": T0 + 5, "exp": T0 + 100}, T0),
    ("issued 6 seconds ahead", "DPoP", {}, {"iat": T0 + 6, "exp": T0 + 100}, T0),
    ("now is the expiry", "DPoP", {}, {"iat": T0, "exp": T0 + 60}, T0 + 60),
    ("now is just before the expiry", "DPoP", {}, {"iat": T0, "exp": T0 + 60}, T0 + 59.999),
    ("binding with an extra field", "DPoP", {}, {"cnf": {"jkt": b64(bytes(32)), "kid": "x"}}, T0),
    ("binding with a non-canonical thumbprint", "DPoP", {}, {"cnf": {"jkt": b64(bytes(32))[:-1] + "B"}}, T0),
    ("binding null under DPoP", "DPoP", {}, {"cnf": None}, T0),
    ("binding null under Bearer", "Bearer", {}, {"cnf": None}, T0),
    ("binding empty under Bearer", "Bearer", {}, {"cnf": {}}, T0),
    ("binding false under Bearer", "Bearer", {}, {"cnf": False}, T0),
    ("blank subject", "DPoP", {}, {"sub": "\u3000"}, T0),
    ("audience in a list", "DPoP", {}, {"aud": [TARGET]}, T0),
    ("issued as a float", "DPoP", {}, {"iat": float(T0)}, T0),
    ("expiry as a float", "DPoP", {}, {"exp": float(T0 + 60)}, T0),
    ("both times as floats", "Bearer", {}, {"iat": float(T0), "exp": float(T0 + 60)}, T0),
    ("issued as true", "DPoP", {}, {"iat": True}, T0),
    ("expiry as true", "DPoP", {}, {"exp": True}, T0),
    ("issued as text", "DPoP", {}, {"iat": str(T0)}, T0),
    ("expiry as text", "Bearer", {}, {"exp": str(T0 + 60)}, T0),
] + [(f"{name} {value!r}", "DPoP", {name: value} if name == "typ" else {}, {} if name == "typ" else {name: value}, T0)
     for name, pinned in (("iss", ISSUER), ("aud", TARGET), ("typ", "at+jwt"))
     for value in near_misses(pinned)]


@pytest.mark.parametrize(("scheme", "header_change", "change", "now"), [case[1:] for case in LIMIT_CASES],
                         ids=[case[0] for case in LIMIT_CASES])
def test_p_at_1_limits_follow_the_rule(scheme, header_change, change, now):
    header = {"alg": "RS256", "kid": KID, "typ": "at+jwt", **header_change}
    claims = {"iss": ISSUER, "aud": TARGET, "sub": "synthetic", "jti": "synthetic-jti",
              "iat": T0, "exp": T0 + 60}
    if scheme == "DPoP":
        claims["cnf"] = {"jkt": b64(bytes(32))}
    claims.update(change)
    assert accepted(signed(header, claims), scheme, now) == token_model(header, claims, True, scheme, now)


def test_p_at_1_a_token_without_a_binding_is_refused_under_dpop_and_one_with_a_binding_under_bearer():
    now = 1_800_000_000
    claims = {"iss": ISSUER, "aud": TARGET, "sub": "synthetic", "jti": "synthetic-jti",
              "iat": now, "exp": now + 60}
    header = {"alg": "RS256", "kid": KID, "typ": "at+jwt"}
    bound = {**claims, "cnf": {"jkt": b64(bytes(32))}}
    assert accepted(signed(header, claims), "Bearer", now)
    assert accepted(signed(header, bound), "DPoP", now)
    assert not accepted(signed(header, claims), "DPoP", now)
    assert not accepted(signed(header, bound), "Bearer", now)


# P-POLICY-1 ----------------------------------------------------------------------

scope_like = st.sampled_from([SCOPE, SCOPE + " other", "other " + SCOPE, SCOPE.upper(), " " + SCOPE,
                              SCOPE + " ", [SCOPE], {SCOPE: True}, "", "other"]) | json_values
client_like = st.sampled_from([CLIENT, CLIENT.upper(), CLIENT + " ", [CLIENT], ""]) | json_values


@settings(max_examples=300)
@given(st.sampled_from([ABSENT, CLIENT, CLIENT]) | client_like,
       st.sampled_from([ABSENT, "asked", "asked"]) | scope_like,
       st.sampled_from([SCOPE]) | st.text(min_size=1, max_size=20),
       st.sampled_from(["DPoP", "Bearer"]),
       st.dictionaries(st.text(max_size=8), json_values, max_size=3))
def test_p_policy_1_enforce_policy_accepts_only_the_lab_client_and_the_exact_scope(
        client, scope, asked, scheme, others):
    claims = {key: value for key, value in others.items() if key not in ("client_id", "scope")}
    if client is not ABSENT:
        claims["client_id"] = client
    if scope == "asked":
        scope = asked
    if scope is not ABSENT:
        claims["scope"] = scope
    check_policy(claims, scheme, asked)


def check_policy(claims, scheme, asked):
    expected = (isinstance(claims.get("client_id"), str) and claims["client_id"] == CLIENT
                and isinstance(claims.get("scope"), str) and claims["scope"] == asked)
    try:
        answer = gateway.enforce_policy(claims, scheme, asked)
    except Failure as failure:
        assert failure.status == 403 and not expected
    else:
        assert answer is None and expected


@pytest.mark.parametrize("claims", [{"client_id": value, "scope": SCOPE} for value in near_misses(CLIENT)]
                         + [{"client_id": CLIENT, "scope": value} for value in near_misses(SCOPE)]
                         + [{"client_id": CLIENT, "scope": SCOPE}])
def test_p_policy_1_near_misses_of_the_pinned_values_are_refused(claims):
    check_policy(claims, "DPoP", SCOPE)


# P-ROUTES-1 ----------------------------------------------------------------------

@st.composite
def valid_looking_routes(draw):
    allowed = draw(st.lists(st.sampled_from(["stop_sequences", "temperature", "top_p"]), unique=True))
    allowed.insert(draw(st.integers(0, len(allowed))), "max_tokens")
    route = {
        "region": draw(st.sampled_from(["us-east-1", "eu-west-2", "ap-southeast-1"])
                       | st.from_regex(r"[a-z]{2}(-[a-z]+)+-[0-9]+", fullmatch=True)),
        "model_id": draw(st.sampled_from(["synthetic.claude", "us.synthetic.model-v1:0"])
                         | st.text(min_size=1, max_size=30)),
        "resource_arns": draw(st.lists(st.text(max_size=20).map(lambda s: "arn:aws:" + s), min_size=1,
                                       max_size=3)),
        "capabilities": draw(st.permutations(sorted(bedrock.REQUIRED_CAPABILITIES))),
        "max_output_tokens": draw(st.integers(1, 128)),
        "allowed_parameters": allowed,
        "route_version": draw(st.from_regex(r"[A-Za-z0-9_.-]{1,64}", fullmatch=True)),
    }
    if draw(st.booleans()):
        route["additional_model_request_fields"] = {"thinking": {"type": "disabled"}}
    return {draw(st.from_regex(r"[A-Za-z0-9_.-]{1,128}", fullmatch=True)): route}


@st.composite
def route_documents(draw):
    kind = draw(st.sampled_from(["valid", "field", "drop", "extra", "two", "any"]))
    if kind == "any":
        return draw(json_values)
    document = draw(valid_looking_routes())
    route = next(iter(document.values()))
    if kind == "field":
        name = draw(st.sampled_from(sorted(route) + ["additional_model_request_fields"]))
        route[name] = draw(json_values | st.sampled_from(
            [0, 129, True, 1.0, ["*"], ["arn:aws:*"], [], {"thinking": {"type": "enabled"}},
             sorted(bedrock.REQUIRED_CAPABILITIES) + ["converse"], ["max_tokens", "max_tokens"]]))
    elif kind == "drop":
        route.pop(draw(st.sampled_from(sorted(route))))
    elif kind == "extra":
        route[draw(st.text(max_size=10))] = draw(json_values)
    elif kind == "two":
        document[draw(st.text(max_size=10))] = draw(json_values)
    return document


@settings(max_examples=300)
@given(route_documents())
@example(routes())
def test_p_routes_1_validate_routes_gives_back_what_went_in_or_refuses(document):
    before = json.loads(json.dumps(document))
    try:
        answer = bedrock.validate_routes(document)
    except ValueError:
        return
    assert same(answer, before)


DEEP = 1_000_000


def deep_nesting(depth):
    return st.sampled_from([b"[" * depth + b"]" * depth, b'{"a": ' * depth + b"1" + b"}" * depth,
                            b'{"r": ' + b"[" * depth])


route_files = (st.binary(max_size=60)
               | route_documents().map(lambda document: json.dumps(document).encode())
               | valid_looking_routes().map(lambda document: json.dumps(document).encode())
               | st.sampled_from([b"", b"{}", b"\xef\xbb\xbf{}", b'{"a": 1, "a": 2}', b"NaN", b"[]",
                                  b'{"a": 1' + b"0" * LONG_DIGITS + b"}"]))


def check_routes_file(content):
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "routes.json"
        path.write_bytes(content)
        try:
            answer = bedrock.load_routes(path)
        except (ValueError, FoundationError):
            return
    assert same(answer, json.loads(content))


@pytest.mark.xfail(strict=True, raises=RecursionError,
                   reason="finding: a deeply nested routes file raises RecursionError")
@settings(max_examples=200)
@given(route_files | st.integers(1, DEEP).flatmap(deep_nesting))
@example(b"[" * DEEP + b"]" * DEEP)
def test_p_routes_2_load_routes_gives_routes_or_refuses(content):
    check_routes_file(content)


@settings(max_examples=200)
@given(route_files | st.integers(1, 500).flatmap(deep_nesting))
@example(json.dumps(routes()).encode())
def test_p_routes_2_load_routes_gives_routes_or_refuses_apart_from_deep_nesting(content):
    check_routes_file(content)


@pytest.mark.xfail(strict=True, raises=RecursionError,
                   reason="finding: a deeply nested routes file raises RecursionError")
@pytest.mark.parametrize("content", [b"[" * DEEP + b"]" * DEEP, b'{"r": ' * DEEP + b"1" + b"}" * DEEP],
                         ids=["array", "object"])
def test_f_deep_routes_file_is_refused_with_value_error_or_foundation_error(content):
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "routes.json"
        path.write_bytes(content)
        with pytest.raises((ValueError, FoundationError)):
            bedrock.load_routes(path)


# P-PREPARE-1 and P-PREPARE-2 -----------------------------------------------------

def message_text():
    return st.text(min_size=1, max_size=20) | st.lists(
        st.fixed_dictionaries({"type": st.just("text"), "text": st.text(min_size=1, max_size=10)}),
        min_size=1, max_size=3)


overflowing = st.sampled_from([math.inf, -math.inf])


def json_text(value):
    """JSON text in which an infinite float is written as 1e999, which the reader takes as infinity."""
    if isinstance(value, float) and math.isinf(value):
        return "1e999" if value > 0 else "-1e999"
    if isinstance(value, dict):
        return "{" + ", ".join(json.dumps(key) + ": " + json_text(item) for key, item in value.items()) + "}"
    if isinstance(value, list):
        return "[" + ", ".join(json_text(item) for item in value) + "]"
    return json.dumps(value)


VALID = {
    "messages": st.lists(st.fixed_dictionaries({"role": st.sampled_from(["user", "assistant"] * 4 + ["system", "User"])
                                                         | json_values,
                                                "content": message_text()}), min_size=1, max_size=3),
    "system": message_text(),
    "stream": st.booleans(),
    "max_tokens": st.integers(1, 128) | st.sampled_from([0, 129]) | overflowing,
    "temperature": st.floats(0, 1) | st.sampled_from([0, 1, -0.0, 1.0000000000000002, 1.5]) | overflowing,
    "top_p": st.floats(0, 1) | st.sampled_from([0, 1, -5e-324]) | overflowing,
    "stop_sequences": st.lists(st.text(min_size=1, max_size=8) | st.sampled_from(["", "s" * 256, "s" * 257]),
                               max_size=5) | st.lists(st.text(min_size=1, max_size=3), min_size=4, max_size=5),
    "metadata": st.just({}) | st.fixed_dictionaries({"user_id": st.text(max_size=10)}),
    "tools": st.just([]),
    "thinking": st.just({"type": "disabled"}),
    "context_management": st.just({"edits": []}),
    "output_config": st.just({}),
}
REQUIRED_FIELDS = ("messages", "max_tokens")
FIELD_NAMES = sorted(VALID) + ["model", "unknown_field"]
SAMPLING = ("temperature", "top_p")


@st.composite
def request_cases(draw, huge_sampling=True):
    document = draw(st.just(routes()) | valid_looking_routes())
    alias = next(iter(document))
    if draw(st.sampled_from(["near"] * 9 + ["any"])) == "any":
        return document, draw(st.dictionaries(st.text(max_size=10), json_values | overflowing, max_size=5))
    limit = document[alias]["max_output_tokens"]
    body = {"model": draw(st.sampled_from([alias] * 4 + [ABSENT]))}
    if body["model"] is ABSENT:
        body["model"] = draw(st.text(max_size=5))
    for name, strategy in VALID.items():
        if name in REQUIRED_FIELDS or (name not in SAMPLING and draw(st.booleans())):
            body[name] = draw(strategy)
    for name in draw(st.sampled_from([(), SAMPLING[:1], SAMPLING[1:], SAMPLING])):
        body[name] = draw(VALID[name])
    if draw(st.booleans()):
        body["max_tokens"] = draw(st.sampled_from([limit, limit + 1]))
    changes = draw(st.sampled_from([0, 0, 1, 2]))
    for name in draw(st.lists(st.sampled_from(FIELD_NAMES + list(SAMPLING) * 3),
                              min_size=changes, max_size=changes)):
        value = draw(overflowing | numbers | json_values | st.just(ABSENT))
        if not huge_sampling and name in SAMPLING:
            assume(not (whole(value) and abs(value) > 1e300))
        if value is ABSENT:
            body.pop(name, None)
        else:
            body[name] = value
    return document, body


def asking(**fields):
    return {"model": "lab-claude-text", "max_tokens": 16,
            "messages": [{"role": "user", "content": "prompt"}], **fields}


def check_prepare_answer(document, body):
    text = json_text(body).encode()
    gateway.strict_json(text)
    try:
        answer = bedrock.prepare(text, document)
    except AdapterError as error:
        assert error.status == 400
        return None
    return answer


@pytest.mark.xfail(strict=True, raises=OverflowError,
                   reason="finding: a huge integer temperature or top_p raises OverflowError")
@settings(max_examples=400)
@given(request_cases())
@example((routes(), {"model": "lab-claude-text", "max_tokens": 1, "top_p": 2 ** 1024 - 2 ** 970,
                     "messages": [{"role": "user", "content": "0"}]}))
def test_p_prepare_1_prepare_gives_a_request_or_refuses_with_400(case):
    check_prepare_answer(*case)


@settings(max_examples=300)
@given(request_cases(huge_sampling=False))
@example((routes(), {"model": "lab-claude-text", "max_tokens": 1, "top_p": 2 ** 1024 - 2 ** 971,
                     "messages": [{"role": "user", "content": "0"}]}))
@example((routes(), {"model": [], "max_tokens": 1, "messages": [{"role": "user", "content": "0"}]}))
@example((routes(), {"model": ["lab-claude-text"], "max_tokens": 1, "messages": [{"role": "user", "content": "0"}]}))
@example((routes(), {"model": {}, "max_tokens": 1, "messages": [{"role": "user", "content": "0"}]}))
@example((routes(), {"model": None, "max_tokens": 1, "messages": [{"role": "user", "content": "0"}]}))
@example((routes(), {"model": 1, "max_tokens": 1, "messages": [{"role": "user", "content": "0"}]}))
@example((routes(), {"model": True, "max_tokens": 1, "messages": [{"role": "user", "content": "0"}]}))
@example((routes(), asking(temperature=math.inf)))
@example((routes(), asking(temperature=-math.inf)))
@example((routes(), asking(top_p=math.inf)))
@example((routes(), asking(top_p=-math.inf)))
@example((routes(), asking(max_tokens=math.inf)))
@example((routes(), asking(max_tokens=-math.inf)))
@example((routes(), asking(unknown_field=math.inf)))
@example((routes(), asking(unknown_field=-math.inf)))
def test_p_prepare_1_prepare_gives_a_request_or_refuses_with_400_apart_from_huge_sampling_values(case):
    check_prepare_answer(*case)


@pytest.mark.xfail(strict=True, raises=OverflowError,
                   reason="finding: a huge integer temperature or top_p raises OverflowError")
@pytest.mark.parametrize("field", SAMPLING)
@pytest.mark.parametrize("value", ["1" + "0" * 400, "-1" + "0" * 400], ids=["positive", "negative"])
def test_f_huge_sampling_value_is_refused_with_400_by_prepare(field, value):
    body = ('{"model": "lab-claude-text", "max_tokens": 32, "messages": [{"role": "user", '
            '"content": "prompt"}], "' + field + '": ' + value + "}")
    with pytest.raises(AdapterError) as error:
        bedrock.prepare(body.encode(), routes())
    assert error.value.status == 400


def huge_sampling_reply(lab, directory, value):
    setup_gateway_dpop(lab, directory)
    app = gateway.create_app(
        certifi.where(), "", dpop_nonce_key=directory / "nonce.key", dpop_replay_dir=directory,
        trust_transport=httpx.MockTransport(lab.trust), bedrock_routes=routes(),
        bedrock_client_factory=lambda _: Client(),
    )
    signer = ProofClient()
    token = lab.token(cnf={"jkt": signer.jkt})
    body = ('{"model": "lab-claude-text", "max_tokens": 32, "messages": [{"role": "user", '
            '"content": "prompt"}], "temperature": ' + value + "}")
    replies = []

    async def check():
        async with app.router.lifespan_context(app):
            transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
            async with httpx.AsyncClient(transport=transport, base_url="https://127.0.0.1:8082") as client:
                headers = {**dpop_headers(token, signer.sign(GATEWAY, token)),
                           "content-type": "application/json"}
                signer.remember_nonce(GATEWAY, await client.post("/v1/messages", content=body,
                                                                  headers=headers))
                headers["dpop"] = signer.sign(GATEWAY, token)
                replies.append(await client.post("/v1/messages", content=body, headers=headers))
    asyncio.run(check())
    return replies[0]


def test_p_prepare_1_gateway_answers_400_for_an_out_of_range_temperature(lab, tmp_path):
    assert huge_sampling_reply(lab, tmp_path, "2").status_code == 400


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="finding: a huge integer temperature makes the gateway answer 500, not 400")
@pytest.mark.parametrize("value", ["1" + "0" * 400, "-1" + "0" * 400], ids=["positive", "negative"])
def test_f_huge_sampling_value_is_refused_with_400_by_the_gateway(lab, tmp_path, value):
    reply = huge_sampling_reply(lab, tmp_path, value)
    assert reply.status_code == 400, (
        f"the gateway answered {reply.status_code} {dict(reply.headers)} {reply.text!r}")


def caller_texts(content):
    return [content] if isinstance(content, str) else [block["text"] for block in content]


CONVERSE_NAMES = {"max_tokens": "maxTokens", "temperature": "temperature", "top_p": "topP",
                  "stop_sequences": "stopSequences"}


def limited(limit):
    document = routes()
    document["lab-claude-text"]["max_output_tokens"] = limit
    return document


@settings(max_examples=500)
@given(request_cases(huge_sampling=False))
@example((routes(), asking(stop_sequences=[""])))
@example((routes(), asking(stop_sequences=["s" * 257])))
@example((routes(), asking(stop_sequences=["a", "b", "c", "d", "e"])))
@example((routes(), asking(temperature=0.5, top_p=0.5)))
@example((routes(), asking(temperature=1.5)))
@example((routes(), asking(top_p=-0.5)))
@example((limited(15), asking()))
@example((routes(), asking(messages=[{"role": "system", "content": "prompt"}])))
@example((routes(), asking(messages=[{"role": 1, "content": "prompt"}])))
def test_p_prepare_2_an_accepted_request_stays_within_its_route(case):
    document, body = case
    answer = check_prepare_answer(document, body)
    if answer is None:
        return
    alias, args, streamed = answer
    route = document[body["model"]]
    config = args["inferenceConfig"]
    assert alias == body["model"] and streamed is body.get("stream", False)
    assert args["modelId"] == route["model_id"]
    assert whole(config["maxTokens"]) and 1 <= config["maxTokens"] <= route["max_output_tokens"]
    assert not ("temperature" in config and "topP" in config)
    for name in ("temperature", "topP"):
        if name in config:
            assert is_number(config[name]) and 0 <= config[name] <= 1
    stops = config.get("stopSequences", [])
    assert len(stops) <= 4 and all(isinstance(s, str) and 1 <= len(s) <= 256 for s in stops)
    assert [message["role"] for message in args["messages"]] == [m["role"] for m in body["messages"]]
    assert all(message["role"] in ("user", "assistant") for message in args["messages"])
    assert ([[block["text"] for block in message["content"]] for message in args["messages"]]
            == [caller_texts(m["content"]) for m in body["messages"]])
    assert all(list(block) == ["text"] for m in args["messages"] for block in m["content"])
    assert all(list(m) == ["role", "content"] for m in args["messages"])
    for field, name in CONVERSE_NAMES.items():
        if name in config:
            assert field in body and field in route["allowed_parameters"]
            assert same(config[name], body[field])
    assert set(config) <= set(CONVERSE_NAMES.values())
    allowed = {"modelId", "messages", "inferenceConfig"}
    if "system" in body:
        allowed.add("system")
        assert [block["text"] for block in args["system"]] == caller_texts(body["system"])
    if "additional_model_request_fields" in route:
        allowed.add("additionalModelRequestFields")
        assert args["additionalModelRequestFields"] == route["additional_model_request_fields"]
    if body.get("stop_sequences"):
        allowed.add("additionalModelResponseFieldPaths")
    assert set(args) <= allowed


# P-STREAM-1 ----------------------------------------------------------------------

STOPS = ["end_turn", "max_tokens", "stop_sequence"]
LARGE_COUNTS = [10 ** 4299, 10 ** 4000, 2 ** 10000]
usage_values = st.fixed_dictionaries({"inputTokens": st.integers(0, 10 ** 6),
                                      "outputTokens": st.integers(0, 10 ** 6)})


usage_numbers = numbers | json_values | st.sampled_from(LARGE_COUNTS)


@st.composite
def stream_event(draw):
    kind = draw(st.sampled_from(["messageStart", "contentBlockStart", "contentBlockDelta",
                                 "contentBlockStop", "messageStop", "metadata", "throttlingException",
                                 "validationException", "modelStreamErrorException", "Exception",
                                 "other", "shape"]))
    index = draw(st.integers(0, 2) | integers | json_values)
    near = {
        "messageStart": st.fixed_dictionaries({"role": st.just("assistant") | json_values}),
        "contentBlockStart": st.fixed_dictionaries({"start": st.just({}) | json_values,
                                                    "contentBlockIndex": st.just(index)}),
        "contentBlockDelta": st.fixed_dictionaries({"contentBlockIndex": st.just(index),
                                                    "delta": st.fixed_dictionaries({"text": odd_text})
                                                    | json_values}),
        "contentBlockStop": st.fixed_dictionaries({"contentBlockIndex": st.just(index)}),
        "messageStop": st.fixed_dictionaries(
            {"stopReason": st.sampled_from(STOPS) | json_values},
            optional={"additionalModelResponseFields": st.fixed_dictionaries(
                {"stop_sequence": st.text(max_size=3) | json_values}) | json_values}),
        "metadata": st.fixed_dictionaries({"usage": usage_values | st.fixed_dictionaries(
            {"inputTokens": usage_numbers, "outputTokens": usage_numbers})
            | json_values}),
    }
    if kind == "shape":
        return draw(json_values)
    if kind == "other":
        return {draw(st.text(max_size=10)): draw(json_values)}
    if kind not in near:
        return {kind: draw(json_values)}
    return {kind: draw(near[kind] | json_values)}


@st.composite
def well_formed_streams(draw):
    events = [{"messageStart": {"role": "assistant"}}]
    pieces = []
    for index in range(draw(st.integers(1, 4))):
        explicit = draw(st.booleans())
        deltas = draw(st.lists(odd_text, min_size=0 if explicit else 1, max_size=5))
        if explicit:
            events.append({"contentBlockStart": {"start": {}, "contentBlockIndex": index}})
        events += [{"contentBlockDelta": {"contentBlockIndex": index, "delta": {"text": text}}}
                   for text in deltas]
        events.append({"contentBlockStop": {"contentBlockIndex": index}})
        pieces += deltas
    stop = {"stopReason": draw(st.sampled_from(STOPS))}
    if draw(st.booleans()):
        stop["additionalModelResponseFields"] = {"stop_sequence": draw(st.text(max_size=3))}
    events.append({"messageStop": stop})
    events.append({"metadata": {"usage": draw(usage_values)}})
    return events, pieces


@st.composite
def cut_short_streams(draw):
    """A well-formed sequence that ends before its usage event, or before its stop event too."""
    events, _ = draw(well_formed_streams())
    return events[:draw(st.sampled_from([len(events) - 1, len(events) - 2]) | st.integers(0, len(events) - 1))]


@st.composite
def changed_streams(draw):
    """A well-formed sequence with one event replaced, removed, repeated, or its usage changed."""
    events, _ = draw(well_formed_streams())
    at = draw(st.integers(0, len(events) - 1))
    change = draw(st.sampled_from(["replace", "remove", "repeat", "usage"]))
    if change == "replace":
        events[at] = draw(stream_event())
    elif change == "remove":
        del events[at]
    elif change == "repeat":
        events.insert(at, events[at])
    else:
        events[-1] = {"metadata": {"usage": {"inputTokens": draw(usage_numbers),
                                             "outputTokens": draw(usage_numbers)}}}
    return events


any_events = st.lists(stream_event(), max_size=8) | changed_streams() | cut_short_streams()


def parse_events(chunks):
    parsed = []
    for chunk in chunks:
        assert type(chunk) is bytes and chunk.startswith(b"event: ") and chunk.endswith(b"\n\n")
        name, data = chunk[:-2].split(b"\n")
        assert data.startswith(b"data: ")
        name = name.removeprefix(b"event: ").decode("ascii")
        fields = json.loads(data.removeprefix(b"data: "))
        assert fields["type"] == name
        parsed.append(fields)
    return parsed


def run_stream(events, requested):
    try:
        return parse_events(list(bedrock.stream_events(events, "alias", "msg_id", requested)))
    except AdapterError as error:
        assert error.status in (502, 429)
        if error.status == 429:
            assert any(isinstance(e, dict) and "throttlingException" in e for e in events)
        return None


def check_any_events(events, requested):
    parsed = run_stream(events, requested)
    if events and isinstance(events[0], dict) and list(events[0]) == ["throttlingException"]:
        assert parsed is None
    if parsed is not None:
        assert [e["type"] for e in parsed].count("message_start") == 1
        assert parsed[-1]["type"] == "message_stop"


requested_stops = st.lists(st.text(min_size=1, max_size=3), max_size=3)


UNHASHABLE_STOP = [{"messageStart": {"role": "assistant"}},
                   {"contentBlockDelta": {"contentBlockIndex": 0, "delta": {"text": ""}}},
                   {"contentBlockStop": {"contentBlockIndex": 0}},
                   {"messageStop": {"stopReason": []}}]


def unhashable_stop_reason(events):
    return any(isinstance(event, dict) and isinstance(event.get("messageStop"), dict)
               and isinstance(event["messageStop"].get("stopReason"), (list, dict)) for event in events)


@pytest.mark.xfail(strict=True, raises=TypeError,
                   reason="finding: a list or object as stopReason raises TypeError")
@settings(max_examples=400)
@given(any_events, requested_stops)
@example(UNHASHABLE_STOP, [])
def test_p_stream_1_any_events_give_events_or_refuse_with_502_or_429(events, requested):
    check_any_events(events, requested)


@settings(max_examples=400)
@given(any_events, requested_stops)
@example([{"throttlingException": {}}], [])
@example([{"throttlingException": "not an object"}], [])
@example([{"messageStart": "assistant"}], [])
@example([0], [])
@example(["x"], [])
@example([["messageStart"]], [])
def test_p_stream_1_any_events_give_events_or_refuse_with_502_or_429_apart_from_unhashable_stop_reasons(
        events, requested):
    assume(not unhashable_stop_reason(events))
    check_any_events(events, requested)


@pytest.mark.xfail(strict=True, raises=TypeError,
                   reason="finding: a list or object as stopReason raises TypeError")
@pytest.mark.parametrize("reason", [[], {}], ids=["list", "object"])
def test_f_unhashable_stop_reason_is_refused_with_502_by_stream_events(reason):
    events = UNHASHABLE_STOP[:-1] + [{"messageStop": {"stopReason": reason}}]
    with pytest.raises(AdapterError) as error:
        list(bedrock.stream_events(events, "alias", "msg_id"))
    assert error.value.status == 502


@settings(max_examples=200)
@given(cut_short_streams(), requested_stops)
def test_p_stream_1_a_sequence_cut_short_is_refused_with_502(events, requested):
    with pytest.raises(AdapterError) as error:
        list(bedrock.stream_events(events, "alias", "msg_id", requested))
    assert error.value.status == 502


@settings(max_examples=300)
@given(well_formed_streams(), requested_stops)
def test_p_stream_1_well_formed_events_keep_the_text_in_order(stream, requested):
    events, pieces = stream
    parsed = run_stream(events, requested)
    assert parsed is not None
    types = [e["type"] for e in parsed]
    assert types.count("message_start") == 1 and types[0] == "message_start"
    assert types[-1] == "message_stop" and types.count("message_stop") == 1
    out = [e["delta"]["text"] for e in parsed if e["type"] == "content_block_delta"]
    assert out == pieces and "".join(out) == "".join(pieces)


# P-JSON-2, the strict_json part --------------------------------------------------

KEYS = st.sampled_from(["a", "b", "\u00e9", "\u0000", "\ud800"])
CONSTANTS = st.sampled_from(["NaN", "Infinity", "-Infinity"])
tree = st.recursive(
    st.tuples(st.just("leaf"), json_scalars) | st.tuples(st.just("raw"), CONSTANTS),
    lambda inner: st.tuples(st.just("list"), st.lists(inner, max_size=3))
    | st.tuples(st.just("object"), st.lists(st.tuples(KEYS, inner), max_size=3)),
    max_leaves=10,
)


def written(node):
    kind, value = node
    if kind == "leaf":
        return json.dumps(value)
    if kind == "raw":
        return value
    if kind == "list":
        return "[" + ", ".join(written(item) for item in value) + "]"
    return "{" + ", ".join(json.dumps(key) + ": " + written(item) for key, item in value) + "}"


def meaning(node):
    """The value a reader must give, and whether a strict reader must refuse it."""
    kind, value = node
    if kind == "leaf":
        return value, False
    if kind == "raw":
        return None, True
    if kind == "list":
        items = [meaning(item) for item in value]
        return [v for v, _ in items], any(bad for _, bad in items)
    pairs = [(key, meaning(item)) for key, item in value]
    keys = [key for key, _ in pairs]
    return ({key: v for key, (v, _) in pairs},
            len(set(keys)) != len(keys) or any(bad for _, (_, bad) in pairs))


@settings(max_examples=400)
@given(tree, st.sampled_from(["", " ", "\n"]))
def test_p_json_2_strict_json_refuses_repeated_fields_and_constants(node, padding_text):
    expected, refused = meaning(node)
    body = (padding_text + written(node) + padding_text).encode("utf-8", "surrogatepass")
    try:
        answer = gateway.strict_json(body)
    except (ValueError, FoundationError, RecursionError):
        return
    assert not refused and isinstance(answer, dict) and same(answer, expected)


@settings(max_examples=300)
@given(st.binary(max_size=40) | st.sampled_from([b"[" * 100_000, b'{"a": ' * 100_000, b"\xef\xbb\xbf{}",
                                                 b'{"a": 1' + b"0" * LONG_DIGITS + b"}"]))
def test_p_json_2_strict_json_gives_an_object_or_one_of_its_errors_for_any_bytes(body):
    try:
        answer = gateway.strict_json(body)
    except (ValueError, FoundationError, RecursionError):
        return
    assert isinstance(answer, dict)
