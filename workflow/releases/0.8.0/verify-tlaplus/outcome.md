# Outcome: verify-tlaplus

Consumes: [spec.md](spec.md), [plan.md](plan.md) · Written 2026-12-06

## What was built

- A project skill, [`verify-tlaplus`](../../../../.claude/skills/verify-tlaplus/SKILL.md),
  that says how a model-checking run is done here, with a script that builds a
  Docker image and runs the checker on every configuration.
- [16 rules](../../../verification/tlaplus/rules.md) in plain words. The first 15
  were committed before any model (commit `aa7a9f0`).
- Four models in `workflow/verification/tlaplus/models/`, with 52
  configurations: the code as it is, the code with one protection switched off,
  and checks that each model can reach the situations its rules are about.
- 12 tests on the real code in three new files: `test_gateway_orders.py`,
  `test_broker_orders.py` and `test_oauth_as_orders.py`. Five are marked as
  expected to fail.
- [5 deliberate changes](../../../verification/tlaplus/mutants.toml) to the real
  code that those tests must notice.
- A concept page with two diagrams,
  [Every order of events, tried on a model](../../../../docs/concepts/model-checking.md).

No application file changed: `git diff --name-only main -- components` lists the
three new test files only. No project dependency was added. The Docker image
holds a pinned Java image and one download, `tla2tools.jar` version 1.7.4 from
the TLA+ project's releases, checked against a SHA-256 in the `Dockerfile`. That
checksum was taken from the first download, not from a second source.

## What the run found

Four findings, each shown on the real code by a test marked as expected to fail.
Three of them skip no check and cross no boundary. The fourth, L-1, lets a
second ID token from one sign-in be exchanged, and whether that is a defect
depends on what the rule is meant to be. None is fixed here. Each has a roadmap row.

| ID | What goes wrong | Shown by | Roadmap row |
| --- | --- | --- | --- |
| TF-1 | If the Bedrock worker thread cannot start, the one-at-a-time lock is never freed. Every later Bedrock request gets a 429 until the gateway restarts. The trigger is rare; the effect lasts | `Bedrock.finding-TF1.cfg`; one test, and a second that shows three 429s in a row | `bedrock-lock-leak` |
| TI-1 | A client that leaves just as the last piece becomes ready is logged as `invocation_succeeded`, though it received only part. Only the audit line is wrong | `Invocation.finding-TI1.cfg`; two tests, one for each task being woken first; a probe through the real web server with a real socket; the verifier's own runs through the real server | `audit-success-after-disconnect` |
| L-1 | A second ID token from the same sign-in is accepted about 65 seconds after the first: statuses 200, 400, 200. The store accepts a key once only as long as the key always comes with the same expiry, and for a sign-in it does not | `Replay.finding-L1.cfg`; one test on the real `/token` endpoint | `sign-in-replay-per-token` |
| TR-1 | A tool call sent without its `Mcp-Method` header is refused by the MCP gateway, and the broker's exit code can still be 0. Claude Code sends the header | One test. Found by the verifier reading the code, not by a model | `relay-unnamed-tool-call` |

TF-1 and TI-1 are the two findings in the friend's summary that this task set
out to reproduce. L-1 is the friend's third, found there with Lean: the model
here has it too, and the verifier showed it on the code, so it is filed now
rather than left for `verify-lean`. TR-1 is new.

Two of the four need the owner's decision before any fix: what
`invocation_succeeded` means when the client has left (TI-1), and whether a
sign-in gives one exchange or one per token (L-1).

One thing the run showed that is not a defect. The web server tells the watcher
"disconnected" when a response is complete as well as when the client leaves.
A complete response is logged as a success today only because the forwarding
task waits for nothing after its last write. Rule T-INVOKE-5 and three tests now
guard that, and a fix for TI-1 has to keep it.

## The checker's result

`uv run python .claude/skills/verify-tlaplus/scripts/check.py`, last run on
2026-12-06, about one minute:

```text
52 checks, 52 as expected, 0 not.
```

| Model | Sizes | States, code as it is | Holds | Weakened, must break | Reachability | Findings |
| --- | --- | --- | --- | --- | --- | --- |
| Replay | 2 processes, 3 keys, clock 0 to 16, 5 seconds of grace | 26,095 | 1 | 8 | 5 | 1 (L-1) |
| Bedrock | 2 requests, 3 chunks, queue of 2 | 20,852 | 2 | 5 | 6 | 1 (TF-1) |
| Invocation | 1 request, 3 pieces | 89 | 2 | 4 | 6 | 1 (TI-1) |
| Relay | 3 tool calls | 3,903 | 1 | 4 | 5 | 0 |

A pass says: in the model, at these sizes, no order of events breaks the rule.
Larger sizes were not tried, and a model is our description of the code.

What each rule's pass is worth:

- **Worth something**, because the rule is about an outcome several steps apart:
  T-REPLAY-1 (five protections, each shown necessary by its own weakened
  configuration), T-BEDROCK-1 to T-BEDROCK-4, T-INVOKE-1 to T-INVOKE-5,
  T-RELAY-1.
- **Worth little.** T-REPLAY-2, T-REPLAY-3, T-REPLAY-4, T-BEDROCK-5 and T-RELAY-2
  are decided in one step by one switch in the model. Their pass says the model
  was written with the protection on. What they add is the weakened
  configuration, which shows the model can tell the difference.
- **Not shown able to fail.** The second half of T-INVOKE-1, that every request
  ends, has no weakened configuration.

## Changes to the rules

The rules were committed before the models. Later changes:

- **T-INVOKE-5 added** (before the verifier). Reading the web server showed that
  the opposite mistake to T-INVOKE-4 is one `await` away.
- **T-REPLAY-1 given its condition** (after the verifier): "as long as it is
  always offered with the same expiry". The first model treated that as a
  protection the code has. It is an assumption the code does not enforce.
- **T-RELAY-1 and T-RELAY-2 narrowed** (after the verifier) to a request that
  passed the broker's own checks and whose header says `tools/call`. As first
  written they were false for a tool call without the header, which is TR-1.

## Where a model was wrong

- The first replay model passed every rule and never purged a key in a call
  that was accepted: its keys expired too close together. The reachability
  check for a purge after an acceptance caught it. The keys are now 7 seconds
  apart and there are three, which one weakened configuration needs.
- The Invocation model says one extra wait after the last write is enough to
  log a complete response as a disconnect. On the real code one turn of the
  event loop is not enough; a real wait is. The model is coarser than the code
  and errs towards reporting.
- The replay and relay models each assumed away something the code does, as
  above. Both are now said in the model's header and in the rules.

## The independent verifier

Verdict: "holds with caveats". It confirmed TF-1 and TI-1, the second through
the real web server (30 of 30 runs when it forced the order, 1 of 40 and 1 of
123 with natural timing). It could not break T-INVOKE-5 in 1,440 complete
responses through the real server.

| Finding | Answer |
| --- | --- |
| The replay model's accept-once pass rests on an assumption the code does not enforce, and the rule and concept page did not say so | Fixed. The rule, the model's header and the concept page state the condition. The configuration is now `Replay.finding-L1.cfg`, with a test on the real code and a roadmap row |
| The relay rules are false for a refused tool call that the header does not name | Fixed by narrowing both rules and the model's header. The header-less case is finding TR-1 with a test. The case with an `Origin` header is deliberate and already tested |
| The T-INVOKE-5 protection was tested on the gateway's class only; the same mistake in the broker's class survived the whole broker suite | Fixed. A test through the real web server for `BrokerInvocation`, and the mistake is in `mutants.toml` for both classes and for the non-streaming line |
| A main task cancelled a second time while cleaning up writes no audit event | Recorded, not tested. The model's header already left cancellation of the main task out. On the backlog with the verifier's evidence |
| Several rules pass by construction; one break was never shown by name; a `weak-` configuration that broke the wrong rule still printed "ok" | Fixed where it could be. Each `weak-` and `finding-` configuration now names the rule that must break, and the script checks it. `weak-no-clock-guard` now shows T-REPLAY-3 breaking by name. The rules that pass by construction are listed above |
| No outcome, no roadmap rows, plan not updated | This file, the rows and the plan |
| Not confirmed: whether Keycloak issues a second ID token with the same nonce | Said in the roadmap row for L-1. The test re-signs a token, as the fixtures do |
| Not confirmed: "low severity" may understate TF-1 | The concept page no longer rates it; the roadmap row says the trigger is rare and the effect lasts |
| Not confirmed, by reading only: two wrong audit labels | On the backlog, marked as unconfirmed |

Things the verifier tried that found nothing: the two-second wait for the
database lock, a process dying inside a transaction, the time checks of all
three callers of the store, the Bedrock worker's cleanup on every error path,
and the broker's exit code when the report cannot be read.

## How the tests were tested

`uv run python .claude/skills/verify-properties/scripts/mutants.py workflow/verification/tlaplus/mutants.toml`:

```text
5 mutants, 5 caught, 0 not.
```

Three are the mistake T-INVOKE-5 guards against, in the gateway's streaming
line, its non-streaming line and the broker's class. One removes the broker's
marking of a failed tool call. One is the fix for TF-1: the test expected to
fail notices it by passing. Run as ordinary tests, each expected failure fails
on the assertion it is about.

## Checks run

All offline, on 2026-12-06.

- On this Mac (Python 3.14.7): mock model 27 passed; mock tool server 28 passed;
  sign-in 34 passed and 13 skipped (need Keycloak); authorization server 248
  passed and 1 expected failure; gateway 339 passed and 19 expected failures;
  broker 151 passed, 15 skipped (need the hardware signer) and 3 expected
  failures; tools 185 passed. Lint and the documentation check pass.
- In a `python:3.12-slim` container (Python 3.12.16), from a copy under the home
  folder, with `CI=1`: the three suites this task touches. Authorization server
  and broker the same; gateway 339 passed, 1 skipped and 18 expected failures,
  as before this task.
- The model checker runs in Docker on this Mac only. It is not part of
  continuous integration.
- Not run: the 13 live Keycloak tests, the 15 hardware signer tests, and any
  live lab run. No accepted protocol behavior changed.

## What is not covered

- Sizes larger than those in the table.
- The main task of a request being cancelled, a process dying inside a
  transaction, the event loop closing under the Bedrock worker, requests the
  broker refuses itself, and the time limits. Each model's header lists what it
  leaves out.
- Whether the models match the code beyond what the tests on the real code and
  the verifier's reading showed.

## Decided on the owner's behalf

- L-1 was reproduced and filed here, although the roadmap had it under
  `verify-lean`. The model had it and the verifier showed it on the code;
  leaving it out would have left the replay rule overstated.
- TI-1 and L-1 have tests marked as expected to fail, although whether each is
  a defect is the owner's decision. If the decision is "this is intended", the
  test is turned round to assert today's behavior.
- The findings are filed as backlog rows. Whether they join 0.8.0 is the
  owner's call.
- One line was added to the known pitfalls in `workflow/PROJECT.md`, about what
  the web server does when a client leaves and when a response completes.
- The tests on the real code use the mutant script of `verify-properties` with a
  list of their own, not a second script.

## Decided by the owner after the run (2026-12-06)

- `verify-lean` is skipped.
- All six fixes ship in 0.8.0: `sampling-value-overflow`, `unplanned-error-kinds`,
  `broker-infinity-rewrite`, `bedrock-lock-leak`,
  `audit-success-after-disconnect` and `sign-in-replay-per-token`.
- TI-1: `invocation_succeeded` means the client got the whole response.
- L-1: one sign-in gives one exchange per target.
- TR-1 is accepted without a fix. Its test now pins today's behavior, so four
  tests from this task are marked as expected to fail, not five, and the root
  `README.md` lists the limit.
