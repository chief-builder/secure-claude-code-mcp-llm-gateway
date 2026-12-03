# Plan: remaining-error-names

Status: **approved** (2026-12-03; part A changes token-validation code)

A bug fix, so no spec. The roadmap line lists the defects; this plan says what
causes each and what changes. In every case the request already fails closed. What
is wrong is the name in the log, or that there is no log line at all.

## The defects and their causes

| | What happens today | Why |
|---|---|---|
| A | A broken connection to the authorization server, of a kind the HTTP library does not wrap (an operating-system error), is answered 503 and logged `replay_unavailable`, on both gateways | `Trust.key` in `components/gateway/gateway.py` catches the HTTP library's errors only. The error travels up to the request handler, whose clause for operating-system errors was written for the replay store |
| B | On the model path, an operating-system error from the model server is logged `client_disconnected` | `Invocation.__call__` treats every operating-system error as the caller going away, because writing to a caller who has left raises one too |
| C | An error nobody planned for writes no audit line in the MCP gateway, the broker's `/mcp` and `/v1/messages` handlers before the call is forwarded, the LLM gateway before the call is forwarded, and the authorization server's token endpoint | None of these handlers has a last clause. Only the model path's forwarding step got one, in 0.5.0 |

## The changes

**A. Token validation: `Trust.key`, and its twin in the authorization server.**
Needs approval.

- `Trust.key` also catches `OSError` where it catches the HTTP library's errors.
  The result is what a wrapped connection error gives today: keys already checked
  keep serving until their original expiry, and after that the answer is 503
  `trust_unavailable`.
- **The one change in behavior to approve:** today such an error fails the request
  even while checked keys are still in the cache. After the change the cached keys
  serve, exactly as they already do for every other connection error. No token is
  accepted that would not be accepted on a healthy connection: the keys, their
  expiry and every check on the token are unchanged.
- `UpstreamTrust.ready` in `components/oauth-as/app.py` (the same code for
  Keycloak's keys) gets the same one-word change. There the result is "not ready",
  which the token endpoint already answers with 503 `dependency_failed`.
- Not changed: which keys are trusted, how long, the pins on the metadata, and
  every clause in `validate_access_token`.

**B. The model path names the right side.** In `Invocation.__call__`:

- An operating-system error while writing to the caller becomes the existing
  "caller disconnected" case, at the point of writing.
- Any other operating-system error inside the forwarding step is the model
  server's: 502, logged `mock_failed` or `bedrock_failed`, the names connection
  errors already have.

**C. A last clause in each handler.** An error of no known kind is logged with an
event name and the request ID, then passed on as today (the server answers 500 and
prints the error). Nothing else about the answer changes.

| Handler | Event name |
|---|---|
| LLM gateway, before forwarding | `invocation_failed` (the name the forwarding step already uses) |
| MCP gateway `/mcp` | `request_failed`, with the user and the tool when they are known |
| Broker `/v1/messages`, before forwarding | `invocation_failed` |
| Broker `/mcp` | `mcp_request_failed` |
| Authorization server `/token` | `exchange_failed` |

## Units, each ending in a check

1. **A.** A test first, for both gateways and the authorization server: a trust
   fetch that raises `ConnectionResetError` gives 503 `trust_unavailable` with no
   cache and a normal answer with a warm cache, and never `replay_unavailable`.
   It fails on today's code. Then the change. Suites: oauth-as, gateway, broker.
2. **B.** A test first: the model server raising an operating-system error is
   logged `mock_failed`, and a caller that disconnects is still logged
   `client_disconnected`. Then the change. On Linux with Python 3.12 as well, as
   the project asks for code around connections.
3. **C.** A test per handler: an injected unplanned error writes exactly one line
   with the new name and is not logged as a success. Then the clauses.
4. **Show the tests notice:** remove each change in turn and confirm a test fails.
5. **Documentation:** `docs/concepts/when-a-request-fails.md` (its table and the
   section on unplanned errors), and the component READMEs where they list event
   names.
6. **A live lab run on this Mac,** as the project asks after a change to an
   accepted protocol behavior: the documented flow end to end with DPoP, model and
   MCP, to show nothing in the normal path changed. The owner signs in.
7. **An independent verifier pass,** findings answered in the record.

## Not in this task

- Answering an unplanned error with a tidy 500 that carries a request ID. The
  error is passed on as it is today, so the server's own printout of it stays.
- The HTTP library's "used wrongly" errors and a closed connection pool in the
  trust fetch. They are mistakes in this code, not failures of the other side, and
  are covered by C's last clause.
- Any change to status codes that a caller already gets for a named failure.
