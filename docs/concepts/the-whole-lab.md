# The whole lab in one picture

Every other page shows one part. This one shows all of them at once: where each
part runs, which lines between them carry a secret, and who holds what. It is the
picture the other pages zoom in on.

## The parts and the three places they run

```mermaid
%%{init: {'flowchart': {'wrappingWidth': 260}}}%%
flowchart TD
    subgraph laptop["The laptop: what the person's own machine runs"]
        BW["Browser<br/>the person signs in here"]
        CC["Claude Code"]
        B["Credential broker"]
        SH["Signing helper<br/>Secure Enclave or TPM,<br/>only with --secure-signer"]
    end
    subgraph servers["The server side: one Mac, or one AWS host"]
        KC["Keycloak · 8080<br/>checks the password"]
        AS["Authorization server · 8081<br/>issues the two tokens"]
        LG["Model gateway · 8082"]
        MG["MCP gateway · 8083"]
        M["Mock model · 8765"]
        T["Mock tool server · 8767"]
    end
    subgraph outside["Outside the lab: reached over the internet"]
        BR["Amazon Bedrock<br/>a real model"]
        GH["GitHub's tool server"]
    end
    BW -.->|"1 sign-in"| KC
    KC -.->|"2 a code through the browser,<br/>redeemed for an ID token"| B
    B -.->|"3 ID token, signed client<br/>statement, proof"| AS
    AS -.->|"4 one token<br/>for each gateway"| B
    CC ==>|"model request,<br/>session secret"| B
    CC ==>|"tool call,<br/>session secret"| B
    B -->|"asks for each proof"| SH
    B ==>|"model token<br/>+ fresh proof"| LG
    B ==>|"MCP token<br/>+ fresh proof"| MG
    LG ==>|"mock backend"| M
    LG ==>|"Bedrock backend,<br/>AWS credentials"| BR
    MG ==>|"the mock's<br/>shared secret"| T
    MG ==>|"this user's<br/>GitHub token"| GH
    AS -.->|"public keys"| LG
    AS -.->|"public keys"| MG
    linkStyle 4,7,9,10 stroke:#2563eb,stroke-width:3px
    linkStyle 5,8,11,12 stroke:#d97706,stroke-width:3px
    classDef lap fill:#1e3a5f,stroke:#60a5fa,color:#fff
    classDef srv fill:#14532d,stroke:#4ade80,color:#fff
    classDef out fill:#3f3f46,stroke:#a1a1aa,color:#fff
    class BW,CC,B,SH lap
    class KC,AS,LG,MG,M,T srv
    class BR,GH out
```

Blue arrows follow a model request, orange arrows a tool call, and dotted arrows
the sign-in and the trust checks, in the order of their numbers. The numbers
after a name are the ports the services listen on by default.

The three boxes are the lab's trust boundaries:

- **The laptop** is where the person is. Claude Code runs here and is treated
  as the part that must hold nothing worth stealing.
- **The server side** issues and checks tokens. In the local lab it is the same
  Mac, which is easy to try and proves less; [on AWS](servers-on-aws.md) it is a
  host the laptop reaches only through SSH tunnels.
- **Outside the lab** are the two services the lab does not run. Each is
  optional: without them the mock model and the mock tool server answer. They
  are the only connections a component makes out of the lab.

Every listener in the first two boxes is on the loopback address of its own
machine. Nothing in the lab accepts a connection from another machine, except
the AWS host's SSH.

## Who holds what

One row for each part, in the order of the picture. "Never" is as much a part of
the design as "holds".

| Part | Holds | Never holds |
|---|---|---|
| Browser | The person's sign-in with Keycloak, as a cookie | Any token of the lab's gateways |
| Claude Code | The [session secret](../glossary.md#session-secret), good at this broker only | A gateway token, a key, an AWS credential |
| Credential broker | The model token and the MCP token, for five minutes each; the exchange client's key, a file; a refresh token from Keycloak, in memory, used only in a typed session; the DPoP key, unless a signing helper has it | A password, an AWS credential, a tool server's secret |
| Signing helper | The DPoP private key, in hardware that does not give it out | Any token |
| Keycloak | The users' passwords and its own signing key | The lab's gateway tokens |
| Authorization server | Its token signing key; the list of who may have which token; a record of sign-ins already exchanged | The DPoP private key, a password |
| Model gateway | A record of proofs already used; with the Bedrock backend, the AWS credentials | The DPoP private key, the user's ID token |
| MCP gateway | The tool policy; the mock tool server's shared secret; one GitHub token for each user, when GitHub's server is added; a record of proofs already used | The DPoP private key, an AWS credential |
| Mock tool server | The shared secret it expects from the MCP gateway | Who the user is |
| Bedrock, GitHub's server | Their own side of the two credentials above | Any token of the lab |

Three things follow from the table, and the rest of the documentation is mostly
their detail:

- **A token alone is not enough.** Each gateway token is tied to the DPoP key,
  and a request needs a fresh proof signed by it
  ([tokens and modes](tokens-and-modes.md)).
- **Each token works at one gateway.** The model token is refused by the MCP
  gateway and the other way round ([the MCP gateway](mcp-gateway.md)).
- **A secret for something downstream stays at its gateway.** The AWS
  credentials never leave the model gateway's side, and a tool server's secret
  never leaves the MCP gateway ([two tool servers](two-tool-servers.md)).

## Where to zoom in

| To see | Read |
|---|---|
| One model request, step by step | [One request, end to end](request-walkthrough.md) |
| One tool call, step by step | [From Claude Code to a tool server](claude-code-to-tool-server.md) |
| What a person typing adds | [An interactive session](interactive-session.md) |
| The server side on its own host | [What moves to AWS and what stays](servers-on-aws.md) |
| The laptop side on Windows | [The laptop side on Windows](windows-laptop.md) |
| What goes wrong, and what is logged | [When a request fails](when-a-request-fails.md) |
| What none of this protects against | [Known limitations](../limitations.md) |
