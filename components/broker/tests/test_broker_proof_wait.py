"""The broker goes on working while it waits for a proof, and what it does if things change meanwhile."""

import asyncio
import threading
import time

import httpx
import jwt
import pytest

import broker
from dpop import token_hash
from foundation import MCP_RESOURCE
from test_broker import HOST, PAYLOAD
from test_broker_mcp import LIST, MCP, json_reply
from test_hardware_signer_stand_in import stand_in

OLD, NEW, OLD_MCP, NEW_MCP = "model-token-old", "model-token-new", "mcp-token-old", "mcp-token-new"
# How long the held signer waits to be released. On an event loop that is stopped by
# the wait, nothing can release it, and it answers after this long.
HOLD = 1.0


class Held(broker.ProofClient):
    """A software key that answers a request for a proof only when the test lets it, or fails then."""

    def __init__(self, fail=False):
        super().__init__()
        self.asked, self.release, self.fail = threading.Event(), threading.Event(), fail

    def sign(self, endpoint, token=None):
        self.asked.set()
        self.release.wait(HOLD)
        if self.fail:
            raise ValueError("Hardware signer unavailable")
        return super().sign(endpoint, token)


def model_request(client, session):
    return client.post("/v1/messages", json=PAYLOAD, headers={"authorization": f"Bearer {session.secret}"})


def mcp_request(client, session):
    return client.post("/mcp", json=LIST, headers={"authorization": f"Bearer {session.secret}", **MCP,
                                                   "content-type": "application/json"})


REQUESTS = {"model": (model_request, broker.GATEWAY, OLD, NEW), "mcp": (mcp_request, MCP_RESOURCE, OLD_MCP, NEW_MCP)}


def held_app(check, proof=None):
    """A broker app with a held signer and stand-in gateways. Returns what reached the gateways."""
    seen = []

    def upstream(request):
        claims = jwt.decode(request.headers["dpop"], options={"verify_signature": False})
        seen.append((request.headers["authorization"], claims["ath"], claims["htu"]))
        return json_reply({"jsonrpc": "2.0", "id": 1, "result": {}})

    async def run():
        session = broker.Session(OLD, proof or Held(), int(time.time()) + 120, mcp_token=OLD_MCP)
        async with (httpx.AsyncClient(transport=httpx.MockTransport(upstream)) as llm,
                    httpx.AsyncClient(transport=httpx.MockTransport(upstream)) as tools):
            app = broker.create_app(session, llm, HOST, tools)
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                         base_url=f"http://{HOST}") as client:
                try:
                    return await check(client, session)
                finally:
                    session.proof.release.set()
    return asyncio.run(run()), seen


async def asked(session):
    """Wait, on the event loop, until the signer has been asked. Returns whether the loop got there in time."""
    start = time.monotonic()
    while not session.proof.asked.is_set():
        await asyncio.sleep(0.005)
    return time.monotonic() - start < HOLD / 2


@pytest.mark.parametrize("kind", REQUESTS)
def test_the_broker_answers_another_request_while_a_proof_is_waited_for(kind):
    send = REQUESTS[kind][0]

    async def check(client, session):
        first = asyncio.create_task(send(client, session))
        await asyncio.sleep(0.05)
        start = time.monotonic()
        refused = await client.post("/v1/messages", json=PAYLOAD, headers={"authorization": "Bearer wrong"})
        waited = time.monotonic() - start
        still_waiting = not first.done() and not session.proof.release.is_set()
        session.proof.release.set()
        return refused.status_code, waited, still_waiting, (await first).status_code
    (refused, waited, still_waiting, first), seen = held_app(check)
    assert refused == 401 and first == 200 and len(seen) == 1
    assert still_waiting and waited < HOLD / 2


def test_the_event_loop_keeps_ticking_while_a_slow_helper_makes_a_proof(tmp_path):
    """With the real helper client, and a stand-in helper that takes a second to answer."""
    signer, _ = stand_in(tmp_path, '{"id":"ID","proof":"a.b.c"}', delay=1)
    session = broker.Session(OLD, signer, int(time.time()) + 120)

    async def check():
        ticks = 0

        async def clock():
            nonlocal ticks
            while True:
                await asyncio.sleep(0.02)
                ticks += 1
        ticking = asyncio.create_task(clock())
        try:
            proof = await broker.sign(session, broker.GATEWAY, OLD)
        finally:
            ticking.cancel()
        return proof, ticks
    try:
        proof, ticks = asyncio.run(check())
    finally:
        signer.close()
    # A second holds fifty ticks; a loop that stood still has none.
    assert proof == "a.b.c" and ticks >= 20


@pytest.mark.parametrize("kind", REQUESTS)
def test_tokens_replaced_during_the_wait_leave_the_request_with_the_token_it_started_with(kind):
    send, target, old, new = REQUESTS[kind]

    async def check(client, session):
        first = asyncio.create_task(send(client, session))
        in_time = await asked(session)
        # As a renewal does it: both tokens and the expiry in one step.
        session.token, session.mcp_token, session.expiry = NEW, NEW_MCP, session.expiry + 300
        session.proof.release.set()
        status = (await first).status_code
        return in_time, status, (await send(client, session)).status_code
    (in_time, status, later), seen = held_app(check)
    assert in_time and status == 200 and later == 200
    assert seen == [(f"DPoP {old}", token_hash(old), target), (f"DPoP {new}", token_hash(new), target)]


@pytest.mark.parametrize("kind", REQUESTS)
@pytest.mark.parametrize("ending", ["inactive", "expired"])
def test_a_session_that_ends_during_the_wait_sends_nothing(kind, ending):
    send = REQUESTS[kind][0]

    async def check(client, session):
        first = asyncio.create_task(send(client, session))
        in_time = await asked(session)
        if ending == "inactive":
            session.active = False
        else:
            session.expiry = int(time.time()) - 1
        session.proof.release.set()
        return in_time, (await first).status_code
    (in_time, status), seen = held_app(check)
    assert in_time and status == 401 and seen == []


@pytest.mark.parametrize("kind", REQUESTS)
def test_a_signer_that_fails_after_a_wait_ends_the_session(kind):
    send = REQUESTS[kind][0]

    async def check(client, session):
        first = asyncio.create_task(send(client, session))
        in_time = await asked(session)
        session.proof.release.set()
        return in_time, (await first).status_code, session.active, (await send(client, session)).status_code
    (in_time, status, active, later), seen = held_app(check, Held(fail=True))
    assert in_time and (status, active, later) == (503, False, 401) and seen == []


def test_a_signer_that_fails_after_the_caller_was_cancelled_still_ends_the_session():
    session = broker.Session(OLD, Held(fail=True), int(time.time()) + 120)

    async def check():
        waiting = asyncio.create_task(broker.sign(session, broker.GATEWAY, OLD))
        in_time = await asked(session)
        waiting.cancel()
        with pytest.raises(asyncio.CancelledError):
            await waiting
        still_active = session.active
        session.proof.release.set()
        for _ in range(200):
            if not session.active:
                break
            await asyncio.sleep(0.005)
        return in_time, still_active
    in_time, still_active = asyncio.run(check())
    assert in_time and still_active and not session.active


@pytest.mark.parametrize("kind", REQUESTS)
def test_a_caller_who_leaves_during_the_wait_sends_nothing(kind):
    send = REQUESTS[kind][0]

    async def check(client, session):
        first = asyncio.create_task(send(client, session))
        in_time = await asked(session)
        first.cancel()
        with pytest.raises(asyncio.CancelledError):
            await first
        session.proof.release.set()
        await asyncio.sleep(0.1)
        return in_time, (await send(client, session)).status_code
    (in_time, later), seen = held_app(check)
    # The request that left reached no gateway; the session goes on, and the next one does.
    assert in_time and later == 200 and len(seen) == 1
