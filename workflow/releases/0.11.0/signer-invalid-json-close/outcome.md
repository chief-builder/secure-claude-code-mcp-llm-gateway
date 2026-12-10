# Outcome: signer-invalid-json-close

Consumes: [spec.md](spec.md), [plan.md](plan.md)

## What was built

`HardwareProofClient.request` in `components/broker/hardware_signer.py` now also
catches the JSON reader's error (`FoundationError`) in the clause that closes the
helper and raises "Hardware signer unavailable". An answer that is not one JSON
object therefore ends like every other bad answer.

The tests are in `components/broker/tests/test_hardware_signer_stand_in.py`. They
start a stand-in helper, a short script written to the test's temporary folder,
which answers the public-key request properly and the next request with a line the
test chose. They run without a Secure Enclave, in CI too. The only key involved is
the public half of one made in the test's memory.

No diagram was added: no idea changed, one more bad answer is handled like the rest.

## What changes for a person

- During sign-in: "Login failed" in the browser tab, where there was a dropped
  connection.
- During a session: the helper is closed at once, and because the broker stops its
  run when the helper is gone, the broker ends within a tenth of a second with
  `session_cancelled` and exit code 130. Before, it stayed up refusing every
  request until Claude Code ended. Any other bad answer already ended it this way.

## The verifier's findings and the answers

An independent verifier tried to refute the claim of done on 2026-12-10.

1. **The broker's run now ends on such an answer, which the spec did not say.**
   True, and wanted: it is what "ends the same way" means. The spec's "Changed
   during the build" says so, and a new test runs the broker's own watcher
   (`supervise_signer`) against the stand-in and sees the run cancelled. Not
   measured: whether the 503 for the request under way reaches Claude Code before
   the run stops; the same is true of every other bad answer.
2. **The "nested too deep" answer is read as a list on every build tried.** True.
   Nothing within the client's line limit is too deep there. The test's comment
   and the spec now say what the case shows.
3. **The session test wrapped the client in a way the broker does not.** Fixed: it
   now builds the session as `broker.run` does, with the helper client itself.
4. **A request too large to send raises the client's error and leaves the helper
   open.** There before this task; nothing can send one (a nonce is at most 256
   characters, a token is short). Filed on the backlog with the next item.
5. **A proof is checked only for being a string of at most 8,192 characters.**
   There before; a proof that is not a proof fails when it is sent. Filed.

Held under attack: 31 different bad answers to a proof request and 12 at start-up
all closed the helper and raised an error the broker catches; `close` ends a helper
that ignores the request to stop, does not hang, and may be called twice; eight
threads asking at once sent one request.

## Deliberate mistakes tried

Each was made in `hardware_signer.py`, tests failed, and the file was restored. The
first by me, before the fix existed; the rest by the verifier.

| Mistake | Tests that failed |
|---|---|
| The fix absent | 12 |
| Raise without closing | 12 |
| Close only asks the process to end | 12 |
| Pipes left open, or only one closed | 12 |
| Another message for this error | 4 |
| Close, then let the reader's error out | 8 |

## Checks

All offline, at the last code commit, on 2026-12-10.

- Suites on this Mac: mock-llm 27, mock-mcp 28, oauth-lab 86 (23 skipped, live
  Keycloak), oauth-as 257, gateway 621, broker 243 (20 skipped, hardware signer), tools 185. All passed.
- The `broker` suite with the hardware tests, against the real helper built on this
  Mac: 263 passed, none skipped.
- The `broker` suite on Linux with Python 3.12 in a container: 243 passed, 20 skipped;
  the stand-in tests five more times in a row, all passed.
- `uv run ruff check` and `uv run python tools/check_docs.py`: passed.
- No live lab run. The real helper cannot be made to answer with a line that is not
  JSON, so a live run could not reach the changed line; the stand-in is the proof.
- Not run: the three checks with the installed Claude Code. Nothing the broker asks
  of Claude Code changed.
