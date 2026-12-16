# Outcome: broker-timing

Status: measured; its pull request waits for the owner's word.

The question, from the owner on 2026-12-14: what does the broker add to a request,
and is the lock that makes it handle one request at a time needed for a correct
order of proofs, nonces and renewed tokens?

## The answer

1. **The broker adds about 1 millisecond to a request with the software key and
   about 8 with the Secure Enclave key.** Nearly all of the 8 is the signature
   (6.8). Beside a model's reply, which takes seconds, neither is noticeable.
2. **A request after a pause costs more, up to about 60 milliseconds**, because the
   connection has closed and, after a minute, the nonce is too old.
3. **Renewing the tokens does not hold up requests.**
4. **The lock is the one real cost.** A request that arrives during another waits
   for the whole of that reply, and the wait counts against its own time limit.
5. **The lock is not needed for a correct order of proofs, nonces and tokens.** It
   does something else that is needed today: it keeps one person's model requests
   from meeting at the Bedrock adapter, which refuses a second one.

No component code changed.

## The figures

Median, in milliseconds, with the smallest and largest in brackets. On 2026-12-15, on the owner's
Mac (Apple M3 Max, macOS 26.6.2, Python 3.14.7), every process on that one machine.
All values: [software key](software-key.json), [Secure Enclave key](secure-enclave-key.json).

| What was timed | Times | Software key | Secure Enclave key |
|---|---|---|---|
| The mock model alone | 30 | 1.5 (1.1–2.9) | 1.1 (0.9–1.9) |
| Through the gateway, no broker | 30 | 4.1 (3.0–7.2) | 3.2 (2.8–5.9) |
| **Through the broker and the gateway** | 30 | **5.1** (3.9–9.0) | **10.8** (10.1–16.4) |
| The same with a 100 KB request, no broker | 30 | 4.6 (3.1–7.8) | 3.7 (3.1–5.0) |
| The same with a 100 KB request, through the broker | 30 | 7.4 (5.2–10.3) | 11.9 (11.2–29.1) |
| Making one proof | 30 | 0.2 (0.1–0.3) | 6.8 (6.4–8.8) |
| The tool list, through the broker and the MCP gateway | 30 | 6.7 (5.2–13.4) | 12.3 (10.7–17.7) |
| No nonce yet, so the broker asks twice | 10 | 7.0 (5.9–12.8) | 19.6 (18.8–25.1) |
| The request directly after that one | 10 | 3.9 (3.5–5.5) | 10.5 (9.9–11.3) |
| After 7 quiet seconds | 5 | 27.8 (21.9–32.8) | 40.9 (33.5–48.7) |
| After 7 quiet seconds, no broker | 5 | 18.8 (17.1–32.8) | 12.7 (8.0–15.8) |
| After 62 quiet seconds | 5 | 38.7 (37.5–42.7) | 59.4 (49.0–65.6) |
| The first request of a session | 5 | 29.3 (20.9–44.0) | 50.7 (41.1–70.0) |
| A request sent while tokens are renewed | 39 and 30 | 5.2 (4.2–5.8) | 12.0 (11.4–16.8) |
| The renewal itself, with the stand-in for Keycloak | 10 | 16.0 (14.0–17.1) | 34.4 (33.8–35.3) |

Two at once. The first is a streamed reply that takes about 315 milliseconds, because
the mock model pauses on purpose; the second is sent 30 milliseconds after it.

| The second request | Lock | Software key | Secure Enclave key |
|---|---|---|---|
| Another streamed reply | in place | 602.8 (600.3–606.0) | 629.5 (624.3–632.2) |
| Another streamed reply | taken out | 313.3 (310.7–316.2) | 319.1 (318.4–322.7) |
| The tool list | in place | 300.4 (294.1–320.1) | 326.8 (317.0–350.4) |
| The tool list | taken out | 10.5 (9.5–11.5) | 16.1 (15.5–24.7) |

### How to read them

- The comparison that isolates the broker is "through the broker" with "no broker", in
  the same column. Columns come from two runs; the rows without the broker differ
  between them by about a millisecond, which is how far a difference can be trusted.
- The proof for a "no broker" request was made before the clock started.
- The broker's HTTP client closes a connection after 5 idle seconds (the library's
  default, as is the web server's). Every request after such a pause makes a new TLS
  connection. So does a caller with no broker, and part of the rise may be the computer
  itself waking up; the figures do not separate the two.
- After a minute the gateway refuses the nonce and the broker asks again, which takes
  a second proof. The gateway also fetches the authorization server's keys again
  (`TRUST_TTL`, 60 seconds), which is not the broker's doing.
- Keycloak was stood in for, so a real renewal takes longer. It runs beside requests, so
  what they wait does not depend on that.
- Not measured: a Windows laptop, where one TPM signature takes about 35 milliseconds
  ([trial](../../0.15.0/windows-tpm-helper/trial-result.md)); gateways on another
  machine, where each trip adds the network's time; a real model.

## Is the lock needed?

`session.lock` is held in `BrokerInvocation.forward` and `forward_mcp`
(`components/broker/broker.py`) for a whole request and its reply. The
[first design](../../../../docs/component-06/design-spec.md) said to "start with"
one at a time so that nonces and streams are predictable.

**Not for the order of things.** Shown by a run: with the lock taken out, four requests
at once (two model, two MCP), all without a nonce, while the tokens were being replaced.
Ten rounds with each key: 80 of 80 accepted. Why, from the code:

- A proof is used once and has its own random identifier; two requests never share one.
- The gateway keeps no list of nonces. Any nonce it issued to this key in the last minute
  is good, as often as it is used (`Verifier.nonce_expiry` in
  `components/oauth-as/dpop.py`). Two challenged at once each get one, and either works.
- Each request reads its token once and makes its proof for that token, so a renewal in
  between cannot mix an old token with a new proof.
- The signing helper has a lock of its own, for one proof at a time.

Ten rounds are evidence, not proof of every order. A task that loosens the lock should
model it, as [the other timing rules](../../../verification/tlaplus/rules.md) are.

**For the Bedrock adapter, yes, today.** `BedrockTransport` serves one request at a time
and answers another with 429, which the gateway's reply turns into 502 at Claude Code
(`broker-gateway-status-lost` on the backlog). Read in the code, not run here.

**What the lock costs.** The time spent waiting counts against a request's own limit:
60 seconds for a model request, 35 for an MCP request. Shown by [a probe](probe_lock.py)
with both limits cut to 1.0 second and replies of 0.7: the second request, model or MCP,
got 504 with the lock and 200 without. With a real model, a reply of more than 35
seconds would fail any MCP request sent at its start.

**Does it happen?** Not in the offline MCP check with the real Claude Code 2.1.337: five
requests, none sent during another. That is one fixed prompt with one tool call. A typed
session, or one with several tool calls in a reply, was not looked at.

## Recommendation

Leave the lock as it is for now. If it is loosened, the change worth making is **one lock
for each gateway** in place of one for both: an MCP request would no longer wait for a
model's reply, and model requests would still take turns, as Bedrock needs. Let the live
run `real-model-long-session` (0.18.0) say first whether a request ever waits in a real
session. Filed on the backlog as `broker-lock-per-gateway`.

## How it was measured

[`measure.py`](measure.py) starts the real authorization server, both gateways, the mock
model and the mock tool server, each in its own process and over TLS, and the broker's own
listener in one more. It replaces Keycloak, and it does not start Claude Code: a Python
client sends the requests. One request at a time, at most four at once; no load test.

A first run was thrown away. It timed the cases in a fixed order, and the first call after
each pause was slower whatever it was, so a small request without the broker looked
slower than a large one. The order is now different in each round.

```sh
uv run python workflow/releases/0.17.0/broker-timing/measure.py results.json
```

Add `--secure-signer PATH` for the Secure Enclave key, with the screen unlocked. The lab's
usual ports must be free. A run takes about eight minutes.

