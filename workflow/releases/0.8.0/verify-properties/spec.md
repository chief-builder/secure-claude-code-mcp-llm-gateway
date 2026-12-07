# Spec: verify-properties

Release: 0.8.0 · Roadmap line: `verify-properties` · Capability: Verification evidence
Status: **approved** (by the owner, 2026-12-06)

## Intent

**Problem.** The lab's tests check examples someone thought of. A friend of the
owner ran property-based tests against release 0.7.0 and found an input nobody had
thought of: a huge number as `temperature` crashes a request. Only their summary
reached us, not their tests, so today we can neither rerun their result nor look
for the next such input ourselves.

**Why now.** The owner chose on 2026-12-06 to make release 0.8.0 about stronger
verification, before the next feature. This is the cheapest of the three methods
and the only one that runs on the real code, so it goes first.

**Success looks like.** Anyone with the repository can run one command and see the
project's rules tested against thousands of generated inputs; the friend's finding
is reproduced or refuted by our own test; and the next person who changes a
validation rule has a written method for adding a property test for it.

**Constraints.** No application code changes in this task. The tests import the
accepted security modules and change none of them.

## Spec

**Behavior.**

- A project skill, `.claude/skills/verify-properties/`, describes how a
  property-test run is done in this project: write each rule in plain words first,
  commit the rules before the tests, write a Hypothesis test per rule, show each
  rule can fail by breaking the code on purpose, and record the result.
- The rules live in `workflow/verification/properties/rules.md`, one line each
  with the function it judges and the test that checks it. This file is current
  state: it is updated whenever a rule is added or changed.
- The tests live beside the existing ones, as
  `components/<component>/tests/test_<component>_properties.py`, and run as part of
  each component's ordinary suite, locally and in continuous integration.
- In continuous integration the generated inputs are the same on every run, so a
  pull request cannot fail by chance. Locally they are random, which is how new
  inputs get found. A failing input is printed in a form that can be pasted into a
  test.
- A small script in the skill applies a list of deliberate mistakes ("mutants") to
  the code one at a time, runs the rule's test, expects it to fail, and restores
  the file. The list is `workflow/verification/properties/mutants.md`.
- A rule that fails on the real code is a finding. It gets a test marked as
  expected to fail (`xfail(strict=True)`), so the suite stays green while the
  defect exists and turns red when a fix makes the test pass and the marker has
  not been removed. It also gets a row in the roadmap. It is not fixed here.

**Scope.** Rules for what judges one request at a time:

- DPoP proofs and nonces: `Verifier.validate`, `nonce_expiry`, `decode` in
  `components/oauth-as/dpop.py`.
- Token and time checks in the exchange: `valid_times`, `token_parts`,
  `accepted_assertion_type` in `components/oauth-as/exchange.py`.
- The replay store in one process: `ReplayStore.reserve`, as a sequence of calls
  with a clock that can jump.
- Strict JSON: `read_object` in `oauth-as/foundation.py`, the copy in
  `oauth-lab/oidc.py`, and `strict_json` in the gateway. The debt register says
  the first two are duplicates; a rule checks that they agree.
- The gateway's credential and policy checks: `access_credential`,
  `enforce_policy`, the access-token checks in `Trust`.
- The MCP gateway's tool rules: `load_tool_policy`, the filtering of a paged tool
  list, and the refusal of a tool the policy does not allow.
- The Bedrock request translation: `validate_routes`, `prepare`, `stream_events`.
- The broker's local boundary: which headers and tokens cross it in each direction.

**Non-goals.**

- Fixing anything the run finds.
- Anything that depends on two things happening at once. That is `verify-tlaplus`.
- Matching the friend's count of 21 rules or their 126 mutants. The measure is the
  criteria below.
- An automated mutation tool. It stays on the backlog.
- The mocks, `tools/`, `deploy/aws`, the launcher and the hardware signer.
- Rules for form parsing in `exchange.read_form`, `mcp_gateway.read_request` and
  `oidc.validate_id_token`, which the friend's run also left out. Accepted risk
  for this task: the example tests cover them. Filed to the backlog if the run
  shows the time is there.

**Other requirements.**

- One new development dependency, `hypothesis`, pinned to an exact version in
  `pyproject.toml` like every other, with `uv.lock` updated.
- The whole of the new tests adds no more than about one minute to the offline
  suites on this Mac.
- No literal token, key or credential in a test file; every one is generated when
  the test runs, so the secret scan has nothing to flag.

**Acceptance criteria.**

- [x] `.claude/skills/verify-properties/SKILL.md` exists, and a person who has not
      read this conversation can follow it to add a rule, its test and its mutant.
- [x] `rules.md` was committed before the first property test, and every later
      change to a rule is listed in the task's outcome with its reason.
- [x] Every area under Scope has at least one rule with a passing or
      expected-to-fail test.
- [x] Every rule has at least one mutant that its test catches, or one sentence
      saying why no mutant applies. The mutant script's output is in the outcome.
- [x] After the mutant script, `git status` shows no change to any application file.
- [x] The friend's finding F-1 is reproduced by our own test, at the function and
      through the gateway, or the outcome says why it does not reproduce. (Probed
      on 2026-12-06: `prepare` raises `OverflowError` for both fields.)
- [x] All six component suites, the tools suite, lint and the documentation check
      pass on this Mac, and the suites pass in a `python:3.12-slim` container.
- [ ] Both continuous-integration runs of the pull request pass, every line read.
- [x] `git diff main --stat` shows no application file changed: only tests, the
      skill, `workflow/`, `pyproject.toml`, `uv.lock`, and `docs/concepts/` for
      the diagram the project asks for with a new concept.
- [x] An independent verifier pass, prompted to refute the claims above, and its
      findings answered in the outcome.

**Open questions.** None that block the build. Whether each finding is a bug to
fix or a behavior to document is decided by the owner after the run, when the
roadmap is updated.
