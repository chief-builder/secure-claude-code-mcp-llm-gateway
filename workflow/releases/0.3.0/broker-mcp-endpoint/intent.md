# Intent: broker-mcp-endpoint

Date: 2026-11-27
Playbook: feature
Roadmap line: broker-mcp-endpoint (capability: MCP gateway)

**What is wanted.** Claude Code, launched by the broker, sees the tools the
signed-in user is allowed and no others. The broker becomes Claude Code's MCP
server on loopback and passes each MCP request to the MCP gateway with a
DPoP-bound token and a fresh proof, the same way it already passes model calls.

**Why.** The MCP gateway exists but only a test client can reach it. Claude Code
cannot hold a DPoP key, so without the broker in between it could only use a
bearer token, which is the weakness the project exists to remove.

**Who it is for.** Readers who want to see the whole path: one sign-in, and Claude
Code talking to both a model and a tool server without ever holding a credential
that works anywhere but on this Mac for this session.

**Done looks like.** One sign-in, one run of the broker, and the real Claude Code
reports the tool server as connected with `lab_echo` available and `lab_add`
absent. Claude Code's environment and files contain the session secret and
nothing else: no MCP token, no model token, no key.

**Constraints.** The design is
[decision 0003](../../../decisions/0003-mcp-through-the-broker-with-its-own-tokens.md).
This changes the broker's local boundary, so the spec and the plan both need the
owner's approval, each security check is shown to be tested, and a live run closes
the task. No model in the lab asks for a tool, so Claude Code will list tools but
not call one; that is the next release's scripted mock model.
