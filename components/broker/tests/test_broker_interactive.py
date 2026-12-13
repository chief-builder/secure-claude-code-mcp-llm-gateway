"""The broker's --interactive option: Claude Code on the terminal, for a person to type."""
import asyncio
import json
import logging
import os
import shlex
import sys
import time
from pathlib import Path

import httpx
import pytest

import broker
from test_broker_mcp import MCP_TOKEN, MODEL_TOKEN, json_reply

# These tests give the broker a Unix pseudo-terminal. Windows has none; its
# interactive session has tests of its own.
UNIX_TERMINAL = pytest.mark.skipif(sys.platform == "win32", reason="needs a Unix pseudo-terminal")
pytestmark = UNIX_TERMINAL
if sys.platform != "win32":
    import pty
    import termios
    import tty

RECORD = """
import json, os, sys, time
from pathlib import Path
config = Path(os.environ["CLAUDE_CONFIG_DIR"])
seeded = config / ".claude.json"
arguments = sys.argv[1:]
mcp = None
if "--mcp-config" in arguments:
    mcp = json.loads(Path(arguments[arguments.index("--mcp-config") + 1]).read_text())
Path(%(record)r).write_text(json.dumps({
    "arguments": arguments, "environment": dict(os.environ), "folder": os.getcwd(), "pid": os.getpid(),
    "seeded": json.loads(seeded.read_text()), "seeded_mode": seeded.stat().st_mode & 0o777,
    "files": sorted(str(path) for path in Path.cwd().rglob("*") if path.is_file()), "mcp": mcp,
    "own_session": os.getsid(0) == os.getpid(),
    "streams": [[os.fstat(n).st_dev, os.fstat(n).st_ino] for n in (0, 1, 2)]}))
time.sleep(%(sleep)r)
"""


def stand_in(tmp_path, body):
    """A program in place of `claude`. Its input is left alone, so it is whatever the broker gave it."""
    program, script = tmp_path / "client.py", tmp_path / "client"
    program.write_text(body)
    script.write_text(f"#!/bin/sh\nexec {shlex.quote(sys.executable)} {shlex.quote(str(program))} \"$@\"\n")
    script.chmod(0o700)
    return str(script)


def alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def ended(pid):
    """Whether this test's own child has ended, within two seconds.

    A killed child nobody waited for still has an entry on Linux, so `alive` would say yes.
    """
    for _ in range(100):
        try:
            if os.waitpid(pid, os.WNOHANG)[0] == pid:
                return True
        except ChildProcessError:
            return True
        time.sleep(0.02)
    return False


def session_with(tmp_path, *, mcp, lifetime=120, sleep=0, during=None, cancel=False, renew=None, ends=None):
    """Run `launch` with a stand-in Claude Code and a pseudo-terminal; return what happened."""
    record = tmp_path / "record.json"
    claude = stand_in(tmp_path, RECORD % {"record": str(record), "sleep": sleep})
    terminal, other_end = pty.openpty()
    before = termios.tcgetattr(terminal)

    async def check():
        session = broker.Session(MODEL_TOKEN, broker.ProofClient(), int(time.time()) + lifetime,
                                 mcp_token=MCP_TOKEN if mcp else None)
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda request: json_reply({}))) as client:
            task = asyncio.create_task(broker.launch(claude, "sonnet", session, client, text_only=True,
                                                     mcp_gateway=client if mcp else None, terminal=terminal,
                                                     renew=renew and (lambda: renew(session)),
                                                     ends=ends and session.expiry - lifetime + ends))
            if during is not None:
                async with asyncio.timeout(5):
                    while not record.exists() and not task.done():
                        await asyncio.sleep(0.01)
                during(terminal)
                if cancel:
                    task.cancel()
            async with asyncio.timeout(10):
                result = (await asyncio.gather(task, return_exceptions=True))[0]
        return session, result

    try:
        session, result = asyncio.run(check())
        return {"session": session, "result": result, "seen": json.loads(record.read_text()),
                "before": before, "after": termios.tcgetattr(terminal)}
    finally:
        os.close(terminal)
        os.close(other_end)


@pytest.mark.parametrize("mcp", [False, True], ids=["model only", "with the lab's tools"])
def test_claude_code_is_started_on_the_terminal_with_no_prompt_and_no_token(tmp_path, capfd, mcp):
    happened = session_with(tmp_path, mcp=mcp)
    seen, session = happened["seen"], happened["session"]
    assert happened["result"] == 0
    folder = Path(seen["folder"])
    tools = []
    if mcp:
        tools = ["--mcp-config", seen["arguments"][11], "--allowedTools", "mcp__lab"]
        assert Path(tools[1]).parent.resolve() == folder and Path(tools[1]).name == "mcp.json"
    # The whole command line: no --print, no prompt, and not "auto" permission mode.
    assert seen["arguments"] == [
        "--permission-mode", "default", "--tools", "", "--setting-sources", "", "--strict-mcp-config",
        "--disable-slash-commands", "--settings", '{"disableAllHooks":true}', *tools, "--model", "sonnet"]
    # The same terminal session as the broker, and its input and output. Claude Code's
    # error output goes to the screen too, not to wherever the broker's log is sent.
    assert not seen["own_session"]
    assert seen["streams"] == [[os.fstat(n).st_dev, os.fstat(n).st_ino] for n in (0, 1, 1)]
    assert os.fstat(1).st_ino != os.fstat(2).st_ino
    # The three first-run questions are answered, in the broker's own folder only.
    assert seen["seeded"] == {"hasCompletedOnboarding": True, "theme": "dark",
                              "projects": {str(folder.resolve()): {"hasTrustDialogAccepted": True}}}
    assert seen["seeded_mode"] == 0o600
    assert seen["files"] == sorted(str(folder / name) for name in ["config/.claude.json"] + ["mcp.json"] * mcp)
    assert not folder.exists()
    # Claude Code holds the session secret and neither gateway token.
    environment = seen["environment"]
    assert environment["ANTHROPIC_AUTH_TOKEN"] == session.secret
    assert environment["CLAUDE_CODE_DISABLE_OFFICIAL_MARKETPLACE_AUTOINSTALL"] == "1"
    everything = json.dumps(seen)
    assert MODEL_TOKEN not in everything and MCP_TOKEN not in everything
    if mcp:
        assert seen["mcp"]["mcpServers"]["lab"]["headers"] == {"Authorization": f"Bearer {session.secret}"}
    assert "This session ends at" in capfd.readouterr().out


def test_the_session_ends_when_the_token_does_and_the_terminal_is_put_back(tmp_path, capfd, caplog):
    caplog.set_level(logging.INFO)
    started = time.time()
    # Claude Code changes the terminal's settings; the stand-in cannot, so the test does.
    happened = session_with(tmp_path, mcp=False, lifetime=2, sleep=60, during=tty.setraw)
    # At the token's end, not a minute after it as for a fixed prompt.
    assert happened["result"] == 0 and time.time() - started < 8
    assert happened["after"] == happened["before"]
    assert not alive(happened["seen"]["pid"]) and not Path(happened["seen"]["folder"]).exists()
    assert not happened["session"].active
    assert "This session is over: its token has expired" in capfd.readouterr().out
    assert sum("event=session_ended" in record.getMessage() for record in caplog.records) == 1


def test_a_broker_stopped_from_outside_stops_claude_code_and_puts_the_terminal_back(tmp_path, capfd, caplog):
    caplog.set_level(logging.INFO)
    happened = session_with(tmp_path, mcp=False, sleep=60, during=tty.setraw, cancel=True)
    assert isinstance(happened["result"], asyncio.CancelledError)
    assert happened["after"] == happened["before"]
    assert not alive(happened["seen"]["pid"]) and not Path(happened["seen"]["folder"]).exists()
    # Not the planned end: no line saying so, no such event.
    assert "session is over" not in capfd.readouterr().out
    assert not any("session_ended" in record.getMessage() for record in caplog.records)


def test_a_fixed_prompt_still_gets_its_minute_after_the_token_ends(tmp_path, monkeypatch):
    limits = []
    real = asyncio.timeout
    monkeypatch.setattr(broker.asyncio, "timeout", lambda delay: limits.append(delay) or real(delay))
    claude = stand_in(tmp_path, "")

    async def check():
        session = broker.Session(MODEL_TOKEN, broker.ProofClient(), int(time.time()) + 100)
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda request: json_reply({}))) as client:
            return await broker.launch(claude, "sonnet", session, client)

    assert asyncio.run(check()) == 0
    assert any(155 < limit <= 160 for limit in limits)


class Stream:
    def __init__(self, terminal):
        self.terminal = terminal

    def isatty(self):
        return self.terminal

    def write(self, text):
        return len(text)

    def flush(self):
        pass


@pytest.mark.parametrize(("typing", "screen"), [(False, True), (True, False), (False, False)],
                         ids=["input is not a terminal", "output is not a terminal", "neither is"])
def test_interactive_without_a_terminal_is_refused_before_any_sign_in(tmp_path, monkeypatch, capsys, typing, screen):
    monkeypatch.setattr(broker, "acquire", lambda *_: pytest.fail("Signed in without a terminal"))
    monkeypatch.setattr(sys, "argv", ["broker.py", str(tmp_path), "--keycloak-ca", "a", "--as-ca", "b",
                                      "--gateway-ca", "c", "--interactive"])
    monkeypatch.setattr(sys, "stdin", Stream(typing))
    monkeypatch.setattr(sys, "stdout", Stream(screen))
    with pytest.raises(SystemExit) as stopped:
        broker.main()
    assert stopped.value.code == 2 and "needs a terminal" in capsys.readouterr().err


def test_a_second_stop_while_claude_code_is_slow_to_leave_still_cleans_up(tmp_path):
    record = tmp_path / "record.json"
    # A Claude Code that ignores the polite request to stop.
    body = "import signal\nsignal.signal(signal.SIGTERM, signal.SIG_IGN)\n" + RECORD % {"record": str(record), "sleep": 60}
    claude = stand_in(tmp_path, body)
    terminal, other_end = pty.openpty()
    before = termios.tcgetattr(terminal)

    async def check():
        session = broker.Session(MODEL_TOKEN, broker.ProofClient(), int(time.time()) + 120)
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda request: json_reply({}))) as client:
            task = asyncio.create_task(broker.launch(claude, "sonnet", session, client, terminal=terminal))
            async with asyncio.timeout(5):
                while not record.exists():
                    await asyncio.sleep(0.01)
            tty.setraw(terminal)
            task.cancel()
            await asyncio.sleep(0.3)
            task.cancel()
            assert isinstance((await asyncio.gather(task, return_exceptions=True))[0], asyncio.CancelledError)

    try:
        asyncio.run(check())
        assert termios.tcgetattr(terminal) == before
        pid = json.loads(record.read_text())["pid"]
        assert ended(pid)
    finally:
        os.close(terminal)
        os.close(other_end)


@pytest.mark.parametrize("log_on_terminal", [True, False], ids=["log on the terminal", "log sent elsewhere"])
def test_log_lines_are_kept_off_the_screen_claude_code_draws_on(tmp_path, monkeypatch, caplog, log_on_terminal):
    caplog.set_level(logging.INFO)
    monkeypatch.setattr(broker.os, "isatty", lambda number: log_on_terminal)
    during = []

    def while_running(_terminal):
        broker.audit("written_during_the_session", "request-1")
        during.append(sum("written_during_the_session" in record.getMessage() for record in caplog.records))

    session_with(tmp_path, mcp=False, during=while_running, sleep=0.5)
    # Held until Claude Code has left the terminal, then written once. Never lost.
    assert during == [0 if log_on_terminal else 1]
    assert sum("written_during_the_session" in record.getMessage() for record in caplog.records) == 1


def test_held_log_lines_are_written_when_the_session_fails(caplog):
    caplog.set_level(logging.INFO)
    with pytest.raises(OSError), broker.held_log(True):
        broker.audit("before_the_failure", "request-1")
        raise OSError
    assert sum("before_the_failure" in record.getMessage() for record in caplog.records) == 1


def test_a_fixed_prompt_writes_its_log_lines_as_they_happen(tmp_path, monkeypatch):
    asked, real = [], broker.held_log
    monkeypatch.setattr(broker, "held_log", lambda hold: asked.append(hold) or real(hold))
    monkeypatch.setattr(broker.os, "isatty", lambda number: True)
    claude = stand_in(tmp_path, "")

    async def check():
        session = broker.Session(MODEL_TOKEN, broker.ProofClient(), int(time.time()) + 100)
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda request: json_reply({}))) as client:
            return await broker.launch(claude, "sonnet", session, client)

    assert asyncio.run(check()) == 0 and asked == [False]


def test_a_claude_code_that_has_left_is_not_signalled(tmp_path, monkeypatch):
    # Its process number may by then belong to another program.
    signalled = []
    monkeypatch.setattr(broker.os, "kill", lambda pid, how: signalled.append((pid, how)))
    assert session_with(tmp_path, mcp=False)["result"] == 0
    assert signalled == []
