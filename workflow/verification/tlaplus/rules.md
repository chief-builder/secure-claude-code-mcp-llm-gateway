# Rules checked by model checking

Each rule below must hold in every order of events. A model is a small
description of the code, written in TLA+, and a tool (TLC) tries every order of
events in it at the sizes its configuration names. How a run is done:
[the `verify-tlaplus` skill](../../../.claude/skills/verify-tlaplus/SKILL.md).

A pass says: in the model, at those sizes, no order of events breaks the rule.
The model is our description of the code, not the code. A rule that fails in a
model counts as a finding only once a test on the real code shows the same.

The rules were written and committed before any model. A later change to a rule
is listed, with its reason, in the outcome of the task that made it.

## The replay store shared by several processes

Model: `models/Replay.tla`. Code: `ReplayStore.reserve` in
`components/oauth-as/exchange.py`, and what its callers check before they call it.

Several processes share one database. Each reads the machine's clock when it
needs it, and the clock may jump forwards or backwards between any two readings.
A caller offers a key only after it has checked that the clock is before the
key's expiry.

- **T-REPLAY-1** — A key is accepted at most once, as long as it is always
  offered with the same expiry. The store does not enforce that condition. It
  holds for a client assertion, for a DPoP proof and, since `broker-token-refresh`,
  for an ID token: the key is the token's own `jti` and the expiry its own `exp`,
  both from one signed object. Until then a sign-in's key was its nonce, which
  every ID token of the sign-in carried with its own expiry; the condition did
  not hold, and without it the rule breaks in the model
  (`Replay.weak-expiry-varies.cfg`, kept to show why the condition matters).
  A test on the real code shows that one ID token is accepted once per target
  and that a second ID token of the same sign-in is accepted.
- **T-REPLAY-2** — A call that is refused leaves the database as it was: no key
  it named is spent, none is purged, and the stored clock is unchanged.
- **T-REPLAY-3** — A call that reads a clock more than 5 seconds behind the
  highest clock the database has stored is refused.
- **T-REPLAY-4** — A call that names several keys spends all of them or none.

## The record of a sign-in at the authorization server

Model: `models/Sessions.tla`. Code: the session check in `ReplayStore.reserve` in
`components/oauth-as/exchange.py`.

Several processes share one database. ID tokens of one sign-in keep arriving for
as long as the sign-in service goes on issuing them, which may be longer than
the authorization server allows a sign-in to last. Each arrives with a proof
from some key. Old rows are removed from the database.

- **T-SESSION-1** — No exchange of a sign-in is accepted an hour or more after
  the first accepted exchange of that sign-in, as long as the sign-in service
  stops issuing its ID tokens before the row is removed.
- **T-SESSION-2** — Every accepted exchange of one sign-in carries a proof from
  the same key as the first.
- **T-SESSION-3** — An exchange that is refused leaves the sign-in's row as it
  was: a refused first exchange does not fix the sign-in's key or its start.

## The Bedrock worker thread and its lock

Model: `models/Bedrock.tla`. Code: `BedrockTransport.handle_async_request` and
`WorkerStream` in `components/gateway/bedrock.py`.

Several requests arrive. A request that gets the lock starts one worker thread,
which calls the model service and hands chunks to the request through a queue
of two places. The caller may stop reading at any moment.

- **T-BEDROCK-1** — At most one call to the model service is in progress at any
  moment.
- **T-BEDROCK-2** — When every request and every worker has ended, the lock is
  free.
- **T-BEDROCK-3** — The chunks a caller receives are the first chunks the worker
  produced, in the same order, with none repeated and none left out.
- **T-BEDROCK-4** — Every worker ends, also when its caller stopped reading: no
  order of events leaves a worker waiting forever.
- **T-BEDROCK-5** — A request that was refused for capacity started no worker
  and did not touch the lock.

## A client that leaves mid-response

Model: `models/Invocation.tla`. Code: `Invocation.__call__` and
`Invocation.forward` in `components/gateway/gateway.py`.

One request is forwarded to the model server while a second task watches for
the client leaving. The model server may answer in full, fail before or after
the first byte, or be slow; the client may leave at any moment.

- **T-INVOKE-1** — Every request writes exactly one audit event.
- **T-INVOKE-2** — When the request has ended, a connection to the model server
  that was opened has been closed.
- **T-INVOKE-3** — A request whose model server failed is never logged as
  `invocation_succeeded`.
- **T-INVOKE-4** — A request logged as `invocation_succeeded` gave the whole
  response to a client that was still connected.
- **T-INVOKE-5** — A request that gave the whole response to a client that is
  still connected is logged as `invocation_succeeded`. Added after the other
  rules, on reading the web server: it tells the watcher "disconnected" when a
  response is complete as well, so the opposite mistake to T-INVOKE-4 is one
  `await` away.

## The broker's MCP relay

Model: `models/Relay.tla`. Code: the `/mcp` handler in `create_app` and the
exit-code decision in `launch`, both in `components/broker/broker.py`.

Claude Code sends several tool calls through the broker, some at once, and may
end at any moment. Each call succeeds, is refused, fails or times out. A tool
call here is a request that passed the broker's own checks and whose
`Mcp-Method` header says `tools/call`: the header is all the broker goes by. A
tool call sent without the header is outside these rules; the owner accepted
that on 2026-12-06.

- **T-RELAY-1** — The broker's exit code is 0 only if every such tool call it
  answered before Claude Code ended had succeeded.
- **T-RELAY-2** — A tool call that did not succeed is marked as failed before
  its answer leaves the broker.
