"""Protocol checks against the disposable Keycloak realm when LAB_TLS_DIR is set."""

import base64
import hashlib
import json
import os
from html.parser import HTMLParser
from urllib.parse import parse_qsl, urlsplit

import httpx
import jwt
import pytest

from oidc import (CLIENT_ID, ENDPOINTS, ISSUER, REDIRECT_URI, Keycloak, LoginError, SignInKey,
                  Transaction, tls_client)

LAB_TLS_DIR = os.environ.get("LAB_TLS_DIR")
pytestmark = pytest.mark.skipif(not LAB_TLS_DIR, reason="set LAB_TLS_DIR for live Keycloak checks")


class LoginForm(HTMLParser):
    action = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "form" and attrs.get("id") == "kc-form-login":
            self.action = attrs.get("action")


@pytest.fixture
def client():
    with tls_client(os.path.join(LAB_TLS_DIR, "ca.pem")) as client:
        yield client


def authorize(client, transaction, **changes):
    params = dict(parse_qsl(urlsplit(transaction.authorization_url()).query))
    params.update(changes)
    return client.get(ENDPOINTS["authorization_endpoint"],
                      params={key: value for key, value in params.items() if value is not None})


def obtain_code(client, transaction, username="synthetic-employee"):
    response = authorize(client, transaction)
    if response.status_code == 200:
        form = LoginForm()
        form.feed(response.text)
        assert form.action and form.action.startswith(ISSUER + "/login-actions/authenticate?")
        response = client.post(form.action, data={
            "username": username, "password": "synthetic-local-only",
        })
    assert response.status_code == 302
    destination = urlsplit(response.headers["location"])
    assert destination._replace(query="").geturl() == REDIRECT_URI
    callback = dict(parse_qsl(destination.query))
    assert callback.get("state") == transaction.state and callback.get("iss") == ISSUER
    assert "error" not in callback and "code" in callback
    return callback["code"]


def test_live_discovery_and_invalid_tls(client):
    Keycloak(client).discover()
    with httpx.Client(trust_env=False, timeout=5) as untrusted:
        with pytest.raises(LoginError, match="Issuer request failed"):
            Keycloak(untrusted).discover()


@pytest.mark.parametrize("redirect", [
    "http://localhost:8766/callback",
    "http://127.0.0.1:8767/callback",
    "http://127.0.0.1:8766/other",
])
def test_live_redirect_registration(client, redirect):
    response = authorize(client, Transaction(), redirect_uri=redirect)
    assert response.status_code == 400 and "location" not in response.headers


@pytest.mark.parametrize("method, challenge", [("plain", "a" * 43), (None, None)])
def test_live_pkce_required(client, method, challenge):
    response = authorize(client, Transaction(), code_challenge_method=method, code_challenge=challenge)
    assert response.status_code == 302
    params = dict(parse_qsl(urlsplit(response.headers["location"]).query))
    assert "error" in params and "code" not in params


@pytest.mark.parametrize("change", [
    {"code_verifier": "a" * 43},
    {"code_verifier": None},
    {"redirect_uri": "http://127.0.0.1:8766/other"},
    {"client_id": "account"},
])
def test_live_code_binding(client, change):
    transaction = Transaction()
    code = obtain_code(client, transaction)
    data = {"grant_type": "authorization_code", "client_id": CLIENT_ID, "code": code,
            "redirect_uri": REDIRECT_URI, "code_verifier": transaction.verifier}
    data.update(change)
    # With a valid proof, so that the refusal is for the change and not for a missing proof.
    response = client.post(ENDPOINTS["token_endpoint"], headers=proof_header(SignInKey()),
                           data={key: value for key, value in data.items() if value is not None})
    assert response.status_code in (400, 401)
    assert "access_token" not in response.json() and "id_token" not in response.json()
    assert "DPoP" not in response.json().get("error_description", "")


def proof_header(key, endpoint=ENDPOINTS["token_endpoint"]):
    return {"DPoP": key.sign(endpoint)}


def redeem_raw(client, headers):
    transaction = Transaction()
    return client.post(ENDPOINTS["token_endpoint"], headers=headers, data={
        "grant_type": "authorization_code", "client_id": CLIENT_ID, "redirect_uri": REDIRECT_URI,
        "code": obtain_code(client, transaction), "code_verifier": transaction.verifier})


@pytest.mark.parametrize("headers", [
    {},
    proof_header(SignInKey(), ENDPOINTS["authorization_endpoint"]),
    {"DPoP": "not-a-proof"},
])
def test_live_sign_in_without_a_valid_proof_is_refused(client, headers):
    response = redeem_raw(client, headers)
    assert response.status_code == 400
    assert not {"access_token", "id_token", "refresh_token"} & response.json().keys()
    assert "DPoP" in response.json()["error_description"]


def test_live_tokens_name_the_key_that_signed_in(client):
    key = SignInKey()
    reply = redeem_raw(client, proof_header(key))
    assert reply.status_code == 200
    tokens = reply.json()
    canonical = json.dumps({name: key.jwk[name] for name in ("crv", "kty", "x", "y")},
                           separators=(",", ":"), sort_keys=True).encode()
    thumbprint = base64.urlsafe_b64encode(hashlib.sha256(canonical).digest()).rstrip(b"=").decode()
    # The only place the lab reads Keycloak's access token: evidence of the binding.
    access = jwt.decode(tokens["access_token"], options={"verify_signature": False})
    assert tokens["token_type"] == "DPoP" and access["cnf"]["jkt"] == thumbprint
    # Refresh tokens stay off until the broker renews sessions.
    assert "refresh_token" not in tokens


def test_live_token_and_code_replay(client):
    keycloak = Keycloak(client)
    keycloak.discover()
    transaction = Transaction()
    code = obtain_code(client, transaction)
    assert keycloak.redeem(code, transaction)[0] == ISSUER
    with pytest.raises(LoginError, match="Issuer request failed"):
        keycloak.redeem(code, transaction)


@pytest.mark.parametrize(("username", "subject"), [
    ("synthetic-employee", "9ae7b8d8-cb6a-49f3-924c-2d73c8bd5b95"),
    ("synthetic-analyst", "4c1f0e52-7b3a-4d86-9e2f-6a8d5c3b1f70"),
])
def test_live_each_user_signs_in_as_themselves(username, subject):
    # A client of its own, so that one user's browser session is not reused for the other.
    with tls_client(os.path.join(LAB_TLS_DIR, "ca.pem")) as client:
        keycloak = Keycloak(client)
        keycloak.discover()
        transaction = Transaction()
        assert keycloak.redeem(obtain_code(client, transaction, username), transaction) == (ISSUER, subject)
