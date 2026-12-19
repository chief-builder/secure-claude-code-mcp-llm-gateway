# The shape of an MCP request

The Model Context Protocol (MCP) is how Claude Code asks a server which tools it
has and asks it to run one. This page shows what such a request looks like in the
revision this lab uses, 2026-07-28. Unfamiliar terms are in the
[glossary](../glossary.md).

## No sessions: every request stands alone

Earlier revisions of MCP opened with a handshake and kept a session. This one does
neither. Each request is its own HTTP `POST` and carries everything needed to answer
it, including which revision of the protocol it speaks.

```mermaid
sequenceDiagram
    participant C as Claude Code
    participant S as MCP server
    C->>S: POST server/discover
    S-->>C: Which revisions I speak, and that I offer tools
    C->>S: POST tools/list
    S-->>C: The tools, with how long the list may be cached and by whom
    Note over C: Later, when the model decides to use a tool
    C->>S: POST tools/call lab_add with a=2, b=40
    S-->>C: Result, text 42
```

This is what the installed Claude Code actually sends when it is pointed at the
lab's mock server: `server/discover`, then `tools/list`.

## The same facts, twice

An MCP request is a JSON-RPC message, and JSON-RPC has always put the method in
the body. That has not changed. What this revision does is require a copy of some
of the body's fields in HTTP headers. Here is a complete tool call, headers first,
then the body:

```http
POST /mcp HTTP/1.1
Content-Type: application/json
Accept: application/json, text/event-stream
MCP-Protocol-Version: 2026-07-28
Mcp-Method: tools/call
Mcp-Name: lab_echo

{"jsonrpc": "2.0", "id": 2, "method": "tools/call",
 "params": {"name": "lab_echo", "arguments": {"text": "hi"},
            "_meta": {"io.modelcontextprotocol/protocolVersion": "2026-07-28",
                      "io.modelcontextprotocol/clientCapabilities": {}}}}
```

| Fact | In the body | Copied into the header | Since |
|---|---|---|---|
| Which revision of MCP this is | `params._meta` → `io.modelcontextprotocol/protocolVersion` | `MCP-Protocol-Version` | The header exists since revision 2025-06-18. Carrying the revision in the body of every request, and requiring the two to match, is new in 2026-07-28 |
| The method | `method` | `Mcp-Method` | New in 2026-07-28 |
| The thing being asked for by name | `params.name` for a tool call or a prompt, `params.uri` for a resource | `Mcp-Name` | New in 2026-07-28 |

- **The body is the request.** The server acts on the body. Before revision
  2026-07-28 the method and the name appeared nowhere else.
- **The headers are a mirror.** In the specification's words, the transport
  "mirrors selected JSON-RPC body fields into HTTP headers so that intermediaries
  (load balancers, gateways, observability tooling) can route and inspect requests
  without parsing the body."
- **Both are required now.** A client must send the headers, and they must say
  what the body says.
- **Arguments are copied only when a tool asks for it.** A tool can mark one of
  its arguments, in its schema, to be copied into a header named `Mcp-Param-`
  followed by the argument's name, and a client must then do so. The mock's two
  tools mark none. GitHub's tools mark `owner` and `repo`, and the MCP gateway
  writes those two headers itself on a call it sends to GitHub's server
  ([two tool servers](two-tool-servers.md)). The lab's broker and gateway pass no
  `Mcp-Param` header on from their caller, so a tool that relied on any other
  one would not work through them.

The installed Claude Code does this: pointed at a test server, it sent
`Mcp-Method: server/discover` and then `Mcp-Method: tools/list`, each with the
revision header, alongside the JSON-RPC body.

```mermaid
flowchart LR
    subgraph REQ["One tools/call request"]
        direction TB
        H["HTTP headers<br/>MCP-Protocol-Version: 2026-07-28<br/>Mcp-Method: tools/call<br/>Mcp-Name: lab_add"]
        B["JSON body<br/>protocolVersion: 2026-07-28<br/>method: tools/call<br/>name: lab_add, arguments: a=2, b=40"]
    end
    H -->|"read by"| G["A gateway deciding<br/>whether to allow it"]
    B -->|"read by"| S["The server that<br/>runs the tool"]
    S -.->|"must refuse the request<br/>if the two disagree"| H
```

The headers exist so that something in the middle, such as a gateway, can see which
tool is being called without having to understand the whole body. That creates a
risk: if the headers said one tool and the body another, a gateway could approve one
call while the server ran a different one. So the protocol requires the server to
check that the two agree, and to refuse the request if they do not.

In this lab three things handle the request, and they treat the two copies
differently:

| Who | Reads the headers? | Reads the body? | Compares them? |
|---|---|---|---|
| The broker, which only relays | No. It passes the three headers on | No. It passes the body on unopened | No. It decides who is calling, not what they ask for |
| The MCP gateway, which decides | Yes | Yes | Yes, and refuses a mismatch before looking at the tool's name |
| The tool server | Yes | Yes | Yes, when the header names this revision |

The broker leaving MCP alone is deliberate. If two components each parsed and
judged a request, they would have to agree on every edge case, and a difference
between them is the kind of gap an attacker looks for. So one component, the
gateway, makes the decision, and it is the one that compares the copies.

That protection exists only in this revision. A request that names an older
revision in its header, or none, is not checked this way. The protocol therefore
advises a gateway that decides from the headers to refuse any request whose
`MCP-Protocol-Version` header is missing or older.

## What comes back

| Situation | Answer |
|---|---|
| The tool ran | A result containing the tool's output |
| The tool was given bad arguments | A normal result, flagged as an error, so the model can read it and try again |
| The headers and body disagree, in a request whose header names this revision | Refused, HTTP 400 |
| The revision is not one the server speaks | Refused, HTTP 400, naming the revisions it does speak |
| The method does not exist | Refused, HTTP 404 |

A list of tools also says how long it may be cached and whether a shared cache may
hand it to other users. That matters: a gateway that shows each user only the
tools they are allowed must mark its list as private.

## What a gateway cannot leave to the lab's mock

The mock is built with the official MCP software kit. Its tests record the
following, and the MCP gateway is strict about each ([how](mcp-gateway.md)).

One departure from the protocol's text:

- A call to a tool that does not exist comes back as a result flagged as an error,
  not as the protocol's "unknown tool" error.

Three things the protocol permits, because the kit also serves clients built for
older revisions:

- It picks the rules from the `MCP-Protocol-Version` header alone. Without
  `2026-07-28` there, it does not compare headers with body: headers naming
  `lab_echo` over a body that calls `lab_add` run `lab_add`. So the gateway must
  require that header from its caller and send it on what it forwards.
- Under the older rules a `GET` opens a long-lived stream.
- The server says it offers prompts and resources as well as tools.

Code: [`mock-mcp/mock_mcp.py`](../../components/mock-mcp/mock_mcp.py) and its
[tests](../../components/mock-mcp/tests/test_mock_mcp.py).
