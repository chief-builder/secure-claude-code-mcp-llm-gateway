# Outcome: mcp-reply-write-failure

Release: 0.9.0 · Roadmap line: `mcp-reply-write-failure` · A bug fix

## The bug

A tool server's reply nested just under the JSON reader's limit was read by the
MCP gateway, logged as `tool_called`, and then could not be written out to the
caller. The caller got a 500, and the log said the call had succeeded. Found by
the verifier of `unplanned-error-kinds` in release 0.8.0.

## Reproduced

With the test lab in `components/gateway/tests/test_mcp_gateway.py` and a
stand-in tool server whose reply holds `structuredContent` nested `[[[...]]]`:

- Python 3.14.7 on this Mac: depths up to 104,552 are answered, depths from
  104,568 are refused with a 502 as a bad reply, and the 15 depths between raise
  `RecursionError` after the line `event=tool_called` is logged.
- Python 3.12 on Linux: the same failure, at a different depth.

The depths differ from the roadmap's (about 24,770 and 9,970) because the
verifier nested a different member. The window is the same thing.

## Root cause

The gateway checks that a reply can be written back out when it reads it
(`sendable_json`), but the answer to the caller is written later and somewhere
else, in the request handler, where a different amount of stack is left. So "it
could be written" was true where it was checked and not where it mattered. And
the success was logged before the answer was written.

Which of the two places has less room is not something to reason from: the
verifier found the same gap the other way round (see "Where else"), and showed
that the number of Python frames is not what decides it. The rule that holds is
only this: write the value where it is sent, and refuse there.

The same happened for `tools/list`, logged as `tools_listed`; the fix is on the
line all three methods share.

## The fix

In `mcp`, `components/gateway/mcp_gateway.py`: the answer is now written before
the success is logged. If writing it raises `RecursionError`, the request is
refused like any other reply that cannot be passed on: a 502, and the log line
`event=invalid_upstream_response` with the user and the tool. Nothing else
changes. The tool server did run the call in that case, as with every reply the
gateway refuses after the fact.

## How it was shown

- New test `test_a_reply_that_is_read_but_cannot_be_written_out_is_a_bad_reply`:
  it finds the first depth that is not answered and checks it and the next 39
  depths. Each must be a 502 logged as a bad reply; every depth it tries is
  either that or a 200 logged as a call.
- Shown able to fail: on the code before the fix the test fails with
  "a reply that was read could not be written out", on Python 3.14 on this Mac
  and on Python 3.12 in a `python:3.12-slim` container.
- The reproduction rerun after the fix: no depth raises; the first refused
  depth follows the last answered one.
- Suites, all offline. This Mac (Python 3.14): gateway 574 passed. Linux
  (Python 3.12): gateway 573 passed and 1 skipped; broker 157 passed and 15
  skipped (hardware signer). The linter passes.
- No live lab run: the fix is in how an unusable reply from the tool server is
  refused, which no step of the lab reaches; no accepted protocol behavior
  changed.
- No mutant added: this is error handling, not a security check, and the test
  was shown to fail without it.

## Where else

- **Fixed here too, found by the verifier:** the same gap on the way in. A
  caller's `arguments` nested just under the reader's limit were read in the
  handler and could not be written into the request for the tool server
  (`upstream_request`). Nothing was sent and the caller got a planned 502, but
  it was logged as `invalid_upstream_response`, blaming the tool server for the
  caller's request. It is now a 400 logged as `invalid_json`, as the depths next
  to it are. The bug was on `main`; about 15 depths on Python 3.14 and 3 on 3.12.
- The LLM gateway passes bytes through, and its Bedrock adapter writes with its
  own check and limit (`packed`).
- The broker has the sibling bug on its request side. It is the next task,
  `broker-deep-body-rewrite`.

## The independent verifier

Verdict: "holds with caveats". For replies it tried 15 combinations of method,
member and nesting, on both Pythons, and could not make an error escape or a
success be logged without an answer. It confirmed that the refusal has the same
form as the other bad-reply refusals, that the caller's `id` cannot break a
written answer, and that the new test fails on `main`'s code.

| # | Finding | Answer |
| --- | --- | --- |
| 1 | The sibling on the request side: deep `arguments` logged as a bad reply from the tool server | Fixed, with the test `test_arguments_that_are_read_but_cannot_be_sent_on_are_the_callers_mistake`, which fails without the fix |
| 2 | The root cause said the check runs with less on the stack than the write; finding 1 is the reverse, and Python frames do not decide it | The root cause, the code comment and the pitfall in `PROJECT.md` were reworded: two places, different room, write where it is sent |
| 3 | "Where else" missed finding 1, and the record named only `tool_called` | Both corrected above |
| 4 | Under pytest the window before the fix is 14 depths at 104,475 to 104,488, not the script's 15 at 104,553 to 104,567 | A different harness; the numbers above are the script's |

Not exercised by anyone: the fix under a real web server, as opposed to the test
client. After the answer is built it is bytes, and nothing later depends on depth.

