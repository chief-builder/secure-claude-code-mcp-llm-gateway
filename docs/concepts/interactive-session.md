# An interactive session

With `--interactive` the broker gives Claude Code no prompt: a person types.
This page shows what is the same as a fixed prompt, what is different, and how a
session ends. It builds on [One request, end to end](request-walkthrough.md) and
[From Claude Code to a tool server](claude-code-to-tool-server.md). The command
is in the [broker's README](../../components/broker/README.md#with-a-person-typing).

## Who holds what

The person signs in once, the broker holds the gateway tokens and the key, and
Claude Code holds one secret that is good only for the broker's listener on this
Mac, for this session. One thing is added: the broker also holds a refresh token
from Keycloak, in memory only, to get the next tokens with. Every part of the
lab is in [one table](the-whole-lab.md#who-holds-what).

```mermaid
flowchart LR
    P["Person<br/>at the terminal"] -->|"types"| C
    subgraph mac["This Mac"]
        C["Claude Code<br/>holds: the session secret<br/>no token, no key"]
        B["Broker<br/>holds: gateway tokens,<br/>the refresh token,<br/>the DPoP key"]
        F[("Throwaway folder<br/>first-run answers,<br/>the conversation's record")]
        C -->|"loopback, session secret"| B
        C --- F
        B -. "makes it, deletes it" .- F
    end
    B -->|"token + proof"| G["Model gateway"]
    B -->|"token + proof"| M["MCP gateway"]
    G --> L["Model"]
    M --> T["Tool server"]
    classDef person fill:#3f3f46,stroke:#a1a1aa,color:#fff
    classDef local fill:#1e3a8a,stroke:#60a5fa,color:#fff
    classDef remote fill:#14532d,stroke:#4ade80,color:#fff
    class P person
    class C,B,F local
    class G,M,L,T remote
```

Every message the person types is one request to the model. A turn in which the
model calls a tool is two requests to the model and one to the tool, each
checked by its gateway exactly as for a fixed prompt. The drawing shows one
tool server; the MCP gateway can stand in front of a second
([two tool servers](two-tool-servers.md)), and each further tool call adds one
request to the model and one to the tool.

## What the broker does differently

| | Fixed prompt | Interactive |
|---|---|---|
| What Claude Code is asked | One prompt the broker wrote | Whatever the person types |
| Claude Code's input and output | Print mode: no screen for a person; in MCP mode its output goes to the broker | The terminal the broker was started in |
| First-run questions | Never asked | Answered beforehand, in the throwaway folder |
| Permission mode | Not set | `default`, because "auto" adds local folder paths to every request |
| Conversation saved by Claude Code | No | Yes, in the throwaway folder, until the broker exits |
| Broker's log on a terminal | Written as it happens | Held until Claude Code has left the screen |
| Tokens | The first pair, five minutes at most | Renewed with two minutes left, for one hour at most |
| Wait after the token's end | One minute, for Claude Code to report a refusal | None |
| Built-in tools for the model, slash commands, hooks, the person's settings | Off | Off |
| Claude Code's own error output | With the broker's | On the screen |

## How a session is kept alive

A gateway token lasts five minutes at most. When two minutes are left the broker
gets the next pair, without the person and without Claude Code noticing.

```mermaid
sequenceDiagram
    participant C as Claude Code
    participant B as Broker
    participant K as Keycloak
    participant A as Authorization server
    participant G as Gateways

    Note over B: Two minutes left on the tokens
    B->>K: Refresh token, with a proof signed by the session key
    K->>K: Is the sign-in still alive, the person still enabled,<br/>the proof from the key the token is tied to?
    K-->>B: A fresh ID token and the next refresh token.<br/>The used one no longer works
    B->>A: ID token, client assertion, proof (model gateway)
    A->>A: This ID token: not used before for this target.<br/>This sign-in with this key: under an hour old
    A-->>B: A new model token: a five-minute pass<br/>for the model gateway, ending within the hour
    B->>A: The same ID token, for the MCP gateway (MCP mode)
    A-->>B: A new MCP token: the same kind of pass,<br/>for the MCP gateway
    B->>B: Check both new tokens as at the start,<br/>then swap them for the old pair in one step
    C->>B: The next request, with the session secret as before
    B->>G: The request, now with the new token for that gateway<br/>and a fresh proof from the same key
```

In plain words: a token is a pass that is good for five minutes at one gateway.
Before the passes run out, the broker shows Keycloak that the sign-in is still
good, gets a new pass for each gateway, and throws the old pair away. Claude Code
never sees a pass, old or new. It goes on using the same session secret, and the
broker attaches whichever pass is current.

What holds this together:

- **One key for the whole session.** The refresh token works only with a proof
  from the session's DPoP key, and every token the session gets is tied to that
  key. With `--secure-signer` it never leaves the Secure Enclave.
- **One hour.** Keycloak ends the sign-in after an hour, and the authorization
  server counts an hour of its own from the session key's first exchange and issues no token
  that lasts past it. The broker asks for nothing once its tokens reach the hour.
- **Keycloak decides at every renewal.** A person who was disabled, or whose
  sign-in was ended, gets no fresh ID token. The session then runs on the tokens
  it has, five minutes at most.
- **A refusal is final, silence is not.** After a refusal the broker does not ask
  again. When a service gives no answer it asks again every 15 seconds until the
  tokens end. A request that is under way when the tokens are replaced completes
  with the token it started with.
- **A session that has ended stays ended.** Tokens that arrive after the old ones
  expired, as when the computer slept, are not put in place.
- **The refresh token stays in the broker's memory.** It is in no file, log,
  environment or command line, and Claude Code never has it. A broker with a
  fixed prompt keeps none and sends no refresh.

Code: [`broker.py`](../../components/broker/broker.py), functions `keep_alive`
and `acquire` and the class `Renewal`; [`oidc.py`](../../components/oauth-lab/oidc.py),
`Keycloak.refresh`; [`exchange.py`](../../components/oauth-as/exchange.py),
`ReplayStore.reserve`.

## How a session ends

```mermaid
stateDiagram-v2
    [*] --> SignIn: broker started
    SignIn --> Typing: tokens checked,<br/>latest end printed
    SignIn --> [*]: sign-in or a check fails<br/>(exit 1)
    Typing --> Left: the person leaves<br/>(Ctrl-C twice)
    Typing --> Typing: two minutes left:<br/>tokens renewed
    Typing --> LastTokens: a renewal is refused,<br/>or no service answers
    LastTokens --> Typing: a service answers again<br/>and renews
    LastTokens --> Expired: the tokens it has expire,<br/>five minutes at most
    Typing --> Expired: the sign-in is one hour old,<br/>or the computer slept past the tokens' end
    Typing --> Stopped: the broker is stopped (exit 130),<br/>or its signing helper stops or fails (exit 1)
    Left --> CleanUp: Claude Code's exit code
    Expired --> CleanUp: the broker stops Claude Code<br/>(asks it to quit, ends it after 2 seconds),<br/>one line says why (exit 0)
    Stopped --> CleanUp: the broker stops Claude Code<br/>the same way; for a helper that failed,<br/>one line says so
    CleanUp --> [*]: terminal put back,<br/>held log lines written,<br/>folder deleted
```

Claude Code is a program the broker started, so the broker stops it: it sends
the signal that asks a program to quit (`SIGTERM`), waits up to two seconds, and
if Claude Code is still there ends it outright (`SIGKILL`). Claude Code is not
asked whether it agrees. What was on the screen stays, and Claude Code may add
its "Resume this session" line, which leads nowhere. Then the broker puts the
terminal back and prints its own line.

The one line names the reason: the hour, a refusal, a service that could not be
reached, or an expired token
([the lines](../../components/broker/README.md#with-a-person-typing)). A signing
helper that stopped is not an ending but a failure: the broker says so in a line
that starts `The broker stopped:`, and exits with 1. A request
that arrives after the tokens' end is refused by the broker with
`session_expired`, as before. The planned end has an event of its own in the
broker's log, `session_ended`. After it, a new session is a new sign-in.

## How a waiting request is counted

The broker takes one request at a time, and its log has no times and no line for
a request's arrival, so the log alone cannot say whether a request waited for
another. For a live run, a small script starts the unchanged broker with two
additions: every log line gets a time, and the broker's one lock writes a line
each time a request gets its turn, saying whether it found the lock taken and how
long it waited.

```mermaid
sequenceDiagram
    participant C as Claude Code
    participant B as Broker, with its one lock
    participant G as Gateway
    C->>B: request 1 arrives
    Note over B: lock free: turn_taken waited_ms=0 busy=no
    B->>G: request 1 is sent
    C->>B: request 2 arrives while 1 is under way
    Note over B: lock taken: request 2 waits
    G-->>B: reply 1
    B-->>C: reply 1 ends
    Note over B: turn_taken waited_ms=673 busy=yes
    B->>G: request 2 is sent
    G-->>B: reply 2
    B-->>C: reply 2
```

A line with `busy=yes` is one request that waited, and `waited_ms` is how long.
The line does not say which kind of request it was. The request's own lines come
after it, but the very next line can be the end of the request it waited for,
written at the same moment; read on to the first line with a new request ID. Nothing of the request is logged.

In two typed sessions with real models, 4 of 79 requests waited, 1.5 seconds at
most. Two were model requests that Claude Code sent while one of its own was
under way, and two were tool calls it started while the last pieces of the reply
that asked for them were still arriving
([record](../../workflow/releases/0.18.0/real-model-long-session/outcome.md),
[the script](../../workflow/releases/0.18.0/real-model-long-session/run_broker_counted.py)).

## What it does not do

- It does not turn the lab into a daily tool. The model cannot read files or
  run commands: Claude Code's built-in tools are off, and the model can only
  answer and call the lab's tools.
- It does not stop the person from doing two things by hand that Claude Code
  offers at its prompt and that no option turns off: a line starting with `!`
  runs a shell command on this Mac, and `@` followed by a path attaches a
  file. The command, its output and the file's content are then part of the
  conversation and go to the model. The person could do both in any terminal;
  what is new is that the result is sent through the gateway. The shell such a
  command runs in holds the session secret, and no token or key.
- It does not stop the person from switching Claude Code to "auto" permission
  mode. Requests are then refused by the Bedrock adapter until they switch
  back.
- It does not hide what Claude Code prints about itself: two warnings at the
  start and a "Resume this session" line at the end, which leads nowhere.
