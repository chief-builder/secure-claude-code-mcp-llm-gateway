# Intent: claude-code-release-check

Release: 0.17.0 · Roadmap line: `claude-code-release-check` ·
Capability: Local credential broker

**Problem.** The broker starts the installed Claude Code and depends on details of
it that a new release can change: the options it is started with, the environment
variables it reads, the format of its `stream-json` report, and the shape of the
requests it sends. Three offline checks in
`components/gateway/manual_claude_check.py` run the real Claude Code through the
broker and both gateways, but only when someone runs them by hand, because
continuous integration (CI) has no Claude Code. Two of the three failed from
2026-12-08 until the 0.10.0 release checks and nobody knew. Claude Code updates
itself on the owner's Mac, often several times a week.

**Why now.** The owner asked on 2026-12-14 how each Claude Code release is tested
with the broker; the honest answer was "by hand, when remembered". The next
release plans a long live session with real models, which costs money to run and
should not be the place a broken release is first noticed.

**Success looks like.** Within a day of a Claude Code release that breaks one of
the three checks, the owner is told, without anyone having run anything, and can
see which version failed and which version last passed.

**Constraints.** No Anthropic account, key or other secret in CI. The job must not
block a pull request that has nothing to do with Claude Code.
