# Outcome: messages-and-what-to-do

Status: done on 2026-12-20. One new page, `docs/messages.md`, links to it, and
two small corrections on neighbouring pages. No code, test or command changed.

The task, from the roadmap: one page of each service's messages with what to do
about each, apart from the evidence tables; only the broker has one today. It
describes the messages as they are. Finding D10 of
[the review of the documentation](../docs-and-videos-review/report.md).

## What changed

- **[`docs/messages.md`](../../../../docs/messages.md)**, new:
  - where each service's lines are, on one Mac and on the AWS host, and how an
    ID in a reply finds the line;
  - that Claude Code is shown the broker's answer: any refusal by the model
    gateway reaches it as status 502;
  - every line a server prints when it will not start, with what to check,
    including the four kinds of cause behind the MCP gateway's one line;
  - every event each server logs when it refuses a request, with its status and
    what to do, and the Bedrock adapter's own lines;
  - what the browser shows at sign-in;
  - two cases where the logs mislead.
- **Links** from the index, the quickstart's troubleshooting and two concept
  pages.
- **`docs/concepts/when-a-request-fails.md`**: its example of the authorization
  server's error was `invalid_grant`, which the server never sends. Now
  `invalid_client`.
- **`docs/concepts/bedrock-text-stream.md`**: one sentence added, that the
  statuses in its table are what the broker gets, and Claude Code is shown the
  broker's 502.

The broker's own lines stay on `docs/broker-failure-points.md`, which the new
page links.

## How the page was checked

An explorer listed every start-up line and log event from the code, with its
status and causes. The advice beside each was then written by inference, and a
verifier tried to refute it. Every quoted text, event name and status was
right. Nineteen pieces of advice or description were not, and all are
corrected. The ones that would have sent a reader the wrong way:

| The page said | The code shows |
|---|---|
| `dpop_rejected` at the authorization server points to clocks or addresses | Those show as `client_rejected`. `dpop_rejected` every time means the server runs in Bearer mode |
| `authentication_failed`: check both were started from the same lab folder | A wrong folder shows as `trust_unavailable`. The likely causes are Bearer mode, new keys during a session, or a clock |
| A mode mismatch shows as `trust_unavailable` | Only for a hand-made request |
| The traceback is above the line of an unplanned error | Below it |
| An older Keycloak causes `subject_rejected` | Nothing supports it; removed |
| The MCP gateway checks its shared secret against the mock's | Only its form; a wrong value shows later |
| `upstream_timeout` means more than 30 seconds | Also no connection within a few seconds, which is where a missing internet connection shows |
| A throttle in mid-reply is status 502 | The status was already 200; the reply ends in an error |
| "Signing in often needs a second try" | Documented nowhere; removed |

Two events and several adapter codes that were missing were added, and the AWS
units are now named with the service each one runs.

## Not confirmed by reading

- The exact wording of a traceback for a missing certificate file, and of the
  operating system's "address already in use" line. The page describes them
  loosely.
- That Claude Code prints exactly "API Error: 502". The 0.18.0 live run showed
  that form for 502 and 504.

Nothing on the page was tried by causing the failure. That would be a task of
its own.

## Checks

- `uv run python tools/check_docs.py`: 0 problems. `uv run ruff check`: passed.
- No test suite was run: nothing a test reads changed.
