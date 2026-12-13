"""What this component builds from the addresses, checked with whichever set the run was given."""

import re
import sys
from pathlib import Path

import pytest

from lab_address_sets import MINE, in_child, leftovers, rerun_with_other_addresses
import broker
import hardware_signer

sys.path.insert(0, str(Path(broker.__file__).parent / "native"))
import build_signer  # noqa: E402


def test_the_constants_follow_the_addresses():
    assert broker.GATEWAY == MINE["gateway"] + "/v1/messages"
    assert broker.MCP_RESOURCE == MINE["mcp_gateway"] + "/mcp"
    assert set(hardware_signer.SIGNS) == {
        MINE["keycloak"] + "/protocol/openid-connect/token", MINE["authorization_server"] + "/token",
        MINE["gateway"] + "/v1/messages", MINE["mcp_gateway"] + "/mcp"}
    assert leftovers(broker, hardware_signer) == []



def test_the_mac_helper_is_built_from_a_source_that_names_this_runs_four_addresses():
    source = build_signer.source(windows=False)
    written = dict(re.findall(r'"(https://[^"]+)": (true|false)', source))
    assert written == {address: str(token).lower() for address, token in hardware_signer.SIGNS.items()}
    assert len(re.findall(r"https?://", source)) == 4


def test_the_windows_helper_is_built_from_a_source_that_names_them_too():
    source = build_signer.source(windows=True)
    written = dict(re.findall(r'\{ "(https://[^"]+)", (true|false) \}', source))
    assert written == {address: str(token).lower() for address, token in hardware_signer.SIGNS.items()}
    assert len(re.findall(r"https?://", source)) == 4


@pytest.mark.skipif(in_child(), reason="this is the run with the other addresses")
def test_this_suite_passes_with_the_other_addresses(tmp_path):
    code, output = rerun_with_other_addresses(Path(__file__).parents[1], tmp_path)
    assert code == 0, output


@pytest.mark.skipif(in_child(), reason="this is the run with the other addresses")
def test_the_constants_follow_the_other_addresses_too(tmp_path):
    code, output = rerun_with_other_addresses(Path(__file__).parents[1], tmp_path, "tests/" + Path(__file__).name)
    assert code == 0 and " passed" in output, output
