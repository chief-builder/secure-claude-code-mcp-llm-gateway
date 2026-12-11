"""What this component builds from the addresses, checked with whichever set the run was given."""

from pathlib import Path

import pytest

from lab_address_sets import MINE, in_child, leftovers, rerun_with_other_addresses
import login
import oidc

KEYCLOAK = MINE["keycloak"]


def test_the_constants_follow_the_addresses():
    assert oidc.ISSUER == KEYCLOAK
    assert oidc.ENDPOINTS == {
        "authorization_endpoint": KEYCLOAK + "/protocol/openid-connect/auth",
        "token_endpoint": KEYCLOAK + "/protocol/openid-connect/token",
        "jwks_uri": KEYCLOAK + "/protocol/openid-connect/certs"}
    assert leftovers(oidc, login) == []


def test_the_sign_in_callback_stays_where_it_is():
    assert oidc.REDIRECT_URI == "http://127.0.0.1:8766/callback" and login.HOST == "127.0.0.1:8766"


@pytest.mark.skipif(in_child(), reason="this is the run with the other addresses")
def test_this_suite_passes_with_the_other_addresses(tmp_path):
    code, output = rerun_with_other_addresses(Path(__file__).parents[1], tmp_path)
    assert code == 0, output


@pytest.mark.skipif(in_child(), reason="this is the run with the other addresses")
def test_the_constants_follow_the_other_addresses_too(tmp_path):
    code, output = rerun_with_other_addresses(Path(__file__).parents[1], tmp_path, "tests/" + Path(__file__).name)
    assert code == 0 and " passed" in output, output
