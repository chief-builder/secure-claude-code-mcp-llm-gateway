# Where the broker can fail, and what stands behind it

The broker is the one program on the laptop that holds the tokens and the key.
This page shows the stages a session passes through and how each can end, how
the tests of its protecting checks are themselves tested, and which of the
broker's rules a server enforces again when the broker is not the program
asking. Every single failure, with what a person sees and the test that covers
it, is in [the broker's failure points](../broker-failure-points.md).

## A session, stage by stage

A session is a chain. Each stage can end it, and a later stage is never reached
once an earlier one has failed.

```mermaid
%%{init: {'flowchart': {'wrappingWidth': 300}}}%%
flowchart TD
    subgraph before["Before Claude Code runs"]
        S1["1 · Start<br/>options, the addresses file,<br/>Claude Code on the PATH"]
        S2["2 · The client key file<br/>the user's alone, not a link,<br/>outside the repository, RSA of 2048 bits"]
        S3["3 · The signing helper<br/>starts, shows its public key,<br/>was built for these addresses"]
        S4["4 · Sign-in and token exchange<br/>Keycloak, the browser,<br/>the authorization server"]
        S5["5 · The tokens are checked<br/>issuer, audience, lifetime,<br/>tied to this session's key"]
        S6["6 · The local listener<br/>on loopback, a port of its own,<br/>a secret for this session"]
        S7["7 · Claude Code is started<br/>a private folder, built-in tools off,<br/>a fixed list of variables"]
        S1 --> S2 --> S3 --> S4 --> S5 --> S6 --> S7
    end
    S8["8 and 9 · Each request<br/>the local boundary, the body,<br/>a fresh proof, the gateway's answer"]
    S10["10 · Renewal<br/>every five minutes,<br/>for one hour at most"]
    S11["11 · The end<br/>Claude Code is stopped,<br/>the folder is removed"]
    X["The broker exits with code 1.<br/>One line says why, in fixed words;<br/>the log says session_failed"]
    R["Claude Code gets a refusal<br/>with a status and an event name.<br/>The session goes on"]
    E["The session ends<br/>with a closing line that says why"]
    H["The session ends as if<br/>the person had stopped it, exit code 130"]
    S7 --> S8
    S8 --> S10 --> S8
    S8 --> S11
    before -.->|"any of these fails"| X
    S8 -.->|"one request refused"| R
    S8 & S10 -.->|"the signing helper failed"| H
    S10 -.->|"refused, or the hour is up"| E
    classDef stage fill:#1e3a8a,stroke:#60a5fa,color:#fff
    classDef bad fill:#7c2d12,stroke:#fb923c,color:#fff
    classDef mid fill:#3f3f46,stroke:#a1a1aa,color:#fff
    class S1,S2,S3,S4,S5,S6,S7,S8,S10,S11 stage
    class X bad
    class R,E mid
    class H bad
```

Three things in this picture matter.

- **Before Claude Code starts, a failure ends the broker, and one line says why.**
  Apart from a mistyped option or addresses file, stages 1 to 7 end in
  `session_failed` and exit code 1, after a line such as "The broker stopped:
  Keycloak gave no answer. Is it running?". How the words are chosen is
  [below](#how-the-broker-says-why-it-stopped).
- **Once a session runs, a failure is one request's.** A refused request gets a
  status and an event name, and the next request is served. Apart from the
  person stopping it, three things end the whole session: the signing helper
  failing, the tokens ending, and the local listener stopping. The first is
  reported badly today, as if the person had stopped the broker.
- **A failure is one of two kinds.** A *protecting check* refuses something to
  keep a token, a key or the local boundary safe: a key file others can read, a
  request without the session's secret, a token tied to another key. A
  *breakdown* is something not working: a server that is down, a browser that
  does not open. The two are treated differently below.

## How the broker says why it stopped

An error's own text can hold a path, a part of a server's reply or worse. So the
broker never prints it. It looks at two things only, where it was and what type of
error it met, and picks one of a fixed list of phrases.

```mermaid
%%{init: {'flowchart': {'wrappingWidth': 300}}}%%
flowchart LR
    E["An error ends the broker"]
    W["Where was it?<br/>the stage nearest to the error,<br/>such as 'asking the model gateway'"]
    K["What type of error?<br/>no connection, an expired certificate,<br/>an answer with an error"]
    P["One fixed phrase<br/>'the model gateway gave no answer.<br/>Is it running?'"]
    U["No type it knows:<br/>a phrase that names<br/>only the stage"]
    T["The error's text"]
    N["never printed"]
    E --> W --> K --> P
    K --> U
    E --> T --> N
    classDef tool fill:#3f3f46,stroke:#a1a1aa,color:#fff
    classDef good fill:#14532d,stroke:#4ade80,color:#fff
    classDef bad fill:#7c2d12,stroke:#fb923c,color:#fff
    class E,W,K tool
    class P,U good
    class T,N bad
```

A phrase says no more than these two things can show. All the rules a client key
can break share one phrase, for example, because the broker cannot tell them apart
without reading the error's text, and the cure is the same: make a new key.

## How a protecting check is known to work

A test that passes shows the code works today. It does not show that the test
would notice if the check were gone. So each protecting check has two things:
a test, and a proof that the test can fail.

```mermaid
%%{init: {'flowchart': {'wrappingWidth': 300}}}%%
flowchart LR
    C["A protecting check<br/>'the key file must be<br/>the user's alone'"]
    T["A test that sets up<br/>exactly that condition<br/>and expects the refusal's own words"]
    M["A deliberate mistake<br/>the check removed,<br/>in a temporary copy of the code"]
    Q{"Does the test<br/>fail now?"}
    Y["caught<br/>the test can see<br/>this check go missing"]
    N["not caught<br/>the test is too weak:<br/>something else refused first"]
    C --> T --> M --> Q
    Q -->|yes| Y
    Q -->|no| N --> T
    classDef rule fill:#1e3a8a,stroke:#60a5fa,color:#fff
    classDef tool fill:#3f3f46,stroke:#a1a1aa,color:#fff
    classDef good fill:#14532d,stroke:#4ade80,color:#fff
    classDef bad fill:#7c2d12,stroke:#fb923c,color:#fff
    class C rule
    class T,M,Q tool
    class Y good
    class N bad
```

The words in the middle box matter. Many of the broker's refusals raise the
same kind of error. A test that only expects "an error" passes when the check
it is named after is removed and a later check refuses instead. Each test
therefore expects the words or the event of its own refusal.

The list names the few checks that have no proof of their own, and why: mostly
because a second check stands directly behind the first and refuses the same
thing. A breakdown needs no proof. Its row says which test covers it, or "none".

## What stands behind the broker

The broker is a program a person runs from source. Nothing on the server side
can tell whether the program asking is the broker, a changed copy of it, or
something else that holds the same client key and has signed in. So a rule
that only the broker applies protects against mistakes and against the model,
not against the person at the laptop or a program running as them.

```mermaid
%%{init: {'flowchart': {'wrappingWidth': 300}}}%%
flowchart LR
    subgraph laptop["The laptop: the person can change everything here"]
        B["The broker's rules"]
    end
    subgraph servers["The servers: the person cannot change these"]
        A["Authorization server<br/>and Keycloak"]
        G["Model gateway"]
        M["MCP gateway"]
    end
    B -->|"token lifetime, the one hour,<br/>one use of each sign-in token"| A
    B -->|"audience and scope, the tie to the key,<br/>a fresh proof and nonce, body size,<br/>the Bedrock route's limits"| G
    B -->|"which tools a user may list and call,<br/>headers that must match the body"| M
    B -.->|"no server stands behind these"| O["Broker only<br/>built-in tools off · which variables Claude Code gets ·<br/>Claude Code's own traffic off · one request at a time ·<br/>no retries · the key held in hardware"]
    classDef lab fill:#1e3a8a,stroke:#60a5fa,color:#fff
    classDef good fill:#14532d,stroke:#4ade80,color:#fff
    classDef bad fill:#7c2d12,stroke:#fb923c,color:#fff
    class B lab
    class A,G,M good
    class O bad
```

| The broker's rule | Does a server refuse the same thing? |
|---|---|
| A token lives five minutes; a sign-in is good for one hour | Yes. The authorization server issues nothing longer, and each gateway checks the expiry on every request. |
| A token is for one gateway and tied to this session's key | Yes. Each gateway checks the audience, the scope and the proof on every request. |
| Which tools a user may list and call | Yes. The MCP gateway decides, for each user. |
| A limit on output, no thinking, no prompt caching, one model | Yes, on a Bedrock route. The mock model accepts more. |
| Body size and form | Yes. The model gateway uses the same reader; the MCP gateway has its own, with the same limit. |
| Claude Code's built-in tools are off | No. The mock model accepts any tools, and a Bedrock route with tool use up to sixteen of any name. |
| Claude Code gets a fixed list of variables, so no AWS credential | No. A server cannot see what a laptop's program was given. |
| Claude Code's telemetry, updates and error reports are off | No. That traffic never passes a lab server. |
| One request at a time, no retries | No. Only the Bedrock adapter serves one request at a time, for all users together. |
| The session ends when the signing helper fails; the key is held in hardware | No. The servers accept any key of the right kind and cannot tell where it is kept. |
| The client key file is the user's alone | No, and none could: it guards the file against other accounts on the laptop. |

What follows from the "no" rows is listed among the
[known limitations](../limitations.md). They are not faults of the broker: a
program on the laptop cannot bind the person who runs it. They are the reason
the servers, not the broker, carry every rule about who may do what.
