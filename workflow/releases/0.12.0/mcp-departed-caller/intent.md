# Intent: mcp-departed-caller

Roadmap line: `mcp-departed-caller`, capability "Local credential broker", filed
in 0.11.0. Playbook: bug fix.

**The problem.** In MCP mode Claude Code sends its tool calls to the broker, and
the broker passes each one to the MCP gateway with the session's token and a
fresh proof. If Claude Code gives up on a call and closes the connection while
the broker is still preparing it, the broker sends the call anyway. A tool then
runs with the user's identity for a caller that no longer exists, and the MCP
gateway's audit log records a tool call nobody received.

**Why it happens.** The web server the broker runs on does not stop a request
whose caller has left; the code has to watch for that itself. The handler for
model requests does. The handler for MCP requests never looks.

**Why now.** It has been so since MCP mode was built. The verifier of
`hardware-proof-nonblocking` showed it with the real web server on 2026-12-10,
and since that task a proof from the Secure Enclave can take up to five seconds:
a long window in which the caller can leave. The broker's README lists it as a
known gap.

**Who benefits.** A reader who takes the broker as a model for their own: "act
only for a caller who is still there" should hold on both paths, not one.

**Done means.** An MCP request whose caller has left is not sent to the MCP
gateway, the wait for an answer already asked for is given up, the broker's log
says the caller left, and a model request behaves as before.
