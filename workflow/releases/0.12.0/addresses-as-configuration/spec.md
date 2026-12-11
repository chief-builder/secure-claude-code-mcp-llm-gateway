# Spec: addresses-as-configuration

Status: **approved** (by the owner on 2026-12-10); built 2026-12-11. Four details changed
during the build and are listed in [outcome.md](outcome.md#changed-during-the-build).

**Behavior.** The lab's addresses come from one file.

- **The addresses file.** One JSON file names six addresses:

  | Entry | What it names | Today's value |
  |---|---|---|
  | `keycloak` | Keycloak's realm, the issuer of the sign-in | `https://127.0.0.1:8080/realms/claude-security-lab` |
  | `authorization_server` | The authorization server, the issuer of gateway tokens | `https://127.0.0.1:8081` |
  | `gateway` | The model gateway | `https://127.0.0.1:8082` |
  | `mcp_gateway` | The MCP gateway | `https://127.0.0.1:8083` |
  | `mock_model` | The mock model the gateway calls | `http://127.0.0.1:8765` |
  | `mock_tools` | The mock tool server the MCP gateway calls | `http://127.0.0.1:8767` |

  Paths under an address stay fixed (`/token`, `/v1/messages`, `/mcp` and so
  on). Every program that uses an address takes one new option,
  `--addresses FILE`: the authorization server, both gateways, the mock tool
  server, the broker, and the three lab commands (`login.py`, `lab_exchange.py`,
  `lab_invoke.py`). The same file is given to all of them.
- **Without the option, nothing changes.** A program started without
  `--addresses` uses today's addresses. The quickstart, the AWS guide and an
  existing lab folder work as they are.
- **The file is read strictly, once, at start.** A program refuses to start,
  with a line naming the entry, when the file is not JSON, has an entry it does
  not know, lacks one of the six, or holds a value that is not acceptable. A
  value is an address with a scheme, a host that is a DNS name or an IP address,
  and a port; no user name, query or fragment; no path, except Keycloak's, which
  must be `/realms/claude-security-lab`. The first four must be `https`. The two
  mocks must be `http` on a loopback IP address such as `127.0.0.1`; a name,
  `localhost` included, or any other host is refused. A gateway sends its mock
  one fixed bearer token and the request's content over a connection that is
  not encrypted, and has no way to trust a mock's certificate, so a mock stays
  on its gateway's own machine. Only a mock's port can change. No two
  entries may name the same host and port.
- **Every check compares the configured value.** Wherever a program today
  compares an address constant, it compares the address from its file: the
  issuer of an ID token and of a gateway token, the audience of the MCP token
  and of the client's assertion, the resource a token is asked for, the address
  in a DPoP proof, the issuer and endpoints in Keycloak's and the authorization
  server's metadata, and the issuer in the exchange policy. What is written into
  tokens and metadata is the configured value too. No check is dropped,
  loosened, or made to accept more than one value.
- **Each address is written once.** Today's values are in one module that the
  others read. The second copies go: the gateway's own proof address, the
  sign-in's copy of Keycloak's address, and the lab commands' copies.
- **Listeners stay on loopback.** Every service still listens only on
  `127.0.0.1`, on the port of its own address in the file. A service whose
  address names another host is reached there by whatever forwards to it (the
  SSH tunnels today); opening a listener to a network is not part of this task.
- **The Secure Enclave helper is built for one set of addresses.** The four
  addresses it signs for are compiled in, as today. The build takes the
  addresses file; without one it builds today's four. The running helper still
  takes nothing but requests, so the broker cannot widen the list. A broker
  whose addresses differ from its helper's ends at the first proof, with a line
  that says the helper was built for other addresses and how to rebuild it.
- **Keycloak and the certificates follow.** The Keycloak start-up takes its
  public address from the environment, with today's as the default, and
  `make-lab-tls.sh` takes an optional host name to put in the certificate
  beside `127.0.0.1`.

**Scope.** A new small module for the addresses and its reader; the programs
named above; `SecureSigner.swift` and how it is built; `compose.yaml` and
`make-lab-tls.sh`; tests; the READMEs that document the options; a concept
diagram under `docs/concepts/`; the root README's Known limitations, which says
today that addresses are fixed.

**Non-goals.**

- Listening on anything but `127.0.0.1`, and services on separate hosts: the
  next task in this direction, with its firewall and its own threat discussion.
- Using an addresses file on the AWS host. `deploy/aws` keeps today's addresses
  and must pass its rehearsal unchanged.
- The sign-in callback, `http://127.0.0.1:8766/callback`. It is on the laptop by
  design and stays fixed.
- The realm's name, the paths under an address, and the token audience
  `urn:lab:llm-gateway`, which is a name and not an address.
- A mock server on another host than its gateway. It needs an encrypted
  connection and a certificate the gateway trusts, which belongs with the
  separate-hosts task.
- Reading the file again while a program runs.
- The mock model's own start command, which is `uvicorn` with a port typed by
  the person; the file says where the gateway looks for it.

**Other requirements.** No address check may pass because a value is missing:
a program with no file has all six defaults, never an empty value. The file
holds no secret and may sit in the lab folder or anywhere else; it is never
written by a program. Log lines stay as they are: event names and request IDs.

**Acceptance criteria.**

1. With no `--addresses` anywhere, every existing test passes without a change
   to what it asserts, and the quickstart's blocks are unchanged.
2. With one addresses file that names a host name resolving to loopback for the
   first four addresses, and six other ports, the lab runs end to end on this Mac, live: Keycloak, the five
   services, and the broker in MCP mode with the Secure Enclave helper built
   for that file end with `MOCK_TOOL_OK`. The tokens' issuer and audience, read
   from the run's own output by a test command, are the file's values.
3. A program holding one set of addresses refuses what was made for another:
   a gateway token with the other issuer, an MCP token with the other
   audience, a proof made for the other address, an ID token from the other
   Keycloak address, an exchange asking for the other resource. Each is a test,
   and each check is shown able to fail by removing it (the deliberate-mistake
   list gains entries for them).
4. Each kind of bad file stops each program at start with a line naming the
   entry: not JSON, unknown entry, missing entry, wrong scheme, a path, a user
   name, a mock that is not `http` on a loopback IP address, two entries with
   the same host and port.
5. A helper built with no file refuses to sign for an address from the other
   set, and a helper built with the file signs for its four and refuses
   today's. Run against the real Secure Enclave.
6. A test reads the source and fails if a lab address is written anywhere in
   the components' code but the one module.
7. Every service still listens only on `127.0.0.1`: a test for each, and the
   AWS host rehearsal passes with `deploy/aws` unchanged.
8. The three offline checks with the installed Claude Code pass, and the Linux
   run with Python 3.12 passes for the suites that changed.
9. The documents say how to run the lab with other addresses, the diagram shows
   which program reads which address, and Known limitations says what is still
   fixed.

**Open questions.** For the plan, to be settled by trying: which host name to
use for the live run (a name that resolves to loopback on this Mac for Python,
for Docker's Keycloak and for the browser), and whether the helper's build
takes the file through a generated Swift file or another way.
