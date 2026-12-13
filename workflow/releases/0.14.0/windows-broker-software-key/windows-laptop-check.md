# The offline check on the Windows laptop, step by step

Unit 9 of the [plan](plan.md). Commands to copy into PowerShell on the Windows
laptop, one block at a time. It runs the broker's own code with the installed
Claude Code against stand-ins on the laptop: no lab, no key, no AWS, no sign-in.
Use an ordinary PowerShell window, not one opened "as administrator".

Needs `git`, `uv` and Claude Code, all on the laptop since 2026-12-12.

## 1. Get the task's branch

```powershell
git clone --branch windows-broker-software-key https://github.com/chief-builder/secure-claude-code-mcp-llm-gateway.git $HOME\scc-lab
cd $HOME\scc-lab
uv sync
```

## 2. Run the tests on the laptop

The same tests the Windows job in CI runs. Here they run as an ordinary user and
in a real console, which CI does not have.

```powershell
cd $HOME\scc-lab\components\broker
uv run python -m pytest -q -rs | Tee-Object $HOME\scc-lab\tests-broker.txt
```

```powershell
cd $HOME\scc-lab\components\oauth-as
uv run python -m pytest -q -rs tests\test_windows_private.py | Tee-Object $HOME\scc-lab\tests-files.txt
```

In CI the first ends with `250 passed, 69 skipped` and the second with `24 passed`.
On the laptop a few more are skipped (`249 passed, 70 skipped` and `21 passed, 3
skipped` on 2026-12-12): an ordinary user may not give a file away or make a
symbolic link.

## 3. A fixed prompt

```powershell
cd $HOME\scc-lab\components\broker
uv run python manual_broker_check.py | Tee-Object $HOME\scc-lab\check-text.txt
```

It should print `MOCK_OK — Local inference working`, then `Claude Code ended with
exit code 0`, and a line saying whether the request held your user name.

## 4. A fixed prompt with tools

```powershell
uv run python manual_broker_check.py --mcp | Tee-Object $HOME\scc-lab\check-mcp.txt
```

It should print `MCP tools: mcp__lab__lab_add, mcp__lab__lab_echo` and a line
starting `MOCK_TOOL_OK`.

## 5. A session you type in

```powershell
uv run python manual_broker_check.py --interactive
```

Claude Code opens in the window. Type `hello` and press Enter; the mock model
answers `MOCK_OK`. Then press Ctrl-C twice to leave. Afterwards, in the same
window:

```powershell
echo "the console still works"
Get-Process claude -ErrorAction SilentlyContinue
Get-ChildItem $env:TEMP -Filter llm-broker-*
```

The first line should be echoed normally, and the other two should print nothing:
no Claude Code is left running and no session folder is left.

## 6. Closing the window

Open a second PowerShell window and start a session in it:

```powershell
cd $HOME\scc-lab\components\broker
uv run python manual_broker_check.py --interactive
```

When Claude Code is showing, close that window with its X. Wait ten seconds. Then
in the first window:

```powershell
Get-Process claude -ErrorAction SilentlyContinue
Get-ChildItem $env:TEMP -Filter llm-broker-*
```

Both should print nothing.

## 7. Send back what you saw

```powershell
Get-Content $HOME\scc-lab\tests-broker.txt, $HOME\scc-lab\tests-files.txt, $HOME\scc-lab\check-text.txt, $HOME\scc-lab\check-mcp.txt | Set-Clipboard
```

Paste that, and say in your own words what happened in steps 5 and 6. The files
hold no token and no file's content; they can hold your user name inside a path.
