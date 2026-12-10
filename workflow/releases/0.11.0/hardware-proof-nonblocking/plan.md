# Plan: hardware-proof-nonblocking

Consumes: [spec.md](spec.md)

**Design summary.** `sign` becomes a coroutine that hands the question to a worker
thread (`asyncio.to_thread`) and waits for it without blocking. Three details make
the gap safe:

1. **The token is read once, before the wait.** Each caller reads the session's
   token into a local name, builds the `Authorization` header from it and passes
   the same value to `sign`. Today both are read in one step of the event loop;
   after the change a renewal could swap the tokens between two separate reads.
2. **The session is checked again after the wait.** `check_active` runs before the
   proof is asked for, as today, and once more when it arrives, so a request is
   not sent for a session that ended meanwhile.
3. **A failure is recorded on the worker thread.** The code that marks the session
   as ended when the signer fails moves into the function the thread runs. If the
   caller's task was cancelled during the wait, nobody is left to receive the
   error, and the session is still marked.

The helper client is already safe to call from a thread: it has a lock of its own,
and a renewal has called it from a thread since `broker-token-refresh`.

Considered and not chosen:

- **A thread only for the helper, the direct call for the software key.** Two
  paths, and CI would test only the one that never waits.
- **Rewriting the helper client with the event loop's own pipes.** It would remove
  the thread, and rewrite key-handling code that has hardware tests and a year of
  use. Much more risk for the same result.
- **Asking for the proof before taking the session's lock.** Proofs for two
  requests could then be made side by side, and a nonce learnt by one request
  could arrive between another's proof and its sending. The lock stays where it is.

**Units.**

| # | Unit | Check | Status |
|---|------|-------|--------|
| 1 | The stand-in helper can answer after a delay; tests for the clock task, the second request, replaced tokens, an ended session, a bad answer, a caller who left | The clock-task and second-request tests fail on today's code | **done** |
| 2 | `sign` on a worker thread, the token read once, the second `check_active` | Unit 1's tests pass; the whole `broker` suite passes | **done** |
| 3 | Deliberate mistakes: the second check removed; the token read after the wait; the failure recorded by the caller instead of the thread | A test fails for each; file restored | **done** |
| 4 | Broker README; roadmap row; task record | Docs check passes | **done** |
| 5 | Whole checks: all suites, linter, the `broker` suite on Linux with Python 3.12, hardware tests against the real helper, the three checks with the installed Claude Code | Results in the task record | **done** |
| 6 | Independent verifier pass; findings answered | Record updated | **done** |

**A live lab run.** The project asks for one after a change to an accepted
protocol behavior. Nothing on the wire changes here: the same proofs, tokens and
order of requests. My recommendation is no separate run for this task: the
hardware tests with the real helper and the three checks with the installed Claude
Code cover the changed path offline, and the release's closing run on AWS, with an
interactive session and the Secure Enclave helper, runs it live a step later. If
that run shows a problem it is found before the release is tagged. The owner may
ask for a run of its own instead.

**Risks.**

- A test that waits on a process for a set time needs room for the process to
  start (a project pitfall). The stand-in's delay is one second and the tests
  measure what happens inside it, not its exact length.
- Thread behavior differs between this Mac's Python and CI's (a project pitfall).
  The Linux run in unit 5 is the signal.
- The verifier may find an order of events the tests do not cover. Then a small
  model of the request's three steps (check, wait, send) against the renewal's
  swap is the answer, with the `verify-tlaplus` skill.
