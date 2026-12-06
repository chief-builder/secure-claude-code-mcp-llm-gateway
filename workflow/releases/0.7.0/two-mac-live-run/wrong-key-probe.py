"""Show that a model token works only with the proof key it was issued to.

Used once, in the two-Mac live run of 2026-12-06. Run from `components/gateway`
with the same arguments as `lab_invoke.py`. It signs in through the browser,
receives one model token bound to one proof key, and calls the gateway with that
key and then with a second, freshly made key. It prints the token's subject and
what the gateway answered, never the token.
"""

import argparse
import sys
from pathlib import Path

import jwt

from lab_exchange import ExchangeLogin, login, tls_client
from lab_invoke import GATEWAY, REQUEST, ProofClient, exchange_token


def call(client, token, proof):
    for _ in range(2):
        response = client.post(GATEWAY, json=REQUEST, headers={
            "authorization": f"DPoP {token}", "DPoP": proof.sign(GATEWAY, token)})
        challenge = response.headers.get("www-authenticate")
        if response.status_code == 401 and challenge == 'DPoP error="use_dpop_nonce"':
            proof.remember_nonce(GATEWAY, response)
            continue
        break
    return response.status_code, challenge


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("client_dir", type=Path)
    parser.add_argument("--keycloak-ca", required=True)
    parser.add_argument("--as-ca", required=True)
    parser.add_argument("--gateway-ca", required=True)
    args = parser.parse_args()

    with tls_client(args.keycloak_ca) as keycloak_client:
        keycloak = ExchangeLogin(keycloak_client)
        login(keycloak)
    own, other = ProofClient(), ProofClient()
    token = exchange_token(args, keycloak.subject_token, own)
    print("token subject:", jwt.decode(token, options={"verify_signature": False})["sub"])
    with tls_client(args.gateway_ca) as client:
        with_own = call(client, token, own)
        with_other = call(client, token, other)
        again = call(client, token, own)
    print("with the key it was issued to:", *with_own)
    print("with another key:", *with_other)
    print("with the key it was issued to, again:", *again)
    held = (with_own[0] == 200 and again[0] == 200
            and with_other == (401, 'DPoP error="invalid_dpop_proof"'))
    print("wrong_key_probe_succeeded" if held else "wrong_key_probe_failed")
    return 0 if held else 1


if __name__ == "__main__":
    sys.exit(main())
