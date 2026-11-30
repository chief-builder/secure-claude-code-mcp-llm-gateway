# Intent: scripted-mock-model

Date: 2026-11-29
Playbook: feature
Roadmap line: scripted-mock-model (capability: MCP gateway)

**What is wanted.** The lab's mock model asks for one MCP tool, once, so that the
real Claude Code calls that tool through the broker and the MCP gateway, and the
broker prints a reply that contains what the tool returned.

**Why.** Release 0.3.0 proved that Claude Code lists only the tool a user is
allowed. It did not prove that a call goes through, because the mock model always
answers with the same text and never asks for a tool. The call path is covered only
by an offline test that sends a hand-written request through the broker. The root
`README.md` lists this under Known limitations.

**Why now.** It is the stated theme of 0.4.0: Claude Code really calls a tool. The
per-tool rules were made whole by `tool-list-paging`, and the hardware-key task that
follows needs a tool call to demonstrate.

**Who it is for.** Readers who follow the MCP lab flow and want to see a tool call
cross every boundary under the user's identity, without paying for a real model.

**Done looks like.** A reader runs the documented MCP lab flow on one Mac. The
broker prints the allowed tool and a reply that carries the tool's result, and the
MCP gateway's log has one `tool_called` line with the synthetic user and
`lab_echo`. A user who is not allowed the tool gets the plain reply and no call.

**Constraints.** The broker changes: how it launches Claude Code, and the request
body it accepts. That is the broker's local boundary, so the plan needs approval and
the task shows that changed checks are really tested. Token validation, DPoP and
replay protection are not touched. The task ends with a live lab run. Probed on
2026-11-29 with Claude Code 2.1.332; the request format it sends can change with an
update.
