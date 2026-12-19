"""The lab's two synthetic users are written in four places. They must agree."""

import json
import re
import subprocess
import sys
from pathlib import Path

from mcp_gateway import load_tool_policy

ROOT = Path(__file__).resolve().parents[2]
EMPLOYEE, ANALYST = "synthetic-gateway-subject-01", "synthetic-gateway-subject-02"
TOOLS = ({"lab_echo": "mock", "lab_add": "mock"},
         {EMPLOYEE: frozenset({"lab_echo"}), ANALYST: frozenset({"lab_echo", "lab_add"})})


def realm_users():
    users = json.loads((ROOT / "components/oauth-lab/realm.json").read_text())["users"]
    return {user["username"]: user["id"] for user in users}


def people():
    """Each user's ID in Keycloak and the identity the gateways see for them."""
    users = realm_users()
    return {users["synthetic-employee"]: EMPLOYEE, users["synthetic-analyst"]: ANALYST}


def problems(realm, quickstart, mcp_readme, host_script, expected_policy, tmp_path):
    found = []
    users = json.loads(realm)["users"]
    names = [user["username"] for user in users]
    if names != ["synthetic-employee", "synthetic-analyst"] or len({user["id"] for user in users}) != 2:
        found.append("the realm does not hold exactly the two users, each with an ID of their own")
        return found
    mapping = dict(zip((user["id"] for user in users), (EMPLOYEE, ANALYST)))
    if any(not user["email"].endswith("@example.invalid") for user in users):
        found.append("a user has an address that could be real")
    # Run the two documented blocks' own code, in order, and read what they wrote.
    policy_path = tmp_path / "exchange-policy.json"
    policy_path.unlink(missing_ok=True)
    first = re.search(r'exchange-policy\.json" \\\n((?:[^\n]*\\\n)*[^\n]*) <<\'PY\'\n(.*?)\nPY\n', quickstart, re.S)
    second = re.search(r'exchange-policy\.json" <<\'PY\'\n(.*?)\nPY\n', mcp_readme, re.S)
    written = {}
    if first and second:
        arguments = first.group(1).replace("\\\n", " ").split()
        for code, extra in ((first.group(2), arguments), (second.group(1), [])):
            done = subprocess.run([sys.executable, "-c", code, str(policy_path), *extra],
                                  cwd=ROOT / "components/oauth-as", capture_output=True)
            if done.returncode:
                break
        else:
            written = json.loads(policy_path.read_text())
    if written.get("subjects") != mapping:
        found.append("the quickstart does not map each user to their own identity")
    if sorted(written.get("mcp_subjects", [])) != sorted(mapping):
        found.append("the MCP README does not let both users have MCP tokens")
    printed = re.search(r"printf '(\{\"servers\".*?)' ", mcp_readme)
    policy_file = tmp_path / "tool-policy.json"
    policy_file.write_text(printed.group(1) if printed else "{}")
    try:
        if load_tool_policy(policy_file) != TOOLS:
            found.append("the MCP README does not give each user their own tools")
    except Exception:
        found.append("the MCP README's tool policy is not one the gateway loads")
    variables = dict(re.findall(r"^((?:KEYCLOAK|GATEWAY)_SUBJECT(?:_2)?)=(\S+)$", host_script, re.M))
    host = {variables.get("KEYCLOAK_SUBJECT"): variables.get("GATEWAY_SUBJECT"),
            variables.get("KEYCLOAK_SUBJECT_2"): variables.get("GATEWAY_SUBJECT_2")}
    if host != mapping:
        found.append("the host script does not map each user to their own identity")
    expected = json.loads(expected_policy)
    if expected["subjects"] != mapping or sorted(expected["mcp_subjects"]) != sorted(mapping):
        found.append("the rehearsal's expected policy does not hold both users")
    return found


def files():
    return {
        "realm": (ROOT / "components/oauth-lab/realm.json").read_text(),
        "quickstart": (ROOT / "docs/quickstart.md").read_text(),
        "mcp_readme": (ROOT / "components/gateway/README-mcp.md").read_text(),
        "host_script": (ROOT / "deploy/aws/host-setup.sh").read_text(),
        "expected_policy": (ROOT / "deploy/aws/expected/exchange-policy.json").read_text(),
    }


def test_the_two_users_agree_everywhere(tmp_path):
    assert problems(**files(), tmp_path=tmp_path) == []
    assert len(set(people())) == 2


BROKEN = [
    ("realm", '"synthetic-analyst"', '"synthetic-employee"'),
    ("realm", "4c1f0e52-7b3a-4d86-9e2f-6a8d5c3b1f70", "9ae7b8d8-cb6a-49f3-924c-2d73c8bd5b95"),
    ("realm", "analyst@example.invalid", "analyst@example.com"),
    ("quickstart", "    4c1f0e52-7b3a-4d86-9e2f-6a8d5c3b1f70 synthetic-gateway-subject-02 <<",
     "    4c1f0e52-7b3a-4d86-9e2f-6a8d5c3b1f70 synthetic-gateway-subject-01 <<"),
    ("quickstart", " \\\n    4c1f0e52-7b3a-4d86-9e2f-6a8d5c3b1f70 synthetic-gateway-subject-02", ""),
    ("quickstart", '"subjects": dict(zip(sys.argv[2::2], sys.argv[3::2])),', '"subjects": {sys.argv[2]: sys.argv[3]},'),
    ("mcp_readme", 'list(policy["subjects"])', 'list(policy["subjects"])[:1]'),
    ("mcp_readme", '"synthetic-gateway-subject-01": ["lab_echo"], "synthetic-gateway-subject-02": ["lab_echo", "lab_add"]',
     '"synthetic-gateway-subject-01": ["lab_echo", "lab_add"], "synthetic-gateway-subject-02": ["lab_echo"]'),
    ("mcp_readme", ', "synthetic-gateway-subject-02": ["lab_echo", "lab_add"]', ""),
    ("mcp_readme", '02": ["lab_echo", "lab_add"]', '02": ["lab_echo"]'),
    ("host_script", "GATEWAY_SUBJECT_2=synthetic-gateway-subject-02", "GATEWAY_SUBJECT_2=synthetic-gateway-subject-01"),
    ("host_script", "KEYCLOAK_SUBJECT_2=4c1f0e52-7b3a-4d86-9e2f-6a8d5c3b1f70",
     "KEYCLOAK_SUBJECT_2=9ae7b8d8-cb6a-49f3-924c-2d73c8bd5b95"),
    ("expected_policy", ', "4c1f0e52-7b3a-4d86-9e2f-6a8d5c3b1f70": "synthetic-gateway-subject-02"', ""),
    ("expected_policy", '["9ae7b8d8-cb6a-49f3-924c-2d73c8bd5b95", "4c1f0e52-7b3a-4d86-9e2f-6a8d5c3b1f70"]',
     '["9ae7b8d8-cb6a-49f3-924c-2d73c8bd5b95"]'),
]


def test_each_broken_copy_is_caught(tmp_path):
    for name, old, new in BROKEN:
        changed = files()
        assert changed[name].count(old) == 1, (name, old)
        changed[name] = changed[name].replace(old, new)
        assert problems(**changed, tmp_path=tmp_path), (name, old)
