# Intent: signer-mcp-address

Date: 2026-11-29
Playbook: feature
Roadmap line: signer-mcp-address (capability: Sender-constrained access)

**What is wanted.** The broker's MCP mode works with the hardware key. A reader
adds `--secure-signer` to the MCP lab command and Claude Code still lists and calls
the tool, with every proof signed inside the Secure Enclave.

**Why.** The Secure Enclave signer signs only for the addresses on a fixed list in
`SecureSigner.swift`. The list has two: the authorization server's token address
and the model gateway's messages address. The MCP gateway's address is not on it,
so the broker refuses `--mcp-gateway-ca` together with `--secure-signer`. The lab's
strongest key protection and its newest feature cannot be shown together, and the
root `README.md` lists that under Known limitations.

**Why now.** It is the second half of the 0.4.0 theme: Claude Code really calls a
tool, also with the hardware key. `scripted-mock-model` delivered the tool call
this task needs to demonstrate.

**Who it is for.** Readers who want to see that a tool call can be bound to a key
that cannot be copied off the Mac.

**Done looks like.** The documented MCP lab flow, run with `--secure-signer` on
one Mac, prints the allowed tool and the reply carrying the tool's result, and the
MCP gateway logs one `tool_called` line. The signer still refuses every address
not on its list.

**Constraints.** This changes key-handling code (the signer's list of addresses
and its rule for when a token is required) and removes a refusal from the broker's
start-up. The plan needs approval, the task shows the changed checks are really
tested, and it ends with a live run on the hardware. Token validation, DPoP
verification and replay protection on the servers are not touched.
