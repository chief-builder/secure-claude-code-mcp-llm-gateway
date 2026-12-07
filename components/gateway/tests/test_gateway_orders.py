"""Tests on the real code for what the models under workflow/verification/tlaplus found.

A model is a description of the code. What a model shows counts only when a test
here shows the same on the code itself. A test marked as expected to fail is a
finding that is not fixed yet; it turns into an ordinary test when it is.
"""
import asyncio
import logging
import socket
import threading

import httpx
import pytest
import uvicorn

import bedrock
import gateway
from lab_fixtures import Client, routes
from test_bedrock import payload
from test_gateway import gateway_events


class UnstartableThread(threading.Thread):
    def start(self):
        raise RuntimeError("can't start new thread")


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="TF-1: only the worker frees the lock, and the worker never ran")
def test_f_tf1_the_bedrock_lock_is_free_again_when_the_worker_thread_cannot_start(monkeypatch):
    """T-BEDROCK-2. Model: Bedrock.finding-TF1.cfg."""
    adapter = bedrock.BedrockTransport(routes(), lambda _: Client())

    async def check():
        async with httpx.AsyncClient(transport=adapter) as client:
            with monkeypatch.context() as patch:
                patch.setattr(bedrock.threading, "Thread", UnstartableThread)
                with pytest.raises(RuntimeError):
                    await client.post("http://fixture", json=payload())
            assert not adapter.capacity.locked()

    asyncio.run(check())


def test_tf1_has_the_effect_the_model_names(monkeypatch):
    """Today, after one thread that could not start, every later request is refused."""
    adapter = bedrock.BedrockTransport(routes(), lambda _: Client())

    async def check():
        async with httpx.AsyncClient(transport=adapter) as client:
            with monkeypatch.context() as patch:
                patch.setattr(bedrock.threading, "Thread", UnstartableThread)
                with pytest.raises(RuntimeError):
                    await client.post("http://fixture", json=payload())
            replies = [(await client.post("http://fixture", json=payload())).status_code for _ in range(3)]
        return replies

    replies = asyncio.run(check())
    if replies != [429, 429, 429]:
        # The finding is fixed: the lock was freed, so the requests ran.
        assert replies == [200, 200, 200]


@pytest.mark.parametrize("woken_first", ["the forwarding task", "the watcher"])
@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="TI-1: a write to a client that has left is dropped quietly, "
                          "and a forwarding task that has ended wins over the watcher")
def test_f_ti1_a_client_that_left_before_the_last_piece_is_not_logged_as_a_success(caplog, woken_first):
    """T-INVOKE-4. Model: Invocation.finding-TI1.cfg.

    The client leaves in the same turn of the event loop in which the last piece
    becomes ready. The stand-in for the web server does what uvicorn does: it
    tells the watcher, and drops later writes without an error.
    """
    caplog.set_level(logging.INFO, logger="uvicorn.error")
    first_written, rest_ready, gone = asyncio.Event(), asyncio.Event(), asyncio.Event()
    received = []

    class Replying(gateway.Invocation):
        async def forward(self, scope, receive, send):
            await send({"type": "http.response.start", "status": 200, "headers": []})
            await send({"type": "http.response.body", "body": b"first", "more_body": True})
            first_written.set()
            await rest_ready.wait()
            await send({"type": "http.response.body", "body": b"last"})

    async def receive():
        await gone.wait()
        return {"type": "http.disconnect"}

    async def send(message):
        if not gone.is_set():
            received.append(message.get("body"))

    async def check():
        call = asyncio.create_task(Replying(None, None, b"", True, "", "c" * 32)({"type": "http"}, receive, send))
        await first_written.wait()
        for event in ((rest_ready, gone) if woken_first == "the forwarding task" else (gone, rest_ready)):
            event.set()
        await call

    asyncio.run(check())
    assert b"last" not in received
    assert gateway_events(caplog) == ["event=client_disconnected"]


def test_a_client_that_left_while_the_rest_is_not_ready_is_logged_as_disconnected(caplog):
    """The same request when the two do not coincide: the watcher wins, as it should."""
    caplog.set_level(logging.INFO, logger="uvicorn.error")
    first_written, gone = asyncio.Event(), asyncio.Event()

    class Replying(gateway.Invocation):
        async def forward(self, scope, receive, send):
            await send({"type": "http.response.start", "status": 200, "headers": []})
            await send({"type": "http.response.body", "body": b"first", "more_body": True})
            first_written.set()
            await asyncio.sleep(3600)

    async def receive():
        await gone.wait()
        return {"type": "http.disconnect"}

    async def send(message):
        pass

    async def check():
        call = asyncio.create_task(Replying(None, None, b"", True, "", "c" * 32)({"type": "http"}, receive, send))
        await first_written.wait()
        gone.set()
        await call

    asyncio.run(check())
    assert gateway_events(caplog) == ["event=client_disconnected"]


class Pieces(httpx.AsyncByteStream):
    def __init__(self, pieces):
        self.pieces = pieces

    async def __aiter__(self):
        for piece in self.pieces:
            yield piece


@pytest.mark.parametrize("stream", [True, False])
def test_a_whole_response_under_the_real_web_server_is_logged_as_a_success(caplog, stream):
    """T-INVOKE-5. Model: Invocation.weak-await-after-last-write.cfg is what must not happen.

    The web server tells the watcher "disconnected" when a response is complete.
    If the forwarding task waited for anything after its last write, the watcher
    could win and a complete response would be logged as a disconnect.
    """
    caplog.set_level(logging.INFO, logger="uvicorn.error")
    media = "text/event-stream" if stream else "application/json"
    pieces = [b"event: a\ndata: {}\n\n", b"event: b\ndata: {}\n\n"] if stream else [b'{"a":', b"1}"]

    class Upstream(httpx.AsyncBaseTransport):
        async def handle_async_request(self, request):
            return httpx.Response(200, headers={"content-type": media}, stream=Pieces(pieces))

    async def app(scope, receive, send):
        if scope["type"] == "http":
            await gateway.Invocation(upstream, "unused", b"{}", stream, "", "c" * 32)(scope, receive, send)

    async def check():
        nonlocal upstream
        upstream = httpx.AsyncClient(transport=Upstream())
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            server = uvicorn.Server(uvicorn.Config(app, log_config=None, access_log=False, lifespan="off"))
            serving = asyncio.create_task(server.serve(sockets=[listener]))
            try:
                async with asyncio.timeout(5):
                    while not server.started:
                        await asyncio.sleep(0.01)
                    async with httpx.AsyncClient() as client:
                        reply = await client.post(f"http://127.0.0.1:{listener.getsockname()[1]}/")
                    while not gateway_events(caplog):
                        await asyncio.sleep(0.01)
            finally:
                server.should_exit = True
                await serving
                await upstream.aclose()
        return reply

    upstream = None
    reply = asyncio.run(check())
    assert reply.status_code == 200 and reply.content == b"".join(pieces)
    assert gateway_events(caplog) == ["event=invocation_succeeded"]
