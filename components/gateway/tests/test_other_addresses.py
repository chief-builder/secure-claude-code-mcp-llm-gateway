"""What this component builds from the addresses, checked with whichever set the run was given."""

from pathlib import Path

import pytest

from lab_address_sets import MINE, in_child, leftovers, rerun_with_other_addresses
import gateway
import lab_invoke
import mcp_gateway

SERVER = MINE["authorization_server"]


def test_the_constants_follow_the_addresses():
    assert gateway.ISSUER == mcp_gateway.ISSUER == lab_invoke.ISSUER == SERVER
    assert gateway.DISCOVERY == SERVER + "/.well-known/oauth-authorization-server"
    assert gateway.JWKS == SERVER + "/jwks"
    assert gateway.MOCK == MINE["mock_model"] + "/v1/messages"
    assert gateway.ENDPOINT == lab_invoke.GATEWAY == MINE["gateway"] + "/v1/messages"
    assert mcp_gateway.MCP_RESOURCE == lab_invoke.MCP_RESOURCE == MINE["mcp_gateway"] + "/mcp"
    assert mcp_gateway.UPSTREAM == MINE["mock_tools"] + "/mcp"
    assert mcp_gateway.METADATA == MINE["mcp_gateway"] + "/.well-known/oauth-protected-resource/mcp"
    assert leftovers(gateway, mcp_gateway, lab_invoke) == []


def test_the_model_gateway_checks_proofs_made_for_its_own_address(lab, tmp_path):
    lab.enable_dpop(tmp_path)

    async def check(client):
        assert lab.app.state.verifier.endpoint == MINE["gateway"] + "/v1/messages"

    lab.run(check)


@pytest.mark.skipif(in_child(), reason="this is the run with the other addresses")
def test_this_suite_passes_with_the_other_addresses(tmp_path):
    code, output = rerun_with_other_addresses(Path(__file__).parents[1], tmp_path)
    assert code == 0, output


@pytest.mark.skipif(in_child(), reason="this is the run with the other addresses")
def test_the_constants_follow_the_other_addresses_too(tmp_path):
    code, output = rerun_with_other_addresses(Path(__file__).parents[1], tmp_path, "tests/" + Path(__file__).name)
    assert code == 0 and " passed" in output, output
