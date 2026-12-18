# Outcome: shape-outside-tool-server

Status: done. It built nothing. It ends in
[decision 0008](../../../decisions/0008-an-outside-tool-server-in-one-merged-list.md)
and two described tasks on the roadmap.

## What the owner decided, on 2026-12-17

- A server by a third party, run by its maker on the internet, and not one of the MCP
  project's reference servers run on the Mac.
- The gateway may connect out to it, for the local lab and synthetic prompts.
- One merged tool list at the gateway's one address.
- The server should do its own protecting, with a secret the gateway holds. That
  comes as a task of its own in this release, after the server is added with no account.
- Context7, because it works without an account and also offers one.
- The product file names the one server.

## Decided on the owner's behalf

- When one server fails, the tools of the others are still listed. An outside server
  should not be able to take the lab's own tools away.
- A tool is tied to its server in the policy file, and a name given to two servers
  stops the gateway at start.

## What was tried

Every request was the gateway's own: revision 2026-07-28, the headers it sends, no
credential. "Passes" means the gateway's code accepted the reply as it is today.

| Server | By | Tool list | One call | Account |
|---|---|---|---|---|
| `mcp.context7.com/mcp` | Upstash | passes, 2 tools | passes, 0.3 to 1.9 s, about 2,000 characters | optional; a free key sent as a bearer token, by its README |
| `mcp.deepwiki.com/mcp` | Cognition | passes, 3 tools | passes, 0.5 s, about 1,500 characters | none offered |
| `docs.mcp.cloudflare.com/mcp` | Cloudflare | passes, 2 tools | passes, 1.5 s, about 36,000 characters | none offered |
| `huggingface.co/mcp` | Hugging Face | passes, 3 tools | passes, 0.1 s | optional |
| `mcp.firecrawl.dev/v2/mcp` | Firecrawl | passes, 3 tools | passes, 0.3 s, about 4,000 characters | optional; more tools with a key |
| `learn.microsoft.com/api/mcp` | Microsoft | refused: an event stream | refused | none offered |
| `knowledge-mcp.global.api.aws` | AWS | no `server/discover` | not tried | none offered |
| `gitmcp.io` | GitMCP | wants a session, the older revision | not tried | none offered |
| `mcp.exa.ai/mcp` | Exa | does not support the revision | not tried | needed |
| GitHub, Tavily, Sentry, Linear, Notion, Kagi | | 401 without a token | not tried | needed |

How the open ones are protected, as seen from outside: none asked who was calling; a
made-up bearer token on a list request was ignored by all; only Cloudflare refused a
request that named a foreign web page as its origin; none showed a rate limit in its
reply. All used TLS 1.3 with a certificate the system trusts.

A stand-in built the way the MCP project's time server builds its HTTP side also
passed, which is how the reference servers were judged before the owner chose a
third party.

Not tried: any call with a key; any server through a running gateway, since the
gateway reaches one fixed address today; Claude Code with Context7's tools.
