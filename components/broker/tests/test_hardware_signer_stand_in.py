"""The helper client against a stand-in helper that answers badly, so no Secure Enclave is needed."""

import json
import shlex
import sys
from pathlib import Path

import pytest

import broker
import oidc
from broker import GATEWAY
from hardware_signer import HardwareProofClient
from oidc import ENDPOINTS, SignInKey

# Answers the public-key request properly and every later request with one fixed line.
# Each request it receives is recorded, so a test can show that nothing more was sent.
HELPER = '''
import json, sys
jwk, answer, record = json.loads(sys.argv[1]), sys.argv[2], sys.argv[3]
for line in sys.stdin:
    with open(record, "a") as file:
        file.write(line)
    request = json.loads(line)
    if request["op"] == "public":
        reply = json.dumps({"id": request["id"], "jwk": jwk})
    else:
        reply = answer.replace("ID", request["id"])
    sys.stdout.write(reply + "\\n")
    sys.stdout.flush()
'''

# Four ways for a line not to be one JSON object.
BAD_ANSWERS = ["not json", '["ID"]', '{"id":"ID","proof":"a","proof":"b"}', "[" * 5000 + "]" * 5000]


def stand_in(folder, answer):
    """A client whose helper is the stand-in. Returns the client and the file of requests it received."""
    program, record = folder / "helper.py", folder / "requests"
    program.write_text(HELPER)
    # The public half of a key made here, in memory. The stand-in never signs.
    arguments = [sys.executable, str(program), json.dumps(SignInKey().jwk), answer, str(record)]
    script = folder / "helper"
    script.write_text("#!/bin/sh\nexec " + " ".join(shlex.quote(part) for part in arguments) + "\n")
    script.chmod(0o700)
    return HardwareProofClient(Path(script)), record


def requests(record):
    return [json.loads(line)["op"] for line in record.read_text().splitlines()]


def closed(signer):
    return signer.process.poll() is not None and signer.process.stdin.closed and signer.process.stdout.closed


def test_the_stand_in_can_answer_well(tmp_path):
    signer, record = stand_in(tmp_path, '{"id":"ID","proof":"a.b.c"}')
    try:
        assert signer.sign(GATEWAY, "synthetic-token") == "a.b.c"
        assert requests(record) == ["public", "proof"] and not closed(signer)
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
        assert requests(record) == ["public", "proof"]
    finally:
        signer.close()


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

    class Session:
        proof, active = broker.Signing(signer), True
    try:
        with pytest.raises(broker.Failure) as failure:
            broker.sign(Session, GATEWAY, "synthetic-token")
        assert (failure.value.status, failure.value.event) == (503, "signer_unavailable")
        assert not Session.active and closed(signer)
    finally:
        signer.close()
