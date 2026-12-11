# Plan: addresses-as-configuration

Consumes: [spec.md](spec.md)

Status: **draft** (waiting for the owner's approval)

**Design summary.** One new module, `lab_addresses.py` in `components/oauth-lab`
(the component every other one already imports from), holds today's six
addresses and the reader of the addresses file. It reads the file once, when it
is first imported, and after that the six values never change in that process.
The existing constants are then built from it: `ISSUER`, `UPSTREAM` and
`MCP_RESOURCE` in `foundation.py`, `ISSUER` in `oidc.py`, `GATEWAY` in
`lab_invoke.py`, the two mock addresses in the gateways, and each listener's
port.

1. **The checks themselves do not change.** Every security check goes on
   comparing the same named constant it compares today. Only the line that gives
   the constant its value changes. That keeps the change to accepted security
   code to a handful of lines, and a check cannot be handed a different address
   half-way through a run.
2. **The file is found before anything else is imported.** The constants get
   their values at import time, which is before a program reads its options. So
   `lab_addresses` looks for `--addresses` on the command line itself, and each
   program also declares the option in the usual way, so that `--help` shows it
   and a misspelling is refused. The two must agree: every program turns off
   shortened option names, and the reader refuses the option given twice or
   without a file.
3. **The helper is built by a small script.** `native/build_signer.py` takes the
   addresses file, writes a copy of `SecureSigner.swift` with the four signing
   addresses in place of today's, and compiles it. The documented command for
   today's addresses stays as it is.
4. **The helper can say what it was built for.** A new request, `addresses`,
   answers with its four signing addresses, which are public. The broker asks it
   once at start, compares with its own four, and if they differ ends with the
   line the spec asks for. Without this the broker could only guess why a proof
   was refused.

Settled by trying, on 2026-12-10:

- **The host name for the live run is `localhost`.** Python reaches a listener
  that is on `127.0.0.1` only by the names `localhost` and `lab.localhost`, both
  at once and without delay. `localhost` is also what a browser and a
  certificate take without surprises.
- **The Swift compiler does not take the list from a second file** unless the
  main file is renamed `main.swift`, which would change the documented build
  command. Hence the generated copy in point 3.

Considered and not chosen:

- **Hand an addresses object to every function that needs one.** The usual
  design in a larger program. Here it would rewrite the signatures of the
  token, proof and exchange checks and several hundred lines of tests that use
  the constants, for no change in behaviour. More accepted security code
  touched, more room for a check that receives the wrong object.
- **An environment variable for the file's path.** Simpler to read early, but
  the owner chose an option on the command line because it is visible.
- **Let the broker tell the helper its addresses.** Rejected in the spec: the
  list must stay a check on the broker.

**Units.** Each ends in a check and a commit.

| # | Unit | Check | Status |
|---|---|---|---|
| 1 | `lab_addresses.py`: today's six values, the strict reader, the look at the command line. Nothing uses it yet. | New tests: each kind of bad file from the spec is refused with a line naming the entry; a good file gives its six values; no option gives today's. | todo |
| 2 | Build the constants from it, in `foundation.py`, `oidc.py`, `lab_invoke.py`, both gateways and the mock tool server; remove the second copies; listeners take their port from their own address; every program declares `--addresses` and turns off shortened options. | Every existing suite passes with no change to what a test asserts. New: a test that reads the source and fails if a lab address is written outside the one module; a test for each service that it listens on `127.0.0.1` only. | todo |
| 3 | Tests with two sets of addresses. A helper starts a child Python with `--addresses FILE`, so the real modules load with that set. One child makes a token or a proof; another, with the other set, is asked to accept it. | Refused across sets, accepted within one: gateway token (issuer), MCP token (audience), proof (address), ID token (Keycloak's address), exchange (resource), exchange policy (issuer). | todo |
| 4 | Deliberate mistakes for unit 2's lines: each constant put back to a fixed value, one at a time. | Each is caught by a test of unit 3; added to the list; the whole list rerun. | todo |
| 5 | The helper: the `addresses` request in `SecureSigner.swift`, `native/build_signer.py`, and the broker's comparison at start. | Against the real Secure Enclave: a helper built without a file refuses the other set's addresses; one built with the file signs for its four and refuses today's; the broker with mismatched addresses ends with the rebuild line and signs nothing. The stand-in helper covers the comparison in the ordinary suite. | todo |
| 6 | Keycloak's public address from the environment in `compose.yaml`, with today's as the default; an optional host name in `make-lab-tls.sh`. | Keycloak started with no variable serves today's issuer; started with one, serves that issuer, and the sign-in suite's live tests pass against each. A certificate made with a name is accepted for that name. | todo |
| 7 | Documents: how to run with other addresses, the concept diagram, Known limitations, the product file's line. | Docs check; the new blocks pasted into an interactive shell. | todo |
| 8 | The whole: all suites, lint, the three checks with Claude Code, Linux with Python 3.12, the AWS host rehearsal with `deploy/aws` unchanged, both lists of deliberate mistakes. Then the live run: a lab on `localhost` and six other ports, broker in MCP mode with a helper built for it, the owner signing in. Then the verifier. | `MOCK_TOOL_OK`; the tokens' issuer and audience are the file's values; a second run with today's addresses still works; the verifier's findings answered in the outcome. | todo |

**Risks.**

- **The early look at the command line and the program's own reading of it
  disagree.** Then a program could run with today's addresses while the person
  believes they gave a file. Unit 1 tests the forms (`--addresses FILE`,
  `--addresses=FILE`, twice, none, a shortened name) and unit 2 turns shortened
  names off everywhere.
- **A test run picks up a file by accident.** The reader looks only at the
  command line, and the test runner has no `--addresses` option, so tests get
  today's values unless they start a child on purpose.
- **A constant computed from another keeps the old value.** `DISCOVERY`,
  `ENDPOINTS`, `CANDIDATE` and the MCP gateway's metadata address are built
  from the first three. Unit 3's cross-set tests are what would show one that
  was missed, and unit 4 proves they can.
- **A copy of an address survives outside the Python code,** as the exchange
  policy file in `components/oauth-as` and the expected policy under
  `deploy/aws` do today. They stay as they are (today's values); the documents
  say that a lab with other addresses writes its policy with the same option.
- **The helper change is key-handling code.** The new request returns public
  values only and signs nothing; unit 5 shows on the real helper that the list
  still cannot be widened by a request.

**Not in this plan.** Anything under `deploy/aws`; the sign-in callback; a mock
on another host; listening on anything but `127.0.0.1`.
