# Release record: 0.18.0

What was decided, what proved this release, and how to undo it.

Status: shipped 2026-12-19

**Scope.** Approved by the owner on 2026-12-19. The four tasks the release was
planned with on 2026-12-16 are all shipped, and nothing slipped. One change that
was not planned rides along: pull request 141, which brought the pages in line
with the code, wording only.

| Task | How it ended | Pull request |
|---|---|---|
| `broker-helper-death-exit-code` | shipped | 138 |
| `shape-outside-tool-server` | decided, no code change | 139 |
| `outside-tool-server` | shipped | 140 |
| `real-model-long-session` | run live, no code change | 142 |

**Verification.** On 2026-12-19, on `main` at `c41d832` (the merge of pull request
142). The release branch adds this record, the changelog and the version number,
and changes no code.

Since 0.17.0 the code outside tests changed in the MCP gateway
(`components/gateway/mcp_gateway.py`, with `lab_fixtures.py`, `lab_invoke.py` and
`manual_claude_check.py` beside it), the broker (`broker.py`, `broker_reasons.py`),
the mock model, one constant in `components/oauth-lab/lab_addresses.py`, and one
line of `deploy/aws/host-setup.sh`. No dependency changed, and neither did either
signing helper's source or Keycloak's realm.

- Live, in a fresh clone of the public repository under the home folder, with the
  pages' own blocks taken by their text, a lab folder of the run's own, Claude Code
  2.1.337, the mock model, and the owner signing in at Keycloak as
  `synthetic-employee`. The lab was made at `v0.17.0` and the clone then moved to
  `c41d832` (see the upgrade path). Four runs of the broker:
  1. The software key and the fixed prompt: `MOCK_OK`, exit 0.
  2. MCP mode with the software key: `MCP tools: mcp__lab__lab_echo` and
     `MOCK_TOOL_OK — lab_echo returned: {"result":"MOCK_TOOL_CALL"}`, exit 0. The
     MCP gateway logged `discovered`, `tools_listed` and `tool_called` for
     `synthetic-gateway-subject-01`, the last naming `lab_echo`.
  3. MCP mode with the Secure Enclave key, the helper built from this version:
     `hardware_signer_selected` and the same two lines, exit 0.
  4. The headline fix: a typed session with the Secure Enclave key, started in a
     terminal. With Claude Code at its prompt the helper's process was ended from
     outside. The broker printed "The broker stopped: the signing helper stopped,
     or gave an answer the broker cannot use. It stops when the screen locks.
     Start the broker again for a new session.", logged `session_failed` and
     exited with 1. No traceback, and no broker, helper or session folder was
     left. No message had been typed: the owner could not find the terminal tab,
     and chose this.

  Over the four runs the authorization server logged 6 `exchange_succeeded` and
  the model gateway 5 `invocation_succeeded`. No log of the run holds a traceback.
- The sign-in suite with Keycloak running, in that clone, twice: 184 passed, none
  skipped, both times.
- The broker's suite with the hardware tests on, in that clone, with the screen
  unlocked: 470 passed, 25 skipped (all Windows only). That is the 41 hardware
  tests a Mac can run.
- The three offline checks with the real Claude Code 2.1.337, in that clone
  (`manual_claude_check.py` with no option, `--mcp`, `--bedrock-mcp`): passed.
- Offline on the owner's Mac (Python 3.14.7), in the working copy at `c41d832`:
  mock model 36 passed; mock tool server 33; sign-in 161 (23 skipped, live
  Keycloak); authorization server 275 (16 skipped, Windows only); gateway 837;
  broker 429 (66 skipped: 49 hardware, 17 Windows only); tools 185. Lint and the
  docs check pass.
- The whole main list of deliberate mistakes at `c41d832`: 431 of 431 caught.
- Continuous integration on `c41d832`: all nine lines passed. They include Linux
  with Python 3.12 and 3.14, the two Windows jobs with their two lists of
  deliberate mistakes, the host rehearsal, and the job with the newest Claude
  Code.
- Earlier in the release, on a task's branch and not repeated here: GitHub's real
  server behind the gateway, on 2026-12-18 at `3ba8c1f`
  ([record](outside-tool-server/live-run.md)); the two long sessions with real
  models on AWS, on 2026-12-19 at `328cabf`
  ([record](real-model-long-session/outcome.md)); a locked screen ending the
  helper, on 2026-12-17 at `f7de791`
  ([record](broker-helper-death-exit-code/outcome.md#live-check)).
- Each task that changed code or ran a procedure had an independent verifier
  pass, answered in its record. The release branch had none: it changes no code.
- Not verified for this release:
  - GitHub's real server on `main`. It needs two new tokens from the owner; the
    owner chose on 2026-12-19 not to repeat it. Since that run only pages changed under
    `components`, `deploy` and `tools`.
  - Anything on AWS on `main`, and a real model. The run of 2026-12-19 was from a
    branch whose code is the same; two pages differ.
  - A Windows laptop, with or without a TPM. CI's Windows jobs passed.
  - The second user, `synthetic-analyst`, in the live run.
  - A message answered in the typed session before the helper was ended, and a
    helper ended while a request is in flight.
  - The TLA+ models, which were not rerun. `keep_alive`, which one of them
    describes, did not change; the code around the broker's exit code gained two
    ways to end with 1, and the model of it was not looked at again.
  - Linux with Python 3.12 in a container on this Mac: CI's run stands for it.
  - The two checks deferred from 0.2.0.

**Upgrade path.** From 0.17.0, exercised. The lab folder of the live runs above
was made with `v0.17.0`'s own blocks, the quickstart's and the MCP guide's; then
the clone was moved to `c41d832` and `uv sync --locked` run, which changed
nothing. Keys, certificates, the exchange policy and Keycloak's realm worked as
they were, and the quickstart's service blocks are the same text in both versions.

One thing does not carry over, and it is intended
([spec](outside-tool-server/spec.md), the fourth open question, which the
owner settled): the MCP gateway's tool policy
file. With the file as 0.17.0 wrote it the gateway ended at start, exit 1, with
"MCP gateway CA, tool policy, tool server credential or GitHub token
configuration invalid". The file was written again with the one `printf` line of
0.18.0's MCP guide, and the gateway started and served runs 2 and 3. The
changelog says this first. The message names four possible causes and not which.

The helper's source is the same in both versions, so one built under 0.17.0 needs
no rebuild; the runs here used one built from this version.

What else someone might notice: exit code 1 and a line naming the helper where
0.17.0 gave 130, for anyone whose script reads the code.

**Rollback plan.** Nothing is deployed, so a rollback is removing the tag and the
GitHub release. A user who hits a problem returns to `v0.17.0` with
`git checkout v0.17.0` and `uv sync --locked`, and writes the MCP tool policy file
in 0.17.0's form again, since 0.17.0 refuses the new one, as its code reads; the rest of the
lab folder needs nothing. This direction was not exercised. The signal would be a
gateway that sends a GitHub token anywhere but GitHub's address or writes one to
a log, a tool reaching a user the policy does not give it, a broker that stops
where 0.17.0 did not, or a secret or local detail found in the tagged history.
For a defect, the normal course is a fix and a new release.

**Ship.** The owner approved the ship on 2026-12-19, with the list of what was not
verified in front of them. The release pull request (143) was merged after its
seventeen checks passed; its head was `a8040c2`. The merge commit `2494b69` on
`main`, whose files are exactly that head's, was tagged `v0.18.0` after continuous
integration passed on it (all nine lines, the job with the newest Claude Code
among them), and the GitHub release was published with the 0.18.0 changelog
section, its links pointed at the tag and each opened. Nothing is deployed.

**Hygiene pass, after the ship.** The roadmap's four rows read shipped. The eight
accepted decisions were listed; the three that touch the MCP gateway or the broker
and are older than this release (0003, 0004, 0005) were searched for the words
this release changed, and none speaks of them. `workflow/PROJECT.md` gained its
pitfalls and the exception for GitHub tokens during the tasks; this pass added
and dropped none. The capability map already says what shipped. The backlog
gained one line from the upgrade check, `mcp-gateway-start-says-which`; none was
dropped or merged. The notes of `outside-tool-server` are kept: that task has no
outcome page, and its notes hold the verifiers' findings and their answers. The
branches of the four tasks and of the release are deleted.

Left as it is: the folder `recordings` beside those notes exists only on the
owner's Mac, is not in the repository, and holds what GitHub's server answered,
a commit list with people's names among it. Deleting it is the owner's call.

Not done by this pass: the roadmap still shows 0.18.0 as the current release.
The tasks named for the release after it are tentative; confirming them is
release planning.

## Next action

None. The release is shipped. Next is planning 0.19.0.
