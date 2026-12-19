# Notes: outside-tool-server

Status: in progress
Next action: the owner runs the recorder (plan, unit 1). Then the recorded replies
become tests, and the live run (unit 9) follows.

## Where the work stands (2026-12-18)

- Units 2 to 7 are built and committed on the branch `outside-tool-server`. Nothing
  is pushed.
- Not done: the recording (unit 1), the live run (unit 9), the pull request (unit 11).
- No call of a tool on GitHub's real server has been seen yet. The form of its
  reply, the arguments `owner`, `repo` and `path`, and where the text of a result
  sits are taken from GitHub's published tool list and are confirmed only by the
  recording. Three places depend on them: `one_event`, the scripted mock model, and
  step 5 of "Add GitHub's tool server" in `components/gateway/README-mcp.md`.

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

## Results

The last run of everything, after the answers to the verifier:

| Check | Result |
|---|---|
| `mock-llm` | 36 passed |
| `mock-mcp` | 33 passed |
| `oauth-lab` | 161 passed, 23 skipped (live Keycloak) |
| `oauth-as` | 275 passed, 16 skipped (Windows-only) |
| `gateway` | 810 passed, 248 of them the MCP gateway's |
| `broker` | 429 passed, 66 skipped (49 hardware, 17 Windows-only) |
| `tools` | 185 passed |
| Lint, docs check | pass |
| Whole list of deliberate mistakes | 421 entries: 419 caught in the run, and the 2 others quoted lines the answers to the verifier had changed; repaired and run again, both caught |
