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
from Keycloak, in memory only, to get the next tokens with.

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
    B -->|"token + proof"| G["LLM gateway"]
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
checked by its gateway exactly as for a fixed prompt.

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
    A->>A: This ID token: not used before for this target.<br/>This sign-in: under an hour old, same key as at first
    A-->>B: Model token, ending within the hour
    B->>A: The same ID token, for the MCP gateway (MCP mode)
    A-->>B: MCP token
    B->>B: Check both tokens as at the start,<br/>then put both in place in one step
    C->>B: The next request, with the session secret as before
    B->>G: The new token, with a fresh proof from the same key
```

What holds this together:

- **One key for the whole session.** The refresh token works only with a proof
  from the session's DPoP key, and the authorization server accepts a sign-in's
  later ID tokens only with proofs from the key the first came with. With
  `--secure-signer` that key never leaves the Secure Enclave.
- **One hour.** Keycloak ends the sign-in after an hour, and the authorization
  server counts an hour of its own from the first exchange and issues no token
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
    Typing --> Expired: the signer fails<br/>during a renewal
    Typing --> Stopped: the broker is stopped,<br/>or its signer fails on a request
    Left --> CleanUp: Claude Code's exit code
    Expired --> CleanUp: Claude Code is stopped,<br/>one line says why (exit 0)
    Stopped --> CleanUp: Claude Code is stopped
    CleanUp --> [*]: terminal put back,<br/>held log lines written,<br/>folder deleted
```

The one line names the reason: the hour, a refusal, a service that could not be
reached, the signing helper, or an expired token
([the lines](../../components/broker/README.md#with-a-person-typing)). A request
that arrives after the tokens' end is refused by the broker with
`session_expired`, as before. The planned end has an event of its own in the
broker's log, `session_ended`. After it, a new session is a new sign-in.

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
