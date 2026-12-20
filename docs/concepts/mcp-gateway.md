# The MCP gateway, step by step

The MCP gateway stands between a caller and a tool server. This page shows what
happens to one tool call, and where each check sits. It builds on
[the shape of an MCP request](mcp-request.md) and
[tokens and modes](tokens-and-modes.md). Unfamiliar terms are in the
[glossary](../glossary.md).

## Who holds what

```mermaid
flowchart LR
    C["Caller<br/>holds: MCP token,<br/>DPoP private key"]
    G["MCP gateway<br/>holds: tool policy,<br/>a credential for each tool server"]
    T["Mock tool server<br/>holds: the lab's tools"]
    H["GitHub's tool server, if added<br/>holds: GitHub's tools"]
    A["Authorization server<br/>holds: token signing key"]
    C -->|"MCP token + fresh proof"| G
    G -->|"its own credential,<br/>a request it built itself"| T
    G -.->|"a GitHub token kept for that user,<br/>a request it built itself"| H
    G -.->|"fetches public keys"| A
```

The caller's token and proof stop at the gateway. No tool server sees them, and
the mock never learns who the lab's user is. GitHub's server, when it is added,
is sent a GitHub token kept for that user
([two tool servers behind one gateway](two-tool-servers.md) shows what changes).
The gateway never sees the caller's private key. In the lab the caller is the
broker, acting for Claude Code, or the lab's test client.
[From Claude Code to a tool server](claude-code-to-tool-server.md) shows the
broker's side, and [one table](the-whole-lab.md#who-holds-what) has every part of the lab.

## One allowed call

```mermaid
sequenceDiagram
    participant C as Caller
    participant G as MCP gateway
    participant T as Tool server
    C->>G: tools/call lab_echo, with token and proof
    Note over G: Token is for this gateway and bound to a key
    Note over G: Proof is signed by that key, for this address, with a fresh nonce
    Note over G: Headers agree with the body
    Note over G: Proof recorded, so it cannot be used again
    Note over G: Policy allows this user lab_echo
    G->>T: tools/call lab_echo, with the gateway's credential
    T-->>G: Result
    Note over G: Reply is one complete result
    G-->>C: Result
    Note over G: Audit line with user and tool name
```

## The checks, in order

Every request passes these in order and stops at the first that fails. Nothing is
sent to the tool server until all have passed.

```mermaid
flowchart TD
    R["Request arrives"] --> O{"Origin header?"}
    O -->|"yes"| X1["403"]
    O -->|"no"| K{"Exactly one<br/>DPoP credential?"}
    K -->|"no"| X2["400 or 401"]
    K -->|"yes"| T{"Valid MCP token?<br/>audience, signature,<br/>lifetime, key binding"}
    T -->|"no"| X3["401"]
    T -->|"yes"| P{"Valid proof?<br/>key, address, nonce"}
    P -->|"no"| X4["401, with a nonce<br/>if one is needed"]
    P -->|"yes"| S{"Lab client and<br/>mcp:invoke scope?"}
    S -->|"no"| X5["403"]
    S -->|"yes"| H{"Headers agree<br/>with the body?"}
    H -->|"no"| X6["400, 413 or 415"]
    H -->|"yes"| Y{"Proof unused?"}
    Y -->|"no"| X7["401"]
    Y -->|"yes"| M{"Which method?"}
    M -->|"server/discover"| D["Gateway answers itself"]
    M -->|"tools/list"| L["Fetch every page, then<br/>remove tools not allowed"]
    M -->|"tools/call"| A{"Tool allowed<br/>for this user?"}
    M -->|"anything else"| X8["404"]
    A -->|"no"| X9["Unknown tool"]
    A -->|"yes"| F["Forward the call"]
```

A model token fails at the token check, because its audience is the model gateway. A
proof made for the model gateway fails at the proof check, because a proof names the
address it was made for.

## Hiding a tool

The policy lists each user's tools. Two things follow from it, and the second is
the one that enforces it:

- `tools/list` shows only the user's tools. The list is marked private so that no
  cache hands one user's list to another.
- `tools/call` for any other tool is refused with the same "unknown tool" reply,
  byte for byte, whether the tool exists or not. The caller cannot tell a hidden
  tool from one that was never there, and the tool server is not contacted.

Leaving a tool out of the list would not be enough on its own. A caller who knew
the name could still ask for it.

## A tool list that comes in pages

A tool server with many tools may send its list a page at a time. Each page ends
with a marker, and the next request sends that marker back to get the next page.
If the gateway filtered each page and passed it on, a user would receive pages with
tools missing, or empty pages that still say "there is more". The shape of the
pages would show that tools are hidden, and roughly how many.

So the gateway fetches every page itself and replies once:

```mermaid
sequenceDiagram
    participant C as Caller
    participant G as MCP gateway
    participant T as Tool server
    C->>G: tools/list
    G->>T: tools/list
    T-->>G: lab_add, lab_echo, marker 1
    G->>T: tools/list, marker 1
    T-->>G: two more tools, marker 2
    G->>T: tools/list, marker 2
    T-->>G: one more tool, no marker
    Note over G: Join the pages, refuse a name that appears twice
    Note over G: Remove the tools this user is not allowed
    G-->>C: lab_echo, and no marker
```

A user with no tools gets the same empty list whether the tool server sent one
page or twenty. The gateway never hands out a marker, so a request that carries
one is refused. A tool server that sends more than 20 pages, or more than 1 MB in
all, or takes longer than 30 seconds for all of them, is refused whole: the caller
gets that server's complete list or none of it. With two tool servers, the
other one's tools are still listed.

What still shows is time. Three requests take longer than one, so a caller who
measures can guess that a list is long, though not what was removed from it.

## What the gateway does not pass on

| From the caller | Reaches the tool server? |
|---|---|
| The MCP token and the DPoP proof | No. The gateway sends its own credential |
| The tool name and arguments | Yes, for an allowed tool |
| The capabilities the caller declares, such as being able to prompt the user | No. The gateway sends an empty set, so a tool server cannot ask the user for input |
| Any other field of the request | No. The gateway builds a new request from named fields |
| The protocol revision | The gateway always sends 2026-07-28, in the header and the body, so the tool server applies this revision's rules |

And in the other direction, the gateway passes back only a complete result, with
the tool server's own name and any extra fields removed. A reply that asks for
input or hands back a task is refused, and so is a stream, unless it holds
exactly one event with one complete result.

## Why the gateway answers discovery itself

`server/discover` asks a server which kinds of feature it offers. The gateway
answers "tools only" under its own name, without asking the tool server. The tool
server would also claim prompts and resources, which the gateway refuses, and would
give its own name and version.

## What the gateway does not vouch for

The gateway checks the shape of what a tool server sends back, not its wording.
Tool descriptions, argument schemas and results, including error text, are relayed
as received and will be read by the model. A gateway like this controls who may
call which tool; it does not make an untrusted tool server safe to listen to.

Code: [`mcp_gateway.py`](../../components/gateway/mcp_gateway.py) and its
[tests](../../components/gateway/tests/test_mcp_gateway.py). How to run it:
[MCP gateway README](../../components/gateway/README-mcp.md).
