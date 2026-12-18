# Outcome: shape-outside-tool-server

Status: done. It built nothing. It ends in
[decision 0008](../../../decisions/0008-an-outside-tool-server-in-one-merged-list.md)
and one described task on the roadmap.

## What the owner decided, on 2026-12-17 and 2026-12-18

- A server by a third party, run by its maker on the internet, and not one of the MCP
  project's reference servers run on the Mac.
- The gateway may connect out to it, for the local lab and synthetic prompts.
- One merged tool list at the gateway's one address.
- The server should do its own protecting, with a secret the gateway holds.
- First planned as Context7 with no account, and its key in a later task. Changed the
  next day: a server that needs a sign-in from the start, GitHub's.
- The product file names the one server.

## Decided on the owner's behalf

- When one server fails, the tools of the others are still listed. An outside server
  should not be able to take the lab's own tools away.
- A tool is tied to its server in the policy file, and a name given to two servers
  stops the gateway at start.
- The gateway reads a stream only if it holds one finished answer, and refuses any
  other stream. The build task's plan, which needs approval, says how.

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

## Servers that need a sign-in

Fifteen were asked for their tool list with no token. All answered 401, so their
replies say nothing about the protocol revision or the kind of key. That was read
from each project's own repository on 2026-12-18.

| Server | Key a machine can send | Its source names revision 2026-07-28 | How narrow the key can be |
|---|---|---|---|
| GitHub, `api.githubcopilot.com/mcp/readonly` | personal access token | yes | public repositories, read-only |
| Neon, `mcp.neon.tech/mcp` | account key | yes | the whole account; reading only is set in the address |
| Tavily, `mcp.tavily.com/mcp` | account key | no | the whole account |
| Sentry, Linear, Notion, Kagi, Vercel, Atlassian, Supabase, Stripe, Cloudflare's bindings | not looked into further, or a browser sign-in only | | |

[`probe_github.py`](probe_github.py) asks GitHub's server for its tool list as the
gateway would, with a token read from a file. The owner ran it on 2026-12-18 with a
fine-grained token limited to public repositories:

| Asked with | Answer |
|---|---|
| the gateway's usual request (`accept: application/json, text/event-stream`) | 200, `text/event-stream`, 147,068 bytes, one event of kind `message` |
| the answer inside that event, through the gateway's `tool_page` | passes: 29 tools, no further page, every name one the policy file can hold |
| `accept: application/json` only | 400 |
| a made-up token | 400, "Invalid token" |

So the gateway as it is refuses GitHub's reply (`invalid_upstream_response`), and
would accept the answer inside it. The 29 tools: `get_commit`,
`get_copilot_job_status`, `get_file_contents`, `get_label`, `get_latest_release`,
`get_me`, `get_release_by_tag`, `get_tag`, `get_team_members`, `get_teams`,
`issue_read`, `list_branches`, `list_commits`, `list_issue_fields`,
`list_issue_types`, `list_issues`, `list_pull_requests`, `list_releases`,
`list_repository_collaborators`, `list_tags`, `pull_request_read`,
`run_secret_scanning`, `search_code`, `search_commits`, `search_issues`,
`search_pull_requests`, `search_repositories`, `search_users`, `ui_get`.

The stream reader in the probe was also tried on Microsoft Learn's reply: one event,
and its answer passed.

Not tried: a tool call on GitHub's server; any server through a running gateway,
since the gateway reaches one fixed address today; Claude Code with an outside
server's tools.
