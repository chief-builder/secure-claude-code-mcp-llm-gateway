"""The mock tool server listens on the port its address names, on loopback only."""

import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

import mock_mcp
from lab_address_sets import MINE, OTHER


def test_the_port_follows_the_addresses():
    assert (mock_mcp.HOST, mock_mcp.PORT) == ("127.0.0.1", int(MINE["mock_tools"].rsplit(":", 1)[1]))


def test_a_started_server_listens_on_the_port_in_its_file_and_on_loopback_only(tmp_path):
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    path = tmp_path / "addresses.json"
    path.write_text(json.dumps({**OTHER, "mock_tools": f"http://127.0.0.1:{port}"}))
    server = subprocess.Popen(
        [sys.executable, str(Path(mock_mcp.__file__)), "--addresses", str(path)],
        env={**os.environ, "MOCK_MCP_TOKEN": "synthetic-mock-credential-0001"},
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(100):
            try:
                socket.create_connection(("127.0.0.1", port), timeout=0.2).close()
                break
            except OSError:
                assert server.poll() is None
                time.sleep(0.1)
        else:
            raise AssertionError("the server did not start listening")
        # Not on the machine's other addresses: only loopback answers.
        name = socket.gethostname()
        others = {info[4][0] for info in socket.getaddrinfo(name, port, socket.AF_INET)} - {"127.0.0.1"}
        for address in others:
            try:
                socket.create_connection((address, port), timeout=0.5).close()
            except OSError:
                continue
            raise AssertionError("the server answered on an address that is not loopback")
    finally:
        server.terminate()
        server.wait(10)


@pytest.mark.parametrize("option", ["--adresses", "--addr", "--address"])
def test_a_misspelled_or_shortened_option_stops_the_server(option):
    result = subprocess.run([sys.executable, str(Path(mock_mcp.__file__)), option, "x.json"],
                            env={**os.environ, "MOCK_MCP_TOKEN": "synthetic-mock-credential-0001"},
                            capture_output=True, text=True, timeout=30)
    assert result.returncode == 2 and "unrecognized arguments" in result.stderr
