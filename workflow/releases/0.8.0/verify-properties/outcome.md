# Outcome: verify-properties

Consumes: [spec.md](spec.md), [plan.md](plan.md) · Written 2026-12-06

## What was built

- A project skill, [`verify-properties`](../../../../.claude/skills/verify-properties/SKILL.md),
  that says how a property-test run is done here, and a script beside it that
  makes deliberate mistakes in a temporary copy of the code.
- [31 rules](../../../verification/properties/rules.md) in plain words, committed
  before any test of them (commit `4f35b1b`).
- Property tests for all 31, in four files: `test_oauth_as_properties.py`,
  `test_gateway_properties.py`, `test_mcp_gateway_properties.py` and
  `test_broker_properties.py`. Together they are 101 tests and add about 27
  seconds to the offline suites on this Mac.
- [115 deliberate mistakes](../../../verification/properties/mutants.toml), at
  least one for every rule.
- A concept page with two diagrams,
  [Rules checked on generated inputs](../../../../docs/concepts/property-tests.md).
- One new development dependency, `hypothesis` 6.170.32, pinned.

No application file changed: `git diff main --stat` over `components/`, leaving
out the `tests` folders, is empty.

## What the run found

Three defects, all low severity. None lets a caller get a token, skip a check or
cross a boundary. Each has tests marked as expected to fail, listed by
`pytest -rx`, and a row or a line on the roadmap. None is fixed here.

| ID | What goes wrong | Where | Who sees it |
| --- | --- | --- | --- |
| F-1 | A whole number from about 1.8 × 10^308 up, as `temperature` or `top_p`, raises `OverflowError`; the gateway answers 500 where 400 is due. The smallest such number is `2**1024 - 2**970` | `prepare` in `components/gateway/bedrock.py` | A caller with a valid token and proof, on the Bedrock backend |
| F-2 | A tool policy file nested about 100,000 deep raises `RecursionError`, which start-up does not catch: the MCP gateway stops with a traceback instead of its one-line message | `load_tool_policy` in `components/gateway/mcp_gateway.py` | Whoever starts the MCP gateway with such a file. Start-up still stops |
| F-3 | A Bedrock stream whose `stopReason` is a list or an object raises `TypeError` where `AdapterError(502)` is due | `stream_events` in `components/gateway/bedrock.py` | Nobody today: the worker thread answers any error with a 502 |

F-1 is the finding in the friend's summary of 2026-12-06, reproduced by our own
tests at the function, for both fields, and through the running gateway. F-2 and
F-3 are new. The friend's other three findings belong to the methods of the next
two tasks.

## Rules that were corrected

A disagreement between a rule and the code has two possible causes. Twelve rules
were corrected after the first run, in two commits that give the reasons
(`e124acc`, `eb1f96c`). No rule was changed to hide something a caller can see.

Narrowed, because the rule covered input the function is never given:

| Rule | What the first wording claimed | Why it was wrong |
| --- | --- | --- |
| P-B64-1 | `decode` accepts the empty text | Refusing it is intended; every caller decodes a field that must have content |
| P-TPARTS-1 | The signature part must be Base64 of some bytes | `token_parts` checks its characters only. All three callers run `verify` next, which refuses such a token |
| P-PREPARE-1, P-INLINE-1 | "Any JSON object" | Both functions run only after `read_messages` accepted the body, and that reader already answers a repeated field or an over-long number with a 400 |
| P-STREAM-1 | Any usage count | A count of over 4,300 digits cannot be written out by Python; the worker thread answers the error with a 502 |
| P-TOOLOK-1 | A reply with a 4,301-digit number is a success | Python cannot read it, so the broker counts the call as failed: the safe side |

Made stricter or clearer, where a deliberate mistake survived or the wording left
a choice open: P-PROOF-1 (`ath` only with a token), P-REPLAY-1 (a key named twice
in one call; where the clock starts), P-CRED-1 (letter case of the scheme),
P-TOOLPOL-1 (which names, which characters), P-CALLRESULT-1 (the kinds of each
field), P-PREPARE-2 (the two roles), P-STREAM-1 (a sequence cut short is refused),
P-INLINE-1 (what is refused).

Two things the narrowing leaves standing, filed on the backlog as one line:
`prepare` and `mock_compatible_body` pass on the reader's own errors when given
bytes the reader would refuse, and `BedrockTransport.handle_async_request`
catches `ValueError`, `TypeError` and `KeyError` around `prepare` but not
`FoundationError`. Neither can be reached while `read_messages` runs first.

## How the tests were tested

`uv run python .claude/skills/verify-properties/scripts/mutants.py`, last run on
2026-12-06 at commit `f3350cd`:

```text
115 mutants, 115 caught, 0 not.
```

Afterwards `git status --short` printed nothing. The first runs caught fewer:
12 of 14 for the tool rules, 40 of 46 for the authorization server, 35 of 37 for
the gateway and Bedrock, and 16 of 17 for the broker once three entries pointed
at the right test. Each survivor showed a limit that no fixed input pinned, and
each is now caught by a fixed input, so catching it does not depend on the seed.
One survivor showed a loosely worded rule instead (P-PROOF-1).

## Checks run

All offline, on 2026-12-06.

- On this Mac (Python 3.14.7): mock model 27 passed; mock tool server 28 passed;
  sign-in 34 passed and 13 skipped (need Keycloak); authorization server 163
  passed; gateway 293 passed and 9 expected failures; broker 142 passed and 15
  skipped (need the hardware signer); tools 185 passed. Lint and the
  documentation check pass.
- In a `python:3.12-slim` container (Python 3.12.16), from a clone under the home
  folder, with `CI=1`: the same counts.
- The 9 expected failures are the three findings: 4 tests for F-1, 2 for F-2 and
  3 for F-3.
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
- A pass is evidence, not proof: an input that was never generated could still
  break a rule.

## Decided on the owner's behalf

- The mutant list is `mutants.toml`, not `mutants.md` as the spec said: a script
  reads it.
- The mistakes are made in a temporary copy, not in the working tree and
  restored. An interrupted run then leaves nothing behind.
- Twelve rules were corrected as listed above. The alternative for the narrowed
  ones was to file six more findings for input no caller can send.
- F-3 is kept as a finding although no caller sees it, and the over-long usage
  count is not. The first is ordinary malformed input the function says it
  refuses; the second needs a number Python itself cannot write.
