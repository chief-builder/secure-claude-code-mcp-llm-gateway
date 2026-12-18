# ADR-0008: One outside tool server, Context7, joined with the mock into one tool list

Date: 2026-12-17
Status: **accepted**

**Context.** The MCP gateway has only ever stood in front of the lab's own mock tool
server, so its claims about a tool server's text, its tool names and its credential
were shown against tools the lab wrote. The owner wants a tool server that someone
else wrote and runs, and, because the lab is about security from end to end, one
that does its own protecting: an account and a secret that the gateway holds and a
laptop never sees.

Two facts from the code shaped the choice. The gateway reaches exactly one tool
server at one address. And the two signing helpers, on the Mac and on Windows, have
the MCP gateway's one address built into the program
([the signing helpers](../../components/broker/native/README.md)): they sign for no
other.

**Decision.**

- The outside server is Context7, which Upstash runs at `https://mcp.context7.com/mcp`.
  It serves public documentation of software libraries through two read-only tools,
  `resolve-library-id` and `query-docs`.
- It comes in two tasks. First with no account: the gateway sends it no credential
  at all. Then with a free key made for the lab, which the gateway holds and sends.
- Claude Code sees one tool list. The gateway keeps its one address and its one
  token audience and joins the tools of both servers.
- The tool policy names the servers and says which server owns each tool. A tool is
  shown and called only if the policy names it, the user may use it, and it came
  from the server the policy names for it. A name the policy gives to two servers
  stops the gateway at start. So a server that adds a tool, or offers a tool under
  another server's name, changes nothing until the policy is edited.
- Each server has its own credential, or none. One server's credential is never
  sent to another.
- If one server gives no usable answer to a list request, the user is shown the
  tools of the servers that did, and the gateway's log names the server that
  failed. A call to a tool of the failed server is refused as a failed tool server,
  as today.
- The gateway connects out to the internet for this one server: HTTPS only, the
  server's certificate checked against the system's trusted authorities, no
  redirects followed. It sends the tool's name and arguments and nothing that
  names the user.
- Offline tests and CI use a stand-in that replays recorded replies. Only a live
  lab run calls the real server.

**Alternatives considered.**

- *One address and token audience per server.* A token for one server would be
  useless at the other, which is tighter. It lost because every added server would
  change the authorization server, the broker and both signing helpers, and the
  helpers would be rebuilt and tested again on a Mac and on Windows.
- *A reference server run on the Mac* (the MCP project's time, memory or filesystem
  server). Nothing would leave the lab. The owner wanted a server by a third party,
  and those servers have no account to hold a secret for.
- *DeepWiki* (Cognition) and *Cloudflare's documentation server*. Both work with
  the gateway unchanged. Neither offers an account, so the second task would have
  needed a different server.
- *Hugging Face.* Works unchanged with no account and takes a token. Its account
  holds real things (private models, an email address), and a token made for it
  reaches them unless it is narrowed with care.
- *Firecrawl.* Works unchanged with no account and takes a key. Its tools fetch
  any web address the model names, which is a far wider way out of the lab than a
  documentation search.
- *Microsoft Learn.* Answers as an event stream, which the gateway refuses. Reading
  streams is a larger change to a security component than this task needs.
- *Servers that need a sign-in before anything* (GitHub, Tavily, Sentry, Linear,
  Notion, Kagi). No first step without a secret, most take only a person's browser
  sign-in, and several reach a person's real data. Exa does not speak the
  protocol revision the gateway requires.

**Consequences.**

- The gateway makes its first connection out of the lab. What a model writes into
  a tool call, which can include words from the prompt, goes to Upstash, and what
  comes back goes to the model. This is for the local lab and synthetic prompts.
- Context7's tool descriptions give the model orders ("You MUST call this function
  before…") and its results are text from the internet. The gateway relays both as
  received, as its README already says of any tool server. With the mock this was
  a remark; now it is real.
- One token covers both servers. Only the gateway's rules keep a user from a tool,
  and nothing in the token does.
- Without an account Context7 limits how often it answers, by its own rules, which
  it does not publish in its replies. A live run can fail for that reason.
- The second task needs the project's first real secret. The convention "synthetic
  identities and disposable keys only" gets one exception, to be agreed in that
  task's spec: one free key, for an account the owner makes for the lab, kept under
  `~/secure-claude-lab`, revoked after the run. The owner makes the account and
  the key.
- Context7 can change or go away. The recorded stand-in keeps the tests running;
  a live run then says what changed.
- The product file's limit changes from "mock tools only" to the mock and this one
  named server. A further outside server is a new decision.

**What was tried, on 2026-12-17.** Each server was asked for its tool list in
revision 2026-07-28, and the reply was put through the gateway's own checks
(`tool_page` in `components/gateway/mcp_gateway.py`). One tool call was then made
through the gateway's own `forward`, with no credential, asking only about public
documentation. Details are in the task's
[record](../releases/0.18.0/shape-outside-tool-server/outcome.md). Not tried: a call
with a Context7 key, which needs the account.
