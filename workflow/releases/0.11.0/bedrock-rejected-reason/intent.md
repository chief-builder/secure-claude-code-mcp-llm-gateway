# Intent: bedrock-rejected-reason

Release: 0.11.0 · Roadmap line: bedrock-rejected-reason ·
Capability: Gateway and inference

**Problem.** When the gateway's Bedrock adapter refuses a reply from Bedrock, the
log says that it did and not why. The adapter makes about thirty separate checks on
a reply, and every one of them ends in the same line, `gateway
event=bedrock_rejected`, or `gateway event=bedrock_failed` when the refusal comes in
the middle of a stream. In the live run of `real-model-tool-call` on 2026-12-07 a
reply was refused this way. Finding the cause took a script that the owner had to
run on the AWS host, which printed the shape of Bedrock's replies; the cause was one
member, `type`, that the Bedrock library does not list
([record](../../0.9.0/real-model-tool-call/outcome.md)). The same holds for a
request turned away because the adapter is already serving one: the caller gets a
429 and the log gives no reason.

**Why now.** The release closes with a live run on AWS, and a live reply is the
only thing that proves the adapter's checks against what Bedrock really sends. If
one refuses, the log should say which, without another script on the host.

**Success looks like.** After a refused reply, one line in the gateway host's log
names the check that refused it, with the request's ID, in a fixed word. Someone
reading the log knows where to look in `bedrock.py` without running anything.

**Constraints.** The log carries event names and request IDs only: the reason is
one of a fixed list of words written in the code, never anything taken from
Bedrock's reply or the caller's request. What the caller receives does not change.
