# Intent: real-model-tool-call

Release: 0.9.0 · Roadmap line: real-model-tool-call ·
Capability: MCP gateway — "A real model on Bedrock choosing to call a tool"

**Problem.** Every tool call in the lab so far was asked for by a scripted mock
model, or by a stand-in for Bedrock. `bedrock-tool-use` taught the Bedrock adapter
to carry a tool call, but what Bedrock really sends for one is known only from a
library's description. Three things stand between that and a real run: the
broker's command line refuses MCP mode together with the settings the Bedrock
backend needs; the script that switches the AWS host to Bedrock writes a route
without tool use; and the broker's one prompt does not ask for anything a tool
could do.

**Why now.** It is the theme of release 0.9.0, and the release cannot close
without it.

**Success looks like.** On an AWS host made from the published repository, a
model on Amazon Bedrock is offered the lab's tools, decides to call `lab_echo`,
Claude Code on the Mac makes the call through the broker and the MCP gateway
under the signed-in user's identity, and the model's last reply holds what the
tool returned. The host's logs show who called which tool and Bedrock's own
request IDs. Both forms of a reply, ordinary and streamed, are seen live.

**Constraints.** The owner runs every `aws` command; nothing is created or billed
without the owner typing it. Claude Code still never receives a token, a key or
an AWS credential. The adapter is loosened only where the live run shows Bedrock
sends something it refuses. Cost: one small host for about an hour and a handful
of requests of at most 128 output tokens each.
