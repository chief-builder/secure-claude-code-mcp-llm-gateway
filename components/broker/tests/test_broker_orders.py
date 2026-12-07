"""Tests on the real code for what the models under workflow/verification/tlaplus found.

A test marked as expected to fail is a finding that is not fixed yet.
"""
import asyncio
import logging
import socket
import time

import httpx
import pytest
import uvicorn

import broker
from test_broker_mcp import CALL, CALL_HEADERS, MCP, local, rpc_error, run_app


def test_a_refused_tool_call_that_names_itself_marks_the_session():
    """T-RELAY-2 as the rule now reads: the header says tools/call."""
    seen = []

    async def check(client, session):
        reply = await client.post("/mcp", json=CALL, headers=local(session, **CALL_HEADERS))
        seen.append((reply.status_code, session.tool_failed))

    run_app(check, lambda request: rpc_error(400)())
    assert seen == [(400, True)]


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="TR-1: only the Mcp-Method header says a request is a tool call, "
                          "and the gateway refuses a tool call that lacks it")
def test_f_tr1_a_refused_tool_call_without_its_method_header_marks_the_session():
    """What T-RELAY-1 said before it was narrowed. The body is a tool call, the
    gateway answers with an error, and the broker would still exit with 0."""
    seen = []
    headers = {name: value for name, value in MCP.items() if name != "Mcp-Method"}

    async def check(client, session):
        reply = await client.post("/mcp", json=CALL, headers=local(session, **headers))
        seen.append((reply.status_code, session.tool_failed))

    run_app(check, lambda request: rpc_error(400)())
    assert seen == [(400, True)]


class Pieces(httpx.AsyncByteStream):
    def __init__(self, pieces):
        self.pieces = pieces

    async def __aiter__(self):
        for piece in self.pieces:
            yield piece


@pytest.mark.parametrize("stream", [True, False])
def test_a_whole_response_through_the_broker_under_the_real_web_server_is_logged_as_a_success(caplog, stream):
    """T-INVOKE-5 for the broker's own forwarding class, which every Claude Code
    request goes through. It adds a lock around the forwarding step; nothing may
    wait between the last write and the end of the task."""
    caplog.set_level(logging.INFO, logger="uvicorn.error")
    pieces = [b"event: a\ndata: {}\n\n", b"event: b\ndata: {}\n\n"] if stream else [b'{"a":', b"1}"]

    class Replying(broker.BrokerInvocation):
        async def open_upstream(self, media):
            return httpx.Response(200, headers={"content-type": media}, stream=Pieces(pieces))

    def events():
        return [line.split()[1] for line in caplog.messages if " event=" in line]

    async def check():
        session = broker.Session("unused", None, int(time.time()) + 120)

        async def app(scope, receive, send):
            if scope["type"] == "http":
                await Replying(None, session, b"{}", stream, "", "c" * 32)(scope, receive, send)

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
                    while not events():
                        await asyncio.sleep(0.01)
            finally:
                server.should_exit = True
                await serving
        return reply

    reply = asyncio.run(check())
    assert reply.status_code == 200 and reply.content == b"".join(pieces)
    assert events() == ["event=invocation_succeeded"]
