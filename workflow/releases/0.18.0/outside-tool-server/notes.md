# Notes: outside-tool-server

Status: shipped; merged into `main` on 2026-12-18 on the owner's word (pull request 140, merge commit `323b03b`)
Next action: none. The branch is deleted, and both runs on `main` after the merge passed.

## Where the work stands (2026-12-18)

- All units are built and committed on the branch `outside-tool-server`.
- The live run passed on 2026-12-18: [live-run.md](live-run.md).
- All three tools of the policy have been recorded answering on GitHub's real
  server, and the recorded replies pass through the gateway in tests. In the live
  run Claude Code called `get_file_contents` on the real server as each user.

## The recording (2026-12-18)

The owner ran `record_github.py` once. What it showed:

- The list (147,068 bytes, 29 tools) and the call of `search_repositories` are each
  a stream of one event with one complete result. Both pass the gateway's checks
  with no change to `one_event`. The token is 93 characters, inside the form the
  gateway accepts.
- The calls of `get_file_contents` and `list_commits` were refused: status 400,
  error -32020, "missing Mcp-Param-owner header". GitHub's tools mark `owner` and
  `repo` with `x-mcp-header`, and the protocol then wants them as headers too. The
  gateway now sends them (`REPEATED`, `header_value`), seven deliberate mistakes
  `M-UPSTREAM-1p` to `1v` are caught, and a test compares the table with the
  recorded list.
- A made-up token gets 401 as plain text.
- Six of the replies, from the two runs, are test fixtures in
  `components/gateway/tests/recorded/`. The reply of `list_commits` is not one of
  them, as the plan said: a commit list holds people's names. The `recordings`
  folder here is not committed.

The owner ran it a second time, with the headers. What that showed:

- `get_file_contents` for the path `README` answers with a text and the file as a
  resource (`Hello World!`). The offline check with the real Claude Code now
  replays this reply, and step 5 of the README section shows what Claude Code
  makes of it.
- `list_commits` answers with a result whose structured part is a list. The
  gateway refused that: since 0.2.0 it allowed an object only. A probe with the
  real Claude Code showed it accepts a list, and that dropping the structured part
  of a tool that states an output form makes Claude Code refuse the result. So a
  list is now allowed, and nothing else new (`M-CALLRESULT-1s`, `1t`).
- A call without a required argument answers 200 with a result marked as an error,
  which the caller gets as it is.

The rule for the headers was read in the protocol's draft pages (tools, and
Streamable HTTP, "Custom Headers from Tool Parameters"), not in the dated revision
the gateway speaks. GitHub's server enforcing it is the evidence that it applies.

## Checks run, all offline, on this Mac

- Suites, after the last change: see "Results" below.
- Lint (`uv run ruff check`) and the docs check: pass.
- `shellcheck deploy/aws/*.sh`: pass. The AWS host rehearsal passed twice (one Mac
  and two Macs) after the policy's new form went into `host-setup.sh`.
- The three offline checks with the real Claude Code (`manual_claude_check.py` with
  no option, `--mcp`, `--bedrock-mcp`): pass. In `--mcp` Claude Code called
  `lab_echo` on the mock and `get_file_contents` on a stand-in for GitHub's server.
- Skipped on this Mac, as always: 23 live Keycloak tests, 49 hardware signer
  tests, and the Windows-only tests. The two Windows lists of deliberate mistakes
  run only in CI.

## Deliberate mistakes

Each new check was removed or weakened, one at a time, to see a test fail. The
entries are in `workflow/verification/properties/mutants.toml`:

- `M-TOOLPOL-1a` to `1i`: the policy file's form, unknown servers, a tool with two
  owners, a user's tool with no owner.
- `M-ONEEVENT-1a` to `1j`: the reader of a one-event stream.
- `M-TWOSERVERS-1a` to `1q`: which server a call goes to, which credential it gets,
  whose tools count, a failing server, the joined list's size, the client's options.
- `M-GHTOKEN-1a` to `1p`: the token folder and files, the token's form, one token
  per user.

One entry was tried and dropped: comparing the folder's mode with `& 0o077` in
place of `!= 0o700` weakens nothing a test can see.

## The verifier's findings and their answers

An independent verifier tried to refute "it works" on 2026-12-18. It could not get
a token, a secret or a tool to the wrong place. It found six things:

1. **The recording and the live run are missing, and two sentences in the pages
   state what has not been seen.** True, and known: both wait for the owner. The
   sentence that a one-event stream is "the only form" GitHub answers in now says
   what was observed, a list request. The expected last line of step 5 stays, and
   is checked in the live run.
2. **No test noticed the owner check of the token folder and files removed.**
   Fixed: a test gives the folder, then a file, to another user. `M-GHTOKEN-1m`, `1n`.
3. **A list from GitHub that passed every check could, written out again, be too
   long for the broker, which then gives Claude Code no list at all.** Fixed: the
   joined list has one limit, measured as it is written, the mock's tools are
   counted first, and a server whose tools no longer fit is left out and logged.
   `M-TWOSERVERS-1p`, `1q`. The broker's side was read, not run.
4. **A token folder that is a link was accepted when named with a slash at its
   end.** Fixed: the slash is taken off before the folder is opened. `M-GHTOKEN-1p`.
5. **The scripted mock model answered 500 for a result placed before its call.**
   Fixed, with a test. Claude Code does not send this.
6. **No test noticed all white space taken off a token in place of one line end.**
   Fixed: four endings are refused at start. `M-GHTOKEN-1o`.

## Decided on the owner's behalf

- GitHub's address is a constant in `components/oauth-lab/lab_addresses.py`; no file
  can change it.
- The joined list has one size limit and the mock comes first (finding 3).
- Four README test counts that were already out of date were corrected.
- A tool result's structured part may now be a list as well as an object. This
  widens a check that has stood since the MCP gateway was built; without it one of
  the three tools the spec names does not work.
- The two header names are a fixed table in the gateway's code, not read from the
  tool list: the gateway keeps no copy of a list, and a table cannot be changed by
  what a server sends. The cost is listed as a limit: a tool that asks for another
  argument as a header does not work until the table is changed.

## Results

The last run of everything, on 2026-12-18, after both recordings were built in:

| Check | Result |
|---|---|
| `mock-llm` | 36 passed |
| `mock-mcp` | 33 passed |
| `oauth-lab` | 161 passed, 23 skipped (live Keycloak) |
| `oauth-as` | 275 passed, 16 skipped (Windows-only) |
| `gateway` | 837 passed, 275 of them the MCP gateway's (run again after the second verifier's answers) |
| `broker` | 429 passed, 66 skipped (49 hardware, 17 Windows-only) |
| `tools` | 185 passed |
| Lint, docs check | pass |
| The three offline checks with the real Claude Code | pass; `--mcp` replays GitHub's recorded list and file reply |
| Whole list of deliberate mistakes | 430 entries, 430 caught; the one entry added since, `M-UPSTREAM-1w`, was run alone and caught |

## The second verifier's findings and their answers

A second independent verifier looked only at what came after the recordings: the
two headers and the list as a structured part. It could not break either: 49
hostile values of `owner`, among them line ends with a second header, went out as
one header in the Base64 form, on the wire as well. It found:

1. **No test noticed the character DEL sent as plain text.** Fixed: DEL and NUL are
   among the tested values, and `M-UPSTREAM-1w` is caught.
2. **Three things rest on the protocol's text and were never seen on GitHub's
   server**: the Base64 form, an empty text (sent in the Base64 form), and a
   Base64 mark written in capitals (sent as it is). Also, an `owner` that is a
   number gets no header. Accepted, and listed as a limit: both recordings sent
   plain names only, and the worst outcome of each is a 502 for an odd value.
3. **Lines in these notes and in the plan were out of date**, and the recorded
   commit list had been committed against the plan. Fixed: the lines are
   corrected, and that file is removed; its test uses a made-up reply of the same
   form.
4. **Two assertions proved little.** Fixed.
