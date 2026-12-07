# Outcome: unplanned-error-kinds

Release: 0.8.0 · Roadmap line: `unplanned-error-kinds` · A bug fix · Written 2026-12-06

## The bugs

Findings F-2, F-3 and F-4 of [`verify-properties`](../verify-properties/outcome.md):
three places where an odd input raised an error of a kind nobody had planned for.

- **F-2.** A tool policy file nested very deep raised `RecursionError` in
  `load_tool_policy`, at the JSON read and, on Python 3.14, where a user's names
  were turned into text. The MCP gateway's start-up ended in a traceback.
- **F-4.** A Bedrock routes file nested very deep did the same to the model
  gateway, through `load_routes`.
- **F-3.** A Bedrock stream whose `stopReason` is a list or an object raised
  `TypeError` in `stream_events`.

## The fix

- `strict_json` in `components/gateway/gateway.py`, the reader both gateways
  share, now answers "nested too deep to read" with the `ValueError` it gives
  for every other unreadable body. Both start-ups already turn that into their
  one-line message.
- `load_tool_policy` checks that every name is text before it compares the
  names with each other.
- `stream_events`, and `message` for a reply that is not streamed, check that
  the stop reason is text before looking it up.

No change to token validation, DPoP, replay protection, key handling or the
broker's local boundary. The shared reader gives the same accept-or-refuse
answer as before for every input; only the kind of one error changed.

## How it was shown

- The nine tests that were marked as expected to fail are ordinary tests and
  pass, and two more cover the reply that is not streamed.
- With the old code restored, the nine fail on Python 3.14. On Python 3.12
  eight fail and one is skipped: that Python's reader gives up before the
  second place in `load_tool_policy` can be reached.
- Five entries in the mutant list restore the old code in each place
  (`M-TOOLPOL-1x`, `M-TOOLPOL-1y`, `M-ROUTES-2x`, `M-STREAM-1x`, `M-STREAM-1y`).
  The full list was run once, 140 entries: 138 caught. The two that were not
  were mistakes in the list, corrected and run again: an older entry quoted the
  line that changed, and `M-TOOLPOL-1y` first restored one word instead of the
  old order. All five, and the corrected older one, are caught.

## The independent verifier

Verdict: "holds with caveats". It compared the old and the fixed code through
both gateways and the broker, on both Pythons, with deep bodies and deep
replies at depths from 50 to 400,000 and around every limit: the same status,
headers, body and audit events everywhere. It ran both start-ups with six deep
shapes: always the one-line message now. 4,026 policy files gave the same
answer before and after.

| Finding | Answer |
| --- | --- |
| `M-TOOLPOL-1y` survived and could not be caught: it changed one word, not the order | Fixed, as above |
| On Python 3.12 no test guards the new order in `load_tool_policy`, so continuous integration on 3.12 would not notice it undone | Accepted. The place cannot be reached on 3.12; the 3.14 job runs the test |
| The same kind of escape remains in the MCP gateway's reply path, before and after this fix: a tool server's reply nested just under the reader's limit is read, logged as a success, and then cannot be written out. The caller gets a 500 | Not fixed here. Filed on the backlog with the depths the verifier saw |
| A reply that is not streamed still raised the `TypeError` of F-3 inside `message` | Fixed, with two tests and a mutant |
| The only thing F-3 ever changed for anyone was a log line: the caller got the same answer before and after | Agreed, and said in the finding from the start. The misleading line `bedrock event=sdk_error category=UnexpectedError code=Unclassified` is no longer written for this case |
| Not confirmed, by calling the functions directly only: an event whose key is not text, and a token count of over 4,300 digits | Neither can come from the AWS client or a JSON reader. Noted here only |

## Checks run

Offline, 2026-12-06.

- On this Mac (Python 3.14.7): gateway 357 passed and 3 expected failures (the
  two findings of `verify-tlaplus` still open there); broker 152 passed, 15
  skipped and 2 expected failures. Lint and the documentation check pass.
- In a `python:3.12-slim` container, from a copy under the home folder, before
  the last two tests were added: gateway 354 passed, 1 skipped and 3 expected
  failures; broker the same as on the Mac.
- Not run: a live lab run. Start-up with a malformed file and the answer to a
  malformed reply are not accepted protocol behavior.
