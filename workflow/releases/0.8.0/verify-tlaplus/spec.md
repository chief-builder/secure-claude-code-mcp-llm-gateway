# Spec: verify-tlaplus

Release: 0.8.0 · Roadmap line: `verify-tlaplus` · Capability: Verification evidence
Status: **approved** (by the owner, 2026-12-06)

## Intent

**Problem.** The property tests of `verify-properties` judge one request at a
time. They cannot see a defect that needs two things to happen in an unlucky
order: a client leaving in the instant the last data arrives, two processes
writing to one replay database, a thread that fails to start after a lock was
taken. A friend of the owner found two such defects in release 0.7.0 with a model
checker. Only their summary reached us, not their models.

**Why now.** It is the second of the three methods the owner chose for release
0.8.0 on 2026-12-06, and the owner's decision on the third (Lean) waits for it.

**Success looks like.** Anyone with the repository and Docker can run one command
and watch a tool try every order of events in four small models of this project;
the friend's two findings are each reproduced or refuted, in the model and then
by a test on the real code; and there is a written method for modelling the next
piece of timing-dependent code.

**Constraints.** No application code changes in this task. A model is a
description of the code, written by us, so every claim it supports says so, and
every finding is shown on the real code before it counts.

## Spec

**Behavior.**

- A project skill, `.claude/skills/verify-tlaplus/`, describes how a model-checking
  run is done here: write each rule in plain words first, commit the rules before
  the models, write the smallest model that can break the rule, show the rule can
  fail by removing a protection from the model, show the model can reach the
  interesting situations at all, and reproduce every finding on the real code.
- The rules live in `workflow/verification/tlaplus/rules.md`. The models live in
  `workflow/verification/tlaplus/models/`, one `.tla` file and its configuration
  per model, each with a short header that names the functions it describes and
  what it leaves out.
- One script in the skill builds a Docker image and runs the checker (TLC) on
  every model, on each model's weakened variants, and on its reachability checks.
  It prints one line per check and ends with a count. A weakened variant that
  passes, or a situation that cannot be reached, is reported as a failure of the
  run.
- A rule that fails in a model is a candidate finding. It becomes a finding when
  a test on the real code shows the same thing. That test is marked as expected
  to fail (`xfail(strict=True, raises=...)`) and the finding gets a roadmap row.
  It is not fixed here.
- A candidate that cannot be shown on the real code is recorded in the outcome as
  a mistake in the model, with the correction.

**Scope.** Four models:

- **The replay store shared by several processes.** `ReplayStore.reserve` in
  `components/oauth-as/dpop.py`: its database transaction, its highest-seen
  clock and its purge. Rule: a key is accepted at most once, also when clocks
  differ or jump and when processes interleave.
- **The Bedrock worker thread and its lock.** `handle_async_request` in
  `components/gateway/bedrock.py`: one inference at a time, chunks in order, the
  lock always freed, the worker always ends. Finding to reproduce: the lock is
  never freed if the thread cannot start (the friend's TF-1).
- **A client that leaves mid-response.** `Invocation.__call__` in
  `components/gateway/gateway.py`: exactly one audit event per request, the
  upstream connection always closed, a failed upstream never logged as a success.
  Finding to reproduce: a client that left can be logged as
  `invocation_succeeded` (the friend's TI-1).
- **The broker's MCP relay.** `forward_mcp` and the exit-code decision in
  `components/broker/broker.py`: exit code 0 only when every answered tool call
  succeeded, whatever order requests, replies and the end of Claude Code arrive in.

**Non-goals.**

- Fixing anything the run finds, or deciding what `invocation_succeeded` should
  mean. The outcome states the question for the owner with what the code does.
- Running the checker in continuous integration. The models change only when the
  code they describe changes; the skill says to rerun them then. The tests on
  the real code do run in continuous integration.
- Matching the friend's 15 rules or their state counts.
- Proof for every size. The checker covers the sizes written in each
  configuration, and the outcome names them.
- The launcher, the hardware signer, the mocks, Keycloak, and `deploy/aws`.

**Other requirements.**

- The checker runs only in Docker. The image is built from a pinned Java base
  image and downloads one file, `tla2tools.jar`, from the TLA+ project's release
  page on GitHub, pinned to a version and checked against a SHA-256 written in
  the `Dockerfile`. **Approving this spec approves that download.** Nothing is
  installed on the Mac, and no project dependency is added.
- The whole run takes no more than about ten minutes on this Mac.
- New tests on the real code add no more than a few seconds to the suites, and
  hold no literal token, key or credential.
- Tests that start threads or processes are also run in a `python:3.12-slim`
  container before the pull request, as the project's pitfalls ask.

**Acceptance criteria.**

- [x] `.claude/skills/verify-tlaplus/SKILL.md` exists, and a person who has not
      read this conversation can follow it to add a rule, a model and a weakened
      variant, and to run them.
- [x] `rules.md` was committed before the first model, and every later change to
      a rule is listed in the outcome with its reason.
- [x] Each of the four models has at least one rule that the checker passes or
      reports as failing, with the sizes checked and the number of states in the
      outcome.
- [x] Every rule has at least one weakened variant on which the checker fails, or
      one sentence saying why none applies.
- [x] Every model has at least one reachability check that shows its interesting
      situation happens.
- [x] The friend's findings TF-1 and TI-1 are each reproduced in a model and by
      a test on the real code, or the outcome says why not.
- [x] Every finding has a test marked as expected to fail and a roadmap row.
- [x] All six component suites, the tools suite, lint and the documentation check
      pass on this Mac, and the suites pass in a `python:3.12-slim` container.
- [x] Both continuous-integration runs of the pull request pass, every line read.
- [x] No application file changed: only tests, the skill, `workflow/`, and a page
      with a diagram under `docs/concepts/`.
- [x] An independent verifier pass, prompted to refute the claims above and in
      particular to find where a model does not match its code, with its findings
      answered in the outcome.

**Open questions.** None that block the build. Two are for the owner after the
run: what `invocation_succeeded` is meant to say when the client has left, and
whether to do `verify-lean`. The second was answered on 2026-12-06: skip it.
