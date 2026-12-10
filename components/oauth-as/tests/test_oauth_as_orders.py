"""Tests on the real code for what the models under workflow/verification/tlaplus found.

None is marked as expected to fail: every finding so far is fixed or decided.
"""
import asyncio
import json
import sqlite3
import time
from pathlib import Path

import jwt
import pytest

import exchange

from conftest import local  # noqa: F401 (a fixture)
from test_exchange import allow_mcp, for_mcp, profile, setup_dpop, sign_proof, thumbprint  # noqa: F401 (a fixture)
from test_foundation import running


def exchanges(profile, local, monkeypatch, steps, *, bound=True):  # noqa: F811
    """Offer one exchange per step, each at its own time, and return the answers.

    A step is (seconds after the start, claims of the ID token, which key signs the
    proof, whether it is for the MCP target).
    """
    app, form = profile
    allow_mcp(local)
    # The second key is made first: making a key also writes the server's nonce key.
    other = setup_dpop(local[0])[2:]
    path, verifier, key, public = setup_dpop(local[0])
    start = int(time.time())
    now = start
    monkeypatch.setattr(time, "time", lambda: now)
    answers = []

    async def check():
        nonlocal now
        async with running(app(dpop_nonce_key=path if bound else None)) as client:
            jwk, = (await client.get("/jwks")).json()["keys"]
            for later, claims, second_key, mcp in steps:
                now = start + later
                request = form(source_claims=claims)
                signer, shown = other if second_key else (key, public)
                proof = sign_proof(signer, shown, nonce=verifier.new_nonce(thumbprint(shown), now))
                response = await client.post("/token", data=for_mcp(request) if mcp else request,
                                             headers={"DPoP": proof} if bound else {})
                body = response.json()
                lasts = None
                if response.status_code == 200:
                    token = jwt.decode(body["access_token"], jwt.PyJWK.from_dict(jwk).key, algorithms=["RS256"],
                                       options={"verify_aud": False, "verify_exp": False, "verify_iat": False})
                    lasts = token["exp"] - start
                answers.append((response.status_code, body.get("error"), lasts))

    asyncio.run(check())
    return answers


REFUSED = (400, "invalid_request", None)


@pytest.mark.parametrize("mcp", [False, True], ids=["model target", "MCP target"])
def test_an_id_token_is_accepted_once_and_the_next_one_of_the_sign_in_is_accepted(
        profile, local, monkeypatch, mcp):  # noqa: F811
    """T-REPLAY-1. Model: Replay.cfg, with FixedUntil now true of an ID token.

    The key of the one-use record is the ID token's own `jti`. The same token is
    refused for as long as it can be offered; another token of the same sign-in,
    as a refresh at Keycloak gives, is accepted.
    """
    first = {"sid": "one-sign-in", "jti": "first"}
    start = int(time.time())
    answers = exchanges(profile, local, monkeypatch, [
        (0, first, False, mcp),
        (0, first, False, mcp),
        (59, {**first, "iat": start, "exp": start + 120}, False, mcp),
        (180, {"sid": "one-sign-in", "jti": "second"}, False, mcp),
        (180, {"sid": "one-sign-in", "jti": "second"}, False, mcp),
    ])
    assert answers == [(200, None, 120), REFUSED, REFUSED, (200, None, 300), REFUSED]


@pytest.mark.parametrize("bound", [True, False], ids=["DPoP", "Bearer"])
def test_a_sign_in_is_honoured_for_one_hour_from_its_first_exchange(profile, local, monkeypatch, bound):  # noqa: F811
    """T-SESSION-1. Model: Sessions.cfg, Sessions.weak-no-hour-check.cfg and
    Sessions.weak-row-removed-early.cfg.

    The ID tokens say nothing about when the person signed in, so the server
    remembers the first exchange. The last token is cut to end with the hour, and
    the row is still there long after the hour, when a row kept only for the hour
    would be gone. A token without a key is renewed by nobody: no hour is counted.
    """
    hour, kept = exchange.SESSION_LIFETIME, exchange.SESSION_KEPT
    sign_in = {"sid": "one-sign-in"}
    answers = exchanges(profile, local, monkeypatch, [
        (0, sign_in, False, False),
        (hour - 100, sign_in, False, False),
        (hour - 1, sign_in, False, bound),
        (hour, sign_in, False, False),
        (hour, {"sid": "another-sign-in"}, False, False),
        (hour + 400, sign_in, False, False),
        (kept, sign_in, False, False),
    ], bound=bound)
    if not bound:
        assert answers == [(200, None, later + 120) for later in (0, hour - 100, hour - 1, hour, hour, hour + 400, kept)]
        with sqlite3.connect(local[0] / exchange.AS_REPLAY_DATABASE) as db:
            assert db.execute("SELECT count(*) FROM sessions").fetchone() == (0,)
        return
    assert answers == [(200, None, 120), (200, None, hour), (200, None, hour),
                       REFUSED, (200, None, hour + 120), REFUSED, REFUSED]


def test_each_key_of_a_sign_in_has_an_hour_of_its_own(profile, local, monkeypatch, caplog):  # noqa: F811
    """T-SESSION-2 and T-SESSION-3. Model: Sessions.weak-one-row-for-all-keys.cfg
    and Sessions.weak-no-rollback.cfg.

    Keycloak gives every sign-in from one browser the same `sid`, and each broker
    makes its own key, so a second key is not refused. Its hour starts at its own
    first exchange, and a first exchange that is refused, here because its scope
    is wrong, starts nothing.
    """
    caplog.set_level("INFO", logger="uvicorn.error")
    app, form = profile
    original = form
    hour = exchange.SESSION_LIFETIME

    def wrong_scope_once(*args, **kwargs):
        request = original(*args, **kwargs)
        if kwargs.get("source_claims", {}).get("jti") == "refused":
            request["scope"] = "other"
        return request

    sign_in = {"sid": "one-sign-in"}
    answers = exchanges((app, wrong_scope_once), local, monkeypatch, [
        (0, {**sign_in, "jti": "refused"}, True, False),
        (10, sign_in, False, False),
        (1000, sign_in, True, False),
        (hour + 9, sign_in, False, True),
        (hour + 10, sign_in, False, False),
        (hour + 10, sign_in, True, True),
        (hour + 999, sign_in, True, False),
        (hour + 1000, sign_in, True, False),
    ])
    assert answers == [(400, "invalid_scope", None), (200, None, 130), (200, None, 1120), (200, None, hour + 10),
                       REFUSED, (200, None, hour + 130), (200, None, hour + 1000), REFUSED]
    assert caplog.text.count("event=session_expired") == 2 and "session_key_mismatch" not in caplog.text
    assert "one-sign-in" not in caplog.text


def test_a_first_exchange_that_fails_to_mint_leaves_no_row(profile, local, monkeypatch):  # noqa: F811
    """T-SESSION-3, for a failure inside the transaction."""
    original, failing = jwt.encode, True

    def encode(claims, *args, **kwargs):
        if failing and kwargs.get("headers", {}).get("typ") == "at+jwt":
            raise ValueError
        return original(claims, *args, **kwargs)

    monkeypatch.setattr(jwt, "encode", encode)
    assert exchanges(profile, local, monkeypatch, [(0, {"sid": "one-sign-in"}, True, False)]) == [
        (503, "temporarily_unavailable", None)]
    failing = False
    with sqlite3.connect(local[0] / exchange.AS_REPLAY_DATABASE) as db:
        assert db.execute("SELECT count(*) FROM sessions").fetchone() == (0,)


def test_rows_of_old_sign_ins_are_removed(profile, local, monkeypatch):  # noqa: F811
    kept = exchange.SESSION_KEPT
    exchanges(profile, local, monkeypatch, [(0, {"sid": "old"}, False, False), (kept, {"sid": "new"}, False, False),
                                            (kept + 1, {"sid": "newer"}, False, False)])
    with sqlite3.connect(local[0] / exchange.AS_REPLAY_DATABASE) as db:
        assert db.execute("SELECT count(*) FROM sessions").fetchone() == (2,)


def test_the_lab_realm_and_the_authorization_server_agree_on_how_long_a_session_lasts():
    realm = json.loads((Path(__file__).parents[2] / "oauth-lab/realm.json").read_text())
    assert realm["ssoSessionMaxLifespan"] == exchange.SESSION_LIFETIME

    # The hour above holds only while Keycloak stops issuing before a row is removed.
    assert exchange.SESSION_KEPT > 36000 > exchange.SESSION_LIFETIME
