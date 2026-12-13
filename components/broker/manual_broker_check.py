"""Offline check of the laptop side: the broker and the installed Claude Code, nothing else.

It runs the broker's own launch code with the real `claude` program. In place of the
two gateways stand the mock model and the mock tool server, in this process: no
Keycloak, no gateway, no key file and no network beyond this machine. It runs on a
Mac and on Windows.

With no option: a fixed prompt with the text-only profile. With --mcp: a fixed prompt
with the mock tool server's tools. With --interactive: a session to type in, with the
tools; leave it with Ctrl-C twice.

It also says whether what Claude Code sent the model held this machine's user name.
"""

import argparse
import asyncio
import getpass
import importlib
import logging
import os
import secrets
import shutil
import sys
import time

import httpx

import broker
import broker_windows
import lab_addresses
import mock_mcp


class StandIn(httpx.AsyncBaseTransport):
    """In place of a gateway: hands each request to a mock, with the mock's own credential."""

    def __init__(self, app, credential, address):
        self.inner, self.credential, self.address = httpx.ASGITransport(app=app), credential, address
        self.bodies = []

    async def handle_async_request(self, request):
        body = await request.aread()
        self.bodies.append(body)
        # The broker's token and proof are for a gateway. A mock takes a plain credential.
        headers = [(name, value) for name, value in request.headers.raw
                   if name.lower() not in (b"authorization", b"dpop", b"host", b"content-length")]
        headers.append((b"authorization", f"Bearer {self.credential}".encode()))
        return await self.inner.handle_async_request(httpx.Request(
            request.method, self.address + request.url.raw_path.decode(), headers=headers, content=body))


def names_the_user(bodies):
    """Where what was sent holds the user's name: a few words around each place, the name left out."""
    user = getpass.getuser()
    places = []
    for body in bodies:
        text = body.decode("utf-8", "replace")
        at = text.find(user)
        if at >= 0:
            places.append(text[max(0, at - 70):at].replace("\\\\", "\\") + "<name>" + text[at + len(user):at + len(user) + 30])
    return places


async def check(claude, mode):
    credential = secrets.token_urlsafe(32)
    os.environ["MOCK_LLM_TOKEN"] = credential
    sys.path.insert(0, str(broker.REPO / "components" / "mock-llm"))
    # Nothing is connected to: the address only has to be one the mock accepts as its own.
    here = f"http://{mock_mcp.HOST}:{mock_mcp.PORT}"
    model = StandIn(importlib.import_module("app.main").app, credential, here)
    tool_server = mock_mcp.create_app(credential)
    tools = StandIn(tool_server, credential, here)
    with_tools = mode != "text"
    async with (tool_server.router.lifespan_context(tool_server),
                httpx.AsyncClient(transport=model, trust_env=False) as model_client,
                httpx.AsyncClient(transport=tools, trust_env=False) as tools_client):
        session = broker.Session("not-a-real-token", broker.ProofClient(), int(time.time()) + 600,
                                 mcp_token="not-a-real-token" if with_tools else None)
        # As the broker's own `run` does: on Windows a closed window or Ctrl-Break stops the session.
        requests = None
        if sys.platform == "win32":
            loop, task = asyncio.get_running_loop(), asyncio.current_task()
            requests = broker_windows.StopRequests(lambda: loop.call_soon_threadsafe(task.cancel))
        try:
            code = await broker.launch(claude, "sonnet", session, model_client, text_only=mode == "text",
                                       mcp_gateway=tools_client if with_tools else None,
                                       terminal=sys.stdin.fileno() if mode == "interactive" else None)
        finally:
            if requests is not None:
                requests.finished()
    print()
    print("Claude Code ended with exit code", code)
    print("Requests to the mock model:", len(model.bodies), "| to the mock tool server:", len(tools.bodies))
    places = names_the_user(model.bodies)
    print("The requests to the model held this user's name:", "yes, here:" if places else "no")
    for place in places[:3]:
        print("   ...", place)
    return code


def main(arguments):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--mcp", dest="mode", action="store_const", const="mcp")
    mode.add_argument("--interactive", dest="mode", action="store_const", const="interactive")
    lab_addresses.option(parser)
    mode = parser.parse_args(arguments).mode or "text"
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    for logger in ("httpx", "httpcore"):
        logging.getLogger(logger).setLevel(logging.WARNING)
    claude = shutil.which("claude")
    if claude is None:
        raise SystemExit("Claude Code is not installed, or `claude` is not on the PATH")
    try:
        return asyncio.run(check(claude, mode))
    except (KeyboardInterrupt, asyncio.CancelledError):
        print("Stopped.")
        return 130


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
