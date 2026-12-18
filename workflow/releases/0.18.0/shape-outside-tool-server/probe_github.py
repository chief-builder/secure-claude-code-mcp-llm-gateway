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


class Every:
    """Stands in for a user's allowed tools: every name is allowed."""

    def __contains__(self, name):
        return True


async def main(token):
    mcp_gateway.UPSTREAM = ADDRESS
    async with httpx.AsyncClient(trust_env=False, follow_redirects=False,
                                 timeout=httpx.Timeout(25, connect=5)) as client:
        reply = await client.send(mcp_gateway.upstream_request(token, "tools/list", {}))
        print("status", reply.status_code, "content type", reply.headers.get("content-type"))
        if reply.status_code != 200:
            print("challenge:", reply.headers.get("www-authenticate", "none")[:200])
            return 1
        try:
            result = await mcp_gateway.forward(client, token, "tools/list", {}, Every())
        except mcp_gateway.Failure as failure:
            print("The gateway's code refuses the tool list:", failure.event)
            return 1
        names = [tool["name"] for tool in result["tools"]]
        unusable = [name for name in names if not mcp_gateway.NAME.fullmatch(name)]
        print("The gateway's code accepts the tool list:", len(names), "tools")
        print("names a policy file cannot hold:", unusable or "none")
        print(", ".join(names))
        return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    sys.exit(asyncio.run(main(Path(sys.argv[1]).read_text().strip())))
