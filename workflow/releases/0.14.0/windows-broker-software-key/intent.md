# Intent: windows-broker-software-key

Release: 0.14.0 · Roadmap line: `windows-broker-software-key` ·
Capability: Windows laptops

**Problem.** The laptop side of the lab runs on macOS only. An engineer or security
architect whose company's laptops are Windows machines cannot run it, and cannot
see from it what the design asks of a Windows laptop. The broker does not start
there at all: its first lines load a module Windows does not have, and its checks
that only the owner can read the client key are written in Unix terms. How Windows
will be done is decided
([decision 0006](../../../decisions/0006-windows-laptops-run-natively-against-the-aws-host.md));
nothing of it is built.

**Why now.** The owner set Windows as the third direction on 2026-12-07 and chose
this as the first slice on 2026-12-12. The second slice, the key in the machine's
Trusted Platform Module, cannot be tried end to end until the broker runs on
Windows.

**Success looks like.** On a Windows 11 laptop, from PowerShell, a person follows
a written page, joins an AWS host a Mac created, signs in, and Claude Code answers
through the broker: with a fixed prompt, with the MCP gateway's tools, and in a
session they type in for up to an hour. Claude Code never holds a gateway token or
a key, as on a Mac. A Mac's lab works exactly as before.

**Constraints.** The DPoP key is the software key; the hardware-held key is the
next task. No server code changes. The owner runs every AWS command. The live run
needs the owner at both machines and costs AWS time. The plan needs the owner's
approval: the task changes the broker's local boundary and key handling.
