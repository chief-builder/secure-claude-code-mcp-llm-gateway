"""The helper client against a stand-in helper that answers badly, so no Secure Enclave or TPM is needed."""

import asyncio
import contextlib
import json
import shlex
import subprocess
import sys
import time
from pathlib import Path
from unittest import mock

import pytest

import broker
import oidc
from broker import GATEWAY
from dpop import decode, encode
from hardware_signer import SIGNS, HardwareProofClient, OtherAddresses
from lab_address_sets import FOREIGN, MINE
from oidc import SignInKey

WINDOWS_ONLY = pytest.mark.skipif(sys.platform != "win32", reason="how the client closes a helper on Windows")

# Answers the first two requests (its public key, the addresses it signs for) properly
# and every later request with one fixed line.
# Each request it receives is recorded, so a test can show that nothing more was sent.
# When its input ends it leaves a file, so a test can tell that end from being stopped.
HELPER = '''
import json, sys, time
jwk, answer, record, delay = json.loads(sys.argv[1]), sys.argv[2], sys.argv[3], float(sys.argv[4])
addresses = json.loads(sys.argv[5])
for line in sys.stdin:
    with open(record, "a") as file:
        file.write(line)
    request = json.loads(line)
    if request["op"] == "public":
        reply = json.dumps({"id": request["id"], "jwk": jwk})
    elif request["op"] == "addresses" and addresses != "refuses":
        reply = json.dumps({"id": request["id"], "addresses": addresses})
    elif request["op"] == "addresses":
        sys.exit(1)
    else:
        time.sleep(delay)
        reply = answer.replace("ID", request["id"]).replace("FLOOD", "a" * 400000)
    sys.stdout.write(reply + "\\n")
    sys.stdout.flush()
open(record + ".ended", "w").close()
'''

# Four ways for a line not to be one JSON object. The last is refused as nested too deep
# by a build with little room and as a list by the others: no line short enough for the
# client was found that is too deep on every build.
BAD_ANSWERS = ["not json", '["ID"]', '{"id":"ID","proof":"a","proof":"b"}', "[" * 5000 + "]" * 5000]


def stand_in(folder, answer, delay=0, addresses=SIGNS, jwk=None):
    """A client whose helper is the stand-in. Returns the client and the file of requests it received.

    `delay` is how many seconds the stand-in takes to answer a request for a proof.
    `addresses` is what it says it signs for; "refuses" makes it stop when asked, as a
    helper built before 0.12.0 does. `jwk` is the public key it gives."""
    script, arguments, record = written(folder, answer, delay, addresses, jwk)
    with started_as(script, arguments):
        return HardwareProofClient(Path(script)), record


def written(folder, answer, delay=0, addresses=SIGNS, jwk=None):
    """Writes the stand-in. Returns its script, the command the script stands for, and the file of requests."""
    program, record = folder / "helper.py", folder / "requests"
    program.write_text(HELPER)
    # The public half of a key made here, in memory. The stand-in never signs.
    arguments = [sys.executable, str(program), json.dumps(jwk or SignInKey().jwk), answer, str(record), str(delay),
                 json.dumps(addresses)]
    script = folder / "helper"
    script.write_text("#!/bin/sh\nexec " + " ".join(shlex.quote(part) for part in arguments) + "\n")
    script.chmod(0o700)
    return script, arguments, record


@contextlib.contextmanager
def started_as(script, arguments):
    """On Windows, has the client start Python with the stand-in's arguments where it starts `script`.

    Windows cannot run the shell script, and a command file would put a second process
    between the client and the stand-in, one the client's stop would end without ending
    the stand-in. Only the program's name is exchanged: the pipes and everything else
    about the start are the client's own."""
    if sys.platform != "win32":
        yield
        return
    popen = subprocess.Popen

    def start(command, **settings):
        ours = len(command) == 1 and Path(command[0]).resolve() == Path(script).resolve()
        return popen(arguments if ours else command, **settings)
    with mock.patch.object(subprocess, "Popen", start):
        yield


def requests(record):
    return [json.loads(line)["op"] for line in record.read_text().splitlines()]


def closed(signer):
    return signer.process.poll() is not None and signer.process.stdin.closed and signer.process.stdout.closed


def test_the_stand_in_can_answer_well(tmp_path):
    signer, record = stand_in(tmp_path, '{"id":"ID","proof":"a.b.c"}')
    try:
        assert signer.sign(GATEWAY, "synthetic-token") == "a.b.c"
        assert requests(record) == ["public", "addresses", "proof"] and not closed(signer)
    finally:
        signer.close()


@pytest.mark.parametrize("answer", BAD_ANSWERS)
def test_an_answer_that_is_not_one_json_object_closes_the_helper(tmp_path, answer):
    signer, record = stand_in(tmp_path, answer)
    try:
        with pytest.raises(ValueError, match="Hardware signer unavailable"):
            signer.sign(GATEWAY, "synthetic-token")
        # Ended and waited for, not only asked to end: see the pitfall about killed children on Linux.
        assert closed(signer)
        with pytest.raises(ValueError, match="Hardware signer unavailable"):
            signer.sign(GATEWAY, "synthetic-token")
        assert requests(record) == ["public", "addresses", "proof"]
    finally:
        signer.close()


def test_an_answer_longer_than_the_client_reads_closes_the_helper(tmp_path):
    # A proper answer in every way but its length, so that only the limit refuses it.
    signer, _ = stand_in(tmp_path, '{"id":"ID","proof":"' + "a" * 20000 + '"}')
    try:
        with pytest.raises(ValueError, match="Hardware signer unavailable"):
            signer.sign(GATEWAY, "synthetic-token")
        assert closed(signer)
    finally:
        signer.close()


def test_an_answer_to_another_request_closes_the_helper(tmp_path):
    signer, _ = stand_in(tmp_path, '{"id":"00000000-0000-4000-8000-000000000000","proof":"a.b.c"}')
    try:
        with pytest.raises(ValueError, match="Hardware signer unavailable"):
            signer.sign(GATEWAY, "synthetic-token")
        assert closed(signer)
    finally:
        signer.close()


def test_an_answer_with_a_member_more_closes_the_helper(tmp_path):
    signer, _ = stand_in(tmp_path, '{"id":"ID","proof":"a.b.c","nonce":"a"}')
    try:
        with pytest.raises(ValueError, match="Hardware signer unavailable"):
            signer.sign(GATEWAY, "synthetic-token")
        assert closed(signer)
    finally:
        signer.close()


@pytest.mark.parametrize("proof", [["a.b.c"], "a" * 8193], ids=["not a string", "too long"])
def test_a_proof_that_is_not_a_string_or_is_too_long_closes_the_helper(tmp_path, proof):
    signer, _ = stand_in(tmp_path, json.dumps({"id": "ID", "proof": proof}))
    try:
        with pytest.raises(ValueError, match="Invalid hardware proof"):
            signer.sign(GATEWAY, "synthetic-token")
        assert closed(signer)
    finally:
        signer.close()


@WINDOWS_ONLY
def test_a_helper_that_writes_far_more_than_is_read_leaves_no_thread_and_a_quick_close(tmp_path):
    """More than the reading thread may hold: it must not be left waiting to hand the rest on.

    The stand-in writes 400,000 letters where its answer says FLOOD."""
    signer, _ = stand_in(tmp_path, '{"id":"ID","proof":"FLOOD"}')
    with pytest.raises(ValueError, match="Hardware signer unavailable"):
        signer.sign(GATEWAY, "synthetic-token")
    assert closed(signer) and not signer.reader.is_alive()
    started = time.monotonic()
    signer.close()
    assert time.monotonic() - started < 1


def test_a_helper_that_answers_too_late_is_closed_after_five_seconds(tmp_path):
    signer, _ = stand_in(tmp_path, '{"id":"ID","proof":"a.b.c"}', delay=15)
    try:
        started = time.monotonic()
        with pytest.raises(ValueError, match="Hardware signer unavailable"):
            signer.sign(GATEWAY, "synthetic-token")
        # Well before the stand-in would have answered. The limit is five seconds; on
        # Windows the client then gives the helper two more to end by itself.
        assert 4 < time.monotonic() - started < 11 and closed(signer)
    finally:
        signer.close()


@WINDOWS_ONLY
def test_closing_lets_the_helper_end_by_itself(tmp_path):
    """On Windows a helper that is stopped by force cannot delete its key, so its input is ended first."""
    signer, record = stand_in(tmp_path, '{"id":"ID","proof":"a.b.c"}')
    assert signer.sign(GATEWAY, "synthetic-token") == "a.b.c"
    signer.close()
    assert closed(signer) and Path(str(record) + ".ended").exists()


@pytest.mark.parametrize("answer", BAD_ANSWERS)
def test_a_sign_in_reports_such_an_answer_as_a_signer_failure(tmp_path, answer):
    signer, _ = stand_in(tmp_path, answer)
    try:
        # The sign-in is given the helper client itself, as `broker.acquire` gives it.
        # No HTTP client: a request to Keycloak would fail the test with another error.
        with pytest.raises(oidc.SignerFailed):
            oidc.Keycloak(None, proof=signer).token_request({})
        assert closed(signer)
    finally:
        signer.close()


@pytest.mark.parametrize("answer", BAD_ANSWERS)
def test_a_request_in_a_session_reports_such_an_answer_as_the_signer(tmp_path, answer):
    signer, _ = stand_in(tmp_path, answer)

    # The session holds the helper client itself, as `broker.run` gives it.
    session = broker.Session("synthetic-token", signer, int(time.time()) + 120)
    try:
        with pytest.raises(broker.Failure) as failure:
            asyncio.run(broker.sign(session, GATEWAY, "synthetic-token"))
        assert (failure.value.status, failure.value.event) == (503, "signer_unavailable")
        assert not session.active and closed(signer)
    finally:
        signer.close()


def test_such_an_answer_ends_the_brokers_run_as_any_helper_that_stops_does(tmp_path):
    """The broker watches the helper and stops its run when the helper is gone."""
    signer, _ = stand_in(tmp_path, "not json")
    session = broker.Session("synthetic-token", signer, int(time.time()) + 120)

    async def check():
        run = asyncio.create_task(asyncio.sleep(30))
        watch = asyncio.create_task(broker.supervise_signer(signer, run))
        await asyncio.sleep(0.3)
        assert not run.done()
        with pytest.raises(broker.Failure):
            await broker.sign(session, GATEWAY, "synthetic-token")
        async with asyncio.timeout(5):
            await asyncio.wait({run, watch})
        return run.cancelled()
    try:
        assert asyncio.run(check())
    finally:
        signer.close()


FOREIGN_SIGNS = {FOREIGN["keycloak"] + "/protocol/openid-connect/token": False,
                 FOREIGN["authorization_server"] + "/token": False,
                 FOREIGN["gateway"] + "/v1/messages": True, FOREIGN["mcp_gateway"] + "/mcp": True}


def test_the_broker_asks_the_helper_to_sign_for_four_addresses_made_from_its_own():
    assert SIGNS == {MINE["keycloak"] + "/protocol/openid-connect/token": False,
                     MINE["authorization_server"] + "/token": False,
                     MINE["gateway"] + "/v1/messages": True, MINE["mcp_gateway"] + "/mcp": True}


@pytest.mark.parametrize("addresses", [
    FOREIGN_SIGNS, "refuses", {}, list(SIGNS), {**SIGNS, MINE["gateway"] + "/v1/messages": False},
    {**SIGNS, "https://unapproved.invalid/token": False},
    {address: token for address, token in SIGNS.items() if not address.endswith("/mcp")},
])
def test_a_helper_built_for_other_addresses_is_refused_before_it_signs(tmp_path, addresses):
    with pytest.raises(OtherAddresses):
        stand_in(tmp_path, "unused", addresses=addresses)
    assert requests(tmp_path / "requests") == ["public", "addresses"]


@pytest.mark.parametrize("change", [{"d": "synthetic"}, {"kty": "RSA"}, {"crv": "P-384"}],
                         ids=["a private member", "another type", "another curve"])
def test_a_helper_key_with_other_members_is_refused_before_it_is_asked_anything_else(tmp_path, change):
    with pytest.raises(ValueError, match="Invalid signer key"):
        stand_in(tmp_path, "unused", jwk={**SignInKey().jwk, **change})
    assert requests(tmp_path / "requests") == ["public"]


@pytest.mark.parametrize("member", ["x", "y"])
def test_a_helper_key_of_the_wrong_length_is_refused_before_it_is_asked_anything_else(tmp_path, member):
    jwk = SignInKey().jwk
    # The same number with a zero in front: the same point, so only the length is wrong.
    with pytest.raises(ValueError, match="Invalid signer key"):
        stand_in(tmp_path, "unused", jwk={**jwk, member: encode(b"\0" + decode(jwk[member]))})
    assert requests(tmp_path / "requests") == ["public"]


def test_a_helper_key_that_is_not_on_the_curve_is_refused_before_it_is_asked_anything_else(tmp_path):
    one = encode((1).to_bytes(32, "big"))
    with pytest.raises(ValueError, match="not on the curve"):
        stand_in(tmp_path, "unused", jwk={**SignInKey().jwk, "x": one, "y": one})
    assert requests(tmp_path / "requests") == ["public"]


def test_the_broker_ends_with_a_line_that_says_to_build_the_helper_again(tmp_path, capsys, monkeypatch):
    script, arguments, _ = written(tmp_path, "unused", addresses=FOREIGN_SIGNS)
    monkeypatch.setattr(sys, "argv", ["broker.py", str(tmp_path), "--keycloak-ca", "ca.pem", "--as-ca", "ca.pem",
                                      "--gateway-ca", "ca.pem", "--secure-signer", str(tmp_path / "helper")])
    monkeypatch.setattr(broker, "acquire", lambda *_: pytest.fail("the broker went on to sign in"))
    with started_as(script, arguments):
        assert broker.main() == 1
    printed = capsys.readouterr().err
    assert "native/build_signer.py" in printed and "--addresses FILE" in printed
