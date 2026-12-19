# ADR-0008: One outside tool server, GitHub's, joined with the mock into one tool list

Date: 2026-12-18
Status: **accepted**

**Context.** The MCP gateway has only ever stood in front of the lab's own mock tool
server, so its claims about a tool server's text, its tool names and its credential
were shown against tools the lab wrote. The owner wants a tool server that someone
else wrote and runs, and, because the lab is about security from end to end, one
that does its own protecting: it needs a sign-in, and the secret for it is held by
the gateway and never by a laptop.

Two facts from the code shaped the choice. The gateway reaches exactly one tool
server at one address. And the two signing helpers, on the Mac and on Windows, have
the MCP gateway's one address built into the program
([the signing helpers](../../components/broker/native/README.md)): they sign for no
other.

**Decision.**

- The outside server is GitHub's own MCP server, at its read-only address
  `https://api.githubcopilot.com/mcp/readonly`. It refuses every request without a
  token.
- The gateway holds a GitHub personal access token and sends it to that server
  only. The token is a fine-grained one, limited to public repositories, read-only,
  with no account permissions and a short life, so that it reaches nothing private.
  The owner makes it. It is kept under `~/secure-claude-lab` and revoked after a run.
- This is the project's first real secret. The convention "synthetic identities and
  disposable keys only" gets one exception for it, to be agreed in the build task's
  spec.
- Claude Code sees one tool list. The gateway keeps its one address and its one
  token audience and joins the tools of both servers.
- The tool policy names the servers and says which server owns each tool. A tool is
  shown and called only if the policy names it, the user may use it, and it came
  from the server the policy names for it. A name the policy gives to two servers
  stops the gateway at start. So a server that adds a tool, or offers a tool under
  another server's name, changes nothing until the policy is edited.
- Each server has its own credential. One server's credential is never sent to
  another, and none appears in a log or a reply.
- If one server gives no usable answer to a list request, the user is shown the
  tools of the servers that did, and the gateway's log names the server that
  failed. A call to a tool of the failed server is refused as a failed tool server,
  as today. A token GitHub refuses counts as a failed tool server, not as the
  user's fault.
- The gateway connects out to the internet for this one server: HTTPS only, the
  server's certificate checked against the system's trusted authorities, no
  redirects followed. It sends the tool's name and arguments and nothing that
  names the lab's user.
- GitHub's server answers only as an event stream that holds one finished answer;
  it refuses a request for plain JSON. So the gateway learns to read exactly that
  and no more: a reply of type `text/event-stream` with one event, whose data is
  one complete result, within the size and time limits a JSON reply already has.
  A second event, a request for the user's input, a stream that does not end in
  time, or anything else is refused as an invalid reply, as today. The gateway
  still answers its own callers with plain JSON.
- Offline tests and CI use a stand-in that replays recorded replies. Only a live
  lab run calls the real server.

**Changed on 2026-12-18, by the owner, while the build task's spec was read.** The
gateway holds a GitHub token for each lab user, not one for all, and sends GitHub
the token of the user who made the request. GitHub can then tell the users apart
and each token is revoked alone. Both tokens belong to the owner's one account.
The mock keeps its one shared secret. The
[spec](../releases/0.18.0/outside-tool-server/spec.md) has the rules.

**Alternatives considered.**

- *One address and token audience per server.* A token for one server would be
  useless at the other, which is tighter. It lost because every added server would
  change the authorization server, the broker and both signing helpers, and the
  helpers would be rebuilt and tested again on a Mac and on Windows.
- *A server with no account first, and a key in a later task* (Context7, which
  works both ways). Planned on 2026-12-17 and changed by the owner the next day:
  a server that needs a sign-in from the start shows the point of the gateway at
  once.
- *Neon*, a database service. Takes an account key and its source names the
  protocol revision. Its key covers the whole account, and reading only is set in
  the address, so nothing but the gateway's own configuration would enforce it.
- *Tavily*, a web search. Takes a key, but its source does not name the protocol
  revision the gateway requires.
- *Servers that take only a person's browser sign-in* (Sentry, Linear, Notion,
  Kagi, Vercel, Atlassian and others). A gateway cannot do that sign-in.
- *Open servers with no account* (DeepWiki, Cloudflare's documentation, Hugging
  Face, Firecrawl). They work with the gateway unchanged and have nothing for the
  gateway to hold, or, with a key, reach more than the lab wants.
- *A reference server run on the Mac* (the MCP project's time, memory or filesystem
  server). Nothing would leave the lab, and there is no secret to hold.

**Consequences.**

- The gateway makes its first connection out of the lab. What a model writes into
  a tool call, which can include words from the prompt, goes to GitHub, and what
  comes back, text that anyone on GitHub may have written, goes to the model. This
  is for the local lab and synthetic prompts.
- The lab now touches a real account. GitHub sees which account the token belongs
  to; the lab's users stay synthetic and are never named to it.
- The token's narrowness is the owner's doing when making it. The gateway cannot
  see a token's permissions, so a wide token would work just as well and reach
  much more. The pages must say how to make the narrow one.
- GitHub's read-only tool list has 29 tools and is about 147,000 characters, fetched
  for every list request. The policy names the few tools the lab uses and the rest
  are never shown; one of them, `get_me`, tells who owns the token.
- The gateway's reader of tool-server replies, a part of a security component,
  grows by a second accepted form. That needs its own tests and deliberate
  mistakes, and the mock keeps answering in plain JSON so both forms stay tested.
- One lab token covers both servers. Only the gateway's rules keep a user from a
  tool, and nothing in the token does.
- GitHub can change its server. The recorded stand-in keeps the tests running; a
  live run then says what changed.
- The product file's limit changes from "mock tools only" to the mock and this one
  named server. A further outside server is a new decision.

**What was tried, on 2026-12-18.** The owner ran
[a probe](../releases/0.18.0/shape-outside-tool-server/probe_github.py) with a token
limited to public repositories. GitHub's server accepted the token and the
gateway's request in revision 2026-07-28, and answered with a stream of one event.
The answer in it passed the gateway's own check of a tool list (`tool_page` in
`components/gateway/mcp_gateway.py`): 29 tools, no further page, every name one the
policy file can hold. Asked for plain JSON only, it answered 400. Not tried: a tool
call, and anything through a running gateway. What was tried on the open servers is
in the task's [record](../releases/0.18.0/shape-outside-tool-server/outcome.md).
