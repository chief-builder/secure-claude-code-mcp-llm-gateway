"""Ask GitHub's MCP server for its tool list as the MCP gateway would, with a token from a file.

Run from components/gateway:

    uv run python ../../workflow/releases/0.18.0/shape-outside-tool-server/probe_github.py TOKEN_FILE

The token is read from the file and sent to GitHub only. It is never printed.
"""

import asyncio
import sys
from pathlib import Path

import httpx

import mcp_gateway

ADDRESS = "https://api.githubcopilot.com/mcp/readonly"


def describe_stream(body):
    """Say what an event stream holds, and whether its one answer passes the gateway's check."""
    events = [block for block in body.replace("\r\n", "\n").split("\n\n") if block.strip()]
    data = ["\n".join(line[5:].lstrip() for line in block.split("\n") if line.startswith("data:"))
            for block in events]
    kinds = [line[6:].strip() for block in events for line in block.split("\n") if line.startswith("event:")]
    print("  the stream holds", len(events), "event(s), of kind", sorted(set(kinds)) or "unnamed")
    if len(data) != 1:
        return
    try:
        tools, cursor = mcp_gateway.tool_page(mcp_gateway.sendable_json(data[0].encode()))
    except (ValueError, mcp_gateway.FoundationError):
        print("  its one answer does not pass the gateway's check of a tool list")
        return
    names = [tool["name"] for tool in tools]
    unusable = [name for name in names if not mcp_gateway.NAME.fullmatch(name)]
    print("  its one answer passes the gateway's check:", len(names), "tools,",
          "more pages follow" if cursor else "no further page")
    print("  names a policy file cannot hold:", unusable or "none")
    print(" ", ", ".join(names))


async def main(token):
    mcp_gateway.UPSTREAM = ADDRESS
    async with httpx.AsyncClient(trust_env=False, follow_redirects=False,
                                 timeout=httpx.Timeout(25, connect=5)) as client:
        for accept in ("application/json, text/event-stream", "application/json"):
            request = mcp_gateway.upstream_request(token, "tools/list", {})
            request.headers["accept"] = accept
            reply = await client.send(request)
            kind = reply.headers.get("content-type", "").split(";")[0].strip().lower()
            print(f"asked with accept: {accept}")
            print("  status", reply.status_code, "content type", kind, "size", len(reply.content))
            if reply.status_code != 200:
                print("  challenge:", reply.headers.get("www-authenticate", "none")[:200])
            elif kind == "text/event-stream":
                describe_stream(reply.text)
            else:
                try:
                    tools, _ = mcp_gateway.tool_page(mcp_gateway.sendable_json(reply.content))
                    print("  passes the gateway's check:", len(tools), "tools")
                except (ValueError, mcp_gateway.FoundationError):
                    print("  does not pass the gateway's check of a tool list")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    sys.exit(asyncio.run(main(Path(sys.argv[1]).read_text().strip())))
