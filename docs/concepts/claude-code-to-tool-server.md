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

Each credential works on one hop only:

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
    Note over B: Prints the tools Claude Code listed, then the model's reply
```

The broker asks for the two tokens one after the other, straight after sign-in.
The authorization server accepts a sign-in once per target, so a stolen sign-in
token cannot be turned into a second MCP token.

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

## What is not here yet

- **Claude Code lists tools but does not call one.** Calling needs a model that
  asks for a tool, and the lab's mock model always replies with the same text. The
  lab's test client does call `lab_echo` through the gateway.
- **The tool server's descriptions travel to the model.** When Claude Code has
  tools it describes them in every model request, so text written by the tool
  server passes through the LLM gateway to the model. Neither gateway inspects it.
- **Software key only.** The Secure Enclave signer signs only for a fixed list of
  addresses, which does not yet include the MCP gateway.
- **Five minutes.** The session ends when the first of the two tokens expires.

Code: [`broker.py`](../../components/broker/broker.py), functions `forward_mcp`,
`write_mcp_config` and `check_local_request`. How to run it:
[MCP gateway README](../../components/gateway/README-mcp.md).
