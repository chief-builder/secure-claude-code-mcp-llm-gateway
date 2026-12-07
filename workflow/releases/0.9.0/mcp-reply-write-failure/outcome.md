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
(`sendable_json`), but that check runs in a task of its own with little on the
stack, and the answer to the caller is written later, in the request handler,
with more on the stack. So "it could be written" was true where it was checked
and not where it mattered. And the success was logged before the answer was
written.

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
- Suites, all offline. This Mac (Python 3.14): gateway 573 passed. Linux
  (Python 3.12): gateway 572 passed and 1 skipped; broker 157 passed and 15
  skipped (hardware signer). The linter passes.
- No live lab run: the fix is in how an unusable reply from the tool server is
  refused, which no step of the lab reaches; no accepted protocol behavior
  changed.
- No mutant added: this is error handling, not a security check, and the test
  was shown to fail without it.

## Where else

- The only other place either gateway writes out data another service sent is
  this line; the LLM gateway passes bytes through and its Bedrock adapter writes
  with its own check and limit (`packed`).
- The broker has the sibling bug on its request side. It is the next task,
  `broker-deep-body-rewrite`.

## The independent verifier

