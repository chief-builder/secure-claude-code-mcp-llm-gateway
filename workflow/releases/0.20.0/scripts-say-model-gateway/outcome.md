# Outcome: scripts-say-model-gateway

Status: done on 2026-12-23. Wording only: comments, one line of the host's set-up
log and three check names. No behavior changed.

The task: the pages say "model gateway" since 0.19.0, and the host's scripts and
a few code comments still said "LLM gateway". It is first in 0.20.0 so that the
set-up script is split, in the next task, with the settled name in it.

## What changed

Ten lines in six files, each the words "LLM gateway" replaced by "model gateway":

- `deploy/aws/host-setup.sh`: two comments, and the name the set-up log gives
  the service it waits for (`wait_for "the model gateway"`).
- `deploy/aws/expected/role-guard.sh`: the same comment, because the rehearsal
  compares this file with the one the set-up script writes.
- `deploy/aws/rehearse-checks.sh`: the names of three checks.
- `deploy/aws/use-bedrock.sh`: one comment.
- `components/gateway/mcp_gateway.py`: two comments.
- `components/gateway/tests/test_mcp_gateway.py`: one comment. The roadmap line
  did not name it; it is the same leftover.

## What was left as it is, on purpose

Names that programs read are not wording: the token audience
`urn:lab:llm-gateway`, the scope `llm:invoke`, the replay database's file name
`llm-gateway-request-proof-replay.sqlite3`, a test's variable `llm_gateway`, the
repository's address and the project's title. Changing any of them would change
behavior or break a link.

## Checks run on 2026-12-23, on this Mac

- `shellcheck deploy/aws/*.sh`: no finding.
- `bash deploy/aws/rehearse.sh`: "REHEARSAL PASSED". Its output shows the three
  renamed checks passing. The rehearsal does not start the services, so the
  changed line of the set-up log was not seen printed; it is one quoted name
  handed to `wait_for`.
- `uv run ruff check`: passed.
- Suites: `gateway` 837 passed; `broker` 429 passed, 66 skipped (the hardware
  and Windows-only tests); `tools` 188 passed. The other four suites were not
  run; nothing they read changed.
- `uv run python tools/check_docs.py`: 0 problems.
- The lists of deliberate mistakes quote none of the changed lines, so they were
  not rerun.

No independent verifier pass: the project exempts wording-only changes.
