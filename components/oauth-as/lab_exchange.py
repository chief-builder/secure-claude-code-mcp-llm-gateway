"""Disposable browser-to-exchange probe. Prints outcome codes only."""

import argparse
import json
import os
import secrets
import sys
import time
from pathlib import Path

import httpx
import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

import lab_addresses
import windows_private
from exchange import ACCESS, ASSERTION, ASSERTION_TYPE, CLIENT, GRANT, SCOPE, TARGET
from foundation import CANDIDATE, EXCHANGE_CLIENT_JWKS, ISSUER, public_jwk

from login import login
from oidc import Keycloak, LoginError, tls_client


class ExchangeLogin(Keycloak):
    def validate_id_token(self, token, access_token, nonce, **renewal):
        identity = super().validate_id_token(token, access_token, nonce, **renewal)
        self.subject_token = token
        self.upstream_access_token = access_token
        return identity


def new_key_file(client_dir):
    """The client's folder and its empty key file, for their owner alone from the moment they exist."""
    if sys.platform == "win32":
        windows_private.make_private_folder(client_dir)
        return windows_private.create_private_file(client_dir / "assertion.key")
    client_dir.mkdir(mode=0o700)
    return os.fdopen(os.open(client_dir / "assertion.key", os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb")


def provision(client_dir, as_keys):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    with new_key_file(client_dir) as target:
        target.write(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                       serialization.NoEncryption()))
    with (as_keys / EXCHANGE_CLIENT_JWKS).open("x") as target:
        json.dump({"keys": [public_jwk(key.public_key())]}, target)


def read_client_key(client_dir):
    """The client key's bytes, if the folder and the file are their owner's alone."""
    if sys.platform == "win32":
        return windows_private.read_private(client_dir, "assertion.key", 65537)
    key_file = client_dir / "assertion.key"
    directory = client_dir.lstat()
    info = key_file.lstat()
    if (directory.st_uid != os.getuid() or directory.st_mode & 0o777 != 0o700
            or client_dir.is_symlink() or info.st_uid != os.getuid()
            or info.st_mode & 0o777 != 0o600 or not key_file.is_file()
            or key_file.is_symlink() or info.st_nlink != 1):
        raise ValueError
    return key_file.read_bytes()


def probe(args):
    key = serialization.load_pem_private_key(read_client_key(args.client_dir), password=None)
    kid = public_jwk(key.public_key())["kid"]
    with tls_client(args.keycloak_ca) as upstream, tls_client(args.as_ca) as client:
        keycloak = ExchangeLogin(upstream)
        login(keycloak)
        jwks = client.get(ISSUER + "/jwks").raise_for_status().json()["keys"]
        jwk, = jwks

        def send(subject):
            now = int(time.time())
            assertion = jwt.encode(
                {"iss": CLIENT, "sub": CLIENT, "aud": ISSUER,
                 "iat": now, "exp": now + 30, "jti": secrets.token_urlsafe(24)},
                key, algorithm="RS256", headers={"kid": kid, "typ": ASSERTION_TYPE},
            )
            return client.post(ISSUER + "/token", data={
                "grant_type": GRANT, "subject_token": subject,
                "subject_token_type": CANDIDATE["subject_token_type"], "audience": TARGET,
                "scope": SCOPE, "client_assertion_type": ASSERTION, "client_assertion": assertion,
            })

        result = send(keycloak.subject_token).raise_for_status().json()
        token = result["access_token"]
        header = jwt.get_unverified_header(token)
        claims = jwt.decode(token, jwt.PyJWK.from_dict(jwk).key, algorithms=["RS256"],
                            audience=TARGET, issuer=ISSUER,
                            options={"require": ["iat", "exp", "sub", "jti", "client_id", "scope"]})
        if (header != {"alg": "RS256", "typ": "at+jwt", "kid": jwk["kid"]}
                or claims["sub"] != args.expected_subject or claims["client_id"] != CLIENT
                or claims["scope"] != SCOPE or not 0 < claims["exp"] - claims["iat"] <= 300
                or result.get("issued_token_type") != ACCESS or result.get("token_type") != "Bearer"
                or result.get("expires_in") != claims["exp"] - claims["iat"]
                or result.get("scope") != SCOPE or "refresh_token" in result):
            raise ValueError
        for upstream_key in keycloak.keys.values():
            try:
                jwt.decode(token, upstream_key, algorithms=["RS256"], audience=TARGET, issuer=ISSUER)
            except jwt.InvalidSignatureError:
                continue
            raise ValueError
        for rejected in (keycloak.subject_token, keycloak.upstream_access_token, token):
            response = send(rejected)
            if response.status_code != 400 or response.json() != {"error": "invalid_request"}:
                raise ValueError


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    init = commands.add_parser("init-client", allow_abbrev=False)
    init.add_argument("client_dir", type=Path)
    init.add_argument("as_keys", type=Path)
    run = commands.add_parser("probe", allow_abbrev=False)
    lab_addresses.option(run)
    run.add_argument("client_dir", type=Path)
    run.add_argument("--keycloak-ca", required=True)
    run.add_argument("--as-ca", required=True)
    run.add_argument("--expected-subject", required=True)
    args = parser.parse_args()
    try:
        if args.command == "init-client":
            provision(args.client_dir, args.as_keys)
        else:
            probe(args)
    except (OSError, ValueError, TypeError, KeyError, AttributeError,
            httpx.HTTPError, LoginError, jwt.PyJWTError):
        print("component_03_failed", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    print("component_03_succeeded")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
