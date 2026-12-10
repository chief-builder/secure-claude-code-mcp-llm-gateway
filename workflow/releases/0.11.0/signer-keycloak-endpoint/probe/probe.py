"""Throwaway probe: does Keycloak bind a public client's refresh token to a DPoP key?"""

import base64
import hashlib
import html
import json
import re
import secrets
import sys
import time
from urllib.parse import parse_qs, urlencode, urlsplit

import httpx
import jwt
from cryptography.hazmat.primitives.asymmetric import ec

BASE = "http://127.0.0.1:8090/realms/probe/protocol/openid-connect"
TOKEN = BASE + "/token"
REDIRECT = "http://127.0.0.1:8766/callback"
http = httpx.Client(trust_env=False, follow_redirects=False, timeout=10)


def b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


class Key:
    def __init__(self):
        self.key = ec.generate_private_key(ec.SECP256R1())
        n = self.key.public_key().public_numbers()
        self.jwk = {"kty": "EC", "crv": "P-256", "x": b64(n.x.to_bytes(32, "big")),
                    "y": b64(n.y.to_bytes(32, "big"))}
        canon = json.dumps({k: self.jwk[k] for k in ("crv", "kty", "x", "y")},
                           separators=(",", ":"), sort_keys=True).encode()
        self.jkt = b64(hashlib.sha256(canon).digest())

    def proof(self, nonce=None, htu=TOKEN):
        claims = {"htm": "POST", "htu": htu, "iat": int(time.time()), "jti": secrets.token_urlsafe(24)}
        if nonce:
            claims["nonce"] = nonce
        return jwt.encode(claims, self.key, algorithm="ES256", headers={"typ": "dpop+jwt", "jwk": self.jwk})


def code_for(client_id, nonce, verifier):
    """Sign in through the real login form, without a browser."""
    query = urlencode({"client_id": client_id, "redirect_uri": REDIRECT, "response_type": "code",
                       "scope": "openid", "state": "s", "nonce": nonce, "code_challenge_method": "S256",
                       "code_challenge": b64(hashlib.sha256(verifier.encode()).digest())})
    page = http.get(BASE + "/auth?" + query)
    cookies = "; ".join(f"{k}={v}" for k, v in page.cookies.items())
    action = html.unescape(re.search(r'<form[^>]*action="([^"]+)"', page.text).group(1))
    reply = http.post(action, headers={"Cookie": cookies},
                      data={"username": "synthetic-employee", "password": "synthetic-local-only"})
    assert reply.status_code == 302, (reply.status_code, reply.text[:300])
    return parse_qs(urlsplit(reply.headers["location"]).query)["code"][0]


def token(data, proof=None):
    r = http.post(TOKEN, data=data, headers={"DPoP": proof} if proof else {})
    try:
        body = r.json()
    except ValueError:
        body = {"raw": r.text[:200]}
    return r, body


def claims(tok):
    return jwt.decode(tok, options={"verify_signature": False})


def show(label, r, body):
    extra = {k: body[k] for k in ("error", "error_description", "token_type", "expires_in",
                                  "refresh_expires_in", "scope") if k in body}
    hdr = {k: v for k, v in r.headers.items() if k.lower() in ("dpop-nonce", "www-authenticate")}
    print(f"{label}: {r.status_code} {extra} {hdr if hdr else ''}")
    for name in ("access_token", "id_token", "refresh_token"):
        if name in body:
            c = claims(body[name])
            keep = {k: c[k] for k in ("typ", "cnf", "nonce", "exp", "iat", "sid", "auth_time") if k in c}
            if "exp" in c and "iat" in c:
                keep["life"] = c["exp"] - c["iat"]
            print(f"    {name}: {keep}")


def run(client_id):
    print(f"\n===== client '{client_id}' =====")
    key, other = Key(), Key()
    print("key jkt:", key.jkt)

    def redeem(proof):
        nonce, verifier = secrets.token_urlsafe(16), secrets.token_urlsafe(32)
        code = code_for(client_id, nonce, verifier)
        r, body = token({"grant_type": "authorization_code", "client_id": client_id,
                         "redirect_uri": REDIRECT, "code": code, "code_verifier": verifier}, proof)
        return nonce, r, body

    _, r, body = redeem(None)
    show("1 redeem code, no proof", r, body)
    unbound_refresh = body.get("refresh_token")

    nonce, r, body = redeem(key.proof())
    show("2 redeem code, with proof", r, body)
    print("    sign-in nonce was:", nonce)
    refresh = body["refresh_token"]

    def refresh_with(tok, proof):
        return token({"grant_type": "refresh_token", "client_id": client_id, "refresh_token": tok}, proof)

    show("3 refresh, no proof", *refresh_with(refresh, None))
    show("4 refresh, proof from another key", *refresh_with(refresh, other.proof()))
    show("5 refresh, proof for a wrong address", *refresh_with(refresh, key.proof(htu=BASE + "/auth")))
    r, body = refresh_with(refresh, key.proof())
    show("6 refresh, proof from the right key", r, body)
    if "id_token" in body:
        print("    refreshed id_token has nonce:", claims(body["id_token"]).get("nonce"), "| same as sign-in:",
              claims(body["id_token"]).get("nonce") == nonce)
    newer = body.get("refresh_token")
    show("7 the used refresh token again, right key", *refresh_with(refresh, key.proof()))
    if newer:
        show("8 the newer refresh token after that", *refresh_with(newer, key.proof()))
    if unbound_refresh:
        show("9 refresh token from the sign-in without a proof, no proof", *refresh_with(unbound_refresh, None))
    return key, client_id


def session_end():
    print("\n===== session length (ssoSessionMaxLifespan 75 s) =====")
    key = Key()
    nonce, verifier = secrets.token_urlsafe(16), secrets.token_urlsafe(32)
    start = time.time()
    code = code_for("bound", nonce, verifier)
    r, body = token({"grant_type": "authorization_code", "client_id": "bound", "redirect_uri": REDIRECT,
                     "code": code, "code_verifier": verifier}, key.proof())
    show("sign-in", r, body)
    refresh = body["refresh_token"]
    for wait in (30, 60, 80):
        time.sleep(max(0, start + wait - time.time()))
        r, body = token({"grant_type": "refresh_token", "client_id": "bound", "refresh_token": refresh}, key.proof())
        show(f"refresh at {int(time.time() - start)} s", r, body)
        refresh = body.get("refresh_token", refresh)


for name in ("bound", "optional"):
    run(name)
if "--session" in sys.argv:
    session_end()
