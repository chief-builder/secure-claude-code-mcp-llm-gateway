"""Property tests for the rules in workflow/verification/properties/rules.md.

Each test models its rule in plain Python and compares the real function with that
model. Keys and nonce secrets are made at run time.
"""

import base64
import hashlib
import json
import secrets
import string
import tempfile
from contextlib import closing
from functools import cache
from pathlib import Path
from unittest.mock import patch

import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
from hypothesis import example, given, settings
from hypothesis import strategies as st

import dpop
import exchange
import foundation
import gateway
import oidc
from dpop import InvalidProof, NonceRequired, Proof, Verifier
from foundation import FoundationError

ALPHABET = string.ascii_uppercase + string.ascii_lowercase + string.digits + "-_"
ENDPOINT = "https://127.0.0.1:8081/token"
NOW = 1_800_000_000
NONCE_KEY = secrets.token_bytes(32)

json_scalars = (st.none() | st.booleans() | st.integers() | st.text(max_size=20)
                | st.floats(allow_nan=False, allow_infinity=False))
json_values = st.recursive(
    json_scalars,
    lambda inner: st.lists(inner, max_size=4) | st.dictionaries(st.text(max_size=8), inner, max_size=4),
    max_leaves=12,
)


def b64(raw):
    return base64.urlsafe_b64encode(raw).decode("ascii").replace("=", "")


@cache
def ec_key(index):
    return ec.generate_private_key(ec.SECP256R1())


def jwk_of(key):
    numbers = key.public_key().public_numbers()
    return {"kty": "EC", "crv": "P-256",
            "x": b64(numbers.x.to_bytes(32, "big")), "y": b64(numbers.y.to_bytes(32, "big"))}


def rfc7638_thumbprint(jwk):
    canonical = '{"crv":"%s","kty":"%s","x":"%s","y":"%s"}' % (jwk["crv"], jwk["kty"], jwk["x"], jwk["y"])
    return b64(hashlib.sha256(canonical.encode("ascii")).digest())


def raw_signature(key, data):
    r, s = decode_dss_signature(key.sign(data, ec.ECDSA(hashes.SHA256())))
    return r.to_bytes(32, "big") + s.to_bytes(32, "big")


def compact(header, claims, key):
    signing_input = b64(json.dumps(header).encode()) + "." + b64(json.dumps(claims).encode())
    return signing_input + "." + b64(raw_signature(key, signing_input.encode("ascii")))


def clock(value):
    return patch.object(dpop.time, "time", return_value=value)


# P-B64-1

def is_unpadded_urlsafe_base64(text):
    """True when some bytes encode to exactly this text, worked out from the bit layout."""
    if not isinstance(text, str) or any(c not in ALPHABET for c in text):
        return False
    tail = len(text) % 4
    if tail == 1:
        return False
    if tail == 0:
        return True
    unused_bits = 4 if tail == 2 else 2
    return ALPHABET.index(text[-1]) % (1 << unused_bits) == 0


b64_like = st.text(alphabet=ALPHABET, max_size=40) | st.binary(max_size=30).map(b64)
any_value = st.text(max_size=40) | b64_like | json_values | st.binary(max_size=10)


@settings(max_examples=500)
@given(any_value)
@example("")
def test_p_b64_1_decode_accepts_exactly_unpadded_urlsafe_base64(value):
    if value != "" and is_unpadded_urlsafe_base64(value):
        raw = dpop.decode(value)
        assert len(raw) == len(value) * 3 // 4
        assert dpop.encode(raw) == value
    else:
        with pytest.raises(ValueError):
            dpop.decode(value)


# P-NONCE-1 and P-NONCE-2

thumbprints = st.binary(min_size=32, max_size=32).map(b64)
endpoints = st.text(alphabet=string.ascii_letters + string.digits + ":/._-?=", min_size=1, max_size=30)
nonce_keys = st.binary(min_size=32, max_size=32)
seconds = st.integers(min_value=100, max_value=2**40)


NONCE_EDGES = dict(key=NONCE_KEY, endpoint=ENDPOINT, jkt="A" * 43, made=NOW)


@settings(max_examples=300)
@given(nonce_keys, endpoints, thumbprints, seconds, st.integers(min_value=-80, max_value=80))
@example(**NONCE_EDGES, offset=-6)
@example(**NONCE_EDGES, offset=-5)
@example(**NONCE_EDGES, offset=59)
@example(**NONCE_EDGES, offset=60)
def test_p_nonce_1_nonce_window_and_expiry(key, endpoint, jkt, made, offset):
    verifier = Verifier(endpoint, key)
    nonce = verifier.new_nonce(jkt, made)
    now = made + offset
    if made - 5 <= now < made + 60:
        assert verifier.nonce_expiry(nonce, jkt, now) == made + 60
    else:
        with pytest.raises(NonceRequired) as caught:
            verifier.nonce_expiry(nonce, jkt, now)
        assert type(caught.value) is NonceRequired


def changed_one_character(data, nonce):
    index = data.draw(st.integers(min_value=0, max_value=len(nonce) - 1))
    replacement = data.draw(st.characters().filter(lambda c: c != nonce[index]))
    return nonce[:index] + replacement + nonce[index + 1:]


@settings(max_examples=300)
@given(st.data(), nonce_keys, endpoints, thumbprints, seconds, st.integers(min_value=-5, max_value=59),
       st.sampled_from(["character", "key", "endpoint", "thumbprint", "not_a_nonce"]))
def test_p_nonce_2_any_other_value_is_refused_with_a_usable_nonce(data, key, endpoint, jkt, made,
                                                                    offset, change):
    now = made + offset
    maker = Verifier(endpoint, key)
    checker, checked_jkt = maker, jkt
    nonce = maker.new_nonce(jkt, made)
    if change == "character":
        nonce = changed_one_character(data, nonce)
    elif change == "key":
        other = data.draw(nonce_keys.filter(lambda k: k != key))
        nonce = Verifier(endpoint, other).new_nonce(jkt, made)
    elif change == "endpoint":
        other = data.draw(endpoints.filter(lambda e: e != endpoint))
        nonce = Verifier(other, key).new_nonce(jkt, made)
    elif change == "thumbprint":
        checked_jkt = data.draw(thumbprints.filter(lambda t: t != jkt))
    else:
        nonce = data.draw(any_value | st.text(alphabet=ALPHABET, min_size=75, max_size=75))
    with pytest.raises(NonceRequired) as caught:
        checker.nonce_expiry(nonce, checked_jkt, now)
    assert type(caught.value) is NonceRequired
    assert checker.nonce_expiry(caught.value.nonce, checked_jkt, now) == now + 60


@pytest.mark.parametrize("value", [None, 0, 75, b"A" * 75, ["A"] * 75, {"A" * 75: 1}, 1.5, True])
def test_p_nonce_2_value_that_is_not_text_is_refused(value):
    verifier = Verifier(ENDPOINT, NONCE_KEY)
    jkt = "A" * 43
    with pytest.raises(NonceRequired) as caught:
        verifier.nonce_expiry(value, jkt, NOW)
    assert type(caught.value) is NonceRequired
    assert verifier.nonce_expiry(caught.value.nonce, jkt, NOW) == NOW + 60


# P-PROOF-1 and P-PROOF-2

def text_not(*excluded):
    return (st.text(max_size=30) | json_values).filter(lambda v: v not in excluded)


def not_a_json_integer():
    return (st.floats(allow_nan=False, allow_infinity=False) | st.text(max_size=10) | st.booleans()
            | st.none() | st.lists(st.integers(), max_size=2))


MUTATIONS = [
    "count", "header_extra", "header_missing", "typ", "alg", "jwk_other_key", "jwk_extra",
    "jwk_missing", "jwk_kty", "jwk_crv", "jwk_coordinate", "signature_bit", "signature_length",
    "other_signer", "htm", "htu", "iat_range", "iat_type", "jti_short", "jti_long", "jti_character",
    "jti_type", "claim_extra", "claim_missing", "ath_wrong", "ath_missing", "binding_wrong",
    "binding_invalid", "ath_without_token",
]
TOKEN_MUTATIONS = {"ath_wrong", "ath_missing", "binding_wrong", "binding_invalid"}


def well_formed_proof(data, now):
    key = ec_key(0)
    jwk = jwk_of(key)
    jkt = rfc7638_thumbprint(jwk)
    verifier = Verifier(ENDPOINT, data.draw(nonce_keys, label="nonce key"))
    made = now - data.draw(st.integers(min_value=-5, max_value=59), label="nonce age")
    token = data.draw(st.none() | st.text(alphabet=ALPHABET + ".~+/", min_size=1, max_size=60), label="token")
    claims = {
        "jti": data.draw(st.text(alphabet=ALPHABET, min_size=22, max_size=128), label="jti"),
        "htm": "POST", "htu": ENDPOINT,
        "iat": now + data.draw(st.integers(min_value=-30, max_value=5), label="iat offset"),
        "nonce": verifier.new_nonce(jkt, made),
    }
    if token is not None:
        claims["ath"] = b64(hashlib.sha256(token.encode("ascii")).digest())
    spec = {"header": {"typ": "dpop+jwt", "alg": "ES256", "jwk": jwk}, "claims": claims,
            "signer": key, "count": 1, "token": token, "binding": jkt if token is not None else None,
            "signature": None}
    return verifier, spec, made + 60


def build(spec):
    proof = compact(spec["header"], spec["claims"], spec["signer"])
    if spec["signature"] is not None:
        head, _, _ = proof.rpartition(".")
        proof = head + "." + b64(spec["signature"](dpop.decode(proof.rpartition(".")[2])))
    return [proof] * spec["count"]


def mutate(data, spec, name, now):
    header, claims, jwk = spec["header"], spec["claims"], spec["header"]["jwk"]
    if name == "count":
        spec["count"] = data.draw(st.sampled_from([0, 2, 3]))
    elif name == "header_extra":
        header[data.draw(st.text(max_size=8).filter(lambda n: n not in header))] = data.draw(json_values)
    elif name == "header_missing":
        del header[data.draw(st.sampled_from(sorted(header)))]
    elif name == "typ":
        header["typ"] = data.draw(text_not("dpop+jwt"))
    elif name == "alg":
        header["alg"] = data.draw(text_not("ES256"))
    elif name == "jwk_other_key":
        header["jwk"] = jwk_of(ec_key(1))
    elif name == "jwk_extra":
        jwk[data.draw(st.text(max_size=8).filter(lambda n: n not in jwk))] = data.draw(json_values)
    elif name == "jwk_missing":
        del jwk[data.draw(st.sampled_from(sorted(jwk)))]
    elif name == "jwk_kty":
        jwk["kty"] = data.draw(text_not("EC"))
    elif name == "jwk_crv":
        jwk["crv"] = data.draw(text_not("P-256"))
    elif name == "jwk_coordinate":
        field = data.draw(st.sampled_from(["x", "y"]))
        jwk[field] = data.draw(text_not(jwk[field]) | st.binary(max_size=40).map(b64).filter(lambda v: v != jwk[field]))
    elif name == "signature_bit":
        bit = data.draw(st.integers(min_value=0, max_value=511))
        spec["signature"] = lambda raw: (int.from_bytes(raw, "big") ^ (1 << bit)).to_bytes(64, "big")
    elif name == "signature_length":
        cut = data.draw(st.integers(min_value=-64, max_value=10).filter(lambda n: n != 0))
        spec["signature"] = lambda raw: raw[:64 + cut] if cut < 0 else raw + bytes(cut)
    elif name == "other_signer":
        spec["signer"] = ec_key(1)
    elif name == "htm":
        claims["htm"] = data.draw(text_not("POST") | st.just("post"))
    elif name == "htu":
        claims["htu"] = data.draw(text_not(ENDPOINT) | st.just(ENDPOINT + "/"))
    elif name == "iat_range":
        claims["iat"] = now + data.draw(st.sampled_from([-31, 6]) | st.integers(max_value=-31)
                                        | st.integers(min_value=6))
    elif name == "iat_type":
        claims["iat"] = data.draw(not_a_json_integer() | st.just(float(now)))
    elif name == "jti_short":
        length = data.draw(st.sampled_from([21, 20, 1]) | st.integers(min_value=0, max_value=21))
        claims["jti"] = data.draw(st.text(alphabet=ALPHABET, min_size=length, max_size=length))
    elif name == "jti_long":
        length = data.draw(st.sampled_from([129, 130]) | st.integers(min_value=129, max_value=300))
        claims["jti"] = data.draw(st.text(alphabet=ALPHABET, min_size=length, max_size=length))
    elif name == "jti_character":
        jti = claims["jti"]
        index = data.draw(st.integers(min_value=0, max_value=len(jti) - 1))
        claims["jti"] = jti[:index] + data.draw(st.characters().filter(lambda c: c not in ALPHABET)) + jti[index + 1:]
    elif name == "jti_type":
        claims["jti"] = data.draw(json_values.filter(lambda v: not isinstance(v, str)))
    elif name == "claim_extra":
        named = {"jti", "htm", "htu", "iat", "nonce", "ath"}
        claims[data.draw(st.text(max_size=8).filter(lambda n: n not in named))] = data.draw(json_values)
    elif name == "claim_missing":
        del claims[data.draw(st.sampled_from(["jti", "htm", "htu", "iat"]))]
    elif name == "ath_wrong":
        claims["ath"] = data.draw(thumbprints.filter(lambda v: v != claims["ath"]) | text_not(claims["ath"]))
    elif name == "ath_missing":
        del claims["ath"]
    elif name == "binding_wrong":
        spec["binding"] = data.draw(thumbprints.filter(lambda v: v != spec["binding"]))
    elif name == "binding_invalid":
        spec["binding"] = data.draw(json_values.filter(lambda v: not isinstance(v, str)) | st.text(max_size=42))
    elif name == "ath_without_token":
        spec["token"] = spec["binding"] = None
        claims["ath"] = data.draw(thumbprints | json_values)


@settings(max_examples=800)
@given(st.data(), st.sampled_from([None, *MUTATIONS]), st.sampled_from([0.0, 0.5, 0.999]))
def test_p_proof_1_right_proof_accepted_and_any_one_change_refused(data, mutation, fraction):
    now = NOW + data.draw(st.integers(min_value=0, max_value=10**6))
    verifier, spec, nonce_expires = well_formed_proof(data, now)
    if mutation in TOKEN_MUTATIONS and spec["token"] is None:
        spec["token"] = "a-token"
        spec["claims"]["ath"] = b64(hashlib.sha256(b"a-token").digest())
        spec["binding"] = rfc7638_thumbprint(spec["header"]["jwk"])
    expected_claims = dict(spec["claims"])
    if mutation is not None:
        mutate(data, spec, mutation, now)
    values = build(spec)
    with clock(now + fraction):
        if mutation is None:
            proof = verifier.validate(values, token=spec["token"], binding=spec["binding"])
        else:
            with pytest.raises(InvalidProof) as caught:
                verifier.validate(values, token=spec["token"], binding=spec["binding"])
    if mutation is None:
        assert proof == Proof(rfc7638_thumbprint(spec["header"]["jwk"]), expected_claims["jti"],
                              expected_claims["iat"], nonce_expires)
    else:
        assert type(caught.value) is InvalidProof


def structured_proof(data):
    """A signed proof whose fields are each either right or any JSON value."""
    key = ec_key(data.draw(st.sampled_from([0, 1])))
    jwk = jwk_of(ec_key(0))
    header = {"typ": "dpop+jwt", "alg": "ES256", "jwk": jwk}
    for name in list(header):
        if data.draw(st.booleans()):
            header[name] = data.draw(json_values)
    claims = {"jti": secrets.token_urlsafe(24), "htm": "POST", "htu": ENDPOINT, "iat": NOW,
              "nonce": data.draw(st.text(alphabet=ALPHABET, min_size=75, max_size=75)),
              "ath": data.draw(thumbprints)}
    for name in list(claims):
        if data.draw(st.booleans()):
            claims[name] = data.draw(json_values)
    claims.update(data.draw(st.dictionaries(st.text(max_size=5), json_values, max_size=2)))
    return compact(header, claims, key)


def joined_parts(data):
    parts = data.draw(st.lists(
        st.binary(max_size=40).map(b64) | json_values.map(lambda v: b64(json.dumps(v).encode()))
        | st.text(max_size=10), min_size=1, max_size=4))
    return ".".join(parts)


@settings(max_examples=300)
@given(st.data(), st.sampled_from(["text", "parts", "signed"]), st.sampled_from([None, "token"]))
def test_p_proof_2_validate_ends_in_one_of_three_ways(data, kind, token):
    if kind == "text":
        values = data.draw(st.lists(st.text(max_size=100), max_size=3))
    elif kind == "parts":
        values = [joined_parts(data) for _ in range(data.draw(st.integers(min_value=1, max_value=2)))]
    else:
        values = [structured_proof(data)]
    binding = data.draw(st.none() | thumbprints | st.just(rfc7638_thumbprint(jwk_of(ec_key(0)))))
    verifier = Verifier(ENDPOINT, NONCE_KEY)
    with clock(NOW):
        try:
            result = verifier.validate(values, token=token, binding=binding)
        except (InvalidProof, NonceRequired) as error:
            assert type(error) in (InvalidProof, NonceRequired)
        else:
            assert type(result) is Proof


def test_p_proof_1_ath_without_a_token_is_refused():
    key = ec_key(0)
    jwk = jwk_of(key)
    jkt = rfc7638_thumbprint(jwk)
    verifier = Verifier(ENDPOINT, NONCE_KEY)
    claims = {"jti": "j" * 22, "htm": "POST", "htu": ENDPOINT, "iat": NOW, "nonce": verifier.new_nonce(jkt, NOW)}
    header = {"typ": "dpop+jwt", "alg": "ES256", "jwk": jwk}
    with clock(NOW):
        assert verifier.validate([compact(header, claims, key)]).jkt == jkt
        claims["ath"] = b64(hashlib.sha256(b"a-token").digest())
        with pytest.raises(InvalidProof) as caught:
            verifier.validate([compact(header, claims, key)])
    assert type(caught.value) is InvalidProof


PROOF_NEAR_MISSES = [
    *(("claims", "htu", value) for value in [
        ENDPOINT.upper(), "HTTPS://127.0.0.1:8081/token", ENDPOINT + "?x=1", ENDPOINT + "#f", ENDPOINT + "/",
        ENDPOINT + " ", " " + ENDPOINT, ENDPOINT + "\n", ENDPOINT[:-1], ENDPOINT + "?", ENDPOINT + "#"]),
    *(("claims", "htm", value) for value in [" POST", "POST ", "post", "Post", "POST\n", "\tPOST", "GET", "PUT"]),
    *(("claims", "jti", value) for value in ["j" * 22 + "\n", "j" * 21, "j" * 129, " " + "j" * 22, "j" * 22 + " ",
                                             "j" * 21 + "=", "j" * 21 + "+", "j" * 21 + "/", "j" * 21 + "."]),
    *(("claims", "iat", value) for value in [float(NOW), str(NOW), True, NOW - 31, NOW + 6, None]),
    ("header", "typ", "DPOP+JWT"), ("header", "typ", "dpop+jwt "), ("header", "typ", "dpop+jwt\n"),
    ("header", "typ", "jwt"), ("header", "alg", "es256"), ("header", "alg", "ES256 "), ("header", "alg", "ES384"),
]


@pytest.mark.parametrize(("where", "name", "value"), PROOF_NEAR_MISSES)
def test_p_proof_1_pinned_near_miss_is_refused(where, name, value):
    key = ec_key(0)
    jwk = jwk_of(key)
    verifier = Verifier(ENDPOINT, NONCE_KEY)
    parts = {
        "header": {"typ": "dpop+jwt", "alg": "ES256", "jwk": jwk},
        "claims": {"jti": "j" * 22, "htm": "POST", "htu": ENDPOINT, "iat": NOW,
                   "nonce": verifier.new_nonce(rfc7638_thumbprint(jwk), NOW)},
    }
    with clock(NOW + 0.5):
        assert verifier.validate([compact(parts["header"], parts["claims"], key)]).jti == "j" * 22
        parts[where][name] = value
        with pytest.raises(InvalidProof) as caught:
            verifier.validate([compact(parts["header"], parts["claims"], key)])
    assert type(caught.value) is InvalidProof


# P-PROOF-3

@settings(max_examples=500)
@given(seconds, st.integers(min_value=-40, max_value=40), st.integers(min_value=-70, max_value=70))
@example(NOW, -30, 70)
@example(NOW, -31, 70)
@example(NOW, 5, 70)
@example(NOW, 6, 70)
@example(NOW, 0, 1)
@example(NOW, 0, 0)
def test_p_proof_3_check_time_window_and_replay_cover(now, issued_offset, expiry_offset):
    proof = Proof("jkt", "jti", now + issued_offset, now + expiry_offset)
    accepted = now - 30 <= proof.issued <= now + 5 and now < proof.nonce_expires
    if accepted:
        assert proof.check_time(now) is None
        assert now <= proof.replay_until
    else:
        with pytest.raises(InvalidProof) as caught:
            proof.check_time(now)
        assert type(caught.value) is InvalidProof


# P-TIME-1

def time_value(now):
    near = st.integers(min_value=-400, max_value=400).map(lambda d: now + d)
    return near | json_values | st.just(float(now)) | st.just(True)


def near_edges(low, high):
    """Whole numbers on and next to the edges of [low, high], and some inside."""
    low, high = min(low, high), max(low, high)
    return (st.sampled_from([low - 1, low, low + 1, high - 1, high, high + 1])
            | st.integers(min_value=low - 2, max_value=high + 2))


@settings(max_examples=3000)
@given(st.data(), st.integers(min_value=0, max_value=2**34), st.integers(min_value=0, max_value=20) | st.integers(min_value=0, max_value=400),
       st.integers(min_value=0, max_value=20) | st.integers(min_value=0, max_value=400))
def test_p_time_1_valid_times_matches_the_model(data, now, lifetime, age):
    claims = {}
    if data.draw(st.booleans(), label="near the edges"):
        claims["iat"] = data.draw(near_edges(now - age, now + 5), label="iat")
        claims["exp"] = claims["iat"] + data.draw(near_edges(0, lifetime) | near_edges(now - claims["iat"], 0)
                                                  | near_edges(now + 6 - claims["iat"], now + 8 - claims["iat"]),
                                                  label="exp")
        if data.draw(st.booleans(), label="nbf present"):
            claims["nbf"] = data.draw(near_edges(now + 4, now + 6) | near_edges(claims["exp"] - 1, claims["exp"]),
                                      label="nbf")
        if data.draw(st.integers(min_value=0, max_value=5), label="spoil one") == 0:
            claims[data.draw(st.sampled_from(sorted(claims)))] = data.draw(time_value(now))
    else:
        for name in ("iat", "exp", "nbf"):
            if data.draw(st.integers(min_value=0, max_value=5 if name == "nbf" else 15), label=name + " present"):
                claims[name] = data.draw(time_value(now), label=name)
    claims.update(data.draw(st.dictionaries(st.text(max_size=4), json_values, max_size=2)
                            .map(lambda d: {k: v for k, v in d.items() if k not in ("iat", "exp", "nbf")})))

    result = exchange.valid_times(claims, now, lifetime, age)
    assert result is True or result is False
    assert result == expected_valid_times(claims, now, lifetime, age)


def expected_valid_times(claims, now, lifetime, age):
    def whole(value):
        return isinstance(value, int) and not isinstance(value, bool)

    iat, exp = claims.get("iat"), claims.get("exp")
    nbf = claims["nbf"] if "nbf" in claims else iat
    return (whole(iat) and whole(exp) and whole(nbf)
            and now - age <= iat <= now + 5 and nbf <= now + 5
            and 0 < exp - iat <= lifetime and nbf < exp and now < exp)


TIME_BASE = {"iat": NOW, "exp": NOW + 30}


@pytest.mark.parametrize("claims", [
    TIME_BASE,
    *({**TIME_BASE, "nbf": value} for value in [None, False, True, 0, 1, NOW, NOW + 5, NOW + 6, NOW + 30,
                                                 float(NOW), str(NOW), [], {}, -1]),
    *({**TIME_BASE, "iat": value} for value in [None, False, True, 0, float(NOW), str(NOW), NOW - 61, NOW - 60,
                                                 NOW + 5, NOW + 6]),
    *({**TIME_BASE, "exp": value} for value in [None, False, True, float(NOW + 30), str(NOW + 30), NOW, NOW + 1,
                                                 NOW + 60, NOW + 61]),
    {"exp": NOW + 30}, {"iat": NOW}, {"iat": True, "exp": 30, "nbf": 1},
])
def test_p_time_1_pinned_claims(claims):
    result = exchange.valid_times(claims, NOW, 60, 60)
    assert result is True or result is False
    assert result == expected_valid_times(claims, NOW, 60, 60)


# P-TPARTS-1

def strict_object(raw):
    """The decoded JSON object of a part, or None when it is not one without repeats."""
    def pairs(items):
        names = [name for name, _ in items]
        if len(names) != len(set(names)):
            raise KeyError
        return dict(items)
    try:
        value = json.loads(raw, object_pairs_hook=pairs)
    except (ValueError, KeyError, RecursionError):
        return None
    return value if isinstance(value, dict) else None


def of_base64_characters(part):
    return part != "" and all(c in ALPHABET for c in part)


def expected_token_parts(token):
    parts = token.split(".")
    if len(parts) != 3 or not all(of_base64_characters(p) for p in parts):
        return None
    if any(len(p) % 4 == 1 for p in parts[:2]):
        return None
    header, claims = (strict_object(base64.urlsafe_b64decode(p + "=" * (-len(p) % 4))) for p in parts[:2])
    if header is None or claims is None:
        return None
    if (header.get("alg") != "RS256" or not isinstance(header.get("kid"), str) or header["kid"] == ""
            or not set(header) <= {"alg", "kid", "typ"}):
        return None
    return header, claims


def object_text(draw, base):
    """JSON text of an object built from `base`, sometimes with a field written twice."""
    items = list(base.items())
    if items and draw(st.integers(min_value=0, max_value=3)) == 0:
        name, _ = draw(st.sampled_from(items))
        items.append((name, draw(json_values)))
    return "{" + ",".join(json.dumps(k) + ":" + json.dumps(v) for k, v in items) + "}"


DANGEROUS_HEADER_FIELDS = ["jku", "jwk", "x5u", "x5c", "x5t", "crit", "b64", "cty", "zip", "enc"]


def header_like(draw):
    header = {"alg": "RS256", "kid": draw(st.text(min_size=1, max_size=8))}
    if draw(st.booleans()):
        header["typ"] = draw(json_values)
    change = draw(st.sampled_from([None, None, "alg", "kid", "no_alg", "no_kid", "extra"]))
    if change == "alg":
        header["alg"] = draw(text_not("RS256"))
    elif change == "kid":
        header["kid"] = draw(st.just("") | json_values.filter(lambda v: not isinstance(v, str)))
    elif change in ("no_alg", "no_kid"):
        del header[change[3:]]
    elif change == "extra":
        name = draw(st.sampled_from(DANGEROUS_HEADER_FIELDS) | st.text(max_size=5))
        header[draw(st.just(name).filter(lambda n: n not in header))] = draw(json_values)
    return header


def part_like(draw, text):
    raw = text.encode("utf-8")
    choice = draw(st.sampled_from(["clean", "clean", "padded", "last_character", "standard", "any"]))
    if choice == "padded":
        return base64.urlsafe_b64encode(raw).decode()
    if choice == "last_character":
        return b64(raw)[:-1] + draw(st.sampled_from(ALPHABET))
    if choice == "standard":
        return base64.b64encode(raw).decode().rstrip("=")
    if choice == "any":
        return draw(st.text(alphabet=ALPHABET + "=+/.", max_size=20))
    return b64(raw)


@st.composite
def tokens(draw):
    if draw(st.integers(min_value=0, max_value=6)) == 0:
        return draw(st.text(max_size=60))
    header = part_like(draw, object_text(draw, header_like(draw)))
    if draw(st.integers(min_value=0, max_value=5)):
        claims = object_text(draw, draw(st.dictionaries(st.text(max_size=5), json_values, max_size=3)))
    else:
        claims = json.dumps(draw(json_values))
    signature = draw(st.binary(max_size=40).map(b64) | st.text(alphabet=ALPHABET, max_size=9)
                     | st.text(max_size=5))
    parts = [header, part_like(draw, claims), signature]
    spoil = draw(st.sampled_from([None, None, None, "drop", "add", "empty", "outside"]))
    if spoil == "drop":
        parts.pop()
    elif spoil == "add":
        parts.append(b64(b"x"))
    elif spoil == "empty":
        parts[draw(st.integers(min_value=0, max_value=2))] = ""
    elif spoil == "outside":
        index = draw(st.integers(min_value=0, max_value=2))
        part = parts[index]
        at = draw(st.integers(min_value=0, max_value=len(part)))
        outside = draw(st.characters().filter(lambda c: c not in ALPHABET and c != "."))
        parts[index] = part[:at] + outside + part[at:]
    return ".".join(parts)


def check_token_parts(token):
    expected = expected_token_parts(token)
    if expected is None:
        with pytest.raises(ValueError):
            exchange.token_parts(token)
    else:
        assert exchange.token_parts(token) == expected


SHORT_SIGNATURE = b64(b'{"alg":"RS256","kid":"k"}') + "." + b64(b"{}") + ".A"


@settings(max_examples=800)
@given(tokens())
@example(SHORT_SIGNATURE)
@example(b64(b'{"alg":"RS256","kid":"k"}') + "." + b64(b"{}") + ".")
@example(b64(b'{"alg":"RS256","kid":"k"}') + "." + b64(b"{}") + ".AA=")
# Pinned: which generated tokens are tried shifts when any constant in the project changes.
@example(SHORT_SIGNATURE + "." + b64(b"x"))
@example(b64(b'{"alg":"RS256","kid":"k"}') + "." + b64(b"{}"))
def test_p_tparts_1_token_parts_matches_the_model(token):
    expected = expected_token_parts(token)
    if expected is None:
        with pytest.raises(ValueError):
            exchange.token_parts(token)
    else:
        assert exchange.token_parts(token) == expected


def header_token(header):
    return b64(json.dumps(header).encode()) + "." + b64(b"{}") + ".c2ln"


@pytest.mark.parametrize("header", [
    *({"alg": "RS256", "kid": "k", name: "https://127.0.0.1/x"} for name in DANGEROUS_HEADER_FIELDS),
    *({"alg": "RS256", "kid": kid} for kid in ["", None, 0, 1, True, [], ["k"], {}, {"k": "k"}]),
    {"alg": "RS256"}, {"kid": "k"}, {"alg": "rs256", "kid": "k"}, {"alg": "none", "kid": "k"},
    {"alg": "RS256 ", "kid": "k"}, {"alg": " RS256", "kid": "k"}, {"alg": "RS256\n", "kid": "k"},
    {"alg": "RS2560", "kid": "k"}, {"alg": "RS256", "kid": "k", "Typ": "JWT"}, {"alg": "RS256", "kid": "k", "KID": "k"},
])
def test_p_tparts_1_pinned_header_is_refused(header):
    with pytest.raises(ValueError):
        exchange.token_parts(header_token(header))


@pytest.mark.parametrize("header", [
    {"alg": "RS256", "kid": "k"}, {"alg": "RS256", "kid": "k", "typ": "JWT"}, {"alg": "RS256", "kid": " "},
])
def test_p_tparts_1_pinned_header_is_accepted(header):
    assert exchange.token_parts(header_token(header)) == (header, {})


# P-ATYPE-1

ASCII_LOWER = str.maketrans(string.ascii_uppercase, string.ascii_lowercase)


def any_case(data, text):
    return "".join(c.upper() if data.draw(st.booleans()) else c for c in text)


@settings(max_examples=400)
@given(st.data())
def test_p_atype_1_accepted_assertion_type_matches_the_model(data):
    kind = data.draw(st.sampled_from(["near", "text", "other"]))
    if kind == "near":
        base = data.draw(st.sampled_from(["client-authentication+jwt", "jwt", "jwt+", "client-authentication",
                                          "jwt ", "jwk", "at+jwt", ""]))
        prefix = data.draw(st.sampled_from(["", "application/", "application/application/", "application",
                                            "/", "text/", " application/"]))
        value = any_case(data, prefix + base)
    elif kind == "text":
        value = data.draw(st.text(max_size=30))
    else:
        value = data.draw(json_values | st.binary(max_size=5) | st.just(b"jwt"))

    if value is None:
        expected = True
    elif not isinstance(value, str):
        expected = False
    else:
        lowered = value.translate(ASCII_LOWER)
        if lowered.startswith("application/"):
            lowered = lowered[len("application/"):]
        expected = lowered in ("client-authentication+jwt", "jwt")
    assert exchange.accepted_assertion_type(value) is expected


# P-REPLAY-1, P-REPLAY-2 and P-REPLAY-3

class ActionFailed(Exception):
    pass


class Refusal(Exception):
    pass


class ReplayLab:
    """A real ReplayStore in a fresh private directory, with its clock under the test's control."""

    def __init__(self, start):
        self.temp = tempfile.TemporaryDirectory()
        directory = Path(self.temp.name) / "replay"
        directory.mkdir()
        directory.chmod(0o700)
        self.now = start
        self.fraction = 0.25
        with self.at():
            self.store = exchange.ReplayStore(directory)

    def at(self):
        return patch.object(exchange.time, "time", return_value=self.now + self.fraction)

    def reserve(self, key, expiry, error, action, additional=()):
        with self.at():
            return self.store.reserve(key, expiry, error, action, additional=additional)

    def snapshot(self):
        with closing(self.store.connect()) as db:
            rows = sorted(db.execute("SELECT digest, expires FROM spent").fetchall())
            high, = db.execute("SELECT high FROM clock WHERE id = 1").fetchone()
            sessions = sorted(db.execute("SELECT digest, jkt, first FROM sessions").fetchall())
        return rows, high, sessions

    def close(self):
        self.temp.cleanup()


KEYS = "abcde"
step = st.fixed_dictionaries({
    "clock": st.integers(min_value=-12, max_value=12),
    "keys": st.lists(st.sampled_from(KEYS), min_size=1, max_size=3),
    "expiry": st.integers(min_value=-10, max_value=20),
    "action_fails": st.integers(min_value=0, max_value=5).map(lambda n: n == 0),
    "fraction": st.sampled_from([0.0, 0.25, 0.5, 0.75, 0.999]),
})


@settings(max_examples=200)
@given(st.integers(min_value=1000, max_value=2**33), st.lists(step, min_size=1, max_size=25))
@example(NOW, [{"clock": 0, "keys": ["a"], "expiry": 5, "action_fails": False, "fraction": 0.75},
               {"clock": 1, "keys": ["b"], "expiry": 5, "action_fails": False, "fraction": 0.999},
               {"clock": 1, "keys": ["c"], "expiry": 5, "action_fails": False, "fraction": 0.5}])
@example(NOW, [{"clock": 0, "keys": ["a"], "expiry": 0, "action_fails": False, "fraction": 0.0},
               {"clock": 5, "keys": ["a"], "expiry": 0, "action_fails": False, "fraction": 0.999},
               {"clock": 1, "keys": ["a"], "expiry": 0, "action_fails": False, "fraction": 0.0},
               {"clock": 0, "keys": ["b", "a"], "expiry": 0, "action_fails": False, "fraction": 0.5}])
def test_p_replay_1_store_agrees_with_the_plain_model(start, steps):
    lab = ReplayLab(start)
    records, latest = {}, start
    try:
        for item in steps:
            lab.now += item["clock"]
            lab.fraction = item["fraction"]
            now = lab.now
            keys, expiry = item["keys"], now + item["expiry"]
            errors = [Refusal(k) for k in keys]
            seen = []

            def action(when):
                seen.append(when)
                if item["action_fails"]:
                    raise ActionFailed
                return "done"

            call = lambda: lab.reserve(keys[-1], expiry, errors[-1], action,  # noqa: E731
                                       additional=tuple(zip(keys[:-1], [expiry] * len(keys), errors[:-1])))
            before = lab.snapshot()

            if now < latest - 5:
                with pytest.raises(FoundationError) as caught:
                    call()
                assert type(caught.value) is FoundationError
                assert lab.snapshot() == before
                continue
            recorded = {k for k, until in records.items() if until >= now}
            colliding = [errors[i] for i, k in enumerate(keys) if k in recorded or k in keys[:i]]
            if colliding:
                with pytest.raises(Refusal) as caught:
                    call()
                assert any(caught.value is error for error in colliding)
                assert seen == []
                assert lab.snapshot() == before
            elif item["action_fails"]:
                with pytest.raises(ActionFailed):
                    call()
                assert seen == [now]
                assert lab.snapshot() == before
            else:
                assert call() == "done"
                assert seen == [now]
                records = {k: until for k, until in records.items() if until >= now}
                records.update({k: expiry + 5 for k in keys})
                latest = max(latest, now)
    finally:
        lab.close()


def test_p_replay_1_repeated_key_and_the_starting_clock():
    lab = ReplayLab(NOW)
    try:
        first, second = Refusal("first"), Refusal("second")
        before = lab.snapshot()
        with pytest.raises(Refusal) as caught:
            lab.reserve("k", NOW + 10, second, lambda now: "ok", additional=(("k", NOW + 10, first),))
        assert caught.value is second
        assert lab.snapshot() == before
        lab.now = NOW - 6
        with pytest.raises(FoundationError):
            lab.reserve("k", NOW, Refusal("k"), lambda now: "ok")
        lab.now = NOW - 5
        assert lab.reserve("k", NOW, Refusal("k"), lambda now: now) == NOW - 5
        for fraction in (0.0, 0.5, 0.75, 0.999):
            lab.now, lab.fraction = NOW + 1, fraction
            assert lab.reserve(f"at {fraction}", NOW + 9, Refusal("x"), lambda now: now) == NOW + 1
    finally:
        lab.close()


@settings(max_examples=100)
@given(st.data(), st.integers(min_value=1000, max_value=2**33), st.integers(min_value=-10, max_value=20),
       st.integers(min_value=0, max_value=2))
def test_p_replay_2_accepted_key_refused_through_expiry_plus_five(data, start, lifetime, extra):
    lab = ReplayLab(start)
    try:
        expiry = start + lifetime
        keys = ["k", *(f"k{i}" for i in range(extra))]
        named = {key: Refusal(key) for key in keys}
        assert lab.reserve("k", expiry, named["k"], lambda now: "ok",
                           additional=tuple((key, expiry, named[key]) for key in keys[1:])) == "ok"
        latest = start
        for _ in range(data.draw(st.integers(min_value=1, max_value=15), label="steps")):
            if latest - 5 > expiry + 5:
                break
            lab.now = data.draw(st.integers(min_value=latest - 5, max_value=expiry + 5), label="second")
            lab.fraction = data.draw(st.sampled_from([0.0, 0.5, 0.999]), label="fraction")
            if data.draw(st.booleans(), label="probe"):
                key = data.draw(st.sampled_from(keys), label="probed key")
                with pytest.raises(Refusal) as caught:
                    lab.reserve(key, data.draw(st.integers(min_value=-50, max_value=50)) + lab.now,
                                named[key], lambda now: "ok")
                assert caught.value is named[key]
            else:
                other = data.draw(st.text(alphabet="xyz", min_size=1, max_size=3), label="other key")
                try:
                    lab.reserve(other, lab.now + data.draw(st.integers(min_value=-10, max_value=20)),
                                Refusal(other), lambda now: "ok")
                    latest = max(latest, lab.now)
                except Refusal:
                    pass
        lab.fraction = 0.999
        for second in range(latest - 5, expiry + 6):
            lab.now = second
            for key in keys:
                with pytest.raises(Refusal) as caught:
                    lab.reserve(key, second, named[key], lambda now: "ok")
                assert caught.value is named[key]
    finally:
        lab.close()


def test_p_replay_2_every_key_of_a_proof_and_subject_call():
    lab = ReplayLab(NOW)
    try:
        expiry = NOW + 20
        named = {key: Refusal(key) for key in ("subject", "proof", "other")}
        assert lab.reserve("subject", expiry, named["subject"], lambda now: "ok",
                           additional=(("proof", expiry, named["proof"]), ("other", expiry, named["other"]))) == "ok"
        for second in range(NOW, expiry + 6):
            lab.now = second
            for key, error in named.items():
                with pytest.raises(Refusal) as caught:
                    lab.reserve(key, second, error, lambda now: "ok")
                assert caught.value is error
        lab.now = expiry + 6
        for key in named:
            assert lab.reserve(key, expiry + 6, Refusal(key), lambda now: "again") == "again"
    finally:
        lab.close()


@settings(max_examples=100)
@given(st.data(), st.integers(min_value=1000, max_value=2**33),
       st.lists(st.tuples(st.sampled_from(KEYS), st.integers(min_value=-5, max_value=20)), max_size=4),
       st.sampled_from(["last_spent", "some_spent", "action_raises"]))
def test_p_replay_3_refused_call_changes_nothing(data, start, history, how):
    lab = ReplayLab(start)
    try:
        for key, offset in history:
            lab.now += data.draw(st.integers(min_value=0, max_value=3))
            try:
                lab.reserve(key, lab.now + offset, Refusal(key), lambda now: None)
            except Refusal:
                pass
        spent = "s"
        lab.reserve(spent, lab.now + 30, Refusal(spent), lambda now: None)
        lab.now += data.draw(st.integers(min_value=1, max_value=12))
        before = lab.snapshot()
        fresh = data.draw(st.lists(st.text(alphabet="vwxyz", min_size=1, max_size=4), min_size=1, max_size=4,
                                   unique=True))
        expiry = lab.now + data.draw(st.integers(min_value=-5, max_value=30))
        if how == "last_spent":
            entries = [*fresh, spent]
        elif how == "some_spent":
            entries = data.draw(st.permutations([*fresh, spent]))
        else:
            entries = fresh
        *first, last = entries

        def action(now):
            raise ActionFailed

        expected = ActionFailed if how == "action_raises" else Refusal
        with pytest.raises(expected):
            lab.reserve(last, expiry, Refusal(last), action,
                        additional=tuple((k, expiry, Refusal(k)) for k in first))
        assert lab.snapshot() == before
    finally:
        lab.close()




# P-REPLAY-4

HOUR, KEPT = exchange.SESSION_LIFETIME, exchange.SESSION_KEPT
session_step = st.fixed_dictionaries({
    "clock": st.sampled_from([0, 1, 7, HOUR - 1, HOUR, HOUR + 1, KEPT - HOUR, KEPT - 1, KEPT, KEPT + 1]),
    "sign_in": st.sampled_from("abc"),
    "jkt": st.sampled_from(["x", "y", ""]),
    "action_fails": st.integers(min_value=0, max_value=5).map(lambda n: n == 0),
})


@settings(max_examples=200)
@given(st.integers(min_value=1000, max_value=2**33), st.lists(session_step, min_size=1, max_size=20))
@example(NOW, [{"clock": 0, "sign_in": "a", "jkt": "x", "action_fails": False},
               {"clock": HOUR - 1, "sign_in": "a", "jkt": "x", "action_fails": False},
               {"clock": 1, "sign_in": "a", "jkt": "x", "action_fails": False},
               {"clock": KEPT - HOUR, "sign_in": "a", "jkt": "x", "action_fails": False},
               {"clock": 1, "sign_in": "a", "jkt": "y", "action_fails": False}])
@example(NOW, [{"clock": 0, "sign_in": "a", "jkt": "x", "action_fails": True},
               {"clock": 0, "sign_in": "a", "jkt": "y", "action_fails": False},
               {"clock": 1, "sign_in": "a", "jkt": "x", "action_fails": False}])
def test_p_replay_4_sign_in_rows_agree_with_the_plain_model(start, steps):
    lab = ReplayLab(start)
    rows = {}
    try:
        for number, item in enumerate(steps):
            lab.now += item["clock"]
            now, sign_in, jkt = lab.now, item["sign_in"], item["jkt"]
            seen = []

            def action(when, first):
                seen.append((when, first))
                if item["action_fails"]:
                    raise ActionFailed
                return "done"

            def call():
                with lab.at():
                    return lab.store.reserve(f"token-{number}", now + 10, Refusal(), action,
                                             session=(sign_in, jkt))

            before = lab.snapshot()
            live = {name: row for name, row in rows.items() if row[1] >= now - KEPT}
            known = live.get(sign_in)
            refusal = None
            if known is not None and now >= known[1] + HOUR:
                refusal = "session_expired"
            elif known is not None and known[0] != jkt:
                refusal = "session_key_mismatch"
            if refusal is not None:
                with pytest.raises(exchange.Rejected) as caught:
                    call()
                assert (caught.value.code, caught.value.event) == ("invalid_request", refusal)
                assert seen == []
                assert lab.snapshot() == before
            elif item["action_fails"]:
                with pytest.raises(ActionFailed):
                    call()
                assert seen == [(now, known[1] if known is not None else now)]
                assert lab.snapshot() == before
            else:
                assert call() == "done"
                rows = live
                rows.setdefault(sign_in, (jkt, now))
                assert seen == [(now, rows[sign_in][1])]
                assert lab.snapshot()[2] == sorted((name, *row) for name, row in rows.items())
    finally:
        lab.close()
# P-JSON-1 and P-JSON-2

def json_text_tree(depth=3):
    """JSON text paired with whether any object in it repeats a field."""
    leaf = json_scalars.map(lambda v: (json.dumps(v), False))
    if depth == 0:
        return leaf

    inner = json_text_tree(depth - 1)

    def as_array(items):
        return "[" + ",".join(t for t, _ in items) + "]", any(d for _, d in items)

    def as_object(pairs):
        names = [n for n, _ in pairs]
        text = "{" + ",".join(json.dumps(n) + ":" + t for n, (t, _) in pairs) + "}"
        return text, len(names) != len(set(names)) or any(d for _, (_, d) in pairs)

    return (leaf | st.lists(inner, max_size=3).map(as_array)
            | st.lists(st.tuples(st.sampled_from(["a", "b", "c", "ä"]) | st.text(max_size=3), inner),
                       max_size=4).map(as_object))


def readers():
    return [(foundation.read_object, (FoundationError,)), (oidc.read_object, (oidc.LoginError,)),
            (gateway.strict_json, (ValueError, FoundationError, RecursionError))]


raw_inputs = (st.binary(max_size=60) | st.text(max_size=60)
              | json_text_tree().map(lambda pair: pair[0])
              | json_text_tree().map(lambda pair: pair[0].encode("utf-8"))
              | st.sampled_from(["NaN", '{"a": NaN}', '{"a": -Infinity}', "[" * 5000, "{\"a\":" * 5000,
                                 '﻿{}', "1" * 5000]))


@settings(max_examples=500)
@given(raw_inputs)
@example(b"[" * 100_000)
def test_p_json_1_the_two_read_object_copies_agree(value):
    def outcome(reader, error):
        try:
            return "object", repr(reader(value))
        except error:
            return "refused", None
    assert outcome(foundation.read_object, FoundationError) == outcome(oidc.read_object, oidc.LoginError)


@settings(max_examples=500)
@given(raw_inputs.map(lambda v: v.encode("utf-8", "surrogatepass") if isinstance(v, str) else v))
@example(b"[" * 100_000)
def test_p_json_2_every_reader_gives_an_object_or_its_own_error(raw):
    for reader, errors in readers():
        try:
            result = reader(raw)
        except Exception as error:
            assert isinstance(error, errors), (reader.__module__, type(error))
        else:
            assert type(result) is dict


@settings(max_examples=400)
@given(json_text_tree(), st.sampled_from(["text", "bytes"]))
def test_p_json_2_repeated_field_at_any_depth_is_refused(tree, form):
    text, repeated = tree
    value = text.encode("utf-8")
    for reader, errors in readers():
        argument = value if reader is gateway.strict_json or form == "bytes" else text
        if repeated:
            with pytest.raises(errors):
                reader(argument)


@settings(max_examples=200)
@given(json_text_tree(), st.sampled_from(["NaN", "Infinity", "-Infinity"]), st.text(max_size=4))
def test_p_json_2_strict_json_refuses_nan_and_infinity(tree, constant, name):
    text, _ = tree
    for body in ('{%s:%s,"t":%s}' % (json.dumps(name), constant, text),
                 '{"a":[%s,{%s:%s}]}' % (text, json.dumps(name), constant)):
        with pytest.raises((ValueError, FoundationError)):
            gateway.strict_json(body.encode("utf-8"))
