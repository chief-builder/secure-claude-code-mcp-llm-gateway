"""Test support: a second set of addresses, and a way to run a suite with it.

The addresses are fixed when a process starts, so a suite is tried with other
addresses by running it again in a child process that is given a file.
"""

import json
import os
import subprocess
import sys

import lab_addresses

OTHER = {
    "keycloak": "https://localhost:9080/realms/claude-security-lab",
    "authorization_server": "https://localhost:9081",
    "gateway": "https://localhost:9082",
    "mcp_gateway": "https://localhost:9083",
    "mock_model": "http://127.0.0.1:9765",
    "mock_tools": "http://127.0.0.1:9767",
}
MINE = lab_addresses.ADDRESSES
# The set this process was not started with: what it must refuse.
FOREIGN = lab_addresses.DEFAULTS if MINE == OTHER else OTHER
CHILD = "LAB_OTHER_ADDRESSES_CHILD"
RUN = ("import sys, pytest; sys.exit(pytest.main("
       "['-q', '-p', 'no:cacheprovider', '--no-header', '--tb=short', *sys.argv[3:]]))")


def in_child():
    return CHILD in os.environ


def rerun_with_other_addresses(directory, tmp_path, *tests):
    """Run the suite in `directory`, or only `tests`, in a child that uses OTHER."""
    path = tmp_path / "addresses.json"
    path.write_text(json.dumps(OTHER))
    # The live Keycloak tests need a Keycloak at the addresses of the run; there is one set of those.
    environment = {name: value for name, value in os.environ.items() if name != "LAB_TLS_DIR"} | {CHILD: "1"}
    result = subprocess.run([sys.executable, "-c", RUN, lab_addresses.OPTION, str(path), *tests], cwd=directory,
                            env=environment, capture_output=True, text=True)
    return result.returncode, result.stdout[-3000:] + result.stderr[-1000:]


def leftovers(*modules):
    """Names in `modules` whose value still holds a host and port of the foreign set."""
    places = [value.split("//")[1].split("/")[0] for value in FOREIGN.values()]

    def holds(value):
        if isinstance(value, str):
            return any(place in value for place in places)
        if isinstance(value, dict):
            return any(holds(item) for item in (*value, *value.values()))
        return isinstance(value, (list, tuple, set, frozenset)) and any(holds(item) for item in value)

    return [f"{module.__name__}.{name}" for module in modules
            for name, value in vars(module).items() if not name.startswith("__") and holds(value)]
