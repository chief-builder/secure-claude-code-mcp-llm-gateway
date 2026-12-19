# Plan: outside-tool-server

Consumes: [spec.md](spec.md) · Status: approved by the owner on 2026-12-18 (a change to which tools the gateway
accepts, where it connects and what secrets it holds).

## Design summary

All of it is in `components/gateway/mcp_gateway.py`, except the scripted model's
second step. No new module and no new dependency.

- **Servers.** A fixed table in the code: `mock` at the lab's address for it, and
  `github` at `https://api.githubcopilot.com/mcp/readonly`. Each has its own HTTP
  client. The mock's is today's. GitHub's checks the certificate against the
  HTTP library's list, follows no redirect, reads no proxy setting, and waits at
  most 5 seconds to connect.
- **Policy.** `load_tool_policy` returns two things in place of one: which server
  owns each tool, and each user's tools. It refuses what point 2 of the spec lists.
- **Credentials.** One function answers "what is sent to this server for this
  user": the mock's shared secret, or that user's GitHub token. It is the only
  place a credential is chosen, and `upstream_request` takes the server and the
  credential together, so a token cannot be paired with the other address.
  `load_github_tokens` reads the folder with the rule the nonce key already has
  (a regular file of this user, mode 600, one name, never a link; the folder
  mode 700), accepts only `github_pat_` followed by letters, digits and
  underscores, and refuses two files with one token.
- **One list.** A list request asks, at the same time, each server that owns at
  least one of the caller's tools. Each server's answer is read and checked as
  today, each within its own limit of 1 MB and 20 pages, all within the one
  30-second limit. From each answer only that server's own tools of the caller
  are kept. A server that fails is logged (`tool_server_failed server=github`)
  and left out; if every asked server fails, the request fails with the first
  failure, as today. A caller with no tools gets an empty list and no server is
  asked.
- **One call.** After the per-tool rule, the call goes to the owner of the tool
  with that server's credential for that user.
- **Reading a stream.** `fetch` accepts `application/json` as today, or
  `text/event-stream`. For a stream it reads the whole body under the same size
  limit, then one small function, `one_event`, returns the data of the one event
  or refuses. What it accepts is exactly what the recording shows GitHub sends
  (which line endings, which fields); every other field, a comment line, a second
  event, an empty stream and data that does not end are refused. The data then
  goes through `sendable_json` and the checks a JSON reply passes.
- **Log lines.** The server's name, from the fixed table, is added to
  `tool_server_failed` only. No other line changes.

Alternatives that lost: server addresses in the policy file (a file could then
point a token at any address); one HTTP client for both servers (the loopback
client would have to trust public certificates, and one server's settings would
be the other's); asking the servers one after the other (a slow GitHub would
delay the mock's tools by its whole wait).

No new decision record: decision 0008 and its note of 2026-12-18 cover it.

## Units

Each ends in a check and a commit. Every gateway unit comes with its tests, its
property rules in `workflow/verification/properties/rules.md` and its deliberate
mistakes in `mutants.toml`.

| # | Unit | Check | Status |
|---|------|-------|--------|
| 1 | **Recording, by the owner.** [`record_github.py`](record_github.py) sends seven requests with one token: the tool list, four calls about the public repository `octocat/Hello-World`, and a list and a call with a made-up token. I read every recorded file; the list and the `get_file_contents` call become test fixtures, the others are read for their form only (a commit list holds people's names). | The call's reply is one event with one finished result. If not, the spec's point 7 changes and I stop for the owner. The tools' argument forms are known. | **done**: recorded twice on 2026-12-18, see [notes.md](notes.md) |
| 2 | **Policy with owners.** The new form, its refusals, and every place that writes or builds a policy: tests, `manual_claude_check.py`, `tools/tests/test_lab_users.py`, the two pages' blocks, `deploy/aws/host-setup.sh` and its rehearsal checks. Behaviour is otherwise as today, mock only. | Gateway, broker and tools suites; property rule P-TOOLPOL-1 rewritten and its mistakes caught; the AWS host rehearsal; `shellcheck`. | **done**, the rehearsal passed twice |
| 3 | **The stream reader.** `one_event` and `fetch`, still with one server. | The recorded list passes through a stand-in; each refused stream of the spec is refused; a property test that any change to a good stream (a second event, a cut, an added field) is refused or leaves the answer unchanged; mistakes caught. | **done** against hand-made streams; the recorded replies are added after unit 1 |
| 4 | **Two servers.** The table, the two clients, the credential function with a token table handed to `create_app`, the joined list, the failing server, the routed call. A stand-in for GitHub's server that replays the recordings and notes every request it gets. | The spec's offline criteria for the list, the failures, the routing and "which secret went where", the last one checked in a fixture that runs after every test of the suite. Two users' requests held open at the same time each carry their own token. Mistakes caught. | **done** against a hand-made stand-in; the recorded replies are added after unit 1 |
| 5 | **The token folder.** `load_github_tokens`, the option `--github-token-dir`, the refusals at start. Test tokens are made-up text of the right form. | Each refusal of the spec's first criterion; property test of the token's form; mistakes caught. | **done** |
| 6 | **The scripted model's second step** in `components/mock-llm`, and the offline Claude Code check with both servers (`manual_claude_check.py --mcp`), GitHub's as the stand-in. `lab_invoke.py --mcp` passes with either policy. | Mock model suite; `uv run python manual_claude_check.py --mcp` and `--bedrock-mcp` on this Mac with the real Claude Code; broker suite. | **done**; the real Claude Code called a tool on each server in the offline check |
| 7 | **Pages.** The new section in `README-mcp.md` (the two tokens step by step, the folder, the policy, the option, what leaves the lab, revoking), the limits there, in the root `README.md` and `docs/limitations.md`; a concept page with Mermaid diagrams; the product file's line; the exception and new pitfalls in `workflow/PROJECT.md`. | Docs check; every new shell block pasted into an interactive shell during unit 9. | **done**, but for what the recording and the live run may correct |
| 8 | **Everything again.** All suites, lint, the whole list of deliberate mistakes, the two Windows lists unchanged. | All pass; the list of mistakes tried goes into the task's record. | **done** on 2026-12-18, see [notes.md](notes.md); run again after units 1 and 9 if they change code |
| 9 | **Live run, with the owner.** A fresh clone under the home folder, the lab built from the pages' blocks, two tokens the owner makes, a run per user, then the run with a made-up token for the first user. | The spec's three live criteria, recorded in `live-run.md`. The owner revokes both tokens. | **done** on 2026-12-18: [live-run.md](live-run.md) |
| 10 | **Independent verifier**, asked to refute "it works": above all one user's token in another's request, a token in a log or reply, a stream that gets through, a failing server that hides the other's tools. Its brief carries the rule against load on this Mac. | Findings answered in the task's record; leftover processes looked for. | **done** on 2026-12-18, see [notes.md](notes.md); run again after units 1 and 9 if they change code |
| 11 | **Pull request.** Roadmap row set to shipped, both CI runs and the Claude Code workflow read line by line. Merge only on the owner's word. | Every check line read and listed. | done: merged on 2026-12-18 on the owner's word, all 17 check lines read |

## What the owner does

- Unit 1: run the recording, once, with the token already in
  `~/secure-claude-lab/github-mcp.token`.
- Unit 9: make two tokens, put each in its file, sign in to Keycloak as each
  user, look at each token's "last used" on GitHub, revoke both.
- Approve the merge.

## Risks

- **A call's reply is not one event.** GitHub's server may send a progress
  message first. Signal: unit 1, before any code. Then the owner decides between
  reading more of the stream and choosing other tools.
- **The argument forms are guesses** until unit 1 (`owner`, `repo`, `path`;
  `query`). A wrong guess shows as an error reply in the recording, which is
  itself worth having; the run is then repeated once with the right ones.
- **The recorded list is 147,000 characters of GitHub's text** in the test
  folder. Its server is published under the MIT licence; I check that before
  committing it, and cut the fixture down to the tools the tests use if not.
- **Hypothesis picks examples from the code's constants** (a known pitfall): new
  constants can stop an old mistake being caught. Signal: unit 8's whole list.
- **The policy's new form touches the AWS set-up script.** Signal: the host
  rehearsal in unit 2, about four minutes with Docker.
- **GitHub changes its server between the recording and the live run.** Signal:
  unit 9; the recording is then made again.
- **A request that holds two connections open** (the joined list) meets the
  existing rule for a caller who leaves. Cancelling stops both; a test leaves
  mid-list and checks that both stand-ins see their request ended.

## Changes to this plan while building

- Units 2 to 5 were built before unit 1, because the owner's recording had not been
  run yet. They are tested against hand-made replies in GitHub's form. The recorded
  replies are added, and the stream reader fitted to them, when the recording exists.
- Units 2 to 5 are one commit: they change the same functions.
- A server that owns none of the caller's tools is not asked for its list. Before, a
  caller with no tools still caused one request to the mock.
- A server left out of a list is named in the log (`tool_server_failed`, with the
  server and the reason) only when the list was still answered. A list no server
  answered is logged as the one failure it was before.
- The token loader refuses a user name that is not a plain name. A test showed that
  a name with `../` in it would have read a file outside the folder. A policy file
  cannot hold such a name, so this is a second check, not a fault that was reachable.
- GitHub's address is written in `components/oauth-lab/lab_addresses.py`, next to
  the lab's six, because a test there allows an address in no other file. It is a
  constant: the addresses file cannot name or change it, and a test says so.
- The lab's test client (`lab_invoke.py --mcp`) passes when GitHub's tools follow
  `lab_echo` in the list. It calls none of them.
- Units 6 and 7 were also built before unit 1. The scripted model reads the text of
  a tool's result; whether GitHub's real result has its text where the stand-in
  puts it is known only from the recording.
- The verifier ran before the live run, not after it, because the live run waits
  for the owner. Its six findings and their answers are in [notes.md](notes.md).
- The joined list has one size limit, with the mock's tools counted first. The plan
  gave each server its own limit; the verifier showed the broker would refuse the sum.
- **The recording, 2026-12-18.** The list and the call of `search_repositories` came
  back as one event with one complete result, and both pass the gateway's checks
  unchanged. The calls of `get_file_contents` and `list_commits` were refused with
  status 400 and error -32020: GitHub's tools mark the arguments `owner` and `repo`
  with `x-mcp-header`, and the protocol then wants each repeated as a header
  (`Mcp-Param-owner`, `Mcp-Param-repo`). The gateway now sends those two headers to
  GitHub's server, from a fixed table and not from the list, with the protocol's
  Base64 form for a value that is not plain text. The recorder sends them too, and
  the owner runs it a second time for the two calls that were refused. A made-up
  token is answered 401 as plain text, not 400; the stand-ins now do the same.
- A tool result's structured part may be a list as well as an object: the second
  recording showed `list_commits` sending one, and the gateway refused it.
- A second verifier looked at what the recordings changed. Its findings are in
  [notes.md](notes.md).
