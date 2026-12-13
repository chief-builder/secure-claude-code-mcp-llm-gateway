"""The Windows signing helper where there is no TPM: it starts no session.

CI's Windows machine has `csc.exe` and no TPM, and says so by setting
`SECURE_SIGNER_EXPECT_NO_TPM`. What the helper does with a TPM is tested on a laptop
that has one, by `test_hardware_signer.py` with `SECURE_SIGNER_TEST_BINARY` set.
"""

import os
import subprocess
import sys
from pathlib import Path

import pytest

import broker
import hardware_signer
from hardware_signer import HardwareProofClient

pytestmark = pytest.mark.skipif(
    sys.platform != "win32" or not os.environ.get("SECURE_SIGNER_EXPECT_NO_TPM"),
    reason="for a Windows machine known to have no TPM: set SECURE_SIGNER_EXPECT_NO_TPM")
BUILD = Path(hardware_signer.__file__).parent / "native" / "build_signer.py"


@pytest.fixture(scope="module")
def helper(tmp_path_factory):
    built = tmp_path_factory.mktemp("helper") / "secure-signer.exe"
    subprocess.run([sys.executable, str(BUILD), "-o", str(built)], check=True, timeout=300)
    return built


def test_the_build_refuses_a_name_windows_could_not_start(tmp_path):
    done = subprocess.run([sys.executable, str(BUILD), "-o", str(tmp_path / "secure-signer")],
                          capture_output=True, text=True, timeout=300)
    assert done.returncode == 2 and ".exe" in done.stderr and not (tmp_path / "secure-signer").exists()


def test_without_a_tpm_the_helper_says_so_and_ends(helper):
    done = subprocess.run([str(helper)], stdin=subprocess.DEVNULL, capture_output=True, timeout=30)
    assert (done.returncode, done.stdout, done.stderr.split()) == (1, b"", [b"secure_signer_unavailable"])


def test_without_a_tpm_the_client_has_no_signer(helper):
    with pytest.raises(ValueError, match="Hardware signer unavailable"):
        HardwareProofClient(helper)


def test_without_a_tpm_the_broker_starts_no_session(helper, tmp_path, caplog, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["broker.py", str(tmp_path), "--keycloak-ca", "ca.pem", "--as-ca", "ca.pem",
                                      "--gateway-ca", "ca.pem", "--secure-signer", str(helper)])
    monkeypatch.setattr(broker, "acquire", lambda *_: pytest.fail("the broker went on to sign in"))
    monkeypatch.setattr(broker.shutil, "which", lambda *_: pytest.fail("the broker went on to look for Claude Code"))
    assert broker.main() == 1
    assert "signer_selected" not in caplog.text and "session_failed" in caplog.text
