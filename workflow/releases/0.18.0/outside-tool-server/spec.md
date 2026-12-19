# GitHub's tool server behind the MCP gateway, beside the mock

Status: approved by the owner on 2026-12-18 · Release 0.18.0 · Roadmap line:
`outside-tool-server` · Capability: MCP gateway · Builds what
[decision 0008](../../../decisions/0008-an-outside-tool-server-in-one-merged-list.md)
decided. Intent and spec are one page.

## The problem

The MCP gateway has only ever stood in front of the lab's own mock tool server. What
it claims about a tool server's text, its tool names and its credential has been
shown only against two tools the lab wrote. The owner wants a server that someone
else wrote and runs, that asks for a sign-in of its own, with the secret held by the
gateway and never by a laptop.

Success: on the owner's Mac, the real Claude Code, started by the broker, is shown
one tool list that holds the mock's tools and GitHub's, and calls a tool on each.
Each lab user has a GitHub token of their own, and every token is on the gateway's
side only: no laptop, broker or Claude Code ever holds one.

## What was seen before this spec

From [the shaping task](../shape-outside-tool-server/outcome.md), on 2026-12-18 with
a token limited to public repositories: GitHub's server at
`https://api.githubcopilot.com/mcp/readonly` answers a list request only as an event
stream (`text/event-stream`) of one event; the answer inside it passes the gateway's
check of a tool list (29 tools, 147,068 bytes); a request for plain JSON gets 400.
The gateway as it is refuses that reply. **A tool call on GitHub's server has not
been tried**, so what its reply looks like is not known.

## What changes

1. **Two tool servers, known by name.** The gateway knows two servers: `mock`, at
   the lab's address for it, and `github`, at the one address above. Both names and
   both addresses are written in the code. A third server is a new decision, so no
   file can add one.

2. **The policy file says which server owns each tool.** It gets a second field:

   ```json
   {"servers": {"mock": ["lab_echo", "lab_add"], "github": ["search_repositories"]},
    "tools": {"synthetic-gateway-subject-01": ["lab_echo", "search_repositories"]}}
   ```

   The gateway refuses to start when a server's name is not one of the two, when a
   tool is given to two servers, or when a user is given a tool that no server
   owns. A server the file does not name is never contacted. The old form, with
   `tools` alone, is refused: there is one form, and the pages and the AWS set-up
   script are changed to it.

3. **One tool list.** For a list request the gateway asks every server the policy
   names, at the same time, and answers with one list. From each server it keeps
   only the tools the policy gives to that server, and of those only the caller's.
   A tool a server offers under a name the policy gives to the other server is
   dropped, as is any tool the policy does not name. So a server that adds a tool,
   or copies the other's tool name, changes nothing.

4. **A call goes to the tool's owner only.** The per-tool rule is checked first, as
   today, with the same answer for a tool that does not exist and one the user may
   not use. An allowed call is sent to the one server the policy names for the tool.

5. **A credential per server, and for GitHub a token per user.** The owner asked
   for this on 2026-12-18; decision 0008 said one token for the gateway. The mock's
   shared secret stays where it is (the variable `MCP_GATEWAY_UPSTREAM_TOKEN`), one
   for all users, as today. GitHub's tokens are read at start from a folder named
   by a new option, `--github-token-dir`: one file per user, named by the user's
   mapped identity (for example `synthetic-gateway-subject-01`). The gateway reads
   a file for each user the policy gives a GitHub tool, and no other file. It
   refuses to start when such a user has no file, when the option is missing, when
   the folder or a file can be read by anyone but its owner, when a file's content
   is not a fine-grained token (`github_pat_` and the characters such a token has),
   or when two users have the same token. A classic token (`ghp_`) is refused: it
   cannot be limited to public repositories.

   A request to GitHub carries the token of the user whose verified lab token
   started it, and never another user's. A user with no GitHub tool causes no
   request to GitHub at all. Each credential is sent to its own server's address
   and nowhere else, and appears in no log line and no reply.

   What this gives and what it does not: GitHub can now tell the two users'
   requests apart, each token can be revoked alone, and a mistake in the gateway's
   rules reaches only what that user's token reaches. Both tokens belong to the
   owner's one GitHub account and are equally narrow, so GitHub still sees one
   account; the pages say so.

6. **One server failing does not take the other's tools away.** If a server gives
   no usable answer to a list request (no connection, too slow, a status other than
   200, a reply that fails a check, a token GitHub refuses), the caller gets the
   tools of the server that answered. A user whose GitHub token is refused loses
   GitHub's tools and the other user does not. In each case the gateway's log has a line
   `tool_server_failed` with the server's name. If no server answers, the request
   fails as today. A call to a tool of a server that fails is refused with the same
   502 or 504 as today. A refused GitHub token is never reported as the caller's
   own credential being wrong (never 401).

7. **The gateway reads a stream that holds exactly one finished answer.** A reply of
   type `text/event-stream` is accepted when the whole of it arrives within the
   size limit (1 MB) and the time limit (30 seconds) a JSON reply already has, it
   holds exactly one event, and that event's data is one JSON-RPC answer that
   passes the same checks a JSON reply passes (`complete_result`, then `tool_page`
   or `call_result`). Refused as an invalid reply, as today: no event, a second
   event, a progress message, a request for the user's input, a field the reader
   does not know, data that is not one complete result, a stream that does not end
   in time or is too large. Either server may answer in either form; the checks on
   the answer are the same. The mock keeps answering in plain JSON, so both forms
   stay tested. The gateway still answers its own callers in plain JSON.

8. **The connection out.** GitHub's server is reached over HTTPS, its certificate
   checked against the list of trusted authorities that comes with the HTTP library
   (decision 0008 says "the system's"; the library's list is what the code can pin
   down, and the page will say so). No redirect is followed and no proxy setting of
   the environment is used. The request is built from named fields, as today: the
   protocol revision, the tool's name and arguments, and the user's GitHub token.
   No lab user name, no lab token, no request ID. GitHub learns which of the
   owner's tokens was used, and so which lab user, only as far as the owner's
   names for the tokens say.

9. **The scripted mock model asks for a second tool.** Today it asks for `lab_echo`
   once. It will ask for `lab_echo`, and then, if a GitHub tool it knows by name is
   offered, for that tool with fixed arguments naming one public repository, and
   report both results. Without that tool on offer it behaves as today. This is
   what lets the real Claude Code call a tool on each server with no model bill.

10. **Using GitHub's server is a choice.** The quickstart and the MCP page's main
    path stay as they are, with the mock alone and no GitHub account. A new section
    says how to make the narrow token, where to put it, the policy with both
    servers, the one added option, what leaves the lab, and how to revoke the token.

## The exception to "synthetic identities and disposable keys only"

The wording for the Conventions in `workflow/PROJECT.md`, agreed with the spec:

> One exception, agreed on 2026-12-18: the MCP gateway may hold real secrets of one
> kind, GitHub fine-grained personal access tokens that the owner makes, one for
> each lab user: public repositories only, read-only, no account permissions,
> expiring within 7 days. Each lives in a file private to the user under
> `~/secure-claude-lab`, is read only by the gateway, is never in the repository,
> a log, a reply or CI, and is revoked after the run. Claude never reads, prints
> or copies one; the owner runs anything else that uses them.

The root `README.md` warning and `docs/limitations.md` get the same exception in
one line each, and a limitation: the gateway cannot see what a token may do, so a
wider token would work just as well. Refusing classic tokens is the one narrowing
it can do itself.

## Scope

- `components/gateway/mcp_gateway.py` and its tests, property tests and deliberate
  mistakes; `components/mock-llm` (the second scripted step); the offline check
  `manual_claude_check.py --mcp`, which gains a stand-in for GitHub's server; the
  test client `lab_invoke.py --mcp`, which must pass with either policy.
- A stand-in for GitHub's server for offline tests, which replays replies recorded
  from the real one. The owner makes the recording with a script; I read every
  recorded file before it is committed, and no token or account name is in one.
- The policy's new form in `README-mcp.md`, `docs/other-addresses.md`,
  `deploy/aws/host-setup.sh` and its rehearsal checks (mock only there).
- Pages: the new section, the limits, the concept diagram under `docs/concepts/`,
  the product file's capability line.

## Not in this task

- GitHub's server on the AWS host. The host's policy names the mock alone.
- More than these two servers, or a server named in a file.
- Rules about a tool's arguments. What a model writes into a call goes to GitHub.
- Looking into or cleaning what GitHub returns. Text that anyone on GitHub wrote
  reaches the model, as the page already says of any tool server. Listed limit.
- A stream of more than one event, progress messages, resuming a stream. If
  GitHub's server starts sending any of these, its tools stop working until a new
  task; the mock's tools go on. Accepted risk.
- Keeping a copy of GitHub's 147,000-character list. It is fetched for every list
  request, as the mock's is. Accepted: a lab with a few requests.
- The broker, the signing helpers, the authorization server and the lab's tokens:
  no change. One lab token covers both servers; the gateway's rules keep a user
  from a tool, and on GitHub's side both tokens can do the same.
- A second GitHub account, or tokens that differ in what they may do.
- A token per user for the mock, which keeps its one shared secret.
- `get_me`, the GitHub tool that tells who owns the token, is in no policy the
  pages give.

## Acceptance criteria

Offline, in CI:

- [ ] A policy in the new form loads; each of these stops the gateway at start: the
      old form, an unknown server name, a tool given to two servers, a user's tool
      that no server owns, a user with a GitHub tool and no token file, no token
      folder, a folder or file others can read, a classic token, one token given
      to two users.
- [ ] With both servers answering, a list request returns exactly the caller's
      tools from both, and nothing a server offered beyond the policy or under the
      other server's tool name.
- [ ] With GitHub's stand-in failing in each way of point 6, the list holds the
      mock's tools, the log names `github`, and no reply is 401. The same with the
      mock failing and GitHub answering. With both failing, the request fails.
- [ ] A call reaches only the owner of the tool. Across every test in the suite,
      a GitHub token is seen only in requests to GitHub's address and the mock's
      secret only in requests to the mock's, and none is in any log line or
      reply.
- [ ] Every request to GitHub's stand-in carries the token of the user who made
      the request, also when the two users' requests overlap in time. A user with
      no GitHub tool causes no request to it. With one user's token refused, that
      user's list holds the mock's tools and the other user's list is whole.
- [ ] The recorded list reply and a recorded call reply from GitHub pass. Each
      refused stream of point 7 is refused with `invalid_upstream_response`, or
      `upstream_timeout` for the one that does not end.
- [ ] Nothing of the caller's request but the tool's name and arguments is in the
      request to GitHub's stand-in.
- [ ] For each new check, a deliberate mistake that removes or weakens it makes at
      least one test fail; the list is in the task's record and the whole existing
      list is rerun.
- [ ] `manual_claude_check.py --mcp` runs the real Claude Code against both servers
      (GitHub's as the stand-in) and ends with both tools called.
- [ ] All suites, lint, the docs check and the AWS host rehearsal pass. CI makes no
      connection to the internet for this.

Live, on the owner's Mac, recorded in the task folder:

- [ ] The lab runs with both servers and two narrow tokens the owner makes, one
      per user. For each user in turn, the broker starts the real Claude Code,
      which lists that user's tools of both servers and calls `lab_echo` and one
      GitHub tool; the gateway's log shows `tool_called` for each, and no token
      is in any terminal output or log.
- [ ] GitHub's own page for each token shows it was used, which is the one sign
      from outside that each user's requests carried that user's token. The owner
      looks.
- [ ] With the first user's token file replaced by a made-up token of the right
      shape, that user's run lists and calls the mock's tool and the log names
      `github` as failed; the second user's run still calls a GitHub tool.
- [ ] The owner revokes both tokens after the run.

And: an independent verifier pass with its findings answered, a concept page with
Mermaid diagrams, and a pull request with every check line read.

## Open questions for the owner

All four were answered by the approval, as recommended.

1. **The exception's wording**, above, now for a token per user. Is 7 days the
   right longest life?
2. **How the live run makes Claude Code call a GitHub tool.** Recommended: the
   scripted mock model (point 9), free and repeatable, and the same step runs
   offline in CI. The other way is a real model on Bedrock, which costs money,
   needs the AWS host, and is the next task's subject anyway.
3. **Which GitHub tools the pages' policy names.** Recommended: three that read
   public things, `search_repositories`, `get_file_contents` and `list_commits`,
   with the first user given one and the second all three, like the mock's tools
   today. The scripted call uses one of them on one public repository; which
   repository and the exact arguments are settled in the plan, once the recording
   shows the tools' argument forms.
4. **The old policy form is refused**, not kept working (point 2). A lab made
   before this change needs its policy file written again.

The plan comes next and also needs approval. Its first step is the owner's
recording run, which is also the first tool call ever tried on GitHub's server: if
that reply is not one event with one finished result, point 7 changes before any
code is written.
