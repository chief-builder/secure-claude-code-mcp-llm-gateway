"""What this component builds from the addresses, checked with whichever set the run was given."""

from pathlib import Path

import pytest

from lab_address_sets import MINE, in_child, leftovers, rerun_with_other_addresses
import app
import exchange
import foundation
import lab_exchange

KEYCLOAK, SERVER = MINE["keycloak"], MINE["authorization_server"]


def test_the_constants_follow_the_addresses():
    assert foundation.ISSUER == exchange.ISSUER == lab_exchange.ISSUER == SERVER
    assert foundation.UPSTREAM == exchange.UPSTREAM == KEYCLOAK
    assert foundation.DISCOVERY == KEYCLOAK + "/.well-known/openid-configuration"
    assert foundation.UPSTREAM_JWKS == KEYCLOAK + "/protocol/openid-connect/certs"
    assert foundation.MCP_RESOURCE == exchange.MCP_RESOURCE == MINE["mcp_gateway"] + "/mcp"
    for candidate in (foundation.CANDIDATE, foundation.EXCHANGE_CANDIDATE, exchange.CANDIDATE,
                      foundation.POLICY["candidate"]):
        assert candidate["issuer"] == KEYCLOAK
    assert leftovers(foundation, exchange, app, lab_exchange) == []


@pytest.mark.skipif(in_child(), reason="this is the run with the other addresses")
def test_this_suite_passes_with_the_other_addresses(tmp_path):
    code, output = rerun_with_other_addresses(Path(__file__).parents[1], tmp_path)
    assert code == 0, output


@pytest.mark.skipif(in_child(), reason="this is the run with the other addresses")
def test_the_constants_follow_the_other_addresses_too(tmp_path):
    code, output = rerun_with_other_addresses(Path(__file__).parents[1], tmp_path, "tests/" + Path(__file__).name)
    assert code == 0 and " passed" in output, output
