import hashlib
import json
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import parse_qs, urlencode, urlsplit

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from login import CallbackServer, HOST, IssuerMismatch, callback_code, login
from lab_address_sets import FOREIGN
from oidc import (CLIENT_ID, ENDPOINTS, ISSUER, REDIRECT_URI, Keycloak, LoginError, LoginUnavailable,
                  SignerFailed, SignInKey, Transaction, b64url)


@pytest.fixture(scope="module")
def signing_key():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


def claims(nonce):
    now = int(time.time())
    return {"iss": ISSUER, "sub": "synthetic", "aud": [CLIENT_ID],
            "azp": CLIENT_ID, "nonce": nonce, "iat": now, "exp": now + 299}


def callback(transaction, **overrides):
    return "/callback?" + urlencode({"state": transaction.state, "iss": ISSUER,
                                     "code": "synthetic-code", **overrides})


def test_authorization_request():
    first, second = Transaction(), Transaction()
    url = urlsplit(first.authorization_url())
    query = parse_qs(url.query)
    assert query["code_challenge"] == [b64url(hashlib.sha256(first.verifier.encode()).digest())]
    assert query["code_challenge_method"] == ["S256"]
    assert query["redirect_uri"] == [REDIRECT_URI]
    assert query["scope"] == ["openid"]
    assert first.state != second.state and first.nonce != second.nonce and first.verifier != second.verifier
    assert first.verifier not in first.authorization_url()


@pytest.mark.parametrize("override", [
    {"state": "wrong"}, {"iss": "https://untrusted.example"}, {"iss": FOREIGN["keycloak"]}, {"iss": ""},
    {"error": "access_denied"}, {"id_token": "front-channel"}, {"code": ""},
    {"state": ""}, {"access_token": "front-channel"},
])
def test_invalid_callback(override):
    tx = Transaction()
    with pytest.raises(LoginError):
        callback_code(callback(tx, **override), HOST, tx)


def test_callback_path_host_duplicates_and_deadline():
    tx = Transaction()
    for target, host, transaction in [
        (callback(tx) + "&code=duplicate", HOST, tx),
        (callback(tx) + "&state=duplicate", HOST, tx),
        (callback(tx).replace("/callback", "/other"), HOST, tx),
        (callback(tx), "localhost:8766", tx),
        ("/callback?code=unsolicited", HOST, tx),
        (callback(tx), HOST, Transaction(state=tx.state, expires=0)),
    ]:
        with pytest.raises(LoginError):
            callback_code(target, host, transaction)


@pytest.mark.parametrize("overrides", [
    {"issuer": "https://untrusted.example"},
    {"issuer": FOREIGN["keycloak"]},
    {"jwks_uri": "https://untrusted.example/keys"},
    {"token_endpoint": "https://untrusted.example/token"},
    {"authorization_response_iss_parameter_supported": False},
    {"code_challenge_methods_supported": "S256"},
    {"code_challenge_methods_supported": ["plain"]},
])
def test_discovery_pins(overrides):
    def respond(request):
        assert str(request.url) == ISSUER + "/.well-known/openid-configuration"
        return httpx.Response(200, json={
            "issuer": ISSUER, **ENDPOINTS, "code_challenge_methods_supported": ["S256"],
            "authorization_response_iss_parameter_supported": True, **overrides,
        })

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        with pytest.raises(LoginError, match="metadata"):
            Keycloak(client).discover()


def issuer_key(key, **changes):
    public = key.public_key().public_numbers()

    def number(value):
        return b64url(value.to_bytes((value.bit_length() + 7) // 8, "big"))

    return {"kid": "test", "kty": "RSA", "use": "sig", "alg": "RS256",
            "n": number(public.n), "e": number(public.e), **changes}


def load_issuer_keys(document):
    def respond(request):
        assert str(request.url) == ENDPOINTS["jwks_uri"]
        return httpx.Response(200, stream=httpx.ByteStream(json.dumps(document).encode()))

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        keycloak = Keycloak(client)
        keycloak.load_keys()
        return keycloak.keys


def test_issuer_keys_that_are_usable_are_kept_and_others_passed_over(signing_key):
    keys = load_issuer_keys({"keys": [issuer_key(signing_key), issuer_key(signing_key, kid="other", use="enc")]})
    assert {kid: key.public_numbers() for kid, key in keys.items()} == {"test": signing_key.public_key().public_numbers()}


@pytest.mark.parametrize("change, message", [
    (lambda key: {"keys": "none"}, "Malformed issuer keys"),
    (lambda key: {"keys": [key, "text"]}, "Malformed issuer keys"),
    (lambda key: {"keys": [{**key, "kid": ""}]}, "Missing or ambiguous key ID"),
    (lambda key: {"keys": [{**key, "kid": 1}]}, "Missing or ambiguous key ID"),
    (lambda key: {"keys": [key, key]}, "Missing or ambiguous key ID"),
    (lambda key: {"keys": [{**key, "d": "AQAB"}]}, "Private issuer key parameters"),
    (lambda key: {"keys": [{**key, "use": "enc"}]}, "No usable issuer keys"),
    (lambda key: {"keys": []}, "No usable issuer keys"),
], ids=["not a list", "not an object", "no id", "an id that is not text", "one id twice", "a private member",
        "for encryption", "none"])
def test_issuer_keys_that_do_not_fit_are_refused(signing_key, change, message):
    with pytest.raises(LoginError, match=message):
        load_issuer_keys(change(issuer_key(signing_key)))


def test_a_short_issuer_key_is_refused():
    short = rsa.generate_private_key(public_exponent=65537, key_size=1024)
    with pytest.raises(LoginError, match="Issuer key too small"):
        load_issuer_keys({"keys": [issuer_key(short)]})


def token_reply(signing_key, tx, **overrides):
    access = "opaque-access"
    payload = claims(tx.nonce)
    payload["at_hash"] = b64url(hashlib.sha256(access.encode()).digest()[:16])
    token = jwt.encode(payload, signing_key, algorithm="RS256", headers={"kid": "test"})
    return {"id_token": token, "access_token": access, "token_type": "DPoP", "expires_in": 300,
            **overrides}


def ready(client, signing_key, proof=None):
    keycloak = Keycloak(client, proof)
    keycloak.keys = {"test": signing_key.public_key()}
    keycloak.keys_loaded_at = time.monotonic()
    return keycloak


def check_proof(request, jwk):
    """The request carries one proof for the token endpoint, signed by the key `jwk` names."""
    proof, = request.headers.get_list("dpop")
    header = jwt.get_unverified_header(proof)
    assert header == {"typ": "dpop+jwt", "alg": "ES256", "jwk": jwk}
    proved = jwt.decode(proof, jwt.PyJWK.from_dict(jwk).key, algorithms=["ES256"],
                        options={"require": ["htm", "htu", "iat", "jti"]})
    assert set(proved) == {"htm", "htu", "iat", "jti"}
    assert (proved["htm"], proved["htu"]) == ("POST", ENDPOINTS["token_endpoint"])
    assert abs(proved["iat"] - time.time()) < 5 and len(proved["jti"]) >= 22
    return proved["jti"]


@pytest.mark.parametrize("given", [True, False])
def test_token_response(signing_key, given):
    tx = Transaction()
    session_key = SignInKey() if given else None
    seen = []

    def respond(request):
        assert str(request.url) == ENDPOINTS["token_endpoint"]
        assert parse_qs(request.content.decode()) == {
            "grant_type": ["authorization_code"], "client_id": [CLIENT_ID],
            "redirect_uri": [REDIRECT_URI], "code": ["synthetic-code"],
            "code_verifier": [tx.verifier],
        }
        seen.append(check_proof(request, keycloak.proof.jwk))
        return httpx.Response(200, json=token_reply(signing_key, tx))

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        keycloak = ready(client, signing_key, session_key)
        # The key handed in is the one that signs; with none, the sign-in makes its own.
        assert (keycloak.proof is session_key) == given and isinstance(keycloak.proof, SignInKey)
        assert keycloak.redeem("synthetic-code", tx) == (ISSUER, "synthetic")
        assert keycloak.redeem("synthetic-code", tx) == (ISSUER, "synthetic")
    assert len(set(seen)) == 2


def test_each_sign_in_without_a_key_makes_its_own():
    assert Keycloak(None).proof.jwk != Keycloak(None).proof.jwk


@pytest.mark.parametrize("token_type", ["Bearer", "bearer", "", None, "DPoP DPoP", ["DPoP"]])
def test_a_reply_that_is_not_bound_is_refused(signing_key, token_type):
    tx = Transaction()

    def respond(request):
        return httpx.Response(200, json=token_reply(signing_key, tx, token_type=token_type))

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        with pytest.raises(LoginError, match="Invalid access token response"):
            ready(client, signing_key).redeem("synthetic-code", tx)


def test_a_signer_that_fails_ends_the_sign_in_before_any_request(signing_key):
    class Broken:
        def sign(self, endpoint):
            raise ValueError("Hardware signer unavailable")

    def respond(request):
        pytest.fail("Sent a token request without a proof")

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        with pytest.raises(LoginError, match="Could not sign"):
            ready(client, signing_key, Broken()).redeem("synthetic-code", Transaction())


@pytest.mark.parametrize("changes, header", [
    ({"nonce": "other"}, {}),
    ({"nonce": None}, {}),
    ({"iss": "https://untrusted.example"}, {}),
    ({"iss": FOREIGN["keycloak"]}, {}),
    ({"aud": ["other"]}, {}),
    ({"aud": [CLIENT_ID, "other"]}, {}),
    ({"azp": "other"}, {}),
    ({"sub": None}, {}),
    ({"exp": 0}, {}),
    ({"iat": True}, {}),
    ({"nbf": "123"}, {}),
    ({"at_hash": "bad"}, {}),
    ({}, {"kid": "unknown"}),
    ({}, {"jku": "https://untrusted.example/keys"}),
])
def test_invalid_identity(signing_key, changes, header):
    keycloak = Keycloak(None)
    keycloak.keys = {"test": signing_key.public_key()}
    keycloak.keys_loaded_at = time.monotonic()
    token = jwt.encode({**claims("nonce"), **changes}, signing_key, algorithm="RS256",
                       headers={"kid": "test", **header})
    with pytest.raises(LoginError):
        keycloak.validate_id_token(token, "opaque-access", "nonce")


def test_bad_signature_and_algorithm(signing_key):
    keycloak = Keycloak(None)
    keycloak.keys = {"test": signing_key.public_key()}
    keycloak.keys_loaded_at = time.monotonic()
    for key, algorithm in [(rsa.generate_private_key(public_exponent=65537, key_size=2048), "RS256"),
                           (b"z" * 32, "HS256")]:
        token = jwt.encode(claims("nonce"), key, algorithm=algorithm, headers={"kid": "test"})
        with pytest.raises(LoginError):
            keycloak.validate_id_token(token, "opaque-access", "nonce")


# A session renewed with a refresh token -------------------------------------------

def signed_in(client, signing_key, proof=None, **sign_in_claims):
    """A sign-in object after a sign-in that gave the refresh token `refresh-1`."""
    keycloak = ready(client, signing_key, proof)
    tx = Transaction()
    reply = token_reply(signing_key, tx, refresh_token="refresh-1")
    payload = {**jwt.decode(reply["id_token"], options={"verify_signature": False}),
               "sid": "sign-in-1", **sign_in_claims}
    reply["id_token"] = jwt.encode(payload, signing_key, algorithm="RS256", headers={"kid": "test"})
    keycloak.sign_in_reply, keycloak.transaction = reply, tx
    return keycloak


def refreshed(signing_key, number, key=None, headers=None, **changes):
    """Keycloak's reply to a refresh: an ID token with no nonce and the next refresh token."""
    access = f"opaque-access-{number}"
    payload = claims(None)
    del payload["nonce"]
    payload.update(sid="sign-in-1", at_hash=b64url(hashlib.sha256(access.encode()).digest()[:16]))
    reply = {"access_token": access, "token_type": "DPoP", "expires_in": 300,
             "refresh_token": f"refresh-{number}"}
    for name in [name for name in changes if name in reply or name == "id_token"]:
        reply[name] = changes.pop(name)
    payload = {name: value for name, value in {**payload, **changes}.items() if value is not None}
    reply.setdefault("id_token", jwt.encode(payload, key or signing_key, algorithm="RS256",
                                            headers={"kid": "test", **(headers or {})}))
    return {name: value for name, value in reply.items() if value is not None}


def test_a_refresh_sends_the_latest_refresh_token_with_a_proof_from_the_session_key(signing_key):
    session_key = SignInKey()
    forms, proofs = [], []

    def respond(request):
        assert request.method == "POST" and str(request.url) == ENDPOINTS["token_endpoint"]
        proofs.append(check_proof(request, session_key.jwk))
        form = parse_qs(request.content.decode())
        forms.append(form)
        if form["grant_type"] == ["authorization_code"]:
            return httpx.Response(200, json=keycloak.sign_in_reply)
        return httpx.Response(200, json=refreshed(signing_key, len(forms)))

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        keycloak = signed_in(client, signing_key, session_key)
        assert keycloak.refresh_token is None
        assert keycloak.redeem("synthetic-code", keycloak.transaction) == (ISSUER, "synthetic")
        assert (keycloak.subject, keycloak.session, keycloak.refresh_token) == (
            "synthetic", "sign-in-1", "refresh-1")
        assert keycloak.refresh() == (ISSUER, "synthetic")
        assert keycloak.refresh() == (ISSUER, "synthetic")
    assert forms[1:] == [
        {"grant_type": ["refresh_token"], "client_id": [CLIENT_ID], "refresh_token": ["refresh-1"]},
        {"grant_type": ["refresh_token"], "client_id": [CLIENT_ID], "refresh_token": ["refresh-2"]},
    ]
    assert keycloak.refresh_token == "refresh-3" and len(set(proofs)) == 3


@pytest.mark.parametrize("changes", [
    {"sub": "another-person"}, {"sub": None}, {"sub": ""},
    {"sid": "another-sign-in"}, {"sid": None}, {"sid": ""}, {"sid": 7}, {"sid": ["sign-in-1"]},
    {"iss": "https://untrusted.example"}, {"iss": FOREIGN["keycloak"]},
    {"aud": ["other"]}, {"aud": [CLIENT_ID, "other"]},
    {"azp": "other"}, {"exp": 0}, {"at_hash": "bad"},
    {"key": rsa.generate_private_key(public_exponent=65537, key_size=2048)},
    {"headers": {"kid": "unknown"}}, {"id_token": None}, {"id_token": "not.a.token"},
    {"token_type": "Bearer"}, {"token_type": None}, {"expires_in": 301}, {"access_token": ""},
    {"refresh_token": None}, {"refresh_token": ""}, {"refresh_token": 7}, {"refresh_token": "caf\u00e9"},
])
def test_a_refresh_reply_that_fails_a_check_is_refused_and_nothing_is_kept(signing_key, changes):
    def respond(request):
        if b"authorization_code" in request.content:
            return httpx.Response(200, json=keycloak.sign_in_reply)
        return httpx.Response(200, json=refreshed(signing_key, 2, **changes))

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        keycloak = signed_in(client, signing_key)
        keycloak.redeem("synthetic-code", keycloak.transaction)
        with pytest.raises(LoginError) as caught:
            keycloak.refresh()
    assert type(caught.value) is LoginError
    assert (keycloak.subject, keycloak.session, keycloak.refresh_token) == ("synthetic", "sign-in-1", "refresh-1")


def test_a_refreshed_id_token_is_not_accepted_as_a_sign_in(signing_key):
    """The sign-in still needs its nonce: only `refresh` may do without one."""
    tx = Transaction()

    def respond(request):
        return httpx.Response(200, json=refreshed(signing_key, 2))

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        keycloak = ready(client, signing_key)
        with pytest.raises(LoginError):
            keycloak.redeem("synthetic-code", tx)
    assert (keycloak.subject, keycloak.session, keycloak.refresh_token) == (None, None, None)


@pytest.mark.parametrize("reply, sign_in", [
    ({"refresh_token": None}, {}),
    ({}, {"sid": None}),
    ({}, {"sid": 7}),
])
def test_a_sign_in_without_a_refresh_token_or_a_session_cannot_be_refreshed(signing_key, reply, sign_in):
    requests = []

    def respond(request):
        requests.append(request)
        return httpx.Response(200, json={name: value for name, value in keycloak.sign_in_reply.items()
                                         if reply.get(name, value) is not None})

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        keycloak = signed_in(client, signing_key, **sign_in)
        if sign_in:
            payload = jwt.decode(keycloak.sign_in_reply["id_token"], options={"verify_signature": False})
            payload = {name: value for name, value in payload.items() if sign_in.get(name, value) is not None}
            keycloak.sign_in_reply["id_token"] = jwt.encode(payload, signing_key, algorithm="RS256",
                                                            headers={"kid": "test"})
        assert keycloak.redeem("synthetic-code", keycloak.transaction) == (ISSUER, "synthetic")
        with pytest.raises(LoginError, match="No refresh token"):
            keycloak.refresh()
    assert len(requests) == 1


def test_a_signer_that_fails_ends_a_refresh_before_any_request(signing_key):
    class Breaks(SignInKey):
        broken = False

        def sign(self, endpoint):
            if self.broken:
                raise ValueError("Hardware signer unavailable")
            return super().sign(endpoint)

    requests = []

    def respond(request):
        requests.append(request)
        return httpx.Response(200, json=keycloak.sign_in_reply)

    key = Breaks()
    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        keycloak = signed_in(client, signing_key, key)
        keycloak.redeem("synthetic-code", keycloak.transaction)
        key.broken = True
        with pytest.raises(SignerFailed):
            keycloak.refresh()
    assert len(requests) == 1 and keycloak.refresh_token == "refresh-1"


@pytest.mark.parametrize("answer, unavailable", [
    (httpx.Response(500), True), (httpx.Response(503), True), (httpx.ConnectError("refused"), True),
    (httpx.ReadTimeout("slow"), True), (ConnectionResetError(), True),
    (httpx.Response(400, json={"error": "invalid_grant", "error_description": "User disabled"}), False),
    (httpx.Response(401), False),
])
def test_a_refresh_tells_a_service_that_cannot_be_reached_from_one_that_refuses(signing_key, answer, unavailable):
    def respond(request):
        if b"authorization_code" in request.content:
            return httpx.Response(200, json=keycloak.sign_in_reply)
        if isinstance(answer, Exception):
            raise answer
        return answer

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        keycloak = signed_in(client, signing_key)
        keycloak.redeem("synthetic-code", keycloak.transaction)
        with pytest.raises(LoginError) as caught:
            keycloak.refresh()
    assert (type(caught.value) is LoginUnavailable) == unavailable
    assert "User disabled" not in str(caught.value)
    assert keycloak.refresh_token == "refresh-1"


@pytest.mark.parametrize("failure", [httpx.Response(503), httpx.ConnectError("refused"), ConnectionResetError()])
def test_a_refresh_whose_reply_could_not_be_checked_keeps_the_new_refresh_token(signing_key, failure):
    """Keycloak answered and replaced the refresh token; then its keys could not be fetched."""
    sent = []

    def respond(request):
        if request.method == "GET":
            if isinstance(failure, Exception):
                raise failure
            return failure
        if b"authorization_code" in request.content:
            return httpx.Response(200, json=keycloak.sign_in_reply)
        sent.append(request.content)
        return httpx.Response(200, json=refreshed(signing_key, len(sent) + 1))

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        keycloak = signed_in(client, signing_key)
        keycloak.redeem("synthetic-code", keycloak.transaction)
        for _ in range(2):
            # The keys are old enough to be fetched again, as at every second renewal,
            # and the broker's next try comes 15 seconds later.
            keycloak.keys_loaded_at = float("-inf")
            with pytest.raises(LoginUnavailable):
                keycloak.refresh()
    # The second try sent the token the first reply brought, not the one Keycloak had replaced.
    assert b"refresh_token=refresh-2" in sent[1] and keycloak.refresh_token == "refresh-3"


class FakeKeycloak:
    def __init__(self):
        self.redemptions = []

    def discover(self):
        pass

    def redeem(self, code, transaction):
        self.redemptions.append(code)
        return ISSUER, "synthetic"


def test_port_conflict_never_opens_browser():
    keycloak = FakeKeycloak()
    with CallbackServer(keycloak, Transaction()), pytest.raises(OSError):
        login(keycloak, lambda _: pytest.fail("opened browser with an unavailable port"))


def test_listener_rejects_then_redeems_at_most_once(capsys):
    keycloak = FakeKeycloak()
    with ThreadPoolExecutor(max_workers=3) as pool:
        def open_browser(url):
            fields = parse_qs(urlsplit(url).query)
            response_url = REDIRECT_URI + "?" + urlencode({
                "state": fields["state"][0], "iss": ISSUER, "code": "test-code-do-not-log",
            })

            def get(url, **kwargs):
                try:
                    return httpx.get(url, trust_env=False, **kwargs)
                except httpx.TransportError:
                    return None  # The listener may close before processing a replay.

            def browser():
                invalid = get(response_url + "&code=duplicate")
                assert invalid.status_code == 400
                assert invalid.headers["Referrer-Policy"] == "no-referrer"
                assert "test-code-do-not-log" not in invalid.text
                assert get(response_url, headers={"Host": "localhost:8766"}).status_code == 400
                return [pool.submit(get, response_url), pool.submit(get, response_url)]

            nonlocal result
            result = pool.submit(browser)
            return True

        result = None
        assert login(keycloak, open_browser) == (ISSUER, "synthetic")
        responses = [future.result() for future in result.result()]
        assert sum(response is not None and response.status_code == 200 for response in responses) == 1
    assert keycloak.redemptions == ["test-code-do-not-log"]
    assert capsys.readouterr() == ("", "")


def test_a_listener_that_has_its_answer_redeems_no_second_one():
    keycloak, transaction = FakeKeycloak(), Transaction()
    with ThreadPoolExecutor(max_workers=1) as pool, CallbackServer(keycloak, transaction) as server:
        server.consumed = True
        server.timeout = 5
        answer = pool.submit(httpx.get, f"http://{HOST}{callback(transaction)}", trust_env=False)
        server.handle_request()
        assert answer.result().status_code == 400
    assert keycloak.redemptions == []


def test_duplicate_claim_and_missing_nonce(signing_key):
    import json

    keycloak = Keycloak(None)
    keycloak.keys = {"test": signing_key.public_key()}
    keycloak.keys_loaded_at = time.monotonic()
    payload = claims("nonce")
    del payload["nonce"]
    encoded = json.dumps(payload).encode()
    for raw in (encoded, encoded[:-1] + b', "nonce":"nonce", "nonce":"nonce"}'):
        token = jwt.api_jws.encode(raw, signing_key, algorithm="RS256", headers={"kid": "test"})
        with pytest.raises(LoginError):
            keycloak.validate_id_token(token, "opaque-access", "nonce")


def test_correlated_error_consumes_without_redemption():
    keycloak = FakeKeycloak()
    with ThreadPoolExecutor(max_workers=1) as pool:
        def open_browser(url):
            state = parse_qs(urlsplit(url).query)["state"][0]
            target = REDIRECT_URI + "?" + urlencode({
                "state": state, "iss": ISSUER, "error": "access_denied",
            })
            nonlocal result
            result = pool.submit(httpx.get, target, trust_env=False)
            return True

        result = None
        with pytest.raises(LoginError, match="Login denied"):
            login(keycloak, open_browser)
        assert result.result().status_code == 400
    assert not keycloak.redemptions


@pytest.mark.parametrize("failure", [SignerFailed("no proof"), LoginUnavailable("no answer"), LoginError("bad reply")])
def test_what_went_wrong_while_the_code_was_redeemed_is_what_the_sign_in_raises(failure):
    """The browser is told only that the sign-in failed."""
    class Failing(FakeKeycloak):
        def redeem(self, code, transaction):
            raise failure

    with ThreadPoolExecutor(max_workers=1) as pool:
        def open_browser(url):
            state = parse_qs(urlsplit(url).query)["state"][0]
            answers.append(pool.submit(httpx.get, REDIRECT_URI + "?" + urlencode({
                "state": state, "iss": ISSUER, "code": "test-code"}), trust_env=False))
            return True

        answers = []
        with pytest.raises(LoginError) as caught:
            login(Failing(), open_browser)
        assert caught.value is failure
        answer = answers[0].result()
        assert (answer.status_code, answer.text) == (400, "Login failed. You can close this tab.")


def test_a_connection_lost_while_the_code_is_redeemed_is_no_refusal():
    """The HTTP library lets some connection errors through as they are."""
    class Lost(FakeKeycloak):
        def redeem(self, code, transaction):
            raise ConnectionResetError

    with ThreadPoolExecutor(max_workers=1) as pool:
        def open_browser(url):
            state = parse_qs(urlsplit(url).query)["state"][0]
            answers.append(pool.submit(httpx.get, REDIRECT_URI + "?" + urlencode({
                "state": state, "iss": ISSUER, "code": "test-code"}), trust_env=False))
            return True

        answers = []
        with pytest.raises(LoginUnavailable):
            login(Lost(), open_browser)
        assert answers[0].result().status_code == 400


def test_a_keycloak_that_is_not_as_expected_is_told_from_one_that_does_not_answer():
    class Described(FakeKeycloak):
        def discover(self):
            raise self.failure

    keycloak = Described()
    keycloak.failure = LoginError("Issuer metadata does not match the lab profile")
    with pytest.raises(IssuerMismatch, match="does not match the lab profile"):
        login(keycloak)
    keycloak.failure = LoginUnavailable("no answer")
    with pytest.raises(LoginUnavailable):
        login(keycloak)


def test_the_realm_makes_keycloak_require_a_proof_and_issue_one_use_refresh_tokens_for_an_hour():
    """Read from the realm file, because the live tests that show it do not run in CI."""
    import json
    from pathlib import Path

    realm = json.loads((Path(__file__).resolve().parents[1] / "realm.json").read_text())
    client, = realm["clients"]
    assert client["clientId"] == CLIENT_ID and client["publicClient"] is True
    assert client["attributes"]["dpop.bound.access.tokens"] == "true"
    # A refresh token is issued, replaced at each use, and the sign-in ends after an hour.
    assert client["attributes"]["use.refresh.tokens"] == "true"
    assert realm["revokeRefreshToken"] is True and realm["refreshTokenMaxReuse"] == 0
    assert realm["ssoSessionMaxLifespan"] == 3600
