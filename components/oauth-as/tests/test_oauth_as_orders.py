"""Tests on the real code for what the models under workflow/verification/tlaplus found.

None is marked as expected to fail: every finding so far is fixed or decided.
"""
import asyncio
import json
import secrets
import time
from pathlib import Path

import pytest

import exchange

from conftest import local  # noqa: F401 (a fixture)
from test_exchange import allow_mcp, for_mcp, profile, setup_dpop, sign_proof, thumbprint  # noqa: F401 (a fixture)
from test_foundation import running


@pytest.mark.parametrize("mcp", [False, True], ids=["model target", "MCP target"])
def test_a_second_token_from_one_sign_in_is_refused_for_as_long_as_the_session_lasts(
        profile, local, monkeypatch, mcp):  # noqa: F811
    """T-REPLAY-1, finding L-1. Model: Replay.weak-expiry-varies.cfg.

    The key of a sign-in is its nonce, and every ID token of the sign-in carries
    it. The record used to last as long as the first token, about 65 seconds, so a
    later token was accepted. It now lasts as long as the session can, plus the 60
    seconds a token may be offered and the store's 5.
    """
    app, form = profile
    allow_mcp(local)
    path, verifier, key, public = setup_dpop(local[0])
    start = int(time.time())
    now = start
    monkeypatch.setattr(time, "time", lambda: now)
    answers = []

    async def check():
        nonlocal now
        async with running(app(dpop_nonce_key=path)) as client:
            nonce = secrets.token_urlsafe(32)
            for later in (0, 0, 66, exchange.SESSION_LIFETIME + 65, exchange.SESSION_LIFETIME + 66):
                now = start + later
                # The first is offered as it is issued; the later ones are as old as a token may be.
                issued = now - 60 if later else now
                request = form(source_claims={"nonce": nonce, "iat": issued, "exp": issued + 120})
                proof = sign_proof(key, public, nonce=verifier.new_nonce(thumbprint(public), now))
                response = await client.post("/token", data=for_mcp(request) if mcp else request,
                                             headers={"DPoP": proof})
                answers.append((response.status_code, response.json().get("error")))

    asyncio.run(check())
    replay = (400, "invalid_request")
    # The last one is a second later than any token of a 10-hour session can be offered.
    assert answers == [(200, None), replay, replay, replay, (200, None)]


def test_the_lab_realm_and_the_authorization_server_agree_on_how_long_a_session_lasts():
    realm = json.loads((Path(__file__).parents[2] / "oauth-lab/realm.json").read_text())
    assert realm["ssoSessionMaxLifespan"] == exchange.SESSION_LIFETIME
