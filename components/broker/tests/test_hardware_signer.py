import asyncio
import json
import os
import secrets
import signal
import subprocess
import sys
import tempfile
import time
import uuid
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
import tpm_tools

KEYCLOAK = ENDPOINTS["token_endpoint"]

# The helper's path. Two words stand for a helper built here, from the source beside these
# tests: "build" for the helper as a person builds it, and, on Windows,
# "software-store-variant" for the variant that needs no TPM (see tpm_tools.py).
BINARY = os.environ.get("SECURE_SIGNER_TEST_BINARY")
VARIANT = BINARY == "software-store-variant"
pytestmark = pytest.mark.skipif(not BINARY, reason="Set SECURE_SIGNER_TEST_BINARY for hardware tests")
BUILD = Path(hardware_signer.__file__).parent / "native" / "build_signer.py"
WINDOWS = sys.platform == "win32"
STORE = tpm_tools.SOFTWARE_STORE if VARIANT else tpm_tools.TPM_STORE
ON_WINDOWS = pytest.mark.skipif(not WINDOWS, reason="a key with a name in a key store: the Windows helper only")


def build(folder, addresses):
    """Build the helper for `addresses`; return the program's path."""
    file, built = Path(folder) / "addresses.json", Path(folder) / ("secure-signer.exe" if WINDOWS else "secure-signer")
    file.write_text(json.dumps(addresses))
    if VARIANT:
        source = subprocess.run(
            [sys.executable, "-c", "import build_signer; print(build_signer.source(), end='')",
             "--addresses", str(file)], cwd=BUILD.parent, check=True, capture_output=True, text=True, timeout=300)
        return tpm_tools.build_variant(folder, source.stdout)
    # With the documented script.
    subprocess.run([sys.executable, str(BUILD), "--addresses", str(file), "-o", str(built)], check=True, timeout=300)
    return built


if BINARY and (in_child() or BINARY in ("build", "software-store-variant")):
    # The rerun with the other addresses needs a helper built for them.
    BINARY = str(build(tempfile.mkdtemp(), MINE))


@pytest.fixture(scope="module")
def probe(tmp_path_factory):
    """The program that does what another program of the same user could do with a key."""
    return tpm_tools.compile_to(Path(__file__).with_name("tpm_probe.cs"),
                                tmp_path_factory.mktemp("probe") / "tpm_probe.exe")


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
    # A nonce that is empty, too long, or has a character a nonce may not have.
    *(("proof", {"endpoint": KEYCLOAK, "nonce": nonce}) for nonce in ("", "n" * 257, "two words", "caf\u00e9")),
    # A token that is empty, too long, or not ASCII.
    *(("proof", {"endpoint": GATEWAY, "token": token}) for token in ("", "t" * 16385, "tok\u00e9n")),
    # A member the request does not have.
    ("proof", {"endpoint": KEYCLOAK, "extra": "x"}), ("public", {"extra": "x"}),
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
    """A proper request for the public key in every way but one: `op` is there twice."""
    signer = HardwareProofClient(Path(BINARY))
    try:
        signer.process.stdin.write(b'{"id":"%s","op":"public","op":"public"}\n' % str(uuid.uuid4()).upper().encode())
        assert signer.process.wait(timeout=3) != 0
    finally:
        signer.close()


IDENTITY = b"6F9619FF-8B86-D011-B42D-00C04FC964FF"


@pytest.mark.parametrize("line", [
    # An identifier that is not a UUID as it is written: a word, a space before it, a sign in it.
    b'{"id":"not-a-uuid","op":"public"}', b'{"id":" ' + IDENTITY + b'","op":"public"}',
    b'{"id":"+' + IDENTITY[1:] + b'","op":"public"}',
    # No operation; no request at all; bytes that are not UTF-8; a line longer than a request may be.
    b'{"id":"' + IDENTITY + b'"}', b"", b'{"id":"' + IDENTITY + b'","op":"\xff"}', b"a" * 24577,
])
def test_a_line_that_is_not_a_request_ends_the_helper(line):
    signer = HardwareProofClient(Path(BINARY))
    try:
        signer.process.stdin.write(line + b"\n")
        assert signer.process.wait(timeout=3) != 0
    finally:
        signer.close()


@pytest.mark.parametrize("line", [
    b'{"op":"public","id":"%s"}', b'{"id": "%s","op":"public"}', b'{"id":"%s","op":"pu\\u0062lic"}'])
def test_a_request_spelled_another_way_than_the_broker_spells_it_ends_the_helper(line):
    """Members out of order, a space, a letter written as an escape: each is good JSON for `public`."""
    signer = HardwareProofClient(Path(BINARY))
    try:
        signer.process.stdin.write(line % str(uuid.uuid4()).upper().encode() + b"\n")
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


# --- the key in the Windows key store ---


@ON_WINDOWS
def test_the_key_is_gone_when_the_helper_is_closed_or_refuses_a_request(probe):
    signer = HardwareProofClient(Path(BINARY))
    try:
        assert len(tpm_tools.key_of(probe, STORE, signer.process.pid)) == 1
    finally:
        signer.close()
    assert tpm_tools.key_of(probe, STORE, signer.process.pid) == []

    signer = HardwareProofClient(Path(BINARY))
    try:
        with pytest.raises(ValueError):
            signer.request("export")
        signer.process.wait(timeout=5)
        assert tpm_tools.key_of(probe, STORE, signer.process.pid) == []
    finally:
        signer.close()


@ON_WINDOWS
@pytest.mark.skipif(VARIANT, reason="the software store takes no secret: this is shown with a TPM only")
def test_a_program_that_opens_the_key_by_its_name_cannot_sign(probe):
    signer = HardwareProofClient(Path(BINARY))
    try:
        [name] = tpm_tools.key_of(probe, STORE, signer.process.pid)
        assert tpm_tools.probe(probe, STORE, "sign", name)[0] == "refused"
        # The helper, which has the secret, still signs.
        assert signer.sign(GATEWAY, "synthetic-token").count(".") == 2
    finally:
        signer.close()


@ON_WINDOWS
def test_a_key_left_by_a_killed_helper_is_deleted_by_the_next_one(probe):
    killed = HardwareProofClient(Path(BINARY))
    try:
        [name] = tpm_tools.key_of(probe, STORE, killed.process.pid)
        killed.process.kill()
        killed.process.wait()
        # Stopped by force, it could not delete its key.
        assert name in tpm_tools.probe(probe, STORE, "list")
    finally:
        killed.close()
    following = HardwareProofClient(Path(BINARY))
    try:
        assert name not in tpm_tools.probe(probe, STORE, "list")
    finally:
        following.close()


@ON_WINDOWS
def test_a_second_helper_leaves_a_running_helpers_key_alone(probe):
    first = HardwareProofClient(Path(BINARY))
    try:
        [name] = tpm_tools.key_of(probe, STORE, first.process.pid)
        second = HardwareProofClient(Path(BINARY))
        try:
            assert name in tpm_tools.probe(probe, STORE, "list")
            assert first.sign(GATEWAY, "synthetic-token").count(".") == 2
            assert second.sign(GATEWAY, "synthetic-token").count(".") == 2
        finally:
            second.close()
    finally:
        first.close()


@ON_WINDOWS
def test_the_key_is_gone_when_the_helpers_parent_is_killed(probe, tmp_path):
    """Nobody closes the helper: the program that started it is stopped by force."""
    # The parent is a new program: it is told this run's addresses, as the helper was built for them.
    addresses = tmp_path / "addresses.json"
    addresses.write_text(json.dumps(MINE))
    parent = subprocess.Popen(
        [sys.executable, "-c", "import sys, time; from pathlib import Path\n"
         "from hardware_signer import HardwareProofClient\n"
         "print(HardwareProofClient(Path(sys.argv[1])).process.pid, flush=True); time.sleep(60)",
         BINARY, "--addresses", str(addresses)],
        stdout=subprocess.PIPE, text=True)
    try:
        helper = int(parent.stdout.readline())
        assert len(tpm_tools.key_of(probe, STORE, helper)) == 1
    finally:
        parent.kill()
        parent.wait()
    deadline = time.monotonic() + 10
    while tpm_tools.key_of(probe, STORE, helper) and time.monotonic() < deadline:
        time.sleep(0.2)
    assert tpm_tools.key_of(probe, STORE, helper) == []


@ON_WINDOWS
def test_the_key_is_gone_when_the_helper_is_told_to_stop_as_a_closed_window_tells_it(probe):
    """Ctrl+Break arrives the way a closed window, a sign-out and a shutdown do."""
    helper = subprocess.Popen([BINARY], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
    try:
        helper.stdin.write(b'{"id":"%s","op":"public"}\n' % IDENTITY)
        helper.stdin.flush()
        assert b"jwk" in helper.stdout.readline()
        assert len(tpm_tools.key_of(probe, STORE, helper.pid)) == 1
        os.kill(helper.pid, signal.CTRL_BREAK_EVENT)
        assert helper.wait(timeout=10) == 1
        # A request to stop is not a failure: nothing is printed.
        assert helper.stderr.read() == b"" and tpm_tools.key_of(probe, STORE, helper.pid) == []
    finally:
        helper.kill()
        helper.wait()


@pytest.mark.skipif(not WINDOWS, reason="the Windows helper's source, pointed at a store that is not the TPM's")
@pytest.mark.parametrize("left_out", [2, 3])
def test_a_helper_whose_store_is_not_the_tpms_does_not_start(tmp_path, left_out):
    """The helper's source with its store exchanged for the software store, and no secret.

    Two checks then stand between that helper and a session: the store must name a TPM as
    its platform, and the key must not come out in any form. Each is shown alone, with the
    other taken out of the source."""
    source = (BUILD.parent / "TpmSigner.cs").read_text()
    changes = [tpm_tools.CHANGES[0], tpm_tools.CHANGES[1], tpm_tools.CHANGES[left_out]]
    built = tpm_tools.build_variant(tmp_path, source, changes)
    done = subprocess.run([str(built)], stdin=subprocess.DEVNULL, capture_output=True, timeout=30)
    assert (done.returncode, done.stdout, done.stderr.split()) == (1, b"", [b"secure_signer_unavailable"])
