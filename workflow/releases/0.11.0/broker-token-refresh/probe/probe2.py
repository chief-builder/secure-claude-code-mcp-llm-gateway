"""Throwaway probe, second part: a second sign-in from the same browser."""

import base64
import hashlib
import html
import re
import secrets
import time
from urllib.parse import parse_qs, urlencode, urlsplit

import httpx
import jwt
from cryptography.hazmat.primitives.asymmetric import ec

ROOT = "http://127.0.0.1:8090"
BASE = ROOT + "/realms/probe/protocol/openid-connect"
TOKEN = BASE + "/token"
CLIENT = "macos-oauth-client"
REDIRECT = "http://127.0.0.1:8766/callback"
ADMIN = ("probe-admin", "probe-admin-local-only")
http = httpx.Client(trust_env=False, follow_redirects=False, timeout=10)
NAME = re.compile(r"[A-Za-z0-9._-]{1,128}")


def b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


class Key:
    def __init__(self):
        self.key = ec.generate_private_key(ec.SECP256R1())
        n = self.key.public_key().public_numbers()
        self.jwk = {"kty": "EC", "crv": "P-256", "x": b64(n.x.to_bytes(32, "big")),
                    "y": b64(n.y.to_bytes(32, "big"))}

    def proof(self):
        claims = {"htm": "POST", "htu": TOKEN, "iat": int(time.time()), "jti": secrets.token_urlsafe(24)}
        return jwt.encode(claims, self.key, algorithm="ES256", headers={"typ": "dpop+jwt", "jwk": self.jwk})


def sign_in(key, user="synthetic-employee", browser=None, **extra):
    nonce, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    query = urlencode({"client_id": CLIENT, "redirect_uri": REDIRECT, "response_type": "code",
                       "scope": "openid", "state": "s", "nonce": nonce, "code_challenge_method": "S256",
                       "code_challenge": b64(hashlib.sha256(verifier.encode()).digest()), **extra})
    # `browser` is a cookie jar kept between sign-ins, as a browser keeps one.
    page = http.get(BASE + "/auth?" + query, cookies=browser)
    if page.status_code == 302 and "code=" in page.headers.get("location", ""):
        print("   Keycloak did not ask for the password: the browser's session was reused")
        reply = page
    else:
        jar = {**(browser or {}), **dict(page.cookies)}
        action = html.unescape(re.search(r'<form[^>]*action="([^"]+)"', page.text).group(1))
        reply = http.post(action, cookies=jar, data={"username": user, "password": "synthetic-local-only"})
        assert reply.status_code == 302, (reply.status_code, reply.text[:300])
        if browser is not None:
            browser.update(jar)
            browser.update(dict(reply.cookies))
    code = parse_qs(urlsplit(reply.headers["location"]).query)["code"][0]
    r = http.post(TOKEN, headers={"DPoP": key.proof()}, data={
        "grant_type": "authorization_code", "client_id": CLIENT, "redirect_uri": REDIRECT,
        "code": code, "code_verifier": verifier})
    assert r.status_code == 200, r.text
    return r.json()


def refresh(key, token):
    r = http.post(TOKEN, headers={"DPoP": key.proof()}, data={
        "grant_type": "refresh_token", "client_id": CLIENT, "refresh_token": token})
    return r.status_code, r.json()


def claims(token):
    return jwt.decode(token, options={"verify_signature": False})


def show(label, body):
    print(f"\n{label}")
    print("   reply fields:", {k: (v if not k.endswith("token") else "<token>") for k, v in body.items()})
    for name in ("id_token", "refresh_token"):
        if name in body:
            c = claims(body[name])
            c = {k: ("<" + type(v).__name__ + ">" if k in ("sub", "at_hash", "email", "name", "given_name",
                 "family_name", "preferred_username") else v) for k, v in c.items()}
            print(f"   {name} header:", jwt.get_unverified_header(body[name]))
            print(f"   {name} claims:", c, "| life:", c.get("exp", 0) - c.get("iat", 0))


def admin():
    r = http.post(ROOT + "/realms/master/protocol/openid-connect/token", data={
        "grant_type": "password", "client_id": "admin-cli", "username": ADMIN[0], "password": ADMIN[1]})
    assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["access_token"]}


def user_id(name):
    r = http.get(ROOT + "/admin/realms/probe/users", params={"username": name, "exact": "true"}, headers=admin())
    return r.json()[0]["id"]




def shape(value):
    """The characters of an identifier by kind, not the identifier."""
    return re.sub(r"[0-9a-f]", "h", re.sub(r"[g-zG-Z]", "a", value))


print("===== 5. two sign-ins from one browser, each with its own key =====")
browser = {}
first, second = sign_in(Key(), browser=browser), sign_in(Key(), browser=browser)
one, two = claims(first["id_token"]), claims(second["id_token"])
print("   sid the same in both:", one["sid"] == two["sid"])
print("   claims of the first ID token: ", sorted(one))
print("   claims of the second ID token:", sorted(two))
print("   claims whose value differs:", sorted(k for k in set(one) | set(two) if one.get(k) != two.get(k)))
status, renewed = refresh(Key(), first["refresh_token"])
r1, r2 = claims(first["refresh_token"]), claims(second["refresh_token"])
print("   refresh token claims:", sorted(r1), "| differing:", sorted(k for k in set(r1) | set(r2) if r1.get(k) != r2.get(k)))

print("\n===== 6. the form of the identifiers =====")
for name in ("jti", "sid"):
    print(f"   {name}: {shape(one[name])} | fits the authorization server's pattern: {bool(NAME.fullmatch(one[name]))}")

print("\n===== 7. the second sign-in asks Keycloak to make the person sign in again (prompt=login) =====")
browser = {}
key = Key()
first = sign_in(key, browser=browser)
second = sign_in(Key(), browser=browser, prompt="login")
print("   sid the same in both:", claims(first["id_token"])["sid"] == claims(second["id_token"])["sid"])
status, body = refresh(key, first["refresh_token"])
print(f"   the first sign-in's refresh token afterwards: {status} {body if status != 200 else '<accepted>'}")
