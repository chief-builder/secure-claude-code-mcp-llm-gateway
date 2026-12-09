# An interactive session

With `--interactive` the broker gives Claude Code no prompt: a person types.
This page shows what is the same as a fixed prompt, what is different, and how a
session ends. It builds on [One request, end to end](request-walkthrough.md) and
[From Claude Code to a tool server](claude-code-to-tool-server.md). The command
is in the [broker's README](../../components/broker/README.md#with-a-person-typing).

## Who holds what

Nothing about the tokens changes. The person signs in once, the broker holds
the gateway tokens and the key, and Claude Code holds one secret that is good
only for the broker's listener on this Mac, for this session.

```mermaid
flowchart LR
    P["Person<br/>at the terminal"] -->|"types"| C
    subgraph mac["This Mac"]
        C["Claude Code<br/>holds: the session secret<br/>no token, no key"]
        B["Broker<br/>holds: gateway tokens,<br/>the DPoP key"]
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
| Wait after the token's end | One minute, for Claude Code to report a refusal | None |
| Built-in tools for the model, slash commands, hooks, the person's settings | Off | Off |
| Claude Code's own error output | With the broker's | On the screen |

## How a session ends

```mermaid
stateDiagram-v2
    [*] --> SignIn: broker started
    SignIn --> Typing: tokens checked,<br/>end time printed
    SignIn --> [*]: sign-in or a check fails<br/>(exit 1)
    Typing --> Left: the person leaves<br/>(Ctrl-C twice)
    Typing --> Expired: the token expires,<br/>five minutes at most
    Typing --> Stopped: the broker is stopped,<br/>or its signer fails
    Left --> CleanUp: Claude Code's exit code
    Expired --> CleanUp: Claude Code is stopped,<br/>one line says why (exit 0)
    Stopped --> CleanUp: Claude Code is stopped
    CleanUp --> [*]: terminal put back,<br/>held log lines written,<br/>folder deleted
```

A request that arrives after the token's end is refused by the broker with
`session_expired`, as before. The planned end has an event of its own in the
broker's log, `session_ended`. No token is refreshed: a new session is a new
sign-in.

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
