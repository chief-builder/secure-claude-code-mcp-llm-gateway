import json
import subprocess
import sys

import pytest

import lab_addresses
from lab_addresses import DEFAULTS, AddressError, load, named, parse

OTHER = {
    "keycloak": "https://localhost:9080/realms/claude-security-lab",
    "authorization_server": "https://localhost:9081",
    "gateway": "https://localhost:9082",
    "mcp_gateway": "https://lab.example.test:9083",
    "mock_model": "http://127.0.0.1:9765",
    "mock_tools": "http://127.0.0.1:9767",
}


def changed(**entries):
    return json.dumps({**OTHER, **entries})


def test_no_option_gives_todays_addresses():
    assert load([]) == DEFAULTS and lab_addresses.ADDRESSES == load(sys.argv[1:])
    assert load(["client", "--as-ca", "ca.pem"]) == DEFAULTS
    assert DEFAULTS["gateway"] == "https://127.0.0.1:8082"
    assert lab_addresses.port(DEFAULTS["mock_tools"]) == 8767


def test_todays_addresses_are_an_acceptable_file():
    assert parse(json.dumps(DEFAULTS)) == DEFAULTS


def test_a_good_file_gives_its_six_values(tmp_path):
    path = tmp_path / "addresses.json"
    path.write_text(json.dumps(OTHER))
    assert load(["--addresses", str(path)]) == OTHER
    assert load(["serve", f"--addresses={path}", "--key-dir", "keys"]) == OTHER


BAD = {
    "not JSON": ("{", "not JSON"),
    "not an object": ("[]", "not a JSON object"),
    "a number too deep to read": ("[" * 100000, "not JSON"),
    "an entry twice": ('{"gateway": "https://a:1", "gateway": "https://a:1"}', "twice"),
    "an unknown entry": (changed(callback="http://127.0.0.1:8766"), "callback: not an entry"),
    "a missing entry": (json.dumps({k: v for k, v in OTHER.items() if k != "mcp_gateway"}),
                        "mcp_gateway: missing"),
    "not a string": (changed(gateway=8082), "gateway: not a string"),
    "http for a service": (changed(gateway="http://localhost:9082"), "gateway: must start with https"),
    "https for a mock": (changed(mock_model="https://127.0.0.1:9765"), "mock_model: must start with http"),
    "no port": (changed(gateway="https://localhost"), "gateway: needs a host and a port"),
    "port zero": (changed(gateway="https://localhost:0"), "gateway: needs a host and a port"),
    "a port that is not a number": (changed(gateway="https://localhost:80a"), "gateway: not an address"),
    "a path": (changed(gateway="https://localhost:9082/v1/messages"), "gateway: must be exactly"),
    "a trailing slash": (changed(gateway="https://localhost:9082/"), "gateway: must be exactly"),
    "a user name": (changed(gateway="https://user@localhost:9082"), "gateway: must be exactly"),
    "a query": (changed(gateway="https://localhost:9082?x=1"), "gateway: must be exactly"),
    "a fragment": (changed(gateway="https://localhost:9082#x"), "gateway: must be exactly"),
    "capitals in the host": (changed(gateway="https://LOCALHOST:9082"), "gateway: must be exactly"),
    "a padded port": (changed(gateway="https://localhost:09082"), "gateway: must be exactly"),
    "an underscore in the host": (changed(gateway="https://lab_host:9082"), "gateway: the host is not"),
    "digits that are not an address": (changed(gateway="https://127.1:9082"), "gateway: the host is not"),
    "an IPv6 host": (changed(gateway="https://[::1]:9082"), "gateway: the host is not"),
    "another realm": (changed(keycloak="https://localhost:9080/realms/other"), "keycloak: must be exactly"),
    "Keycloak without its realm": (changed(keycloak="https://localhost:9080"), "keycloak: must be exactly"),
    "a mock named localhost": (changed(mock_model="http://localhost:9765"), "mock_model: a mock must be"),
    "a mock on another host": (changed(mock_tools="http://10.0.0.5:9767"), "mock_tools: a mock must be"),
    "a mock on another loopback address": (changed(mock_tools="http://127.0.0.2:9767"),
                                           "mock_tools: a mock must be"),
    "two entries in one place": (changed(mcp_gateway="https://localhost:9082"),
                                 "mcp_gateway: same port as gateway"),
    "one port under two host names": (changed(mcp_gateway="https://127.0.0.1:9082"),
                                      "mcp_gateway: same port as gateway"),
    "the sign-in callback's port": (changed(gateway="https://localhost:8766"),
                                    "gateway: same port as the sign-in callback"),
}


@pytest.mark.parametrize("case", BAD)
def test_a_bad_file_is_refused_with_a_line_naming_what_is_wrong(case):
    text, expected = BAD[case]
    with pytest.raises(AddressError, match=expected):
        parse(text)


def test_the_option_is_read_in_both_forms_and_refused_when_unclear(tmp_path):
    assert named([]) is None and named(["--address", "x", "--addr=x"]) is None
    assert named(["--addresses", "a.json"]) == "a.json" == named(["x", "--addresses=a.json"])
    for arguments in (["--addresses"], ["--addresses="], ["--addresses", "a", "--addresses=b"],
                      ["--addresses", "a", "--addresses", "a"]):
        with pytest.raises(AddressError):
            named(arguments)
    with pytest.raises(AddressError, match="cannot read"):
        load(["--addresses", str(tmp_path / "missing.json")])
    large = tmp_path / "large.json"
    large.write_text(" " * 5000)
    with pytest.raises(AddressError, match="too large"):
        load(["--addresses", str(large)])
    binary = tmp_path / "binary.json"
    binary.write_bytes(b"\xff\xfe")
    with pytest.raises(AddressError, match="not JSON"):
        load(["--addresses", str(binary)])


def test_a_program_stops_at_import_when_its_file_is_bad(tmp_path):
    path = tmp_path / "addresses.json"
    path.write_text(changed(gateway="http://localhost:9082"))
    code = "import lab_addresses; print('started')"
    bad = subprocess.run([sys.executable, "-c", code, "--addresses", str(path)],
                         capture_output=True, text=True)
    assert bad.returncode == 1 and bad.stdout == ""
    assert bad.stderr.strip() == "addresses: gateway: must start with https://"
    path.write_text(json.dumps(OTHER))
    good = subprocess.run([sys.executable, "-c", code + "; print(lab_addresses.GATEWAY)",
                           "--addresses", str(path)], capture_output=True, text=True)
    assert good.stdout.split() == ["started", "https://localhost:9082"]


def test_githubs_address_is_fixed_and_no_file_can_name_another(tmp_path):
    """The one address outside the lab: over HTTPS, at the read-only path, and not an entry of the file."""
    assert lab_addresses.GITHUB_TOOLS == "https://api.githubcopilot.com/mcp/readonly"
    for entry in ("github", "github_tools", "GITHUB_TOOLS"):
        path = tmp_path / f"{entry}.json"
        path.write_text(json.dumps({**lab_addresses.DEFAULTS, entry: "https://elsewhere.example/mcp"}))
        with pytest.raises(AddressError):
            load(["--addresses", str(path)])
