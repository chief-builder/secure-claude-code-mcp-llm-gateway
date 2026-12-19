# Every order of events, tried on a model

A property test checks one request at a time against thousands of inputs
([Rules checked on generated inputs](property-tests.md)). It cannot see a defect
that needs two things to happen in an unlucky order: a client leaving in the
instant the last data arrives, two processes writing to one database, a thread
that fails to start after a lock was taken.

For those the project describes the moving parts as a small **model** and lets a
tool try every order of events in it. The language is TLA+ and the tool is TLC.
Both run in Docker; nothing is installed.

```mermaid
flowchart TD
    rule["A rule in plain words<br/>(committed before the model)"] --> model["A small model of the code<br/>each protection can be switched off"]
    model --> main["Code as it is:<br/>does the rule hold in every order?"]
    model --> weak["A protection switched off:<br/>the rule must break"]
    model --> reach["Can the model get to the<br/>situation the rule is about?"]
    main -- "holds" --> pass["A pass, for this model<br/>at these sizes"]
    main -- "breaks" --> trace["A step-by-step trace"]
    trace --> test["A test on the real code<br/>that follows the trace"]
    test -- "shows the same" --> finding["A finding:<br/>test expected to fail, roadmap row"]
    test -- "does not" --> wrong["The model was wrong:<br/>correct it"]
    weak -- "holds" --> useless["The rule checks nothing: fix it"]
    reach -- "cannot" --> useless
```

A model is a description of the code, written by a person, so it can be wrong.
Three things keep it honest. A weakened model must break the rule. The model must
be able to reach the situation the rule is about. And nothing a model shows
counts until a test on the real code shows the same.

## What is modelled

| Model | The moving parts | Rules |
| --- | --- | --- |
| Replay store | Several processes, one database, a clock that can jump | A key is accepted at most once, as long as it is always offered with the same expiry; a refused call changes nothing |
| Bedrock worker | Requests, one lock, a worker thread, a queue of two places | One inference at a time; the lock is always freed; chunks in order |
| Leaving client | A forwarding task, a watcher, the task that writes the audit event | One audit event; a failure or a half-delivered response is not a success |
| Broker relay | Tool calls in flight, Claude Code ending, the exit code | Exit code 0 only if every answered tool call succeeded |
| Sign-in record | Several processes, one database, ID tokens of one sign-in arriving with proofs from several keys, old rows removed | No exchange an hour or more after the first with the same key; each key's hour is its own; a refused exchange changes nothing |
| Renewal | One task, a clock that can jump, a service that answers with new tokens, a refusal or nothing, a signer that can fail | A session that has ended stays ended; tokens never last beyond the hour; no renewal after a refusal or a failed signer; the reason given for the end is the true one |

The rules in full are in
[rules.md](../../workflow/verification/tlaplus/rules.md), and the models beside
it. How to run them and add one:
[the `verify-tlaplus` skill](../../.claude/skills/verify-tlaplus/SKILL.md).

## The order nobody tests by hand

The first run reproduced four findings, listed on the roadmap. This is one of
them, as it was found. The gateway forwards a response while a second
task watches for the client leaving.

```mermaid
sequenceDiagram
    participant C as Client
    participant W as Web server
    participant F as Forwarding task
    participant D as Watcher
    participant M as Main task
    F->>W: first piece
    W->>C: first piece
    C--xW: leaves
    Note over F: the last piece is ready<br/>in the same instant
    F->>W: last piece
    Note over W: dropped, no error
    Note over F: ends normally
    W-->>D: "disconnected"
    Note over D: ends
    Note over M: both have ended:<br/>the forwarding task counts
    M->>M: audit: invocation_succeeded
```

The client received half a response and the audit line said success. Only the
audit record was wrong: the request was authorized and nothing crossed a
boundary. The owner decided that "succeeded" means the client got the whole
response, and the order now ends differently:

```mermaid
sequenceDiagram
    participant C as Client
    participant W as Web server
    participant F as Forwarding task
    participant D as Watcher
    participant M as Main task
    C--xW: leaves
    Note over F: the last piece is ready<br/>in the same instant
    Note over F: gives the watcher a turn
    W-->>D: "disconnected"
    Note over D: notes that the client left
    F->>W: last piece
    Note over W: dropped, no error
    Note over F: asks the watcher's note:<br/>the client left
    M->>M: audit: client_disconnected
```

The forwarding task asks straight after the write, without waiting for
anything. That matters: the web server also tells the watcher "disconnected"
when a response is complete, so a task that waited after its last write would
log every complete response as a disconnect.

One case stays as it was, and no code can change it: a client that leaves
after the operating system has accepted the last piece, or whose departure the
web server has not yet seen, is logged as a success.

## What a pass does not say

- Larger sizes were not tried: three keys, two processes, two requests, three
  chunks, three tool calls, and clocks of 12 and 10 steps in the sign-in record
  and renewal models.
- The model may leave out the thing that matters. Each model's header lists what
  it leaves out.
- The checker is not part of continuous integration. The tests on the real code
  are.
