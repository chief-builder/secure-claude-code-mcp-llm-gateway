# Spec: broker-failure-map

Consumes: [intent.md](intent.md)
Status: **approved** — by the owner on 2026-12-15: tests and proof for all 36, faults shown and filed, and a printed reason as its own task in this release

## What was found first

Two read-only passes over the code on 2026-12-15, kept as working material in
[raw-failure-points.md](raw-failure-points.md) and
[raw-broker-only-restrictions.md](raw-broker-only-restrictions.md). Nothing was
run. Five findings were checked again by hand against the code; the rest are an
explorer's reading and are checked as the page is written.

**Failure points.** 143 places where the broker refuses, ends or exits, in
twelve stages from start to clean-up.

| | Count |
|---|---|
| All failure points | 143 |
| Of these, checks that protect a token, a key or the local boundary | 60 |
| Protecting checks with a test that sets up the condition | 46 |
| Protecting checks with no test | 14 |
| Protecting checks with a test, but no proof that the test fails when the check is removed | 22 |

The 14 with no test are mostly on the client key file on a Mac (the folder's
owner and mode, the key file being a link, the key's size and kind), the
broker's own checks of the token it was just issued, the shape of the signing
helper's public key and proof, and a credential inside a request body.

**What only the broker enforces.** Most rules that matter are enforced again
by a server: token lifetime, audience and scope, the tie to the key, the one
hour, the tool policy, the Bedrock profile, body size. Ten are the broker's
alone and no page says so. The ones that matter most:

- Claude Code's built-in tools are off only because the broker starts it that
  way. The mock model and a Bedrock route with tool use accept any tools.
- Claude Code gets none of the person's environment variables only because the
  broker passes a fixed list. `workflow/PROJECT.md` names "Claude Code never
  receives any AWS credential" as a boundary that must hold; only the laptop
  holds it.
- One request at a time, no retries, and the pace of renewal are the broker's
  habits. No server limits how often or how many at once a person may ask.
- No server can require the key to be held in hardware.

**Faults seen on the way** (read, not run; each is checked before it is filed):

1. A signing helper that fails in the middle of a session ends the broker as
   if the person had pressed Ctrl-C: `session_cancelled`, exit code 130.
   Checked by hand: `supervise_signer` cancels the run when the helper's
   process ends.
2. Every answer from the gateway that is not a 200 reaches Claude Code as 502,
   a throttle (429) included, so Claude Code never sees a rate limit as one.
   Checked by hand: `Invocation.forward` in `components/gateway/gateway.py`.
3. `session_failed` with no reason covers some forty different causes. A
   client key the broker refuses, Keycloak being down and a gateway being down
   look the same.
4. Four kinds of error are not in the list `main` catches and would print a
   Python traceback.
5. A listener slow to stop turns a session that ended well into
   `session_failed`.
6. A reply over 1 MB is logged by the broker as `mock_response_too_large`.
7. One failure path of the helper's client does not close the helper, where
   every other does.

## Behavior

Nothing the broker does changes in this task. It adds pages and tests.

**A page of the failure points**, under `docs/`, grouped by stage. For each:
the condition, what the person or Claude Code sees (status, event name, exit
code or printed line), whether it protects something or is a breakdown, and the
test that covers it or the word "none". Functions are named; no line numbers.

**A concept page with diagrams**, under `docs/concepts/`: the stages a session
passes through and where each can end; and what stands behind the broker's
rules when the broker is replaced.

**Tests for every protecting check that has none** (the 14), each with an
entry in the list of deliberate mistakes showing the test fails when the check
is removed.

**An entry in the list of deliberate mistakes for each protecting check that
has a test but no such proof** (the 22), where the check is in the broker's
own files. Where an entry goes uncaught, the test is strengthened.

**The limitations page and the root README** gain one item: what only the
broker enforces.

**Each fault above** is checked by running it where that is safe, and then
filed: a line on the roadmap's backlog with what was seen. None is fixed here.

## Scope

- The pages, the tests, the entries, the limitation, the backlog lines.
- The whole list of deliberate mistakes is run again before the pull request,
  as the project's rule for a task that adds tests and constants requires.
- Mac and Linux code paths. Windows paths are mapped in the page; a new test
  for one is written only if it can run on GitHub's Windows machine.

## Non-goals

- Fixing any fault found. Each becomes its own task, so that a change to how
  the broker fails gets its own plan and review.
- Printing a reason with `session_failed`. It changes what the broker prints
  and deserves its own spec: which words, and proof that none carries a secret.
  Filed as a task.
- Tests for breakdowns that protect nothing (a browser that does not open, a
  disk that is full). They are named in the page with "none"; the few most
  likely are listed for the owner to choose from.
- Any server-side enforcement of what only the broker enforces today. The page
  says what is open; closing it is a design question for a later release.
- Changes to the sign-in code in `components/oauth-lab` or to the gateway's
  shared checks. Changed on 2026-12-15 while building: three of the 36 checks are
  in the sign-in code, and the owner had asked for all 36, so tests and proofs
  for them are in scope after all.

## Other requirements

- Security: a new test never weakens a check to make itself pass; no key
  material is created inside the repository; test keys are made in the test's
  temporary folder.
- No deliberate load: the list of deliberate mistakes is run once, in the
  foreground, as it is in CI.

## Acceptance criteria

- [ ] The failure-point page exists, every row names a function that exists in
  the code, and `uv run python tools/check_docs.py` passes.
- [ ] Every protecting check in the page has a test named beside it, or the
  word "none" with a reason the owner accepted.
- [ ] Each new test fails when its check is removed: its entry in the list of
  deliberate mistakes is reported "caught".
- [ ] The whole list of deliberate mistakes runs with no entry uncaught that
  was caught before this task.
- [ ] The broker's suite passes on this Mac and in CI on Linux and Windows,
  and in a `python:3.12-slim` container if a new test starts a process.
- [ ] `docs/limitations.md` and the root README name what only the broker
  enforces, and their counts of limitations agree.
- [ ] Each of the seven faults is either shown by a run, with its output in
  the task's record, or marked "read only, not shown", and has a backlog line.
- [ ] The concept page's diagrams are seen to draw on GitHub.
- [ ] An independent verifier's findings are answered in the task's record.

## Open questions

None. The three put to the owner at approval are answered in the status line.
