# Outcome: broker-helper-death-exit-code

Status: done; verified offline and, on 2026-12-17, live with a locked screen.

## What was built

- When the signing helper stops or answers wrongly during a session, the broker says
  so in one line, logs `session_failed` and exits with 1. It used to behave as if the
  person had pressed Ctrl-C. The same for a fixed prompt and interactively.
- One Ctrl-C with `--secure-signer` no longer prints a Python traceback.
- A helper that stops after Claude Code has left changes nothing: the reply is printed.

**The cause.** `supervise_signer` ended the run by cancelling it, as a person's stop
does, without noting which it was, and also while the run was already ending.

**One case the spec did not name.** Claude Code can leave over the request that was not
signed before the broker sees that the helper is gone. The same line is printed then.

No check of a key, a token or the local boundary changed.

## What was run, on 2026-12-16 and 2026-12-17

| What | Result |
|---|---|
| [`probe.py`](probe.py), three runs of each of eight cases, before and after the fix | before: exit 130 and no reason for a failed helper, a traceback at Ctrl-C. After: the line and exit 1; exit 130 and no traceback |
| The first nine new test cases on the old code | all but one fail; that one guards a person's stop after the helper's, which was right before. The two added after the verifier were not run on it |
| All suites on the owner's Mac | passed: mock-llm 27, mock-mcp 33, oauth-lab 160 (23 skipped), oauth-as 275 (16 skipped), gateway 670, broker 429 (66 skipped), tools 185 |
| Broker suite on Linux, Python 3.12, in a container | 425 passed, 70 skipped |
| The whole main list of deliberate mistakes | 374 of 374 caught |
| The three offline checks with the real Claude Code | passed |
| The hardware tests, with a helper built from the branch | 41 passed, 8 skipped (Windows only) |

Not run: the live Keycloak tests, anything by hand on Windows.

## Which checks were weakened on purpose

Ten deliberate mistakes, M-HELPER-1a to 1j, each caught: among them the helper taken for
the person, the person for the helper, a run stopped twice, and a lost reply.

## The verifier's findings and their answers

1. **In MCP mode a finished reply was thrown away** if the helper stopped while the broker
   waited for the rest of the report. Fixed, with a test (M-HELPER-1j).
2. **No test noticed the removal of the second look at the helper**, which is for a Ctrl-C
   that reaches the helper first. A test and M-HELPER-1i added.
3. **A second stop during the clearing-up can still print a traceback.** The exit code is
   right and the old code did the same. Accepted; the spec's sentence was narrowed and
   `broker-second-stop-traceback` filed.
4. **The line would be untrue for a request too long to send**, which nothing sends today.
   Noted on the backlog line about that fault.

It found no order of events in which a session went on, or anything was signed, after the
helper had failed. Its pass was on the code before answers 1 and 2.

## Live check

Run once on 2026-12-17, on the owner's Mac: a fresh clone of the branch at `f7de791`, the
quickstart's lab, a freshly built Secure Enclave helper, the mock model and an
interactive session. The owner signed in, sent one message and locked the screen.

- The message was answered: the gateway logged `invocation_succeeded` under the request
  ID the broker logged, and nothing after it.
- After the lock the broker printed "The broker stopped: the signing helper stopped, or
  gave an answer the broker cannot use. It stops when the screen locks. Start the broker
  again for a new session.", logged `session_failed` and exited with 1. There was no
  traceback.
- No helper, broker or session folder was left.

Not covered: a lock while a request is in flight, and a fixed prompt. Those were shown
only with a helper that was killed or stood in for.
