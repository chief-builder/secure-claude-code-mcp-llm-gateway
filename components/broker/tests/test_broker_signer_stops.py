"""A signing helper that stops during a session is named, and never taken for the person stopping the broker.

The broker's real `main` and the real helper client, with a stand-in for the helper. The
first tests replace the session by a few lines, so they run on Windows too.
"""

import asyncio
import json
import os
import sys
import threading
import time
import types

import pytest

import broker
import broker_reasons
from test_broker_interactive import UNIX_TERMINAL
from test_broker_interactive import stand_in as claude_stand_in
from test_broker_reasons import CANARY, UNIX, started  # noqa: F401 - a fixture
from test_hardware_signer_stand_in import stand_in as helper_stand_in

if sys.platform != "win32":
    import pty
    import termios

STOPPED = broker_reasons.REASONS["signer_stopped"]


@pytest.fixture
def helper(tmp_path):
    folder = tmp_path / "helper"
    folder.mkdir()
    signer, _ = helper_stand_in(folder, "not json")
    yield signer
    signer.close()


def in_session(started, helper, body, renewal=None):  # noqa: F811
    """Everything before Claude Code is done, with the helper holding the key."""
    started.in_session(body)
    started.cas["mcp_gateway"] = None
    started.patch.setattr(broker, "acquire", lambda args, proof: (CANARY, None, helper, renewal))


def stopped_by_hand(started):  # noqa: F811
    """Run `main`, which must end as it does for a person, with nothing said."""
    started.patch.setattr(sys, "argv", ["broker.py", "dir", "--keycloak-ca", "a", "--as-ca", "b", "--gateway-ca", "c"])
    assert broker.main() == 130
    printed = started.capfd.readouterr().err
    assert "The broker stopped" not in printed and "Traceback" not in printed
    assert "event=session_cancelled" in started.caplog.text and "Traceback" not in started.caplog.text


def test_a_helper_that_stops_is_the_reason(started, helper):  # noqa: F811
    async def session(*_):
        helper.process.kill()
        await asyncio.sleep(10)
    in_session(started, helper, session)
    assert started.stops() == STOPPED


def test_a_helper_that_stops_stays_the_reason_when_clearing_up_fails(started, helper):  # noqa: F811
    async def session(*_):
        helper.process.kill()
        try:
            await asyncio.sleep(10)
        finally:
            raise OSError(CANARY)
    in_session(started, helper, session)
    assert started.stops() == STOPPED


def test_a_helper_that_dies_of_the_same_ctrl_c_does_not_break_off_the_clearing_up(started, helper):  # noqa: F811
    cleared = []

    async def session(*_):
        # A terminal sends Ctrl-C to the broker and the helper alike.
        asyncio.current_task().cancel()
        helper.process.kill()
        try:
            await asyncio.sleep(10)
        finally:
            await asyncio.sleep(0.6)
            cleared.append(True)
    in_session(started, helper, session)
    stopped_by_hand(started)
    assert cleared == [True]


def test_a_ctrl_c_that_reaches_the_helper_first_stops_the_run_only_once():
    async def check():
        async def session():
            try:
                await asyncio.sleep(10)
            finally:
                await asyncio.sleep(0.5)
                cleared.append(True)

        def gone():
            # The watcher sees the helper gone; the broker hears of the Ctrl-C a moment later.
            asyncio.get_running_loop().call_later(0.03, run.cancel)
            return 1
        cleared = []
        run = asyncio.create_task(session())
        await asyncio.sleep(0)
        helper = types.SimpleNamespace(process=types.SimpleNamespace(poll=gone))
        watch = asyncio.create_task(broker.supervise_signer(helper, run))
        await asyncio.wait({run})
        assert run.cancelled() and run.cancelling() == 1 and cleared == [True]
        watch.cancel()
    asyncio.run(check())


def test_a_person_who_stops_the_broker_after_the_helper_stopped_is_believed(started, helper):  # noqa: F811
    async def session(*_):
        helper.process.kill()
        try:
            await asyncio.sleep(10)
        finally:
            asyncio.current_task().cancel()
            await asyncio.sleep(1)
    in_session(started, helper, session)
    stopped_by_hand(started)


# --- with the real session and a stand-in Claude Code ---

REQUEST = """
import os, sys, urllib.request
request = urllib.request.Request(os.environ["ANTHROPIC_BASE_URL"] + "/v1/messages", method="POST",
    data=b'{"model":"sonnet","max_tokens":8,"messages":[{"role":"user","content":"x"}]}',
    headers={"authorization": "Bearer " + os.environ["ANTHROPIC_AUTH_TOKEN"], "content-type": "application/json",
             "anthropic-version": "2023-06-01"})
try:
    urllib.request.build_opener(urllib.request.ProxyHandler({})).open(request, timeout=8)
except urllib.error.HTTPError as refused:
    sys.exit(refused.code == 503)
sys.exit(7)
"""


@UNIX
def test_a_helper_that_answers_wrongly_is_the_reason_even_if_claude_code_leaves_first(
        started, helper, tmp_path):  # noqa: F811
    claude = claude_stand_in(tmp_path, REQUEST)
    in_session(started, helper, None)
    started.patch.setattr(broker.shutil, "which", lambda _: claude)

    async def unseen(proof, owner):
        # The watcher is too slow: Claude Code has left before it looks.
        await asyncio.sleep(30)
    started.patch.setattr(broker, "supervise_signer", unseen)
    assert started.stops() == STOPPED
    assert "event=signer_unavailable" in started.caplog.text


@UNIX_TERMINAL
def test_a_helper_that_stops_while_an_ended_session_is_cleared_up_changes_nothing(
        started, helper, tmp_path):  # noqa: F811
    """The broker ends the session because its token has expired; then the helper stops."""
    claude = claude_stand_in(tmp_path, "import time\ntime.sleep(30)\n")
    in_session(started, helper, None)
    started.patch.setattr(broker.shutil, "which", lambda _: claude)

    async def verified(*_):
        return int(time.time()) + 2
    started.patch.setattr(broker, "verified", verified)
    cleared = []

    class SlowToStop(broker.BrokerServer):
        async def shutdown(self, sockets=None):
            helper.process.kill()
            await asyncio.sleep(0.6)
            await super().shutdown(sockets)
            cleared.append(True)
    started.patch.setattr(broker, "BrokerServer", SlowToStop)
    terminal, other_end = pty.openpty()
    try:
        started.patch.setattr(sys, "stdin", types.SimpleNamespace(isatty=lambda: True, fileno=lambda: terminal))
        started.patch.setattr(sys.stdout, "isatty", lambda: True, raising=False)
        started.patch.setattr(sys, "argv", ["broker.py", "dir", "--keycloak-ca", "a", "--as-ca", "b",
                                            "--gateway-ca", "c", "--interactive"])
        assert broker.main() == 0 and cleared == [True]
    finally:
        os.close(terminal)
        os.close(other_end)
    printed = started.capfd.readouterr()
    assert "its token has expired." in printed.out and "The broker stopped" not in printed.err
    assert "Traceback" not in started.caplog.text


@UNIX
def test_a_helper_that_stops_after_claude_code_has_left_does_not_cost_the_reply(
        started, helper, tmp_path):  # noqa: F811
    lines = [{"type": "system", "subtype": "init", "tools": []},
             {"type": "result", "subtype": "success", "is_error": False, "result": "THE REPLY"}]
    claude = claude_stand_in(tmp_path, f"for line in {[json.dumps(line) for line in lines]!r}:\n    print(line)\n")
    in_session(started, helper, None)
    started.patch.setattr(broker, "acquire", lambda args, proof: (CANARY, CANARY, helper, None))
    started.patch.setattr(broker.shutil, "which", lambda _: claude)
    read_report = broker.read_report

    async def still_held_open(stream, report):
        # Something Claude Code started holds its output open after it has left.
        await read_report(stream, report)
        await asyncio.sleep(0.3)
        helper.process.kill()
        await asyncio.sleep(0.8)
    started.patch.setattr(broker, "read_report", still_held_open)
    started.patch.setattr(sys, "argv", ["broker.py", "dir", "--keycloak-ca", "a", "--as-ca", "b", "--gateway-ca", "c",
                                        "--mcp-gateway-ca", "d"])
    assert broker.main() == 0
    assert "THE REPLY" in started.capfd.readouterr().out


@pytest.mark.parametrize("how", ["stops", "answers wrongly"])
@UNIX_TERMINAL
def test_an_interactive_session_ends_with_the_same_reason_and_the_terminal_put_back(
        started, helper, tmp_path, how):  # noqa: F811
    record = tmp_path / "started"
    claude = claude_stand_in(tmp_path, f"import time\nopen({str(record)!r}, 'w').close()\ntime.sleep(30)\n")
    renewal = types.SimpleNamespace(ends=int(time.time()) + 3600, close=lambda: None)
    in_session(started, helper, None, renewal)
    started.patch.setattr(broker.shutil, "which", lambda _: claude)
    terminal, other_end = pty.openpty()
    before = termios.tcgetattr(terminal)
    started.patch.setattr(sys, "stdin", types.SimpleNamespace(isatty=lambda: True, fileno=lambda: terminal))
    started.patch.setattr(sys.stdout, "isatty", lambda: True, raising=False)
    started.options = ["--interactive"]
    sessions = []

    class Session(broker.Session):
        def __init__(self, *args, **options):
            super().__init__(*args, **options)
            sessions.append(self)
    started.patch.setattr(broker, "Session", Session)

    def fail():
        while not record.exists():
            time.sleep(0.02)
        if how == "stops":
            helper.process.kill()
        else:
            with pytest.raises(broker.Failure):
                asyncio.run(broker.sign(sessions[0], broker.GATEWAY, CANARY))
    thread = threading.Thread(target=fail, daemon=True)
    try:
        thread.start()
        began = time.time()
        assert started.stops() == STOPPED
        assert time.time() - began < 8
        assert termios.tcgetattr(terminal) == before
        assert not sessions[0].active
    finally:
        thread.join(timeout=5)
        os.close(terminal)
        os.close(other_end)
