# Two users, one set of services

The lab has two synthetic users. This page shows what tells them apart on the way
from sign-in to a tool call, and where each difference is written down. It builds
on [One request, end to end](request-walkthrough.md) and
[From Claude Code to a tool server](claude-code-to-tool-server.md).

| | `synthetic-employee` | `synthetic-analyst` |
|---|---|---|
| Password | `synthetic-local-only` | `synthetic-local-only` |
| Identity the gateways see | `synthetic-gateway-subject-01` | `synthetic-gateway-subject-02` |
| Tools at the MCP gateway | `lab_echo` | `lab_echo` and `lab_add` |

The tools are those of the lab's own policy file, with the mock tool server
alone. With GitHub's server added, each user also has the GitHub tools that
policy lists for them ([two tool servers](two-tool-servers.md)). That is the
local lab only: the host on AWS is set up with the mock tool server alone.

Both are made up, and their password is in the repository. Never add a real person.

```mermaid
flowchart LR
    E["synthetic-employee<br/>with a broker"] --> K
    A["synthetic-analyst<br/>with a broker"] --> K
    K["Keycloak<br/>signs each user in and puts<br/>the user's own ID in the ID token"] --> AS
    AS["Authorization server<br/>exchange policy:<br/>ID → gateway identity"]
    AS -->|"token for subject-01"| G1["Gateways, for the employee"]
    AS -->|"token for subject-02"| G2["Gateways, for the analyst"]
    G1 --> T1["MCP gateway's tool policy:<br/>lab_echo"]
    G2 --> T2["MCP gateway's tool policy:<br/>lab_echo, lab_add"]
    classDef one fill:#1e3a8a,stroke:#60a5fa,color:#fff
    classDef two fill:#14532d,stroke:#4ade80,color:#fff
    classDef shared fill:#3f3f46,stroke:#a1a1aa,color:#fff
    class E,G1,T1 one
    class A,G2,T2 two
    class K,AS shared
```

The services are the same ones for both users. Three files decide who is who:

1. **The realm** ([`realm.json`](../../components/oauth-lab/realm.json)) lists the
   two users, each with a fixed ID. Keycloak puts that ID in the ID token of
   whoever signed in.
2. **The exchange policy**, written when the lab is created, maps each ID to the
   identity the gateways see. The authorization server issues a token only for an
   ID on that list, and always under that ID's own mapped identity. It refuses a
   policy that maps two users to one identity.
3. **The tool policy**, written when the MCP part of the lab is created, lists
   each mapped identity's tools. The MCP gateway shows a user only their own
   tools and refuses a call to any other, in the same words as for a tool that
   does not exist.

Nothing on the way trusts what the caller says about who they are. The identity
comes from Keycloak's signed ID token, then from the authorization server's signed
access token, and that token works only with the key of the broker it was issued
to.

## Seeing the difference

Run the broker as the [MCP gateway's README](../../components/gateway/README-mcp.md#run-it)
describes and sign in as one user, then as the other. The line the broker prints
before the result differs:

```text
MCP tools: mcp__lab__lab_echo
```

for `synthetic-employee`, and for `synthetic-analyst`:

```text
MCP tools: mcp__lab__lab_add, mcp__lab__lab_echo
```

Both runs end in `MOCK_TOOL_OK`, because the mock model asks for `lab_echo`. In
the MCP gateway's terminal, each audit line written after the token was accepted names the user it served, as
`subject=synthetic-gateway-subject-01` or `-02`. The model gateway's log names
nobody: it carries event names and request IDs only.

## Being the second user on one Mac

Keycloak remembers in the browser who signed in. A second sign-in from the same
browser is answered at once, as the first user, without a form. To be the other
user, sign out first: open
`https://127.0.0.1:8080/realms/claude-security-lab/protocol/openid-connect/logout`
and confirm. The next sign-in shows the form again. On two Macs this does not
arise.

The lab's two test clients, `lab_invoke.py --mcp` and `lab_exchange.py probe`
as its README runs it, expect `synthetic-employee` and fail when the browser is signed in as
the other user. Sign out before running them.

Only one sign-in can be waiting at a time on one Mac, because every broker
listens for Keycloak's answer on the same local port. Start the second broker
after the first has signed in.

## Limits

- The two users are fixed in files. There are no roles or groups, and no way to
  add a user while the services run: the policies are read at startup.
- A lab folder created before the second user existed does not know them. The
  second user can sign in there, and the authorization server then refuses to
  issue a token. Create a new lab.
- Both brokers on one Mac use the same client key. On the AWS host a second Mac
  brings a client key of its own
  ([a second Mac](servers-on-aws.md#a-second-mac)); a key belongs to a Mac, not to
  a user.
