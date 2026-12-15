"""What only Windows does: ending Claude Code with what it started, hearing a request
to stop, and putting the console back. Each test runs the broker's own code; where it
needs a console or a request to stop, it runs it in a Python of its own."""

import asyncio
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest

import broker
from claude_stand_in import windows_stand_in

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows only")

# A stand-in for Claude Code that starts a second program at once, says who both are
# and where it runs, and then waits. %(first)s is run before anything else.
STAND_IN = """
import json, os, subprocess, sys, time
%(first)s
other = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
open(%(record)r, "w").write(json.dumps({"pids": [os.getpid(), other.pid], "folder": os.getcwd()}))
time.sleep(60)
"""

# The broker's own launch, as `run` wraps it: a request to stop cancels the task.
DRIVER = """
import asyncio, json, sys, time
import httpx
import broker, broker_windows

async def main(claude, interactive):
    loop, task = asyncio.get_running_loop(), asyncio.current_task()
    requests = broker_windows.StopRequests(lambda: loop.call_soon_threadsafe(task.cancel))
    try:
        session = broker.Session("token", broker.ProofClient(), int(time.time()) + 120)
        reply = lambda request: httpx.Response(200, json={})
        async with httpx.AsyncClient(transport=httpx.MockTransport(reply)) as client:
            return await broker.launch(claude, "sonnet", session, client,
                                       terminal=sys.stdin.fileno() if interactive else None)
    finally:
        requests.finished()

claude, result, interactive, stop_after = sys.argv[1], sys.argv[2], sys.argv[3] == "interactive", sys.argv[4]
before = broker_windows.console_modes()
print("ready", flush=True)
try:
    if stop_after:
        async def stopped():
            task = asyncio.create_task(main(claude, interactive))
            while not __import__("os").path.exists(stop_after) and not task.done():
                await asyncio.sleep(0.02)
            task.cancel()
            return await task
        code = asyncio.run(stopped())
    else:
        code = asyncio.run(main(claude, interactive))
except (KeyboardInterrupt, asyncio.CancelledError):
    code = 130
open(result, "w").write(json.dumps({"code": code, "before": before, "after": broker_windows.console_modes()}))
sys.exit(code)
"""


def running(pid):
    listed = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH", "/FO", "CSV"],
                            capture_output=True, text=True).stdout
    return f'"{pid}"' in listed


def gone(pids):
    until = time.monotonic() + 5
    while any(running(pid) for pid in pids) and time.monotonic() < until:
        time.sleep(0.1)
    return not any(running(pid) for pid in pids)


@pytest.mark.parametrize("cancel", [False, True], ids=["claude code ends", "the broker is told to stop"])
def test_nothing_claude_code_started_outlives_the_session_and_its_folder_is_removed(tmp_path, cancel):
    record = tmp_path / "record.json"
    body = STAND_IN % {"first": "", "record": str(record)}
    if not cancel:
        # The stand-in itself ends at once; the program it started is still there.
        body = body.rsplit("time.sleep(60)", 1)[0]
    claude = windows_stand_in(tmp_path, body)

    async def check():
        session = broker.Session("token", broker.ProofClient(), int(time.time()) + 120)
        reply = lambda request: httpx.Response(200, json={})  # noqa: E731
        async with httpx.AsyncClient(transport=httpx.MockTransport(reply)) as client:
            task = asyncio.create_task(broker.launch(claude, "sonnet", session, client))
            if cancel:
                async with asyncio.timeout(10):
                    while not record.exists() and not task.done():
                        await asyncio.sleep(0.02)
                await asyncio.sleep(0.2)
                task.cancel()
            async with asyncio.timeout(20):
                return (await asyncio.gather(task, return_exceptions=True))[0]

    result = asyncio.run(check())
    seen = json.loads(record.read_text())
    assert isinstance(result, asyncio.CancelledError) if cancel else result == 0
    assert gone(seen["pids"])
    assert not Path(seen["folder"]).exists() and not Path(seen["folder"]).parent.exists()


def test_claude_code_does_not_run_before_it_is_in_the_job(tmp_path, monkeypatch):
    import broker_windows
    record = tmp_path / "record.json"
    claude = windows_stand_in(tmp_path, (STAND_IN % {"first": "", "record": str(record)}).rsplit(
        "time.sleep(60)", 1)[0])
    add = broker_windows.Job.add

    def late(job, pid):
        # Long enough for a stand-in that was running to have started its second program.
        time.sleep(3)
        assert not record.exists()
        add(job, pid)
    monkeypatch.setattr(broker_windows.Job, "add", late)

    async def check():
        session = broker.Session("token", broker.ProofClient(), int(time.time()) + 120)
        reply = lambda request: httpx.Response(200, json={})  # noqa: E731
        async with httpx.AsyncClient(transport=httpx.MockTransport(reply)) as client:
            async with asyncio.timeout(30):
                return await broker.launch(claude, "sonnet", session, client)

    assert asyncio.run(check()) == 0
    assert gone(json.loads(record.read_text())["pids"])


def test_when_the_broker_is_ended_without_warning_windows_ends_claude_code(tmp_path):
    record = tmp_path / "record.json"
    process = driver(tmp_path, STAND_IN % {"first": "", "record": str(record)}, "fixed")
    try:
        until = time.monotonic() + 20
        while not record.exists() and process.poll() is None and time.monotonic() < until:
            time.sleep(0.05)
        assert record.exists(), "the stand-in did not start"
        time.sleep(0.3)
        # No request to stop: the broker has no chance to clear up.
        process.kill()
        process.wait(timeout=10)
    finally:
        if process.poll() is None:
            process.kill()
    assert gone(json.loads(record.read_text())["pids"])


def test_the_session_folder_is_private_to_the_user_while_claude_code_runs(tmp_path):
    record = tmp_path / "record.json"
    first = ("import windows_private\n"
             "private = [windows_private.is_private(os.getcwd(), True), "
             "windows_private.is_private(os.environ['CLAUDE_CONFIG_DIR'], True)]\n"
             f"open({str(tmp_path / 'private.json')!r}, 'w').write(json.dumps(private))")
    claude = windows_stand_in(tmp_path, (STAND_IN % {"first": first, "record": str(record)}).rsplit(
        "time.sleep(60)", 1)[0])

    async def check():
        session = broker.Session("token", broker.ProofClient(), int(time.time()) + 120)
        reply = lambda request: httpx.Response(200, json={})  # noqa: E731
        async with httpx.AsyncClient(transport=httpx.MockTransport(reply)) as client:
            async with asyncio.timeout(20):
                return await broker.launch(claude, "sonnet", session, client)

    assert asyncio.run(check()) == 0
    assert json.loads((tmp_path / "private.json").read_text()) == [True, True]


def driver(tmp_path, body, mode, stop_after="", **options):
    script = tmp_path / "driver.py"
    script.write_text(DRIVER)
    claude = windows_stand_in(tmp_path, body)
    return subprocess.Popen([sys.executable, str(script), claude, str(tmp_path / "result.json"), mode, stop_after],
                            cwd=Path(broker.__file__).parent, **options)


def test_ctrl_break_ends_the_broker_with_130_and_leaves_nothing_behind(tmp_path):
    import ctypes
    if not ctypes.windll.kernel32.GetConsoleCP():
        pytest.skip("this run has no console to send Ctrl-Break through")
    record = tmp_path / "record.json"
    process = driver(tmp_path, STAND_IN % {"first": "", "record": str(record)}, "fixed",
                     creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
    try:
        until = time.monotonic() + 20
        while not record.exists() and process.poll() is None and time.monotonic() < until:
            time.sleep(0.05)
        assert record.exists(), "the stand-in did not start"
        time.sleep(0.3)
        os.kill(process.pid, signal.CTRL_BREAK_EVENT)
        assert process.wait(timeout=20) == 130
    finally:
        if process.poll() is None:
            process.kill()
    seen = json.loads(record.read_text())
    assert json.loads((tmp_path / "result.json").read_text())["code"] == 130
    assert gone(seen["pids"])
    assert not Path(seen["folder"]).exists()


def test_after_an_interactive_session_is_stopped_the_console_is_as_it_was(tmp_path):
    record, stop = tmp_path / "record.json", tmp_path / "stop"
    # The stand-in changes how the console takes input, as a program that draws its own screen does.
    first = ("import ctypes\n"
             "k = ctypes.windll.kernel32\n"
             "k.GetStdHandle.restype = ctypes.c_void_p\n"
             "k.SetConsoleMode.argtypes = [ctypes.c_void_p, ctypes.c_uint32]\n"
             "changed = k.SetConsoleMode(k.GetStdHandle(ctypes.c_uint32(-10 & 0xFFFFFFFF)), 0)\n"
             f"open({str(tmp_path / 'changed.json')!r}, 'w').write(json.dumps(bool(changed)))")
    process = driver(tmp_path, STAND_IN % {"first": first, "record": str(record)}, "interactive", str(stop),
                     creationflags=subprocess.CREATE_NEW_CONSOLE)
    try:
        until = time.monotonic() + 20
        while not record.exists() and process.poll() is None and time.monotonic() < until:
            time.sleep(0.05)
        assert record.exists(), "the stand-in did not start"
        stop.write_text("now")
        process.wait(timeout=20)
    finally:
        if process.poll() is None:
            process.kill()
    result = json.loads((tmp_path / "result.json").read_text())
    assert json.loads((tmp_path / "changed.json").read_text()) is True
    assert result["code"] == 130
    assert result["before"][0] not in (None, 0)
    assert result["after"] == result["before"]
    assert gone(json.loads(record.read_text())["pids"])


def test_a_request_the_handler_does_not_know_is_left_to_windows():
    import broker_windows
    heard = []
    requests = broker_windows.StopRequests(lambda: heard.append("stop"), patience=0.1)
    try:
        # Ctrl-C is Python's own to turn into KeyboardInterrupt.
        assert requests.handler(0) == 0 and heard == []
        assert requests.handler(2) == 1 and heard == ["stop"]
    finally:
        requests.finished()


@pytest.mark.parametrize("what", ["cannot be put in the job", "cannot be let run"])
def test_a_claude_code_that_cannot_be_put_in_the_job_or_let_run_is_ended(monkeypatch, what):
    import broker_windows
    job = broker_windows.Job()
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"],
                             creationflags=broker_windows.START_SUSPENDED)
    try:
        if what == "cannot be put in the job":
            job.close()
            with pytest.raises(OSError):
                job.add(child.pid)
        else:
            monkeypatch.setattr(broker_windows._kernel(), "resume", lambda process: -1)
            with pytest.raises(OSError, match="could not be let run"):
                job.add(child.pid)
        # Ended by `add`: the job, which would end it too, is closed or still open.
        assert child.wait(timeout=5) == 1
    finally:
        child.kill()
        job.close()
