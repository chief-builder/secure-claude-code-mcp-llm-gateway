import asyncio
import json
import os
import secrets
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import pytest

import broker
from broker import GATEWAY
from dpop import Verifier, decode
from foundation import ISSUER, MCP_RESOURCE
import hardware_signer
from hardware_signer import SIGNS, HardwareProofClient, OtherAddresses
from lab_address_sets import FOREIGN, MINE, in_child
from oidc import ENDPOINTS

KEYCLOAK = ENDPOINTS["token_endpoint"]

BINARY = os.environ.get("SECURE_SIGNER_TEST_BINARY")
pytestmark = pytest.mark.skipif(not BINARY, reason="Set SECURE_SIGNER_TEST_BINARY for hardware tests")
BUILD = Path(hardware_signer.__file__).parent / "native" / "build_signer.py"


def build(folder, addresses):
    """Build the helper for `addresses` with the documented script; return the program's path."""
    file, built = Path(folder) / "addresses.json", Path(folder) / "secure-signer"
    file.write_text(json.dumps(addresses))
    subprocess.run([sys.executable, str(BUILD), "--addresses", str(file), "-o", str(built)], check=True, timeout=300)
    return built


if BINARY and in_child():
    # The rerun with the other addresses needs a helper built for them.
    BINARY = str(build(tempfile.mkdtemp(), MINE))


def test_hardware_proofs_and_key_replacement():
    first = HardwareProofClient(Path(BINARY))
    second = HardwareProofClient(Path(BINARY))
    try:
        assert first.jkt != second.jkt
        for endpoint, token in ((KEYCLOAK, None),
                                (ISSUER + "/token", None),
                                (GATEWAY, "synthetic-token"),
                                (MCP_RESOURCE, "synthetic-mcp-token")):
            verifier = Verifier(endpoint, secrets.token_bytes(32))
            first.nonces[endpoint] = verifier.new_nonce(first.jkt, int(time.time()))
            proof = first.sign(endpoint, token)
            assert len(decode(proof.split(".")[2])) == 64
            verifier.validate([proof], token=token, binding=first.jkt if token else None)
        assert not hasattr(first, "key")
    finally:
        first.close()
        second.close()
    assert first.process.poll() is not None


@pytest.mark.parametrize("operation,fields", [
    ("export", {}), ("proof", {"endpoint": "https://unapproved.invalid/token"}),
    ("proof", {"endpoint": ISSUER + "/token", "token": "unexpected"}),
    ("proof", {"endpoint": MCP_RESOURCE}),
    ("proof", {"endpoint": KEYCLOAK, "token": "unexpected"}),
    *(("proof", {"endpoint": address}) for address in (
        KEYCLOAK + "/", KEYCLOAK.replace("https://", "http://"),
        KEYCLOAK.replace("claude-security-lab", "master"), KEYCLOAK.removesuffix("/token") + "/auth")),
    *(("proof", {"endpoint": address, "token": "synthetic-mcp-token"}) for address in (
        MCP_RESOURCE + "/more", MCP_RESOURCE + "/", MCP_RESOURCE + "?a=1", MCP_RESOURCE.upper(),
        "https://unapproved.invalid/" + MCP_RESOURCE, MCP_RESOURCE.removesuffix("/mcp") + "/v1/messages")),
])
def test_rejected_helper_requests_end_session(operation, fields):
    signer = HardwareProofClient(Path(BINARY))
    try:
        with pytest.raises(ValueError):
            signer.request(operation, **fields)
        assert signer.process.poll() is not None
    finally:
        signer.close()


@pytest.mark.parametrize("failure", ["killed", "refused"])
def test_the_broker_reports_a_real_signer_that_stops(failure):
    """Whatever stops the real helper, the broker sees its ordinary failure and ends the session."""
    signer = HardwareProofClient(Path(BINARY))
    session = broker.Session("synthetic-token", signer, int(time.time()) + 120)
    try:
        assert asyncio.run(broker.sign(session, GATEWAY, "synthetic-token")).count(".") == 2
        endpoint = GATEWAY
        if failure == "killed":
            signer.process.kill()
            signer.process.wait()
        else:
            # The helper refuses an address that is not on its list, and exits.
            endpoint = GATEWAY + "/other"
        with pytest.raises(broker.Failure) as caught:
            asyncio.run(broker.sign(session, endpoint, "synthetic-token"))
        assert (caught.value.status, caught.value.event) == (503, "signer_unavailable")
        assert not session.active
    finally:
        signer.close()


def test_helper_death_stops_signing():
    signer = HardwareProofClient(Path(BINARY))
    signer.process.kill()
    signer.process.wait()
    try:
        with pytest.raises(ValueError):
            signer.sign(GATEWAY, "synthetic-token")
    finally:
        signer.close()


def test_duplicate_ipc_members_end_helper():
    signer = HardwareProofClient(Path(BINARY))
    try:
        signer.process.stdin.write(b'{"id":"duplicate","op":"public","op":"export"}\n')
        assert signer.process.wait(timeout=3) != 0
    finally:
        signer.close()


def test_the_helper_says_which_addresses_it_signs_for():
    signer = HardwareProofClient(Path(BINARY))
    try:
        assert signer.request("addresses")["addresses"] == SIGNS
        with pytest.raises(ValueError):
            signer.request("addresses", endpoint=GATEWAY)
        assert signer.process.poll() is not None
    finally:
        signer.close()


def test_a_helper_built_for_other_addresses_signs_for_those_and_is_refused_here(tmp_path, monkeypatch):
    built = build(tmp_path, FOREIGN)
    with pytest.raises(OtherAddresses):
        HardwareProofClient(built)
    theirs = {FOREIGN["keycloak"] + "/protocol/openid-connect/token": False,
              FOREIGN["authorization_server"] + "/token": False,
              FOREIGN["gateway"] + "/v1/messages": True, FOREIGN["mcp_gateway"] + "/mcp": True}
    monkeypatch.setattr(hardware_signer, "SIGNS", theirs)
    signer = HardwareProofClient(built)
    try:
        for endpoint, token in theirs.items():
            token = "synthetic-token" if token else None
            verifier = Verifier(endpoint, secrets.token_bytes(32))
            signer.nonces[endpoint] = verifier.new_nonce(signer.jkt, int(time.time()))
            verifier.validate([signer.sign(endpoint, token)], token=token, binding=signer.jkt if token else None)
        with pytest.raises(ValueError):
            signer.sign(GATEWAY, "synthetic-token")
        assert signer.process.poll() is not None
    finally:
        signer.close()
