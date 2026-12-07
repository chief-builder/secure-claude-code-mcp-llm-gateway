# Plan: real-model-tool-call

Consumes: [spec.md](spec.md)
Status: **approved** by the owner on 2026-12-07. Approval was needed because unit 1
changes the broker's command line, which is on the broker's local side.

**Design summary.** No new structure. Three small changes make the run possible,
one probe makes the ordinary reply form visible, and the rest is the run itself.

- Broker: delete the two lines in `main` that refuse the pair, and add a second
  prompt constant chosen in `launch` when an MCP gateway is given. The session
  secret, the loopback listener, the header checks, the child's environment and
  what Claude Code may reach are not touched.
- `use-bedrock.sh`: `tool-use` is read the way `prepare` is, and passed to the
  small program that writes the routes file.
- Probe: one request body with one tool; reuse the functions that read a plain
  reply and a stream for the stop-sequence check where they fit.

**Who does what in the live run.**

- **The owner, in the AWS console:** re-activates the lab user's access key
  before the run and deactivates it after, and confirms the account may use the
  model.
- **The owner, at the Mac's prompt:** runs short scripts Claude writes under the
  session's folder, each assembled from blocks of `deploy/aws/README.md` found by
  their text: who the CLI is signed in as and the nothing-left checks; create the
  stack; delete the stack and the nothing-left checks again. Signs in to Keycloak
  in the browser when a run asks.
- **Claude:** everything without `aws` in it: the session's keys, the host's
  identity check, the tunnels, the switch to Bedrock over SSH with the
  administrator's key, the probe, the broker runs, reading the host's logs.

All work on the Mac is done from a fresh clone of the merged commit under the
home folder, so the README that is followed is the published one.

**Units.**

| # | Unit | Check | Status |
|---|------|-------|--------|
| 1 | Broker: allow the pair; the MCP-mode prompt | broker suite; a new test for the pair; `manual_claude_check.py` in three modes | **done** |
| 2 | `use-bedrock.sh tool-use` and its rehearsal checks | `bash deploy/aws/rehearse.sh`; `shellcheck deploy/aws/*.sh` | **done** |
| 3 | `lab_invoke.py --tool-check` with tests | `test_lab_invoke.py` | **done** |
| 4 | Documents for the procedure, written so the run can follow them | `tools/check_docs.py`; the new blocks pasted into an interactive shell where they need no host | **done**: every new block needs the host, so they are first pasted in the live run |
| 5 | All suites here and on Linux; verifier pass; pull request; merge on the owner's word | CI, 12 lines | **done** |
| 6 | The live run, steps 1 to 5 of the spec, then delete | the acceptance criteria marked "Live" | **done** |
| 7 | Record, documents updated with what was seen, roadmap row, second pull request | CI; merge on the owner's word | **done** |

**Checks shown able to fail.** The pair's refusal is removed, not added, so there
is no security check to break on purpose in unit 1; the test for it fails on
today's code. The probe's verdict is tried against replies that must fail it.
Any change to the adapter after the live run gets a mutant.

**Risks.**

- *Bedrock sends something the adapter refuses* (a `type` inside a tool call, a
  block for thinking, an ID of another form). Signal: the probe prints a 502, or
  the broker's reply is an error. The probe runs first so that this shows in the
  cheapest step. Then: fix on a branch with a test, merge, update the host's
  clone as its administrator, restart the gateway, go on.
- *The model answers without calling the tool.* Signal: the broker's reply has no
  tool result and the host has no `tool_called` line. Then: the run is recorded
  as it happened, and the prompt is reworded once; a second miss is a finding for
  the owner, not something to keep retrying.
- *128 output tokens are too few for the call.* Signal: stop reason `max_tokens`,
  which the adapter refuses. Unlikely for one short argument; if seen, it is a
  decision for the owner, not a quiet raise.
- *The account may not use the model.* Signal: a 503 from the gateway and
  `AccessDeniedException` in its log. The owner's to fix in the console.
- *The host's three-hour limit.* The run is planned for about an hour; a fix
  cycle that outlasts the host means a second stack, created by the owner.
