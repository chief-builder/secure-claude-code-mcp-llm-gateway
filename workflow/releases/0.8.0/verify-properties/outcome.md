# Outcome: verify-properties

Consumes: [spec.md](spec.md), [plan.md](plan.md) · Written 2026-12-06

## What was built

- A project skill, [`verify-properties`](../../../../.claude/skills/verify-properties/SKILL.md),
  that says how a property-test run is done here, and a script beside it that
  makes deliberate mistakes in a temporary copy of the code.
- [33 rules](../../../verification/properties/rules.md) in plain words. The first
  31 were committed before any test of them (commit `4f35b1b`); two were added
  after the verifier's pass.
- Property tests for all 33, in four files: `test_oauth_as_properties.py`,
  `test_gateway_properties.py`, `test_mcp_gateway_properties.py` and
  `test_broker_properties.py`. Together they are 243 tests, 18 of them marked as
  expected to fail, and add about 30 seconds to the offline suites on this Mac.
- [135 deliberate mistakes](../../../verification/properties/mutants.toml), at
  least one for every rule. 115 are ours (`M-...`) and 20 are the verifier's
  (`V-...`).
- A concept page with two diagrams,
  [Rules checked on generated inputs](../../../../docs/concepts/property-tests.md).
- One new development dependency, `hypothesis` 6.170.32, pinned.

No application file changed: `git diff --name-only main -- components` lists
files under `tests` folders only.

## What the run found

Five defects, all low severity. None lets a caller get a token, skip a check or
cross a boundary. Each has tests marked as expected to fail, listed by
`pytest -rx`, and a row on the roadmap. None is fixed here.

| ID | What goes wrong | Where | Who sees it |
| --- | --- | --- | --- |
| F-1 | A whole number of about 1.8 × 10^308 or more, positive or negative, as `temperature` or `top_p` raises `OverflowError`. The gateway answers 500 with the plain text `Internal Server Error` and no request ID, where 400 is due. The smallest such number is `2**1024 - 2**970`. The proof is not spent | `prepare` in `components/gateway/bedrock.py` | A caller with a valid token and proof, on the Bedrock backend |
| F-2 | A tool policy file nested very deep raises `RecursionError`, which start-up does not catch: the MCP gateway stops with a traceback instead of its one-line message. There are two places: the JSON read, from a depth of about 10,000 on Python 3.12 and about 50,000 or more on 3.14, and `str(names)` a few lines on, which Python 3.14 reaches with a file its reader accepts | `load_tool_policy` in `components/gateway/mcp_gateway.py` | Whoever starts the MCP gateway with such a file. Start-up still stops |
| F-3 | A Bedrock stream whose `stopReason` is a list or an object raises `TypeError` where the planned refusal is due. The caller gets the same answer either way: a 502, or when streaming a 200 that ends in an error event. The only difference is one log line, `bedrock event=sdk_error category=UnexpectedError code=Unclassified` | `stream_events` in `components/gateway/bedrock.py` | Whoever reads the gateway's log |
| F-4 | A Bedrock routes file nested very deep raises `RecursionError`, which `main` in `gateway.py` does not catch: the same as F-2, for the model gateway | `load_routes` in `components/gateway/bedrock.py` | Whoever starts the gateway with such a file. Start-up still stops |
| F-5 | When a body has an inline system message, the broker writes it out again, and a number too large for a float, such as `1e999`, comes out as `Infinity`. The gateway refuses that body with a 400. Without an inline system message the same body is passed on unchanged | `mock_compatible_body` in `components/broker/broker.py` | A local caller that sends such a number, which Claude Code does not |

F-1 is the finding in the friend's summary of 2026-12-06, reproduced by our own
tests at the function, for both fields and both signs, and through the running
gateway. F-2 and F-3 came from the first run. F-4 and F-5 came from the
verifier. The friend's other three findings belong to the methods of the next
two tasks.

The 18 expected failures: 7 for F-1, 3 each for F-2, F-3 and F-4, and 2 for F-5.
For each finding one of them is the rule's own generated test, which stops at the
pinned failing input. A second test beside it, named `..._apart_from_...`, runs
the generated inputs with the finding left out, so the rule is still checked.

## Rules that were corrected

A disagreement between a rule and the code has two possible causes. Seventeen of
the first 31 rules were corrected, in commits that give the reasons (`e124acc`,
`eb1f96c`, `a86b364`, and one sentence in `20150ce`). No rule was changed to hide
something a caller can see.

Narrowed after the first run, because the rule covered input the function is
never given:

| Rule | What the first wording claimed | Why it was wrong |
| --- | --- | --- |
| P-B64-1 | `decode` accepts the empty text | Refusing it is intended; every caller decodes a field that must have content |
| P-TPARTS-1 | The signature part must be Base64 of some bytes | `token_parts` checks its characters only. All three callers run `verify` next, which refuses such a token |
| P-PREPARE-1, P-INLINE-1 | "Any JSON object" | Both functions run only after `read_messages` accepted the body, and that reader already answers a repeated field or an over-long number with a 400 |
| P-STREAM-1 | Any usage count | A count of over 4,300 digits cannot be written out by Python; the worker thread answers the error with a 502 |
| P-TOOLOK-1 | A reply with a 4,301-digit number is a success | Python cannot read it, so the broker counts the call as failed: the safe side |

Made stricter or clearer after the first run, where a deliberate mistake survived
or the wording left a choice open: P-PROOF-1 (`ath` only with a token),
P-REPLAY-1 (a key named twice in one call; where the clock starts), P-CRED-1
(letter case of the scheme), P-TOOLPOL-1 (which names, which characters),
P-CALLRESULT-1 (the kinds of each field), P-PREPARE-2 (the two roles).

Corrected after the verifier's pass:

- P-RELAY-1 and P-RELAY-2 said what the code does not do. They now name the
  requests the broker refuses itself and the two gateway answers it replaces
  with a 502. The tests had followed the code; the rules had not.
- P-INLINE-1 now also says the body the broker gives must be one the gateway
  reads. That is the rule F-5 breaks.
- P-TIME-1, P-REPLAY-1, P-REPLAY-2, P-TOOLLIST-1 and P-STREAM-1 got smaller
  clarifications, and the page now says once what "whole number", "equal" and
  "refused" mean.
- Two rules are new: P-RESULT-1, the envelope of a tool server's reply, which is
  what refuses a request for the user's input, and P-ROUTES-2, the routes file at
  start-up.

Two things the narrowing leaves standing, filed on the backlog as one line:
`prepare` and `mock_compatible_body` pass on the reader's own errors when given
bytes the reader would refuse, and `BedrockTransport.handle_async_request`
catches `ValueError`, `TypeError` and `KeyError` around `prepare` but not
`FoundationError`. Neither can be reached while `read_messages` runs first.

## How the tests were tested

`uv run python .claude/skills/verify-properties/scripts/mutants.py`, last run on
2026-12-06 at commit `20150ce`:

```text
135 mutants, 135 caught, 0 not.
```

Afterwards `git status --short` listed only the documents being written for this
record. The first runs of our own 115 caught fewer: 12 of 14 for the tool rules,
40 of 46 for the authorization server, 35 of 37 for the gateway and Bedrock, and
16 of 17 for the broker once three entries pointed at the right test. Each
survivor showed a limit that no fixed input pinned, and each is now caught by a
fixed input, so catching it does not depend on the seed.

## The independent verifier

A verifier that had not written the rules or the tests was asked to refute the
claims above. Its verdict was "holds with caveats". What it found, and the
answer to each:

| Finding | Answer |
| --- | --- |
| It made 48 mistakes of its own in the code, and 22 survived. A list in which every mistake is caught had been read as more than it shows | Fixed. 17 were tests that pinned no near miss: another letter case, a space, a float equal to the whole number, `null` for absent. Each now has a fixed input. 3 were checks no rule stated, now P-RESULT-1 and P-ROUTES-2. 20 of the 22 are in the list as `V-...` and are caught. 2 are declined, below |
| P-RELAY-1 and P-RELAY-2 contradicted the code | Fixed in the rules, as above |
| F-2 gave the wrong depth and one of two places | Fixed in the table above, with a test for each place. The second-place test is skipped on Python 3.12, whose reader refuses the file first |
| The routes file has the same defect as the policy file, and it was not filed | Filed as F-4, with a rule and three tests |
| "Answers with a 502" is wrong for a streamed reply | Fixed in F-3 and in the rule: the caller gets what a planned refusal gets |
| A new defect: the broker writes `Infinity` | Filed as F-5, with two tests |
| F-1 also holds for negative numbers, and the 500 has no request ID | Fixed in the table and tested for both signs |
| Expected failures did not name the error they expect, so any failure would satisfy them | Fixed: each names its error |
| Test files held fixed nonce keys and a placeholder credential | Fixed: every key and credential is made when the tests run |
| One mutant whose tests never finish ended the whole script | Fixed: it is reported as an error and the run carries on |
| The script counts a crash as caught | Accepted and said in the skill. A mistake that makes the code crash is noticed, which is the question asked |
| Lowering `MAX_PROOF` survives | Declined. No input was found whose decision changes with it, so no test can tell the two apart |
| A clock that jumps back an hour inside the replay store survives | Declined. The store keeps the highest time it has seen; the case needs a jump the tests would have to stage for one line |

The lesson is in the skill and on the concept page: pin near misses with fixed
inputs, and have someone else make the mistakes.

## Checks run

All offline, on 2026-12-06, at commit `20150ce`.

- On this Mac (Python 3.14.7): mock model 27 passed; mock tool server 28 passed;
  sign-in 34 passed and 13 skipped (need Keycloak); authorization server 248
  passed; gateway 335 passed and 16 expected failures; broker 148 passed, 15
  skipped (need the hardware signer) and 2 expected failures; tools 185 passed.
  Lint and the documentation check pass.
- In a `python:3.12-slim` container (Python 3.12.16), from a clone under the home
  folder, with `CI=1`: the same, except the gateway, with 335 passed, 1 skipped
  and 15 expected failures. The skipped test is the second place of F-2.
- Not run: the 13 live Keycloak tests, the 15 hardware signer tests, and any
  live lab run. No accepted protocol behavior changed, so none is owed.

## What is not covered

- Anything that depends on two things happening at once. The replay store was
  tested in one process only.
- `exchange.read_form`, `mcp_gateway.read_request` and `oidc.validate_id_token`,
  as the spec said. On the backlog.
- P-ROUTES-1 asks only that a route comes back unchanged or is refused. It does
  not pin each limit in `validate_routes`; the example tests in `test_bedrock.py`
  do.
- P-TOOLCALL-1 runs with a valid token and proof every time. Refusals of those
  are P-AT-1 and P-PROOF-1.
- In the relay rules, a gateway reply over 1 MiB, a timeout and a broken
  connection are not generated.
- The mutant list is not a measure of completeness, as the verifier showed.
- A pass is evidence, not proof: an input that was never generated could still
  break a rule.

## Decided on the owner's behalf

- The mutant list is `mutants.toml`, not `mutants.md` as the spec said: a script
  reads it.
- The mistakes are made in a temporary copy, not in the working tree and
  restored. An interrupted run then leaves nothing behind.
- Seventeen rules were corrected as listed above. The alternative for the
  narrowed ones was to file six more findings for input no caller can send.
- F-3 is kept as a finding although the caller's answer is the same, and the
  over-long usage count is not. The first is ordinary malformed input the
  function says it refuses; the second needs a number Python itself cannot write.
- Two of the verifier's mistakes are left uncaught, with reasons, in the table
  above.
- The five findings are filed as three backlog rows, by where the fix goes:
  `sampling-value-overflow` (F-1), `unplanned-error-kinds` (F-2, F-3, F-4) and
  `broker-infinity-rewrite` (F-5). Whether they join 0.8.0 is the owner's call
  once the next two tasks have run.
