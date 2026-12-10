# Spec: hardware-proof-nonblocking

Consumes: [intent.md](intent.md)
Status: **approved** (by the owner on 2026-12-10)

**Behavior.** The broker waits for a proof without stopping its other work.

- While a proof for one request is being made, the broker still accepts and
  answers other requests on its local listener, still notices a caller who has
  left, still watches the helper, and its renewal task still looks at the clock.
- Requests to a gateway still go out one at a time, as today: the session's lock
  is held from before the proof is asked for until the reply is done.
- Each request is sent with the token it read before it asked for the proof, and
  the proof is for that same token. If the session's tokens are renewed while the
  proof is being made, this request still goes out with the older token, which is
  valid for two more minutes. This is the rule that already holds for a request
  under way during a renewal.
- If the session ends while the proof is being made (its tokens expired, the hour
  is up, the signer failed elsewhere), the request is not sent. The caller gets
  the 401 `session_expired` it would have got a moment later.
- If the signer fails while making the proof, the session ends and the caller gets
  503 `signer_unavailable`, as today. This holds too when the caller has left in
  the meantime: the session is still marked as ended.
- If the caller leaves while the proof is being made, nothing is sent to the
  gateway. The proof, if one arrives, is thrown away unused.
- The software key takes the same path as the helper. It answers at once, so
  nothing changes for it, and there is one path to test.

One limit stays: the wait itself is still up to five seconds. When the broker is
told to stop while a proof is being waited for, it can take until that wait is
over to exit. The helper is closed during the broker's clean-up, which ends such a
wait early.

**Scope.** The function `sign` in `components/broker/broker.py` and its two
callers, `BrokerInvocation.open_upstream` and `forward_mcp`; tests with the
stand-in helper from `signer-invalid-json-close`, made able to answer slowly; the
broker README where it describes waiting.

**Non-goals.**

- Sending requests to a gateway side by side. The session's lock stays; a tool
  call still waits for a model reply that is streaming.
- Any change to the helper client (`hardware_signer.py`), the Swift helper, the
  five-second limit, or what is on the pipe.
- The sign-in and the renewal. Neither waits on the event loop today.
- A new model for the model checker. The order rules for renewal
  (`T-RENEW-1` to `5`) are about the renewal task, which does not change; the
  model's header already says that a request reading its tokens in one step is
  outside it. The gap this task opens is covered by tests, listed below.

**Other requirements.** No token, proof or key in any log line. No key material
in the repository.

**Acceptance criteria.**

- [ ] With a stand-in helper that takes one second to answer a proof request, a
      clock task on the event loop keeps ticking during that second (it stops for
      the whole second on today's code).
- [ ] During that second a second request to the broker's local listener, one the
      broker refuses by itself (a wrong session secret), is answered.
- [ ] Tokens replaced during the wait: the request reaches the stand-in gateway
      with the older token in its `Authorization` header and a proof whose `ath`
      is for that same token. For a model request and for an MCP request.
- [ ] Session ended during the wait: nothing reaches the stand-in gateway and the
      caller gets 401.
- [ ] The helper answers badly after a wait: the caller gets 503 and the session
      is ended; the same when the caller's task was cancelled during the wait.
- [ ] The caller leaves during the wait: nothing reaches the stand-in gateway.
- [ ] The checks are really tested: with the "session ended" check taken out, and
      with the token read after the wait instead of before, a test fails. Recorded
      in the task's record.
- [ ] The existing hardware tests pass against the real helper on this Mac.
- [ ] The three checks with the installed Claude Code pass
      (`manual_claude_check.py` with no option, `--mcp`, `--bedrock-mcp`), because
      every request the broker sends takes the changed path.
- [ ] All suites, the linter and the docs check pass; the `broker` suite also on
      Linux with Python 3.12.
- [ ] An independent verifier pass, with its findings answered in the task's record.

**Open questions.** None left. The owner approved the plan on 2026-12-10 with no
live lab run of its own for this task; the release's closing run covers it.
