# From Claude Code to a tool server

This page follows the whole MCP path in the lab: how Claude Code, started by the
broker, comes to see the tools one user is allowed and no others. It builds on
[the shape of an MCP request](mcp-request.md) and
[the MCP gateway, step by step](mcp-gateway.md). Unfamiliar terms are in the
[glossary](../glossary.md).

## The path, and what each part holds

```mermaid
flowchart LR
    C["Claude Code<br/>holds: session secret"]
    B["Broker<br/>holds: MCP token,<br/>model token, DPoP key"]
    G["MCP gateway<br/>holds: tool policy,<br/>tool server credential"]
    T["Tool server<br/>holds: the tools"]
    C -->|"plain MCP on loopback,<br/>session secret"| B
    B -->|"MCP token + fresh proof"| G
    G -->|"its own credential"| T
```

Each credential works on one hop only ([every part of the lab, in one table](the-whole-lab.md#who-holds-what);
[every attacker and what stops them](../threat-model.md)):

| Credential | Held by | Accepted by | What a thief could do with it |
|---|---|---|---|
| Session secret | Claude Code | This broker, on loopback, until the session ends | Nothing from another machine, and nothing after the session |
| MCP token and DPoP key | The broker | The MCP gateway | The token is useless without the key, which never leaves the broker |
| Tool server credential | The MCP gateway | The tool server | Never reaches the laptop at all |

Claude Code is an ordinary MCP client here. It cannot hold a DPoP key, so on its
own it could only use a bearer token, which anyone who copied it could use. The
broker closes that gap: Claude Code speaks plain MCP to the broker, a few
centimetres away inside the same Mac, and the broker speaks to the gateway with a
token bound to a key.

## One sign-in, start to finish

```mermaid
sequenceDiagram
    participant U as You
    participant B as Broker
    participant A as Authorization server
    participant C as Claude Code
    participant G as MCP gateway
    participant T as Tool server
    U->>B: Start the broker in MCP mode, sign in once
    B->>A: Exchange the sign-in for a model token
    B->>A: Exchange the same sign-in for an MCP token
    Note over B: Both tokens are bound to one DPoP key
    Note over B: Verify both tokens, check both gateways are up
    B->>C: Start Claude Code with a private configuration file
    C->>B: server/discover, with the session secret
    B->>G: The same request, with the MCP token and a proof
    G-->>B: Tools only
    B-->>C: Tools only
    C->>B: tools/list
    B->>G: tools/list, with the MCP token and a fresh proof
    G->>T: tools/list, with the gateway's credential
    T-->>G: lab_echo and lab_add
    Note over G: The policy allows this user lab_echo
    G-->>B: lab_echo
    B-->>C: lab_echo
    Note over B: Prints the tools Claude Code listed. The tool call that follows is in the next section
```

The broker asks for the two tokens one after the other, straight after sign-in.
The authorization server accepts each ID token once per target, so a stolen ID
token cannot be turned into a second MCP token.

## How a tool call works

A model cannot call a tool. It can only ask for one, in its reply. Claude Code
makes the call and sends the result back in a second model request. So one tool
call is three trips: a model request, a tool request, and another model request.

```mermaid
sequenceDiagram
    participant U as You
    participant C as Claude Code
    participant M as Model
    participant T as Tool server
    U->>C: Prompt
    Note over C: Already knows the tools: it listed them at startup
    C->>M: Model request 1: the prompt, and a description of each tool
    M-->>C: "Call lab_echo with text = MOCK_TOOL_CALL" (stop reason: tool_use)
    Note over C: Is this call allowed without asking? If not, it stops here
    C->>T: tools/call lab_echo
    T-->>C: The result
    C->>M: Model request 2: the prompt, the model's ask, and the result
    M-->>C: A reply in words (stop reason: end_turn)
    C-->>U: The reply
```

Four things in this picture are worth holding on to:

- **The model only sees text.** It learns which tools exist from the descriptions
  Claude Code puts in each model request, and it sees a result only because Claude
  Code sends it in the next one. The model and the tool server never talk.
- **The model keeps no memory.** Request 2 repeats the whole conversation: the
  prompt, what the model asked for, and what came back. That is how the model
  knows the call is done and does not ask again.
- **The stop reason drives the loop.** `tool_use` means "I am waiting for a
  result", and Claude Code goes round again. `end_turn` means the reply is
  complete.
- **Claude Code decides whether a call may happen.** Normally it asks you. The
  broker starts it with nobody to ask, so it starts it with one rule: the tools of
  the server named `lab` may be called. Without the rule Claude Code refuses the
  call itself.

In the lab every arrow that leaves Claude Code goes to the broker, and the two
kinds of trip take two different roads, each with its own token:

```mermaid
flowchart LR
    C["Claude Code"]
    B["Broker"]
    LG["Model gateway"]
    M["Mock model"]
    MG["MCP gateway"]
    T["Tool server"]
    C -->|"1 and 3: model requests"| B
    C -->|"2: tools/call"| B
    B -->|"model token + proof"| LG --> M
    B -->|"MCP token + proof"| MG --> T
```

The model token is not accepted by the MCP gateway, and the MCP token is not
accepted by the model gateway. The MCP gateway checks the call against the user's
tool rules and writes one `tool_called` line with the user and the tool.

The lab's mock model plays the model's part with a fixed script. Offered
`lab_echo` and shown no result yet, it asks for `lab_echo`. Shown a result, it
replies with `MOCK_TOOL_OK — lab_echo returned: ` and the result, or with
`MOCK_TOOL_FAILED` if the call was refused. If it is also offered
`get_file_contents`, a tool of GitHub's server
([two tool servers](two-tool-servers.md)), it asks for that one before it
replies, and its reply has a second line,
`MOCK_TOOL_OK — get_file_contents returned: ` and that result. In that case the broker also prints
`A tool call failed or was refused` and exits with code 1: Claude Code counts the
turn as a success, so the broker keeps its own note of how each tool call it
relayed ended. Offered no
`lab_echo`, as for a user whose rules hide it, it replies `MOCK_OK` and nothing is
called.

## What Claude Code is told

The broker writes one small file into the session's private temporary folder and
points Claude Code at it:

```json
{"mcpServers": {"lab": {
  "type": "http",
  "url": "http://127.0.0.1:52814/mcp",
  "headers": {"Authorization": "Bearer <session secret>"}
}}}
```

- `lab` is the server's name, which is why Claude Code shows the tool as
  `mcp__lab__lab_echo`.
- The address is the broker's own, on a port chosen for the session. Claude Code
  never learns that a gateway exists.
- The session secret is the same random value the broker already gives Claude Code
  for model calls.
- No token, no key and no gateway address is in the file. It is readable only by
  you and is deleted with its folder when the session ends.

It is a file and not a command-line option because any process on a Mac can read
another process's command line.

## What the broker does with a request, and what it leaves alone

The broker decides one thing: whether the request comes from the Claude Code it
started. It checks the session secret, the `Host` header, that there is no
`Origin` or forwarding header, the size of the body, and that the session is still
alive. These are the same checks, in the same function, that every model call
passes.

It does not read the MCP request. It passes on the body unopened and the three
standard headers that mirror it (and no others), adds the MCP token and a fresh proof, and returns the
gateway's status and body. Whether the headers agree with the body, which method
is allowed and which tool this user may call are all decided by the gateway.
[The shape of an MCP request](mcp-request.md#the-same-facts-twice) explains why
one component makes that decision and not two.

Two things do not pass back through the broker:

- The gateway's challenges. They describe a DPoP credential, which Claude Code
  does not hold and could do nothing about.
- A refusal of the broker's own token. Claude Code is told the upstream failed
  (502), not that it should sign in.

## With the hardware key

[The signing helper](signing-helper.md) has the whole of this, for a Mac and for Windows.

With `--secure-signer` the broker holds no DPoP private key. A helper process asks the
Secure Enclave to sign each proof, and it signs only for four addresses written
into the program. A request for any other address ends the helper, and the
session with it.

```mermaid
flowchart LR
    B["Broker<br/>holds both tokens,<br/>no DPoP private key"]
    subgraph H["Signer helper"]
        L["Address list<br/>exact match only"]
        K["Secure Enclave key<br/>one per session,<br/>cannot be exported"]
        L --> K
    end
    B -- "address, nonce,<br/>token if the address takes one" --> L
    K -- "signed proof" --> B
    B -- "proof, no token hash" --> AS["Authorization server<br/>127.0.0.1:8081/token"]
    B -- "model token + proof<br/>with its hash" --> G["Model gateway<br/>127.0.0.1:8082/v1/messages"]
    B -- "MCP token + proof<br/>with its hash" --> M["MCP gateway<br/>127.0.0.1:8083/mcp"]
```

Both tokens are bound to the one hardware key. The helper cannot read a token or
tell the two apart; it hashes what it is given. Each gateway checks that the
token is for its own address and bound to the key that signed the proof. Code:
[`SecureSigner.swift`](../../components/broker/native/SecureSigner.swift), the
`endpoints` table and the function `reply`.

## What is not here yet

- **The tool server's descriptions travel to the model.** When Claude Code has
  tools it describes them in every model request, so text written by the tool
  server passes through the model gateway to the model. Neither gateway inspects it.
- **Five minutes for a fixed prompt.** The session ends when the first of the two
  tokens expires. An interactive session renews both together, for up to an hour
  ([how](interactive-session.md#how-a-session-is-kept-alive)).

Code: [`broker.py`](../../components/broker/broker.py), functions `forward_mcp`,
`write_mcp_config` and `check_local_request`. How to run it:
[MCP gateway README](../../components/gateway/README-mcp.md).
