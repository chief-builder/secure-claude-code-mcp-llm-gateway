"""Tests on the real code for what the models under workflow/verification/tlaplus found.

None is marked as expected to fail: every finding so far is fixed or decided.
"""
import asyncio
import json
import logging
import secrets
import time
from pathlib import Path

import pytest

import exchange

from test_exchange import profile  # noqa: F401 (a fixture)
from test_foundation import running


@pytest.mark.parametrize("later", [66, exchange.SESSION_LIFETIME + 50])
def test_a_second_token_from_one_sign_in_is_refused_for_as_long_as_the_session_lasts(
        profile, monkeypatch, caplog, later):  # noqa: F811
    """T-REPLAY-1, finding L-1. Model: Replay.weak-expiry-varies.cfg.

    The key of a sign-in is its nonce, and every ID token of the sign-in carries
    it. The record used to last as long as the first token, about 65 seconds, so a
    later token was accepted. It now lasts as long as the session can.
    """
    caplog.set_level(logging.INFO, logger="uvicorn.error")
    app, form = profile
    statuses = []

    async def check():
        async with running(app()) as client:
            nonce = secrets.token_urlsafe(32)
            for _ in range(2):
                statuses.append((await client.post("/token", data=form(source_claims={"nonce": nonce}))).status_code)
            real = time.time
            monkeypatch.setattr(time, "time", lambda: real() + later)
            statuses.append((await client.post("/token", data=form(source_claims={"nonce": nonce}))).status_code)

    asyncio.run(check())
    assert statuses == [200, 400, 400]
    assert [line.split()[1] for line in caplog.messages if "event=" in line][-2:] == \
        ["event=subject_replay", "event=subject_replay"]


def test_the_lab_realm_and_the_authorization_server_agree_on_how_long_a_session_lasts():
    realm = json.loads((Path(__file__).parents[2] / "oauth-lab/realm.json").read_text())
    assert realm["ssoSessionMaxLifespan"] == exchange.SESSION_LIFETIME
