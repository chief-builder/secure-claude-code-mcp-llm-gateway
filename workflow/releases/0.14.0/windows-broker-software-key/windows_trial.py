"""A trial for a Windows laptop: does Claude Code obey the settings the broker gives it?

Needs Python 3.12 or newer and an installed Claude Code. Nothing else: no lab, no
keys, no network beyond this machine. It starts a stand-in model server on
127.0.0.1, runs `claude` against it four times the way the broker does, and prints
a report. The report holds no token and no file's content; it does hold file names
and Claude Code's own error text, so read it before passing it on.

    python windows_trial.py
"""

import asyncio
import json
import os
import platform
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

REPLY = "TRIAL_OK - Windows trial"
PROMPT = "Reply with the synthetic lab response."
UNIX_ENV = ("HOME", "PATH", "USER", "LOGNAME", "SHELL", "TERM", "LANG", "LC_ALL", "TMPDIR")
WINDOWS_ENV = ("PATH", "PATHEXT", "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "TEMP", "TMP",
               "USERPROFILE", "HOMEDRIVE", "HOMEPATH", "USERNAME", "APPDATA", "LOCALAPPDATA",
               "PROGRAMDATA", "PROGRAMFILES", "PROGRAMFILES(X86)", "COMMONPROGRAMFILES")
SEEN = []


def event(kind, data):
    return f"event: {kind}\ndata: {json.dumps(data)}\n\n".encode()


class Model(BaseHTTPRequestHandler):
    secret = work = None

    def log_message(self, *args):
        pass

    def do_GET(self):
        SEEN.append({"method": "GET", "path": self.path.split("?")[0]})
        self.send_error(404)

    do_HEAD = do_GET

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("content-length", 0)))
        seen = {"method": "POST", "path": self.path.split("?")[0],
                "token is the throwaway one": self.headers.get("authorization") == f"Bearer {self.secret}",
                "x-api-key sent": "x-api-key" in self.headers}
        SEEN.append(seen)
        try:
            request = json.loads(body)
            text = json.dumps(request)
            seen.update({"model": request.get("model"), "max_tokens": request.get("max_tokens"),
                         "tools offered": len(request.get("tools") or []),
                         "thinking asked": "thinking" in request, "stream": request.get("stream"),
                         "names the working folder": Path(self.work).name in text,
                         "names the user": (os.environ.get("USERNAME") or os.environ.get("USER") or "\0") in text})
        except ValueError:
            seen["body"] = "not JSON"
            request = {}
        if not self.path.startswith("/v1/messages") or "count_tokens" in self.path:
            self.send_error(404)
            return
        message = {"id": "msg_trial", "type": "message", "role": "assistant", "model": request.get("model"),
                   "content": [], "stop_reason": None, "stop_sequence": None,
                   "usage": {"input_tokens": 10, "output_tokens": 0}}
        if not request.get("stream"):
            message.update(content=[{"type": "text", "text": REPLY}], stop_reason="end_turn")
            data = json.dumps(message).encode()
            self.send_response(200)
            self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        self.send_response(200)
        self.send_header("content-type", "text/event-stream")
        self.send_header("connection", "close")
        self.end_headers()
        for part in (
            event("message_start", {"type": "message_start", "message": message}),
            event("content_block_start", {"type": "content_block_start", "index": 0,
                                          "content_block": {"type": "text", "text": ""}}),
            event("content_block_delta", {"type": "content_block_delta", "index": 0,
                                          "delta": {"type": "text_delta", "text": REPLY}}),
            event("content_block_stop", {"type": "content_block_stop", "index": 0}),
            event("message_delta", {"type": "message_delta", "usage": {"output_tokens": 8},
                                    "delta": {"stop_reason": "end_turn", "stop_sequence": None}}),
            event("message_stop", {"type": "message_stop"}),
        ):
            self.wfile.write(part)
        self.wfile.flush()
        self.close_connection = True


def arguments(claude, extra=()):
    return [claude, "--print", "--no-session-persistence", "--tools", "", "--setting-sources", "",
            "--strict-mcp-config", "--disable-slash-commands", "--settings", '{"disableAllHooks":true}',
            *extra, "--model", "lab-claude-text", "--", PROMPT]


def environment(names, url, secret, config):
    upper = {key.upper(): value for key, value in os.environ.items()}
    env = {name: upper[name] for name in names if name in upper}
    env.update(ANTHROPIC_BASE_URL=url, ANTHROPIC_AUTH_TOKEN=secret, CLAUDE_CONFIG_DIR=str(config),
               CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1", DISABLE_TELEMETRY="1",
               DISABLE_ERROR_REPORTING="1", DISABLE_AUTOUPDATER="1",
               CLAUDE_CODE_DISABLE_OFFICIAL_MARKETPLACE_AUTOINSTALL="1",
               CLAUDE_CODE_MAX_OUTPUT_TOKENS="10000", MAX_THINKING_TOKENS="0",
               CLAUDE_CODE_DISABLE_THINKING="1", CLAUDE_CODE_MAX_RETRIES="0",
               CLAUDE_CODE_EFFORT_LEVEL="unset", CLAUDE_CODE_DISABLE_STRUCTURED_OUTPUTS="1",
               DISABLE_PROMPT_CACHING="1")
    return env


async def as_the_broker_does(command, env, work, own_pipe):
    """Start Claude Code asking for its report, and read the report from a pipe."""
    loop = asyncio.get_running_loop()
    if own_pipe:
        read_end, write_end = os.pipe()
        reader = asyncio.StreamReader(limit=4 * 1024 * 1024)
        await loop.connect_read_pipe(lambda: asyncio.StreamReaderProtocol(reader), os.fdopen(read_end, "rb", 0))
        output = {"stdout": write_end}
    else:
        output = {"stdout": asyncio.subprocess.PIPE}
    try:
        process = await asyncio.create_subprocess_exec(
            *command, cwd=work, env=env, stdin=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL, **output)
    finally:
        if own_pipe:
            os.close(write_end)
    if not own_pipe:
        reader = process.stdout
    found = {"lines": 0}
    while line := await reader.readline():
        found["lines"] += 1
        try:
            item = json.loads(line)
        except ValueError:
            continue
        if isinstance(item, dict) and item.get("type") == "system" and item.get("subtype") == "init":
            found["tools Claude Code lists"] = item.get("tools")
            found["MCP servers it lists"] = item.get("mcp_servers")
        if isinstance(item, dict) and item.get("type") == "result":
            found["reply"], found["marked as error"] = item.get("result"), item.get("is_error")
    found["exit code"] = await process.wait()
    return found


def one_trial(name, claude, url, secret):
    """Runs in a child Python, so that a trial that hangs can be ended."""
    with tempfile.TemporaryDirectory(prefix="broker-trial-") as directory:
        work = Path(directory)
        config = work / "config"
        config.mkdir()
        names = UNIX_ENV if name == "A" else WINDOWS_ENV + UNIX_ENV
        env = environment(names, url, secret, config)
        if name in "AB":
            done = subprocess.run(arguments(claude), cwd=work, env=env, stdin=subprocess.DEVNULL,
                                  capture_output=True, timeout=60)
            result = {"exit code": done.returncode,
                      "output": done.stdout.decode("utf-8", "replace")[:300],
                      "error output": done.stderr.decode("utf-8", "replace")[:600]}
        else:
            command = arguments(claude, ("--output-format", "stream-json", "--verbose"))
            result = asyncio.run(asyncio.wait_for(as_the_broker_does(command, env, work, name == "C"), 60))
            result["event loop"] = type(asyncio.new_event_loop()).__name__
        result["files Claude Code made in its configuration folder"] = sorted(
            str(path.relative_to(config)) for path in config.rglob("*") if path.is_file())[:40]
        result["other files it made in the working folder"] = sorted(
            str(path.relative_to(work)) for path in work.rglob("*")
            if path.is_file() and config not in path.parents)[:40]
    print(json.dumps(result))


def stamps():
    home = Path.home()
    found = {}
    for path in (home / ".claude.json", home / ".claude" / "settings.json", home / ".claude"):
        try:
            found[path.name] = path.stat().st_mtime_ns
        except OSError:
            found[path.name] = None
    return found


def main():
    if len(sys.argv) == 6 and sys.argv[1] == "--trial":
        Model.work = "unused"
        return one_trial(sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5])
    print("== machine")
    print("system:", platform.system(), platform.release(), platform.machine())
    print("python:", platform.python_version())
    claude = shutil.which("claude")
    if claude is None:
        print("claude: not found on PATH. Install Claude Code, open a new PowerShell, and run this again.")
        return 1
    print("claude program file:", Path(claude).name)
    try:
        version = subprocess.run([claude, "--version"], capture_output=True, timeout=30, stdin=subprocess.DEVNULL)
        print("claude --version:", version.stdout.decode("utf-8", "replace").strip()[:80], "| exit", version.returncode)
    except (OSError, subprocess.SubprocessError) as error:
        print("claude --version failed:", type(error).__name__, str(error)[:200])
    print("variables set here, of those the broker could pass on:",
          ", ".join(name for name in WINDOWS_ENV + UNIX_ENV
                    if name in {key.upper() for key in os.environ}))
    print("CLAUDE_CODE_GIT_BASH_PATH set:", "CLAUDE_CODE_GIT_BASH_PATH" in os.environ,
          "| bash on PATH:", shutil.which("bash") is not None, "| git on PATH:", shutil.which("git") is not None)

    secret = secrets.token_urlsafe(24)
    Model.secret = secret
    Model.work = "broker-trial-"
    server = ThreadingHTTPServer(("127.0.0.1", 0), Model)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_address[1]}"
    before = stamps()
    trials = {"A": "the variables the broker passes on today (a Mac's)",
              "B": "with Windows' own variables added",
              "C": "asking for the report, read from a pipe the broker makes (as on a Mac)",
              "D": "asking for the report, read from a pipe Python makes"}
    for name, what in trials.items():
        print(f"\n== trial {name}: {what}")
        del SEEN[:]
        try:
            done = subprocess.run([sys.executable, __file__, "--trial", name, claude, url, secret],
                                  capture_output=True, timeout=90, stdin=subprocess.DEVNULL)
            text = done.stdout.decode("utf-8", "replace").strip()
            try:
                for key, value in json.loads(text.splitlines()[-1]).items():
                    print(f"{key}: {value}")
            except (ValueError, IndexError):
                print("the trial itself failed:", done.stderr.decode("utf-8", "replace").strip()[-600:])
        except subprocess.TimeoutExpired:
            print("no end after 90 seconds; stopped")
        print("requests the stand-in model saw:", len(SEEN))
        for seen in SEEN:
            print("  ", seen)
    after = stamps()
    print("\n== the person's own Claude Code settings")
    for name in before:
        print(f"{name}: {'absent' if before[name] is None and after[name] is None else 'unchanged' if before[name] == after[name] else 'CHANGED during the trial'}")
    server.shutdown()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
