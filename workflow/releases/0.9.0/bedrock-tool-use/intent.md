# Intent: bedrock-tool-use

Release: 0.9.0 · Roadmap line: bedrock-tool-use ·
Capability: Gateway and inference — "Tool use in the Bedrock adapter"

**Problem.** The Bedrock adapter, `components/gateway/bedrock.py`, is text-only. It
refuses any request that offers a tool, and any conversation that contains a tool
call or a tool's result. So the lab's tool path — Claude Code, the broker, the MCP
gateway, a tool server — has only ever been driven by a scripted mock model that
always calls the same tool. A reader cannot see a real model decide to call a tool
under the user's identity, which is the thing the MCP gateway exists to govern.

**Why now.** The owner put it first for release 0.9.0 on 2026-12-07. It has been on
the backlog since 0.2.0, and the next task, `real-model-tool-call`, cannot start
without it.

**Success looks like.** The real Claude Code program, started by the broker in MCP
mode, sends its own request to a gateway that uses the Bedrock adapter; a stand-in
for Bedrock answers with a tool call; Claude Code calls the tool through the MCP
gateway and sends the result back; the adapter accepts that second request too. All
offline. The live run against Bedrock is the next task.

**Constraints.** The adapter stays strict: anything it does not understand is
refused, in a request (400) or in a reply from Bedrock (502). A route that does not
ask for tool use keeps refusing tools exactly as today. No new dependency. No AWS
call in this task.
