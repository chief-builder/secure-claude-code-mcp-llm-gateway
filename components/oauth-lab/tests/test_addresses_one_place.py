"""The lab's addresses are written once, and every listener is on loopback."""

import re
from pathlib import Path

import lab_addresses

COMPONENTS = Path(__file__).resolve().parents[2]
SOURCES = [path for path in sorted(COMPONENTS.rglob("*.py"))
           if not {"tests", ".venv", ".env.native"} & set(path.parts)]
# The one module, and the second set that the tests use.
WRITTEN_HERE = ("lab_addresses.py", "lab_address_sets.py")
ADDRESS = re.compile(r"127\.0\.0\.1|localhost|https?://[\w.\[]|\b(808[0-3]|876[57])\b")


def test_no_lab_address_is_written_outside_the_one_module():
    assert len(SOURCES) > 20
    found = [f"{path.relative_to(COMPONENTS)}:{number}: {line.strip()}"
             for path in SOURCES if path.name not in WRITTEN_HERE
             for number, line in enumerate(path.read_text().splitlines(), 1)
             if ADDRESS.search(line)]
    assert found == []


def test_the_helper_is_written_for_todays_four_signing_addresses():
    source = (COMPONENTS / "broker" / "native" / "SecureSigner.swift").read_text()
    written = dict(re.findall(r'"(https://[^"]+)": (true|false)', source))
    assert written == {
        lab_addresses.DEFAULTS["keycloak"] + "/protocol/openid-connect/token": "false",
        lab_addresses.DEFAULTS["authorization_server"] + "/token": "false",
        lab_addresses.DEFAULTS["gateway"] + "/v1/messages": "true",
        lab_addresses.DEFAULTS["mcp_gateway"] + "/mcp": "true",
    }
    assert len(re.findall(r"https?://", source)) == 4


def test_every_listener_is_on_loopback():
    assert lab_addresses.LOOPBACK == "127.0.0.1"
    text = "\n".join(path.read_text() for path in SOURCES)
    servers = re.findall(r"uvicorn\.run\(\s*\w+,\s*host=([\w.]+)", text)
    assert len(servers) == len(re.findall(r"uvicorn\.run\(", text)) == 4
    assert set(servers) <= {"lab_addresses.LOOPBACK", "HOST"}
    ports = re.findall(r"uvicorn\.run\([^)]*?port=([\w.()]+)", text)
    assert sorted(ports) == ["PORT", "lab_addresses.port(ENDPOINT)", "lab_addresses.port(ISSUER)",
                             "lab_addresses.port(MCP_RESOURCE)"]
    assert "HOST, PORT = lab_addresses.LOOPBACK," in text
    # The broker's listener for Claude Code and the sign-in callback: whatever is written there.
    binds = re.findall(r"\.bind\(\(([^,]*),", text) + re.findall(r"__init__\(\(([^,]*),", text)
    assert sorted(binds) == ["LOOPBACK", "lab_addresses.LOOPBACK"]
    assert len(re.findall(r"\.bind\(|HTTPServer\)", text)) == 2
    assert "LOOPBACK = lab_addresses.LOOPBACK" in text


def test_every_program_that_takes_the_option_refuses_a_shortened_one():
    """With shortened names allowed, `--addr FILE` would start a program on today's addresses."""
    programs = [path for path in SOURCES if "lab_addresses.option(" in path.read_text()]
    assert len(programs) == 10
    for path in programs:
        parsers = re.findall(r"(?:ArgumentParser|add_parser)\(([^\n]*(?:\n\s+[^\n]*)*?)\)\n", path.read_text())
        assert parsers and all("allow_abbrev=False" in arguments for arguments in parsers), path.name
