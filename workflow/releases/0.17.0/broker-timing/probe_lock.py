"""Two questions about the broker's one-request-at-a-time lock, answered by running it.

    uv run python workflow/releases/0.17.0/broker-timing/probe_lock.py

1. Does the time a request waits for the lock count against its own time limit? The
   limits are shortened (60 seconds to 1.0, 35 to 1.0) and each reply takes 0.7 seconds.
2. Does the real Claude Code send a request while another is in progress? It runs the
   offline MCP check (`manual_claude_check.py --mcp`) and looks at the lock at each arrival.
"""

import asyncio
import shutil
import time

import httpx

import broker
import gateway
import manual_claude_check

HOST = "127.0.0.1:54321"


async def limits():
    async def slow(request):
        await asyncio.sleep(0.7)
        return httpx.Response(200, headers={"content-type": "application/json"},
                              stream=httpx.ByteStream(b'{"jsonrpc":"2.0","id":1,"result":{}}'))

    gateway.DEADLINE = broker.MCP_DEADLINE = 1.0
    for locked in (True, False):
        session = broker.Session("token", broker.ProofClient(), int(time.time()) + 120, mcp_token="token")
        if not locked:
            session.lock = broker.nullcontext()
        async with httpx.AsyncClient(transport=httpx.MockTransport(slow)) as upstream:
            app = broker.create_app(session, upstream, HOST, upstream)
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=f"http://{HOST}",
                                         headers={"authorization": f"Bearer {session.secret}"}) as client:
                for path in ("/v1/messages", "/mcp"):
                    first = asyncio.create_task(client.post("/v1/messages", json={}))
                    await asyncio.sleep(0.05)
                    second = await client.post(path, json={})
                    print("lock" if locked else "no lock", "| first", (await first).status_code,
                          "| second, to", path, second.status_code)


class Watched(asyncio.Lock):
    arrivals = []

    async def acquire(self):
        self.arrivals.append(self.locked())
        return await super().acquire()


async def overlap():
    session = broker.Session

    def watched(*args, **more):
        made = session(*args, **more)
        made.lock = Watched()
        return made

    broker.Session = watched
    await manual_claude_check.check_mcp(shutil.which("claude"))
    print("requests from Claude Code:", len(Watched.arrivals),
          "| arrived while another was in progress:", sum(Watched.arrivals))


if __name__ == "__main__":
    asyncio.run(limits())
    gateway.DEADLINE, broker.MCP_DEADLINE = 60, 35
    asyncio.run(overlap())
