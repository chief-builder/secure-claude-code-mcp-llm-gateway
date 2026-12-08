# Spec: broker-interactive-session

Consumes: [intent.md](intent.md)
Status: **approved** (owner, 2026-12-07)

Decided by the owner on 2026-12-07: the output limit may rise to 10,000 tokens;
Claude Code is started outside "auto" permission mode; the session ends when
the token does, after five minutes.

**Behavior.**

*A new broker option, `--interactive`.* With it, the broker signs in and
exchanges tokens exactly as today, then starts Claude Code attached to the
terminal the broker was started in, with no fixed prompt. The person types;
Claude Code answers through the broker and the gateway, as the fixed prompt
does today. The option combines with `--text-only` (needed for the Bedrock
backend) and with `--mcp-gateway-ca` (the lab's tools). Without `--interactive`
nothing about the broker changes, except the output limit below.

*What Claude Code is given.* The same as today and nothing more: the broker's
loopback address, the one-session secret, and a private throwaway configuration
folder. No gateway token, no key, no AWS credential. Built-in tools, slash
commands, hooks and the person's own Claude Code settings stay off, as today.
In addition, for an interactive session:

- The broker writes three settings into the private configuration folder before
  the start, so that Claude Code does not ask for a theme, show its security
  notes, or ask whether the working folder is trusted. The working folder is
  the broker's own empty temporary folder.
- Claude Code is told not to download its plugin list
  (`CLAUDE_CODE_DISABLE_OFFICIAL_MARKETPLACE_AUTOINSTALL=1`). This is set in
  every mode, interactive or not.
- Claude Code is started with `--permission-mode default`. In "auto" mode it
  adds a field with local folder paths to every request, and the Bedrock
  adapter refuses such a request. A person who switches to auto mode during the
  session sees their requests refused; that is accepted.
- With the lab's tools attached, a tool call runs without a question on screen,
  as it does today. Which tools exist and who may call them stays the MCP
  gateway's decision.

*The end of the session.* Before starting Claude Code the broker prints the
time at which the session will end. The session ends in one of three ways:

- The person leaves Claude Code (Ctrl-C twice, or `/exit` if it is offered).
  The broker exits with Claude Code's exit code.
- The token's lifetime is over (five minutes after the exchange). The broker
  stops Claude Code, puts the terminal back as it found it, prints one line
  saying that the session's five minutes are over and that starting the broker
  again starts a new one, and exits with code 0. No token is refreshed.
- The broker is stopped from outside, or its signer or listener fails: as
  today, Claude Code is stopped; the terminal is put back as well.

In every case the temporary folder is deleted, as today. During an interactive
session that folder holds Claude Code's own record of the conversation, because
Claude Code only offers "do not save" for a fixed prompt. The folder is
readable by the person's account only and is gone when the broker exits; if the
broker is killed with no chance to clean up, it stays until deleted by hand.

*The output limit.* A Bedrock route may allow up to 10,000 output tokens,
instead of 128. The limit changes in the three places that must agree: the
largest value the gateway accepts in a route file, the value
`deploy/aws/use-bedrock.sh` writes, and the value the broker's `--text-only`
profile tells Claude Code to ask for. A request asking for more than the
route allows is still refused. The fixed-prompt runs keep working; their
replies stay short because their prompt asks for a short reply.

The adapter's existing limit of 1 MiB on one reply stays. A reply close to
10,000 tokens that arrives one token at a time may reach it and is then cut off
with an error. The plan measures where that point is, and the documents say it.

**Scope.** The broker's `--interactive` option and its tests; the output limit
in the gateway's route check, the AWS route script and the broker's profile,
with their tests; the broker's, gateway's and AWS documents, the root README's
known limitations, and a concept diagram of an interactive session; a demo
script for the recording, in the repository; a live rehearsal on the AWS host
with the real model.

**Non-goals.**

- Token refresh, or a session longer than five minutes (stays on the backlog).
- Built-in tools for the model (reading files, running commands), slash
  commands, or the person's own settings inside the session. Corrected after
  the verifier's pass: the person can still run a shell command with `!` and
  attach a file with `@` at Claude Code's prompt, and Claude Code documents no
  way to turn either off. Accepted and documented; see the outcome.
- Removing the two warnings Claude Code shows at its start (prompt caching is
  off; the model name is not recognised). They will be in the recording.
- Preventing the switch to auto mode. Refusal is the safe outcome.
- A countdown or a warning before the end. The end time is printed once.
- Raising the 1 MiB limit on a reply, or the adapter's 15-second wait between
  pieces of a reply.
- Making the output limit a setting. It is one number, changed in three places.
- Accepted risk: if a later Claude Code version adds a new first-run screen, the
  person sees it and answers it by hand. The probe is rerun after an update.

**Other requirements.**

- Security: the boundaries in `workflow/PROJECT.md` hold unchanged. The new
  option gives Claude Code nothing it does not get today except a terminal.
  The settings the broker writes go into its own temporary folder only.
- Logs: no new content. The one new audit event, for the session's planned end,
  carries an event name and a request ID like the others.
- The process-starting code is checked on Linux with Python 3.12 before the
  pull request, as the project's pitfalls require.

**Acceptance criteria.**

- [ ] `broker.py ... --interactive` with a stand-in Claude Code starts it with
  no `--print`, no prompt, `--permission-mode default`, and its input and
  output on the broker's own terminal; a test shows each.
- [ ] A test shows the private configuration folder holds the three settings
  before Claude Code starts, with the working folder's real path, and that
  nothing is written outside the temporary folder.
- [ ] A test shows the plugin-list variable is in Claude Code's environment in
  every mode, and that the environment still holds no token other than the
  session secret.
- [ ] A test shows that at the token's expiry the broker stops the stand-in,
  prints the end line, exits 0, deletes the temporary folder and writes the
  audit event; and that a request after expiry is refused as today.
- [ ] Real Claude Code, started by the real broker against the mock model in a
  terminal: no first-run screen, a typed message is answered, a lab tool call
  works, leaving returns to a usable shell prompt, and so does the five-minute
  end.
- [ ] A route file with `max_output_tokens` 10,000 is accepted and 10,001 is
  refused; a request for 10,000 tokens passes on such a route and one for
  10,001 does not. The checks changed are shown able to fail.
- [ ] All seven test suites, the lint, the docs check, the property mutants,
  `shellcheck` and the AWS host rehearsal pass.
- [ ] On the AWS host with Claude Haiku 4.5: an interactive session in which a
  typed question gets an answer longer than 128 tokens, a lab tool is called,
  the second user is refused the tool they may not use, and the session ends
  at five minutes. Recorded in the task folder.
- [ ] `docs/demo.md` gives the recording's scenes and the exact text to type,
  and was followed as written in the rehearsal.

**Open questions.** None.
