# Outcome: addresses-as-configuration

Status: built and verified; waiting for the owner's word to merge the pull request.

## What was built

The lab's six service addresses are no longer written into the code. They come
from one file, given to every program as `--addresses FILE`; without the option
a program has the addresses it always had.

- `components/oauth-lab/lab_addresses.py`: the one place the addresses are
  written. It reads the option as the program starts, checks the file strictly,
  and stops the program with a line naming the entry if anything is wrong.
- Every constant that carries an address is built from it: the issuer, Keycloak's
  realm and endpoints, the MCP resource, the LLM gateway's proof address, the two
  mock addresses and each listener's port. Every program declares the option and
  refuses a shortened one.
- Listeners stay on `127.0.0.1`. The two mocks must be on `127.0.0.1`.
- The Secure Enclave helper answers a new request, which addresses it signs for.
  The broker asks before the sign-in and stops with a line that says how to
  rebuild. `native/build_signer.py` builds the helper for a file.
- `compose.yaml` takes Keycloak's host and port from `LAB_KEYCLOAK_HOST` and
  `LAB_KEYCLOAK_PORT`; `make-lab-tls.sh` takes an optional host for the
  certificate. Both default to today's values.
- Documents: [The lab's addresses](../../../../docs/concepts/addresses.md) with
  the diagram, [Run the lab on other addresses](../../../../docs/other-addresses.md),
  the README's Known limitations, and the product file's line.

## How it was verified

All on 2026-12-11, on the final code unless a line says otherwise.

- Offline suites on this Mac (Python 3.14.7): mock-llm 27, mock-mcp 33, oauth-lab
  143 (23 live tests skipped), oauth-as 262, gateway 628, broker 280 (22 hardware
  tests skipped), tools 185. Lint and the docs check pass. Each of oauth-lab,
  oauth-as, gateway and broker also runs its whole suite a second time in a
  child process with a second addresses file.
- With the live parts: oauth-lab 166 passed with a running Keycloak; broker 302
  passed against the real Secure Enclave.
- Linux, Python 3.12.16 in a container: every suite passed. This run was one
  commit before the answers to the verifier; those changes start no process.
- The three offline checks with the installed Claude Code (`manual_claude_check.py`
  with no option, `--mcp`, `--bedrock-mcp`): passed, before the answers to the
  verifier, which do not change what the broker asks of Claude Code.
- AWS host rehearsal and `shellcheck deploy/aws/*.sh`: passed; nothing under
  `deploy/` changed.
- Two live runs with the owner signing in: [live-run.md](live-run.md).

## Changed during the build

- **A mock must be on exactly `127.0.0.1`.** The spec said a loopback IP address.
  A mock on `127.0.0.2` cannot be reached, because its listener binds `127.0.0.1`.
- **No two entries share a port, and none uses 8766.** The spec said host and
  port. Every listener is on this machine, so the same port under two host names
  would collide. Found by the verifier.
- **IPv4 only.** The spec said "an IP address"; an IPv6 host is refused. The owner
  agreed on 2026-12-11 to add IPv6 with the later separate-hosts work; it is in
  the backlog.
- **`mock_mcp.py` gained an option parser**, to take `--addresses`.
- **The address scan test lives in `components/oauth-lab/tests`**, not under
  `tools/`: the runner of deliberate mistakes copies only `components/`.

## Decided on your behalf

- Keycloak's address is two environment variables, host and port, because Docker
  cannot take apart a URL.
- The how-to page creates its lab in a folder `other` inside `~/secure-claude-lab`
  and starts Keycloak under another project name, so it can run next to the
  quickstart's lab. Run 2 of the live run did exactly that.
- A helper that cannot answer the new request (one built before this release) is
  treated as built for other addresses: the rebuild line is the right advice.
- The rerun with other addresses leaves out the live Keycloak tests; there is one
  Keycloak, at one address.

## Not verified

- CI: there is no run until the pull request is open.
- The lab's services on separate hosts. Not in scope; listeners stay on loopback.
- The authorization server started on other addresses without
  `--exchange-policy`. The committed `policy.json` names today's Keycloak, so it
  would stop with the general "policy configuration invalid" message. The how-to
  page always gives a policy. Read from the code by the verifier, not run.

## Checks broken on purpose

31 entries `M-ADDR-*` in `workflow/verification/properties/mutants.toml`, under
rules P-ADDR-1 to P-ADDR-3; each was caught.

- The reader (11): a mock off `127.0.0.1`; either scheme for any entry; another
  spelling of an address; a repeated port; the callback's port; an unknown entry;
  a missing entry filled in; the option given twice; the `--addresses=FILE` form
  ignored; a repeated key; any host name.
- The constants (15): each of the seven constants put back to today's value; the
  gateway's proof address fixed; the mock tool server's port fixed; a listener's
  port fixed; a gateway, the broker and the sign-in callback bound off loopback;
  shortened options allowed in the mock tool server and in the broker.
- The helper (5): a helper that cannot answer accepted; one that signs for more,
  or with another token rule, accepted; a signing address fixed; the rebuild line
  removed.

A constant put back to today's value can only be noticed by a run with other
addresses, so those entries select a test that starts a child with a file.

The whole lists were rerun after the last code change, as the pitfall asks:
property tests 247 of 247 caught; model checking 47 of 47.

Not in the list: the Swift helper cannot be changed by the runner. Its new request
is covered by the hardware tests, which need the Secure Enclave.

## Verifier pass, 2026-12-11

Verdict: holds with caveats. It could not make a program use a wrong address,
accept a token or proof across sets, or bind off loopback, in code or on its own
live lab.

| Finding | Answer |
|---|---|
| With `LAB_TLS_DIR` set, the rerun with other addresses ran the live Keycloak tests against a Keycloak that is not there, so the sign-in suite could not pass live | Fixed: the rerun leaves that variable out. Run live afterwards: 166 passed |
| Nothing tested that shortened option names are off; with the setting removed, `mock_mcp.py --addr FILE` started on today's port | Fixed: a test over every program that takes the option, a behaviour test on the mock tool server, entries M-ADDR-2l and 2m. The code was right; the tests could not fail |
| The loopback test missed a bind written as a quoted address | Fixed: it reads whatever is written and counts the binds; entries M-ADDR-2n and 2o |
| `build_signer.py` had no test that runs in CI | Fixed: a test of the source it generates, in both address sets |
| `manual_claude_check.py --mcp --addresses FILE` silently runs the plain check | Not changed: the script is not one of the programs that take the option. Filed in the backlog |
| A sentence in the how-to page said a program without the option would have its tokens refused; in fact nothing is reached | Fixed in the page |
| "Same host and port" compared as text; a service could take the callback's port | Fixed: ports are compared, the callback's included; entry M-ADDR-1k |
| IPv6 refused although the spec says "an IP address" | Recorded above; the pages say IPv4 |
| `https://0x7f.0.0.1:9082` passes as a DNS name | Accepted risk: it is one spelling, used the same way everywhere, and names nothing a person could not write as a plain name |
| The authorization server without `--exchange-policy` cannot start on other addresses | Recorded under Not verified; filed in the backlog |

Could not be checked by the verifier, and done afterwards with the owner at the
Mac: everything on the real Secure Enclave, and the browser sign-in.
