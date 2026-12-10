# Spec: signer-invalid-json-close

Consumes: [intent.md](intent.md)
Status: **approved** (by the owner on 2026-12-10)

**Behavior.** When the Secure Enclave helper answers a request with a line that is
not one JSON object, the broker's helper client does what it does for every other
bad answer:

- it closes the helper: the process is ended and waited for, and both pipes are
  closed;
- it raises its one error, `ValueError("Hardware signer unavailable")`;
- a later request to the same client fails with the same error and writes nothing
  to the helper.

"Not one JSON object" covers a line that is not JSON, JSON that is not an object
(a list, a number), an object with a member named twice, and JSON nested too deep
to read.

Seen from outside:

- during sign-in the browser tab shows "Login failed" and the broker ends as for
  any other signer failure there;
- during a session the request gets the 503 it already gets and the session ends
  as it already does; what changes is that the helper is gone at once and not when
  the broker exits;
- at start-up, when the broker asks the helper for its public key, the helper is
  already closed on any error. No change.

**Scope.** `HardwareProofClient.request` in `components/broker/hardware_signer.py`;
tests with a stand-in helper that run without a Secure Enclave, in CI too; the
roadmap line and the README's known limitations if they mention this.

**Non-goals.**

- The five-second blocking wait for a proof. That is `hardware-proof-nonblocking`,
  the next task.
- Any change to the helper itself (the Swift program), to what it signs for, or to
  the messages on the pipe.
- A new log line or a different error for this case. It is one more way for the
  helper to answer badly, and they all read the same.

**Other requirements.** No key material in the repository: the stand-in helper is
written to the test's temporary folder at run time and answers with a public key
made in the test's memory.

**Acceptance criteria.**

- [ ] With a stand-in helper that answers its first proof request with each of: a
      line that is not JSON, a list, an object with a member named twice, and JSON
      nested too deep, `sign` raises `ValueError`, the helper process has ended,
      and both pipes are closed.
- [ ] After that, a second `sign` raises `ValueError` and the stand-in received no
      second request.
- [ ] The sign-in code, given a client whose helper answers that way, raises its
      own signer failure (the one that becomes "Login failed"), not another error.
- [ ] The check is really tested: with the fix taken out, at least one of these
      tests fails. Recorded in the task's record.
- [ ] The existing hardware tests pass against the real helper on this Mac, if the
      helper can be built here; otherwise reported as skipped.
- [ ] All suites, the linter and the docs check pass; the `broker` suite also on
      Linux with Python 3.12, because the tests start a process.
- [ ] An independent verifier pass, with its findings answered in the task's record.

**Open questions.** None.
