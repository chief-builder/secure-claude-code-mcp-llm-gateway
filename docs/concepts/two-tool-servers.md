# Two tool servers behind one gateway

The MCP gateway can stand in front of two tool servers at once: the lab's own mock,
and GitHub's, which someone else wrote and runs on the internet. Claude Code still
sees one address and one list of tools. This page shows who holds which secret,
how the one list is made, where a call goes, and what leaves the lab. It builds on
[the MCP gateway, step by step](mcp-gateway.md). Unfamiliar terms are in the
[glossary](../glossary.md). To run it, see
[Add GitHub's tool server](../../components/gateway/README-mcp.md#add-githubs-tool-server).

## Who holds what

```mermaid
flowchart LR
    C["Claude Code<br/>holds: a session secret<br/>for the broker only"]
    B["Broker<br/>holds: MCP token,<br/>DPoP private key"]
    G["MCP gateway<br/>holds: tool policy,<br/>the mock's shared secret,<br/>one GitHub token per user"]
    M["Mock tool server<br/>on this Mac"]
    H["GitHub's tool server<br/>on the internet"]
    C -->|"tool call"| B
    B -->|"MCP token + fresh proof"| G
    G -->|"the mock's secret"| M
    G -->|"this user's GitHub token,<br/>over HTTPS"| H
```

Every secret for a tool server stays at the gateway. The laptop side, Claude Code
and the broker, holds none of them, and the lab's token is the same whether a user
has GitHub's tools or not. Every part of the lab is in
[one table](the-whole-lab.md#who-holds-what).

The GitHub tokens are the only real secrets a lab on one Mac holds. Each is a fine-grained token
that reads public repositories and nothing else, and each lab user has one of
their own.

## The policy names an owner for every tool

```mermaid
flowchart TD
    P["Tool policy file"] --> S["servers:<br/>mock owns lab_echo, lab_add<br/>github owns get_file_contents,<br/>search_repositories, list_commits"]
    P --> U["tools:<br/>first user: lab_echo, get_file_contents<br/>second user: all five"]
    S --> Q{"At start: a server the<br/>gateway does not know?<br/>A tool with two owners?<br/>A user's tool with no owner?<br/>A GitHub user with no token?"}
    U --> Q
    Q -->|"yes"| X["The gateway does not start"]
    Q -->|"no"| R["Running"]
```

The gateway knows two servers by name, `mock` and `github`, and their addresses are
written in its code. A policy file can share tools out between the two. It cannot
add a third server or point a token at another address.

## One list from two servers

```mermaid
sequenceDiagram
    participant B as Broker
    participant G as MCP gateway
    participant M as Mock
    participant H as GitHub
    B->>G: tools/list, with token and proof
    Note over G: The same checks as for any request
    par asked at the same time
        G->>M: tools/list, the mock's secret
        M-->>G: lab_echo, lab_add
    and
        G->>H: tools/list, this user's GitHub token
        H-->>G: 29 tools, as a stream of one event
    end
    Note over G: From each server, keep only tools the policy<br/>gives to that server and to this user
    G-->>B: lab_echo, get_file_contents
```

A tool counts only when it comes from its owner. If GitHub's server offered a tool
called `lab_echo`, or the mock one called `get_file_contents`, it would be dropped.
So would the 26 GitHub tools the policy does not name, one of which tells who owns
the token.

A server that owns none of the caller's tools is not asked at all. A user with no
GitHub tool causes no request to GitHub.

## When one server fails

```mermaid
flowchart TD
    L["tools/list for a user<br/>with tools on both servers"] --> A{"Which servers gave<br/>a usable list?"}
    A -->|"both"| B["One list with both"]
    A -->|"only the mock"| C["The mock's tools.<br/>Log: tool_server_failed server=github"]
    A -->|"only GitHub"| D["GitHub's tools.<br/>Log: tool_server_failed server=mock"]
    A -->|"neither"| E["The request fails, 502 or 504"]
```

"Fails" covers no connection, an answer that takes too long, a status other than
200, and a reply that does not pass the gateway's checks. It also covers a list
too long to join: the whole list has one size limit, the mock's tools are counted
first, and a server whose tools no longer fit is left out. A token that GitHub
refuses is one of these. The caller is never told their own credential is wrong,
because it is not: the lab token was fine, and the gateway's GitHub token was not.

Each user has their own GitHub token, so one user's refused token costs that user
GitHub's tools and nobody else.

## One call

```mermaid
sequenceDiagram
    participant B as Broker
    participant G as MCP gateway
    participant H as GitHub
    B->>G: tools/call get_file_contents, with token and proof
    Note over G: Policy: this user may use get_file_contents
    Note over G: Policy: GitHub owns get_file_contents
    G->>H: tools/call, this user's GitHub token,<br/>the tool's name and arguments<br/>(owner and repo also as headers), nothing else
    H-->>G: a stream of one event
    Note over G: Exactly one event, holding one complete result
    G-->>B: the result, as plain JSON
    Note over G: Audit line with user and tool name
```

The per-tool rule comes first, as before: a tool the user may not use, and a tool
that does not exist, get the same refusal and nothing is sent anywhere.

## Reading GitHub's reply

GitHub's server answers only as an event stream, a form made for answers that
arrive in pieces over time. The gateway does not want pieces: a progress message
or a request for the user's input must never get through. So it reads one narrow
use of the form and refuses the rest.

```mermaid
flowchart TD
    R["Reply, within 1 MB and 30 seconds"] --> T{"Content type?"}
    T -->|"application/json"| J["The body is the answer"]
    T -->|"text/event-stream"| E{"Exactly one event,<br/>ended by a blank line,<br/>then the end of the stream?"}
    T -->|"anything else"| X["Refused"]
    E -->|"no: none, two, a comment,<br/>an unknown field, never ended"| X
    E -->|"yes"| D["The event's data is the answer"]
    J --> C{"One complete result?"}
    D --> C
    C -->|"no: an error, a progress message,<br/>a request for input"| X
    C -->|"yes"| OK["Accepted"]
```

Either server may answer in either form. The checks on the answer are the same.

## What leaves the lab

| Sent to GitHub | Not sent |
|---|---|
| The user's GitHub token | The lab's token, the DPoP proof, the mock's secret |
| The name of the tool | The lab user's name or identity |
| The tool's arguments, which a model wrote and which can hold words from the prompt. GitHub's tools ask for two of them, `owner` and `repo`, a second time as request headers, and refuse a call without | The prompt itself, the request ID, anything else of the caller's request |

GitHub sees which of the owner's tokens was used. It learns which lab user that is
only as far as the names the owner gave the tokens say.

What comes back is text that anyone on GitHub may have written, and it goes to the
model as it is. This is for a local lab with synthetic prompts.
