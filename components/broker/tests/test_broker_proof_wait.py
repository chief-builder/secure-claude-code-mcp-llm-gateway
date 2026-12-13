"""The broker goes on working while it waits for a proof, and what it does if things change meanwhile."""

import asyncio
import json
import re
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
from test_broker_mcp import CALL, CALL_HEADERS as MCP_CALL, LIST, MCP, json_reply
from test_hardware_signer_stand_in import NO_WINDOWS_HELPER, stand_in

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


@NO_WINDOWS_HELPER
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


async def with_real_server(check, upstream, proof=None):
    """Run `check(session, host)` against the broker on the real web server, which does not
    cancel a request whose caller left: the broker has to notice by itself."""
    session = broker.Session(OLD, proof or Held(), int(time.time()) + 120, mcp_token=OLD_MCP)
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    host = f"127.0.0.1:{listener.getsockname()[1]}"
    async with (httpx.AsyncClient(transport=httpx.MockTransport(upstream)) as llm,
                httpx.AsyncClient(transport=httpx.MockTransport(upstream)) as tools):
        server = broker.BrokerServer(uvicorn.Config(
            broker.create_app(session, llm, host, tools), proxy_headers=False, access_log=False,
            log_config=None, timeout_graceful_shutdown=2))
        serving = asyncio.create_task(server.serve(sockets=[listener]))
        try:
            while not server.started:
                await asyncio.sleep(0.01)
            return await check(session, host)
        finally:
            session.proof.release.set()
            server.should_exit = True
            await serving


async def send_raw(session, host, kind, payload=None, reader=False):
    """Open a real connection and send one whole request of `kind`; return the writer,
    or with `reader` the pair (reader, writer)."""
    path, default, more = (("/v1/messages", PAYLOAD, "") if kind == "model" else
                           ("/mcp", CALL, "".join(f"{name}: {value}\r\n" for name, value in MCP_CALL.items())))
    body = json.dumps(payload or default).encode()
    incoming, writer = await asyncio.open_connection(*host.split(":"))
    writer.write((f"POST {path} HTTP/1.1\r\nHost: {host}\r\n{more}"
                  f"Authorization: Bearer {session.secret}\r\nContent-Type: application/json\r\n"
                  f"Content-Length: {len(body)}\r\n\r\n").encode() + body)
    await writer.drain()
    return (incoming, writer) if reader else writer


@pytest.mark.parametrize("kind", REQUESTS)
def test_a_request_whose_caller_leaves_during_the_wait_for_a_proof_is_not_sent(kind, caplog):
    seen = []

    def upstream(request):
        seen.append(request.headers["authorization"])
        return json_reply({"jsonrpc": "2.0", "id": 1, "result": {}})

    async def check(session, host):
        writer = await send_raw(session, host, kind)
        in_time = await asked(session)
        writer.close()
        await writer.wait_closed()
        # Time for the broker to notice, then the proof arrives.
        await asyncio.sleep(0.3)
        session.proof.release.set()
        await asyncio.sleep(0.3)
        return in_time, session.active, session.tool_failed

    with caplog.at_level("INFO"):
        in_time, active, tool_failed = asyncio.run(with_real_server(check, upstream))
    assert in_time and active and seen == []
    assert "event=client_disconnected" in caplog.text
    # A tool call that nobody got an answer to is not a success.
    assert tool_failed is (kind == "mcp")


async def read_reply(reader):
    """The status and JSON body of one reply on a raw connection."""
    head = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), 5)
    length = int(re.search(rb"content-length: (\d+)", head.lower()).group(1))
    return int(head.split()[1]), json.loads(await asyncio.wait_for(reader.readexactly(length), 5))


def test_a_tool_call_whose_caller_leaves_while_it_waits_its_turn_is_not_sent_and_the_session_goes_on(caplog):
    """Two tool calls: the first holds the session while its proof is made, the second waits
    behind it and its caller leaves. The first is answered, the second never sent, a third served."""
    seen = []

    def upstream(request):
        seen.append(json.loads(request.content)["id"])
        return json_reply({"jsonrpc": "2.0", "id": 1, "result": {}})

    async def check(session, host):
        first = await send_raw(session, host, "mcp", {**CALL, "id": 1}, reader=True)
        await asked(session)
        second = await send_raw(session, host, "mcp", {**CALL, "id": 2})
        await asyncio.sleep(0.2)
        second.close()
        await second.wait_closed()
        await asyncio.sleep(0.2)
        session.proof.release.set()
        answered = await read_reply(first[0])
        asks = len(session.proof.asks)
        session.tool_failed = False
        third = await send_raw(session, host, "mcp", {**CALL, "id": 3}, reader=True)
        return answered[0], asks, (await read_reply(third[0]))[0], session.tool_failed

    with caplog.at_level("INFO"):
        first, asks, third, failed_after = asyncio.run(with_real_server(check, upstream))
    # The second call asked for no proof and reached nobody; a caller who stays is answered and not marked.
    assert (first, asks, third, failed_after) == (200, 1, 200, False) and seen == [1, 3]
    assert caplog.text.count("event=client_disconnected") == 1


def test_a_tool_call_whose_caller_leaves_after_it_was_sent_is_given_up_at_once(caplog):
    """The gateway is slow to answer. The broker does not wait for it: it closes its connection."""
    state = {"started": asyncio.Event(), "closed": asyncio.Event()}

    class Slow(httpx.AsyncByteStream):
        async def __aiter__(self):
            state["started"].set()
            await asyncio.sleep(30)
            yield b"{}"

        async def aclose(self):
            state["closed"].set()

    def upstream(request):
        return httpx.Response(200, headers={"content-type": "application/json"}, stream=Slow())

    async def check(session, host):
        session.proof.release.set()
        writer = await send_raw(session, host, "mcp")
        await asyncio.wait_for(state["started"].wait(), 5)
        writer.close()
        await writer.wait_closed()
        await asyncio.wait_for(state["closed"].wait(), 2)
        await asyncio.sleep(0.1)
        # The session's turn is free again: nothing holds the lock.
        return session.tool_failed, session.lock.locked(), session.active

    with caplog.at_level("INFO"):
        assert asyncio.run(with_real_server(check, upstream)) == (True, False, True)
    assert "event=client_disconnected" in caplog.text and "mcp_request_relayed" not in caplog.text


def test_a_tool_call_whose_caller_leaves_before_the_gateway_answers_at_all_is_given_up_at_once(caplog):
    """The gateway has the request and sends nothing back, not even a status line."""
    state = {"started": asyncio.Event(), "abandoned": asyncio.Event()}

    async def upstream(request):
        state["started"].set()
        try:
            await asyncio.sleep(30)
        except asyncio.CancelledError:
            state["abandoned"].set()
            raise

    async def check(session, host):
        session.proof.release.set()
        writer = await send_raw(session, host, "mcp")
        await asyncio.wait_for(state["started"].wait(), 5)
        writer.close()
        await writer.wait_closed()
        await asyncio.wait_for(state["abandoned"].wait(), 2)
        await asyncio.sleep(0.1)
        return session.tool_failed, session.lock.locked(), session.active

    with caplog.at_level("INFO"):
        assert asyncio.run(with_real_server(check, upstream)) == (True, False, True)
    assert "event=client_disconnected" in caplog.text and "mcp_request_relayed" not in caplog.text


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
