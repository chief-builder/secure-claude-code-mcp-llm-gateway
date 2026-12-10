"""The broker goes on working while it waits for a proof, and what it does if things change meanwhile."""

import asyncio
import json
import socket
import threading
import time

import httpx
import jwt
import pytest
import uvicorn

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
        # What it was asked to sign for, in order.
        self.asks = []

    def sign(self, endpoint, token=None):
        self.asks.append((endpoint, token))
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
def test_the_proof_is_for_the_token_the_request_read_even_if_the_thread_starts_late(kind, monkeypatch):
    """The tokens are replaced after the request read its token and before the worker thread runs."""
    send, target, old, _ = REQUESTS[kind]
    to_thread = asyncio.to_thread

    async def check(client, session):
        async def late(function, *arguments):
            session.token, session.mcp_token, session.expiry = NEW, NEW_MCP, session.expiry + 300
            return await to_thread(function, *arguments)
        monkeypatch.setattr(broker.asyncio, "to_thread", late)
        session.proof.release.set()
        return (await send(client, session)).status_code, session.proof.asks
    (status, asks), seen = held_app(check)
    assert status == 200 and asks == [(target, old)]
    assert seen == [(f"DPoP {old}", token_hash(old), target)]


@pytest.mark.parametrize("first", REQUESTS)
@pytest.mark.parametrize("second", REQUESTS)
def test_a_second_request_asks_for_no_proof_while_the_first_waits_for_its_own(first, second):
    """One request to a gateway at a time: the session's lock is held across the wait."""
    async def check(client, session):
        one = asyncio.create_task(REQUESTS[first][0](client, session))
        in_time = await asked(session)
        two = asyncio.create_task(REQUESTS[second][0](client, session))
        await asyncio.sleep(0.2)
        during = list(session.proof.asks)
        session.proof.release.set()
        return in_time, during, (await one).status_code, (await two).status_code, session.proof.asks
    (in_time, during, one, two, asks), seen = held_app(check)
    assert in_time and (one, two) == (200, 200)
    assert during == [(REQUESTS[first][1], REQUESTS[first][2])]
    assert [endpoint for endpoint, _ in asks] == [REQUESTS[first][1], REQUESTS[second][1]] and len(seen) == 2


def test_a_model_request_whose_caller_leaves_during_the_wait_is_not_sent():
    """With the real web server and a real connection: it does not cancel a request whose caller left,
    so the broker has to notice by itself. It does for a model request; for an MCP request see the README."""
    seen = []

    def upstream(request):
        seen.append(request.headers["authorization"])
        return json_reply({})

    async def check():
        session = broker.Session(OLD, Held(), int(time.time()) + 120)
        listener = socket.socket()
        listener.bind(("127.0.0.1", 0))
        host = f"127.0.0.1:{listener.getsockname()[1]}"
        async with httpx.AsyncClient(transport=httpx.MockTransport(upstream)) as llm:
            server = broker.BrokerServer(uvicorn.Config(
                broker.create_app(session, llm, host), proxy_headers=False, access_log=False,
                log_config=None, timeout_graceful_shutdown=2))
            serving = asyncio.create_task(server.serve(sockets=[listener]))
            try:
                while not server.started:
                    await asyncio.sleep(0.01)
                body = json.dumps(PAYLOAD).encode()
                _, writer = await asyncio.open_connection(*host.split(":"))
                writer.write((f"POST /v1/messages HTTP/1.1\r\nHost: {host}\r\n"
                              f"Authorization: Bearer {session.secret}\r\nContent-Type: application/json\r\n"
                              f"Content-Length: {len(body)}\r\n\r\n").encode() + body)
                await writer.drain()
                in_time = await asked(session)
                writer.close()
                await writer.wait_closed()
                # Time for the broker to notice, then the proof arrives.
                await asyncio.sleep(0.3)
                session.proof.release.set()
                await asyncio.sleep(0.3)
                return in_time, session.active
            finally:
                session.proof.release.set()
                server.should_exit = True
                await serving
    in_time, active = asyncio.run(check())
    assert in_time and active and seen == []


def test_the_broker_does_not_wait_at_its_end_for_a_proof_nobody_wants(monkeypatch):
    """A caller left, its proof is still being made, and the broker is done: the helper is closed first."""
    from test_broker_mcp import arguments, signed, trust

    class Helper(broker.ProofClient):
        """As the helper client: a process to watch, a wait of up to five seconds, and a close that ends it."""
        def __init__(self):
            super().__init__()
            self.process, self.closed, self.asked = self, threading.Event(), threading.Event()

        def poll(self):
            return None

        def sign(self, endpoint, token=None):
            self.asked.set()
            if not self.closed.wait(5):
                return super().sign(endpoint, token)
            raise ValueError("Hardware signer unavailable")

        def close(self):
            self.closed.set()

    def service(request):
        return httpx.Response(200, json={"status": "ok"}) if request.url.path == "/health" else trust(request)

    async def launch(claude, model, session, llm, **options):
        waiting = asyncio.create_task(broker.sign(session, broker.GATEWAY, session.token))
        while not session.proof.asked.is_set():
            await asyncio.sleep(0.005)
        waiting.cancel()
        return 0

    monkeypatch.setattr(broker, "https_client", lambda ca: httpx.AsyncClient(transport=httpx.MockTransport(service)))
    monkeypatch.setattr(broker, "launch", launch)
    proof = Helper()
    import gateway
    token = signed(proof, gateway.TARGET, gateway.SCOPE)
    start = time.monotonic()
    assert asyncio.run(broker.run(arguments(), "claude", token, proof)) == 0
    assert proof.closed.is_set() and time.monotonic() - start < 3


@pytest.mark.parametrize("first", REQUESTS)
@pytest.mark.parametrize("second", REQUESTS)
def test_a_request_that_waited_its_turn_does_not_ask_a_signer_that_failed_meanwhile(first, second):
    """The session is checked once the lock is held, before the signer is asked."""
    async def check(client, session):
        one = asyncio.create_task(REQUESTS[first][0](client, session))
        in_time = await asked(session)
        two = asyncio.create_task(REQUESTS[second][0](client, session))
        # Time for the second to pass the broker's own checks and wait for the lock.
        await asyncio.sleep(0.2)
        session.proof.release.set()
        return in_time, (await one).status_code, (await two).status_code, len(session.proof.asks)
    (in_time, one, two, asks), seen = held_app(check, Held(fail=True))
    assert in_time and (one, two, asks) == (503, 401, 1) and seen == []
