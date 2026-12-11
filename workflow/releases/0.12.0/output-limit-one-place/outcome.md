# Outcome: output-limit-one-place

Status: done and verified; waiting for the owner's word to merge the pull request.

A restructure that changes no behaviour, small enough that this page is its
whole record.

## The problem

The broker's text-only profile tells Claude Code to ask for at most 10,000
output tokens, and a Bedrock route must allow as many or it refuses the
request. The number was written twice, in the broker and in the offline check
with the installed Claude Code, and no test compared either with a route. Before
0.10.0 the broker's number was raised and the check's route still allowed 128;
two of the three checks failed for weeks, and they are not in CI.

## What changed

- The number is written once, as `PROFILE_OUTPUT_TOKENS` in
  `components/broker/broker.py`. `child_env` and
  `components/gateway/manual_claude_check.py` use that name.
- A test in `components/broker/tests/test_broker.py`,
  `test_every_route_the_lab_writes_allows_what_the_text_only_profile_asks_for`,
  ties it to every route the lab writes: the example route file, the route
  `deploy/aws/use-bedrock.sh` builds, the most a route may allow, and every
  route the Claude Code check builds.

Claude Code is started with the same environment as before; the verifier
compared it with the one `main` builds and found them equal.

## How it was proven

All on 2026-12-11, offline.

- The test was shown able to fail. Each of these was made in turn and the test
  failed, then every file was restored: the profile's number above the ceiling;
  the example file below the number, and above the ceiling; the host script's
  route below the number; a route in the Claude Code check with the default
  limit, with half the limit, and a third route without the limit.
- Suites on this Mac: gateway 637, broker 285 (22 hardware skipped), tools 185;
  lint passes. They ran one commit before the last, which changed only the new
  test; the broker's test file was run again after it.
- The three checks with the installed Claude Code (no option, `--mcp`,
  `--bedrock-mcp`): each ended with exit code 0.
- Both whole lists of deliberate mistakes were rerun on the last commit, because
  the change edits `broker.py` and adds a constant: 252 of 252 and 47 of 47
  caught.
- Not run: the other suites (nothing they import changed), the Linux container
  run (no code that starts processes changed; CI runs Python 3.12), and a live
  lab run (no behaviour changed).

## Verifier pass, 2026-12-11

Verdict: holds with caveats. The change itself it could not break; the caveats
were about the new test.

| Finding | Answer |
|---|---|
| A new route in the Claude Code check built without the limit passed the test, the very mistake this task is about | Fixed: every `routes(...)` call in that file must end with the profile's number |
| Arithmetic on the number in such a call passed | Fixed by the same check |
| A written route above the most a route may allow passed; nothing else reads the example file | Fixed: each written limit is put through the route check |
| A limit in `deploy/aws/use-bedrock.sh` that depends on a condition, or is assigned again later in the script, passes: the test reads the script as text | Accepted and filed in the backlog as `host-route-limit-read-as-text`. Nobody has a reason to write either, and the test fails, not passes, for other rewrites of that line |
| The 10,000 in the README files is prose nothing checks | Accepted: the number has changed once in the project's life |
| The list of deliberate mistakes had to be rerun | Done, results above |
