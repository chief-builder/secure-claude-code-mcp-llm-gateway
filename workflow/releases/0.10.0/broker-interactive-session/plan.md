# Plan: broker-interactive-session

Consumes: [spec.md](spec.md)

Plan approval is required: this changes the broker's local side.

**Design summary.**

- `launch` gains `interactive=False`. When set, the command line drops
  `--print`, `--no-session-persistence`, the report options and the prompt, and
  adds `--permission-mode default`. The lab tools' options (`--mcp-config`,
  `--allowedTools`) stay. Everything else in the command line is unchanged.
- Claude Code inherits the broker's terminal. Today the child gets a session of
  its own (`start_new_session=True`), which cuts it off from the terminal's
  size changes. In interactive mode the child stays in the broker's session and
  is stopped by its own process ID. Claude Code starts no other programs here
  (built-in tools off, the tool server is reached over HTTP), so nothing is
  left behind. Unit 2 confirms this on a real terminal before anything else is
  built on it.
- The broker saves the terminal's settings before the start and restores them
  in the existing `finally`, because a Claude Code that is stopped from outside
  leaves the terminal unusable.
- The wait for the child is limited to the token's expiry, not expiry plus 60
  seconds, in interactive mode. Reaching it is the planned end: an audit event
  `session_ended`, the printed line, exit code 0.
- `seed_config(config, work)` writes `.claude.json` with onboarding done, a
  theme, and trust for `work.resolve()`, mode 0600, created new.
- `child_env` sets the plugin-list variable always. The text-only profile's
  `CLAUDE_CODE_MAX_OUTPUT_TOKENS` becomes 10000.
- `validate_routes` accepts 1 to 10,000. `use-bedrock.sh` writes 10000.
- Alternative considered: a setting for the output limit in the script and the
  broker. Lost: two more options to keep in step for one demo.
- No decision record: no structure changes.

**Units.**

| # | Unit | Check | Status |
|---|------|-------|--------|
| 1 | Output limit to 10,000 in `validate_routes`, `use-bedrock.sh`, the broker's profile, fixtures; tests and property rules for the new bound; measure how many one-token pieces fit in 1 MiB | gateway, broker and tools suites; the bound's mutants fail a test; the measured number written in notes | **done** |
| 2 | Try the terminal design by hand with a throwaway change: real Claude Code under the real broker against the mock model, child in the broker's session | typed message answered; window resize follows; stopping the broker from another terminal leaves a usable prompt | **done** |
| 3 | `--interactive`: command line, `seed_config`, plugin-list variable, terminal save and restore, stopping by process ID | new broker tests with a stand-in Claude Code on a pseudo-terminal; broker suite | **done** |
| 4 | The five-minute end: wait limited to expiry, `session_ended`, the printed line, exit 0; the end time printed at the start | test with a short-lived session; request after expiry still 401 | **done** |
| 5 | Linux check | broker suite in `python:3.12-slim` from a clone under the home folder | **done** |
| 6 | Real Claude Code through the real broker and gateway with the mock model and lab tools, in a fresh lab | the spec's fifth criterion, recorded in notes | **done** |
| 7 | Documents: broker and gateway READMEs, AWS README, root README limitations, `docs/concepts/interactive-session.md` (Mermaid), `docs/demo.md` | docs check; lint; `shellcheck`; AWS host rehearsal | **done** |
| 8 | Independent verifier pass; findings answered in `outcome.md` | verifier's report | **done** |
| 9 | Pull request with the roadmap row; all 12 CI lines | CI green; owner merges | **done** |
| 10 | Live rehearsal on AWS following `docs/demo.md` (owner runs the AWS scripts and signs in) | the spec's eighth criterion, recorded in the task folder | **done** |

Unit 10 comes after the merge only if it finds nothing; a finding is fixed
through a second pull request before the owner records.

**Risks.**

- *The child cannot use the terminal properly inside the broker's session,* or
  a Ctrl-C reaches the broker as well as Claude Code. Signal: unit 2. Fallback:
  give the child its own process group and make it the terminal's foreground
  group; decided there, before unit 3.
- *A long reply reaches the 1 MiB limit.* Signal: unit 1's measurement. If
  fewer than 10,000 one-token pieces fit, the documents say at what length a
  reply is cut, and the demo's prompts stay well under it.
- *A reply without streaming takes longer than the adapter's 15-second wait.*
  Interactive Claude Code streams (seen in the probe); the fixed prompt's reply
  is short. Signal: unit 6 and unit 10.
- *Claude Code's first-run settings change with an update.* Signal: unit 6
  shows a screen. The version probed is 2.1.337.
- *The real broker in the middle behaves differently from the probe's
  stand-in.* Signal: unit 6, before any document is written.
