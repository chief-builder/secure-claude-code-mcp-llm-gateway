"""Tests on the real code for what the models under workflow/verification/tlaplus found.

A test marked as expected to fail is a finding that is not fixed or decided yet.
"""
import asyncio
import secrets
import time

import pytest

from test_exchange import profile  # noqa: F401 (a fixture)
from test_foundation import running


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="L-1: the record of a sign-in is kept until the first token's expiry, "
                          "and a later token from the same sign-in has a later one")
def test_f_l1_a_second_token_from_one_sign_in_is_refused_also_after_the_first_has_expired(profile, monkeypatch):  # noqa: F811
    """T-REPLAY-1 without its condition. Model: Replay.finding-L1.cfg.

    The replay store accepts a key once as long as the key is always offered with
    the same expiry. The key of a sign-in is its nonce; the expiry comes from
    whichever ID token carries it. Whether one sign-in should give one exchange or
    one exchange per token is the owner's decision.
    """
    app, form = profile
    statuses = []

    async def check():
        async with running(app()) as client:
            nonce = secrets.token_urlsafe(32)
            for _ in range(2):
                statuses.append((await client.post("/token", data=form(source_claims={"nonce": nonce}))).status_code)
            real = time.time
            monkeypatch.setattr(time, "time", lambda: real() + 66)
            statuses.append((await client.post("/token", data=form(source_claims={"nonce": nonce}))).status_code)

    asyncio.run(check())
    assert statuses[:2] == [200, 400]
    assert statuses[2] == 400
