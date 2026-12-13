# The live run: a Windows laptop against an AWS host

Unit 13 of the [plan](plan.md), on 2026-12-12 and 2026-12-13 (the evening ran past
midnight). The owner was at both machines and ran every `aws` command.

**Machines.** The owner's Mac created the host, from a fresh clone of this branch
at commit `f5678d1`, which the host cloned as well. The owner's Windows 11 laptop
(Windows PowerShell 5.1 in Windows Terminal, an ordinary user, Python 3.14 from
`uv`, Claude Code 2.1.341) joined as the second machine, by
[the Windows page](../../../../deploy/aws/README-windows.md). Both were behind one
router, so the host admitted one address. The laptop signed in as
`synthetic-analyst`. The mock model answered; Bedrock was not called.

## What was run, and what it showed

| | Result |
|---|---|
| The page's steps 1 to 4 on the laptop: keys, public values, the host's identity, tunnels, certificate files, health checks | Every block ran as written. The tunnel key's fingerprint was the same on both machines, and the host's fingerprint the same from AWS, from the Mac and from the laptop. All four services answered through the tunnels. |
| The broker with `--mcp-gateway-ca`, a fixed prompt | `MCP tools: mcp__lab__lab_add, mcp__lab__lab_echo`, then `MOCK_TOOL_OK`. The first sign-in and token exchange from Windows. |
| The broker without it, a fixed prompt | `MOCK_OK — Local inference working`. Run without `--text-only`; the text-only profile ran on the laptop offline only (see [the outcome page](outcome.md)). |
| `--interactive` with the tools | A typed message was answered at 11:32 PM and another at 11:43 PM. The broker's log has three `session_renewed` lines between them; the first tokens lasted five minutes. After Ctrl-C twice the console worked, with no `claude` process and no session folder. |
| Closing the tab of a session of the real `broker.py` | No `claude` process and no session folder ten seconds later. |
| The host's logs, read from the Mac with the session's administrator key | Authorization server: 17 `exchange_succeeded`. Model gateway: 9 `invocation_succeeded`. MCP gateway: 4 `tools_listed`, 4 `tool_called`, each `subject=synthetic-gateway-subject-02 tool=lab_echo`; two request IDs are the ones in the laptop's broker log. Event names and IDs only. |
| Deleting | `Stack deleted`, and the seven "what is left" commands printed nothing. The session's files were removed on both machines. |

## What the run found

- **Claude Code asked whether it trusts the session folder, every time.** The
  broker answers that in advance by naming the folder in Claude Code's
  configuration. It named it with backslashes; Claude Code on Windows looks it up
  with forward slashes, with the drive letter in either case (read from the
  configuration it wrote after the owner said yes). Fixed in commit `3943dc7`
  (`project_names` in `broker.py`); the owner pulled it and the next session went
  straight to the prompt. The host was still at `f5678d1`: the fix is on the
  laptop's side only.
- **In Windows PowerShell 5.1 a log sent to a file with `2>` has its first line
  wrapped in an error record.** The rest is intact. The page says so now.
- Whether `--ssl-no-revoke` is needed for the page's `curl.exe` lines was not
  learned: they ran with it and passed.

## By hand on the laptop, after the host was deleted

With a throwaway client key made by `init-client`, and
[`windows_key_check.py`](windows_key_check.py), which calls the broker's own
reader and prints its reason (the broker prints none):

| The client folder | The broker's reader |
|---|---|
| As `init-client` made it | `ACCEPTED` |
| Reached through a junction | `REFUSED: Expected an owner-only lab key directory` |
| With an entry for Everyone added | `REFUSED`, same words; `ACCEPTED` again once removed |
| Set to take entries from the folder above | `REFUSED`, same words |

`broker.py ... --secure-signer x` printed `--secure-signer is not available on
Windows yet: there is no signing helper for it.` and nothing else; exit code 1.

## Not covered

- A fixed prompt with `--text-only` against the host, and real Bedrock.
- A sign-out or a shutdown during a session.
- Windows 10, Windows on ARM, `cmd.exe`, PowerShell 7, a user folder with a space.
- An administrator's PowerShell window.
