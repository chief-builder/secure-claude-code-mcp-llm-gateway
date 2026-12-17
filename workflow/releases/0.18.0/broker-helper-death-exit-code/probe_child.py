"""The broker's real `main` and helper client, with stand-ins for the helper, sign-in, servers and Claude Code."""
import os
import shlex
import signal
import sys
import tempfile
import threading
import time
from pathlib import Path

import httpx

import broker

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "components/broker/tests"))
import test_hardware_signer_stand_in as helper_stand_in  # noqa: E402

how, interactive = sys.argv[1], sys.argv[2] == "interactive"
held = {}


def program(path, command):
    path.write_text(f"#!/bin/sh\nexec {command}\n")
    path.chmod(0o700)
    return str(path)


class Renewal:
    ends = int(time.time()) + 3600

    def close(self):
        pass


class Session(broker.Session):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        held["session"] = self


def acquire(_, proof):
    held["proof"] = proof
    return "synthetic-token", None, proof, Renewal() if interactive else None


async def verified(*_):
    return int(time.time()) + 280


def act():
    time.sleep(1.5)
    if how == "kill":
        held["proof"].process.kill()
    elif how == "bad":
        try:
            held["proof"].sign(broker.GATEWAY, "synthetic-token")
        except ValueError:
            held["session"].active = False
    elif how == "term":
        os.kill(os.getpid(), signal.SIGTERM)
    elif how == "int":
        # As a terminal sends Ctrl-C: to the broker and the helper alike.
        os.killpg(0, signal.SIGINT)


with tempfile.TemporaryDirectory() as name:
    folder = Path(name)
    _, arguments, _ = helper_stand_in.written(folder, "not json")
    helper = program(folder / "signer", " ".join(map(shlex.quote, arguments)))
    claude = program(folder / "claude", "sleep 20")
    broker.acquire, broker.verified, broker.Session = acquire, verified, Session
    broker.https_client = lambda _: httpx.AsyncClient(
        transport=httpx.MockTransport(lambda _: httpx.Response(200)))
    threading.Thread(target=act, daemon=True).start()
    sys.argv = ["broker.py", name, "--keycloak-ca", "a", "--as-ca", "b", "--gateway-ca", "c",
                "--claude", claude, "--secure-signer", helper, *(["--interactive"] if interactive else [])]
    code = broker.main()
print("EXIT", code, flush=True)
