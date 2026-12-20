# The lab's addresses

Six services have an address: Keycloak, the authorization server, the two gateways
and the two mocks. Every program in the lab must agree on them, because an address
is not only where to connect. It is also a value inside tokens and proofs that
another program compares.

By default the six are the loopback addresses the
[quickstart](../quickstart.md) uses. To change them, write them in one file and
start every program with `--addresses FILE`;
[Run the lab on other addresses](../other-addresses.md) has the commands.

## One file, read once

```mermaid
flowchart TD
    F["addresses.json<br/>six entries"]
    F -->|"--addresses"| AS["Authorization server"]
    F -->|"--addresses"| G["Model gateway"]
    F -->|"--addresses"| M["MCP gateway"]
    F -->|"--addresses"| T["Mock tool server"]
    F -->|"--addresses"| B["Broker and test clients"]
    F -->|"build_signer.py --addresses"| H["Signing helper<br/>four addresses compiled in"]
    B -->|"asks at start: which addresses?"| H
    K["Keycloak<br/>LAB_KEYCLOAK_HOST, LAB_KEYCLOAK_PORT"]
    MM["Mock model<br/>--port"]
    F -.->|"by hand"| K
    F -.->|"by hand"| MM
    classDef file fill:#78350f,stroke:#fbbf24,color:#fff
    classDef python fill:#1e3a8a,stroke:#60a5fa,color:#fff
    classDef other fill:#3f3f46,stroke:#a1a1aa,color:#fff
    class F file
    class AS,G,M,T,B python
    class H,K,MM other
```

A program reads the file once, as it starts, and refuses to start if anything in it
is wrong. The message names the entry. It never reads the file again, so an address
cannot change during a run. Without the option a program has the quickstart's six
addresses.

Three things do not read the file. Keycloak and the mock model are not this
project's programs, so their address is given in their own way. The signing
helper, on a Mac or on Windows, reads no addresses file: its addresses are compiled in, and the broker asks
it which they are before the sign-in. A helper built for other addresses ends the
run with a line that says how to build it again.

## The file

```json
{
  "keycloak": "https://localhost:9080/realms/claude-security-lab",
  "authorization_server": "https://localhost:9081",
  "gateway": "https://localhost:9082",
  "mcp_gateway": "https://localhost:9083",
  "mock_model": "http://127.0.0.1:9765",
  "mock_tools": "http://127.0.0.1:9767"
}
```

All six entries are required, and each is written one way only: scheme, host and
port, no path and no trailing slash. Keycloak's entry is the exception: it ends with
the realm path shown. The host is a DNS name or an IPv4 address. No two entries
share a port, and none uses 8766, the sign-in callback's: every listener is on
this machine.

The four services use `https`. The two mocks use `http` and must be on
`127.0.0.1`: the gateways send them a fixed credential in plain HTTP, which is
only acceptable when it never leaves the machine.

## What is compared with an address

| Value | Who checks it | Must equal |
|---|---|---|
| Issuer of the ID token, and of Keycloak's metadata | broker, authorization server | `keycloak` |
| Issuer in the exchange policy | authorization server | `keycloak` |
| Audience of the exchange client's assertion | authorization server | `authorization_server` |
| Issuer of a gateway token, and of the authorization server's metadata | both gateways, broker | `authorization_server` |
| `resource` in a request for an MCP token | authorization server | `mcp_gateway` + `/mcp` |
| Audience of an MCP token | MCP gateway | `mcp_gateway` + `/mcp` |
| Address in a DPoP proof (`htu`) | authorization server, both gateways | the checker's own address and path |
| Addresses the helper signs for | broker, at start | the four addresses it sends proofs to |

So two labs with different files do not accept each other's tokens: a token from
one names an issuer or an audience the other does not have. The tests run every
suite a second time with another file, and try each of these values from the
other set.

## What does not change

- **Where a program listens.** Every listener binds to `127.0.0.1`, on the port of
  its own entry. A name such as `localhost` in the file changes what clients
  connect to and what tokens say, not who can reach the port.
- **The sign-in callback**, `http://127.0.0.1:8766/callback`. It is registered in
  Keycloak's realm file.
- **The realm's name** and every path, such as `/token`, `/v1/messages` and `/mcp`.
- **The AWS deployment**, which uses the default addresses through SSH tunnels.

A lab whose services run on separate hosts needs listeners that are not on
loopback, and with them a decision about who may connect. That is later work; this
page describes the step before it.
