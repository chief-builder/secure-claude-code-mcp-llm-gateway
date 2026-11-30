# Spec: signer-mcp-address

Consumes: [intent.md](intent.md)
Status: **approved** (2026-11-29)

**How it works today.** The signer (`components/broker/native/SecureSigner.swift`)
answers a proof request only when its address is one of two, written into the
program:

| Address | A token in the request |
|---|---|
| `https://127.0.0.1:8081/token` (authorization server) | must be absent |
| `https://127.0.0.1:8082/v1/messages` (model gateway) | must be present; its hash goes into the proof |

Any other request ends the signer, and with it the session. The token rule is
decided by whether the address ends in `/v1/messages`. The Python side
(`hardware_signer.py`) passes addresses and tokens through and needs no change:
the broker's MCP code already asks whatever signer it holds for a proof for the
MCP gateway's address. The only things in the way are the list and the broker's
start-up refusal.

A probe on 2026-11-29 built the unchanged signer outside the repository and ran
the six hardware tests from this session: all passed. So the hardware tests can
be run during the task, not only by the owner.

**Behavior.**

*The signer.* A third address joins the list:

| Address | A token in the request |
|---|---|
| `https://127.0.0.1:8083/mcp` (MCP gateway) | must be present; its hash goes into the proof |

The token rule becomes part of the list itself: each address is written down with
whether it takes a token, instead of being worked out from how the address ends.
A proof request for the MCP gateway's address without a token is refused and ends
the signer, as it does for the model gateway today. Everything else about the
signer is unchanged: the method is always `POST`, the nonce rules, the size
limits, the screen-lock checks, one new key per session.

*The broker.* `--mcp-gateway-ca` together with `--secure-signer` is no longer
refused. The model token and the MCP token are both bound to the one hardware
key, as they are both bound to the one software key today. `--mcp-gateway-ca`
with `--text-only` is still refused.

*Documentation.* The broker README, the signer README, the root README's Known
limitations and `docs/concepts/claude-code-to-tool-server.md` stop saying MCP
mode is software-key only. A diagram under `docs/concepts/` shows the three
addresses the signer signs for and which proofs carry a token's hash.

**Scope.** `SecureSigner.swift`, the start-up check in `broker.py`, their tests,
the documentation above, the capability map and the roadmap.

**Non-goals.**

- The signer does not learn which token belongs to which address. It cannot read
  or check a token; it hashes what it is given. Something that can drive the
  signer can already ask for a proof over any token for the model gateway, and
  will now be able to for the MCP gateway too. The servers still check that the
  token is valid, is for their address and is bound to this key. This is the
  existing limit "anything that can drive the helper can ask it to sign",
  already listed in the root README, widened by one address. Accepted risk.
- Addresses as configuration instead of constants. That is a separate backlog
  line.
- Signing the helper and authorizing its caller. Separate backlog line.
- The three checks slipped from 0.2.0, including signing during screen lock.
- No change to `hardware_signer.py`, to the gateways or to the authorization
  server.

**Other requirements.** Security: the list stays exact-match. No prefix,
pattern or caller-supplied address.

**Acceptance criteria.**

- [ ] With the built signer, a proof for `https://127.0.0.1:8083/mcp` with a
      token and a nonce is accepted by the same DPoP verifier the MCP gateway
      uses, bound to the signer's key. (Hardware test.)
- [ ] A proof request for the MCP gateway's address without a token ends the
      signer. (Hardware test.)
- [ ] An address not on the list, and a token sent with the token address, still
      end the signer. (Existing hardware tests, still passing.)
- [ ] The broker accepts `--mcp-gateway-ca` with `--secure-signer` and still
      refuses it with `--text-only`. (Offline test.)
- [ ] Shown to be really tested: with the MCP address taken off the list, a test
      fails; with the token requirement dropped for the MCP address, a test
      fails; with the list match loosened to a prefix, a test fails. Each tried
      on its own and restored, results in the task's record.
- [ ] All suites, the linter and the documentation check pass, with the hardware
      tests run and not skipped. Reported with which were offline and which used
      the hardware.
- [ ] Live lab run on this Mac with `--mcp-gateway-ca` and `--secure-signer`:
      the broker logs `hardware_signer_selected`, prints `lab_echo` under MCP
      tools and the `MOCK_TOOL_OK` reply, and the MCP gateway logs one
      `tool_called` line. Recorded in the task folder.
- [ ] No documentation still says MCP mode needs the software key.

**Open questions.** None.
