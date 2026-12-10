"""Throwaway probe: what a refreshed ID token carries, and what ends a refresh."""

import base64
import hashlib
import html
import json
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


def sign_in(key, user="synthetic-employee"):
    nonce, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    query = urlencode({"client_id": CLIENT, "redirect_uri": REDIRECT, "response_type": "code",
                       "scope": "openid", "state": "s", "nonce": nonce, "code_challenge_method": "S256",
                       "code_challenge": b64(hashlib.sha256(verifier.encode()).digest())})
    page = http.get(BASE + "/auth?" + query)
    cookies = "; ".join(f"{k}={v}" for k, v in page.cookies.items())
    action = html.unescape(re.search(r'<form[^>]*action="([^"]+)"', page.text).group(1))
    reply = http.post(action, headers={"Cookie": cookies},
                      data={"username": user, "password": "synthetic-local-only"})
    assert reply.status_code == 302, (reply.status_code, reply.text[:300])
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


print("===== 1. what the ID tokens carry =====")
key = Key()
first = sign_in(key)
show("sign-in", first)
time.sleep(2)
status, second = refresh(key, first["refresh_token"])
show(f"first refresh ({status})", second)
time.sleep(2)
status, third = refresh(key, second["refresh_token"])
show(f"second refresh ({status})", third)
ids = [claims(t["id_token"]) for t in (first, second, third)]
print("\n   jti of the three ID tokens all differ:", len({c.get("jti") for c in ids}) == 3,
      "| sid all the same:", len({c.get("sid") for c in ids}) == 1,
      "| auth_time all the same:", len({c.get("auth_time") for c in ids}) == 1,
      "| iat:", [c["iat"] - ids[0]["iat"] for c in ids])

print("\n===== 2. the user is disabled at Keycloak during the session =====")
uid = user_id("synthetic-employee")
r = http.put(ROOT + f"/admin/realms/probe/users/{uid}", headers=admin(), json={"enabled": False})
print("   disable:", r.status_code)
status, body = refresh(key, third["refresh_token"])
print(f"   refresh after disabling: {status} {body if status != 200 else '<accepted>'}")
r = http.put(ROOT + f"/admin/realms/probe/users/{uid}", headers=admin(), json={"enabled": True})
print("   enable again:", r.status_code)
status, body = refresh(key, third["refresh_token"])
print(f"   the same refresh token after enabling again: {status} {body if status != 200 else '<accepted>'}")

print("\n===== 3. an administrator ends the session =====")
key = Key()
tokens = sign_in(key, "synthetic-analyst")
sid = claims(tokens["id_token"])["sid"]
r = http.delete(ROOT + f"/admin/realms/probe/sessions/{sid}", headers=admin())
print("   delete session:", r.status_code)
status, body = refresh(key, tokens["refresh_token"])
print(f"   refresh after that: {status} {body if status != 200 else '<accepted>'}")

print("\n===== 4. two sign-ins by one person =====")
a, b = sign_in(Key(), "synthetic-analyst"), sign_in(Key(), "synthetic-analyst")
print("   sid differs between two sign-ins:", claims(a["id_token"])["sid"] != claims(b["id_token"])["sid"])
