# The live run: the key in a Windows laptop's TPM, against an AWS host

Unit 6 of the [plan](plan.md), on 2026-12-13. The owner was at both machines and
ran every `aws` command.

**Machines.** The owner's Mac created the host from a fresh clone of this branch
at commit `a797337`, which the host cloned as well. The owner's Windows 11
laptop (Windows PowerShell 5.1 in Windows Terminal, an ordinary user, a TPM 2.0)
joined as the second machine, by
[the Windows page](../../../../deploy/aws/README-windows.md), and signed in as
`synthetic-analyst`. Both machines were behind one router, so the host admitted
one address. The mock model answered, and for the last run Claude Haiku 4.5 on
Amazon Bedrock. The helper was the
one built on the laptop for [the laptop check](laptop-check.md), at the same
commit.

## What was run, and what it showed

Every broker command had `--secure-signer` with the helper's path, as the page's
section "The key in the TPM" gives it.

| | Result |
|---|---|
| The page's steps 1 to 4 on the laptop | Every block ran as written. The tunnel key's fingerprint was the same on both machines; the host's fingerprint was the same from AWS's record of the host's console, from the Mac and from the laptop. |
| The broker with `--mcp-gateway-ca`, a fixed prompt | `event=hardware_signer_selected`, `login_succeeded`, `exchange_verified`, then `MCP tools: mcp__lab__lab_add, mcp__lab__lab_echo` and `MOCK_TOOL_OK`. Both gateways asked for a nonce once and were answered. |
| The broker without it, with `--text-only`, a fixed prompt | `MOCK_OK — Local inference working`. This is also the run that `windows-broker-loose-ends` asked for. |
| `--interactive` with the tools, kept past a renewal | The log has two `session_renewed` lines; after them, model requests and a tool call succeeded, each gateway asking for a new nonce first. The times the owner typed were not noted; the first tokens last five minutes. |
| The screen locked during that session | The session ended by itself: Claude Code was gone and the PowerShell prompt was back when the owner unlocked. The log's last line is `session_cancelled`, which is what the broker writes when the helper stops, on a Mac as well. |
| After the switch to Bedrock with tool use (the page's `use-bedrock.sh tool-use`, run on the host with the administrator's key): the broker with `--mcp-gateway-ca --text-only --model lab-claude-text`, a fixed prompt | `MCP tools: mcp__lab__lab_add, mcp__lab__lab_echo`, then the model's own words: ``The tool `lab_echo` returned: `LAB_TOOL_CALL` ``. A real model asked for the tool call; Claude Code made it through the broker and the MCP gateway. The host's gateway log has two `bedrock event=response` lines for the run's two model requests, and the MCP gateway's a `tool_called` line for the analyst and `lab_echo`. The laptop's three gateway request IDs are in the logs. |
| The host's logs before the switch, read from the Mac with the session's administrator key | Authorization server: 9 `exchange_succeeded` (five from three sign-ins, four from two renewals). Model gateway: 8 `invocation_succeeded`. MCP gateway: 2 `tools_listed`, 3 `tool_called`, each `subject=synthetic-gateway-subject-02 tool=lab_echo`. Three request IDs from the laptop's output are in them. Event names and IDs only. |

A first try of the broker, before the tunnels were open, printed
`hardware_signer_selected` and `session_failed` and opened no browser: the
helper had started and there was nothing to sign in to.

## What the run found

- **After a session that the broker ends, some keys print codes in that
  window.** Claude Code turns on a keyboard mode for itself and, stopped at
  once, does not turn it off. In that window Ctrl-Z then arrived as
  `^[[122;5u`. The helper, run by hand there, took that as a line that is not a
  request and ended with `secure_signer_unavailable`. In a new window the same
  keys ended it with nothing printed. The Windows page now says to use a new
  window; the keyboard mode is the broker's to put back and is on the roadmap's
  backlog as `console-keys-after-ended-session`.
- **A test of this task failed on the laptop and was fixed**, see
  [the laptop check](laptop-check.md). The host ran the commit before the fix;
  the two differ in that one test.

## Not covered

- A session a person types in with the real model, and a renewal with it.
- A sign-out or a shutdown during a session, and a closed window: the test that
  sends the helper the same request to stop passed on the TPM.
- A laptop without a TPM, or with it turned off: CI's machine has none, and the
  helper's refusal there is tested on every push.
- Windows 10, Windows on ARM, `cmd.exe`, PowerShell 7.

## Deleting

The owner's delete script printed `Stack deleted`, and the seven "what is left"
commands printed nothing. The session's files and the clone were removed from
the Mac; the owner removes the laptop's with the Windows page's step 6.
