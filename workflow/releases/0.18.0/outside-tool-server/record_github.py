"""Record what GitHub's MCP server answers to the MCP gateway's requests, with a token from a file.

Run from components/gateway:

    uv run python ../../workflow/releases/0.18.0/outside-tool-server/record_github.py TOKEN_FILE OUT_DIR

Seven requests, one after another: the tool list, four tool calls about the public
repository octocat/Hello-World, and the list and one call again with a made-up token.
Each answer is written to OUT_DIR as NAME.body (the bytes as received) and NAME.meta
(the status and the content type, nothing else). The token is sent to GitHub only.
It is never printed or written, and an answer that contains it is not written.
"""

import asyncio
import json
import re
import sys
from pathlib import Path

import httpx

ADDRESS = "https://api.githubcopilot.com/mcp/readonly"
MADE_UP = "github_pat_" + "0" * 82
REPOSITORY = {"owner": "octocat", "repo": "Hello-World"}
REQUESTS = [
    ("list", True, "tools/list", {}),
    ("call-get-file-contents", True, "tools/call",
     {"name": "get_file_contents", "arguments": {**REPOSITORY, "path": "README"}}),
    ("call-search-repositories", True, "tools/call",
     {"name": "search_repositories", "arguments": {"query": "repo:octocat/Hello-World"}}),
    ("call-list-commits", True, "tools/call",
     {"name": "list_commits", "arguments": {**REPOSITORY, "perPage": 1}}),
    ("call-missing-argument", True, "tools/call",
     {"name": "get_file_contents", "arguments": {"owner": "octocat"}}),
    ("list-made-up-token", False, "tools/list", {}),
    ("call-made-up-token", False, "tools/call",
     {"name": "get_file_contents", "arguments": {**REPOSITORY, "path": "README"}}),
]


def request(token, method, params):
    """The MCP gateway's request to GitHub's server, as `upstream_request` builds it on 2026-12-18."""
    version = "2026-07-28"
    sent = {"_meta": {"io.modelcontextprotocol/protocolVersion": version,
                      "io.modelcontextprotocol/clientCapabilities": {}}, **params}
    headers = {"authorization": f"Bearer {token}", "content-type": "application/json",
               "accept": "application/json, text/event-stream", "accept-encoding": "identity",
               "mcp-protocol-version": version, "mcp-method": method}
    if method == "tools/call":
        headers["mcp-name"] = params["name"]
        # GitHub's tools ask for these two arguments as headers too; the first recording showed it.
        for name in ("owner", "repo"):
            if name in params["arguments"]:
                headers[f"mcp-param-{name}"] = params["arguments"][name]
    return httpx.Request("POST", ADDRESS, headers=headers,
                         json={"jsonrpc": "2.0", "id": 1, "method": method, "params": sent})


async def main(token, out):
    out.mkdir(parents=True, exist_ok=True)
    print("token shape:", "fine-grained" if token.startswith("github_pat_") else "not fine-grained",
          "length", len(token), "only letters, digits and underscore:",
          bool(re.fullmatch(r"[A-Za-z0-9_]+", token)))
    async with httpx.AsyncClient(trust_env=False, follow_redirects=False,
                                 timeout=httpx.Timeout(25, connect=5)) as client:
        for name, real, method, params in REQUESTS:
            reply = await client.send(request(token if real else MADE_UP, method, params))
            kind = reply.headers.get("content-type", "")
            events = reply.content.replace(b"\r\n", b"\n").count(b"\n\n")
            print(f"{name}: status {reply.status_code}, {kind or 'no content type'}, "
                  f"{len(reply.content)} bytes, {events} blank-line break(s)")
            if token.encode() in reply.content:
                print("  NOT WRITTEN: the answer contains the token")
                continue
            (out / f"{name}.body").write_bytes(reply.content)
            (out / f"{name}.meta").write_text(json.dumps({"status": reply.status_code, "content_type": kind}) + "\n")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    sys.exit(asyncio.run(main(Path(sys.argv[1]).read_text().strip(), Path(sys.argv[2]))))
