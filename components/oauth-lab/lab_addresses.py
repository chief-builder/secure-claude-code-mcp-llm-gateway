"""The lab's six addresses: today's values, or the ones in a file named on the command line.

The file is read once, when this module is first imported, so that the constants
other modules build from it never change while a program runs.
"""

import ipaddress
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

OPTION = "--addresses"
REALM_PATH = "/realms/claude-security-lab"
DEFAULTS = {
    "keycloak": "https://127.0.0.1:8080" + REALM_PATH,
    "authorization_server": "https://127.0.0.1:8081",
    "gateway": "https://127.0.0.1:8082",
    "mcp_gateway": "https://127.0.0.1:8083",
    "mock_model": "http://127.0.0.1:8765",
    "mock_tools": "http://127.0.0.1:8767",
}
MOCKS = ("mock_model", "mock_tools")
# Every service listens here, whatever name its address gives it.
LOOPBACK = "127.0.0.1"
# Registered in Keycloak's realm file, so it is not one of the addresses that can change.
CALLBACK_PORT = 8766
# GitHub's own tool server, at its read-only address: the one address outside the lab.
# It is not one of the six, and no file can change it.
GITHUB_TOOLS = "https://api.githubcopilot.com/mcp/readonly"
MAX_BYTES = 4096
NAME = re.compile(r"[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?(\.[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?)*")


class AddressError(Exception):
    """The addresses file, or the option that names it, is not acceptable."""


def unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise AddressError("an entry is given twice")
    return result


def ip(host):
    try:
        return ipaddress.IPv4Address(host)
    except ValueError:
        return None


def option(parser):
    """Declare the option on a program's parser; the file itself is read at import."""
    parser.add_argument(OPTION, metavar="FILE",
                        help="JSON file naming the lab's six addresses (default: 127.0.0.1)")


def checked(entry, value):
    """Return the port of one entry's value, or refuse it."""
    if not isinstance(value, str):
        raise AddressError(f"{entry}: not a string")
    try:
        parts = urlsplit(value)
        host, port = parts.hostname, parts.port
    except ValueError:
        raise AddressError(f"{entry}: not an address") from None
    mock = entry in MOCKS
    path = REALM_PATH if entry == "keycloak" else ""
    if parts.scheme != ("http" if mock else "https"):
        raise AddressError(f"{entry}: must start with {'http' if mock else 'https'}://")
    if host is None or port is None or not 0 < port < 65536:
        raise AddressError(f"{entry}: needs a host and a port")
    if mock and host != LOOPBACK:
        raise AddressError(f"{entry}: a mock must be on {LOOPBACK}; only its port can change")
    if ip(host) is None and (not NAME.fullmatch(host) or len(host) > 253 or host.replace(".", "").isdigit()):
        raise AddressError(f"{entry}: the host is not a DNS name or an IPv4 address")
    # One spelling only: no user name, query, fragment, other path, capitals or padded port.
    if value != f"{parts.scheme}://{host}:{port}{path}":
        raise AddressError(f"{entry}: must be exactly scheme://host:port{path}")
    return port


def parse(text):
    """Return the six addresses in `text`, or raise AddressError naming what is wrong."""
    try:
        values = json.loads(text, object_pairs_hook=unique)
    except (ValueError, RecursionError):
        raise AddressError("not JSON") from None
    if not isinstance(values, dict):
        raise AddressError("not a JSON object")
    for entry in values:
        if entry not in DEFAULTS:
            raise AddressError(f"{entry}: not an entry this lab knows")
    # Every listener is on this machine's loopback address, so a port is used once.
    seen = {CALLBACK_PORT: "the sign-in callback"}
    for entry in DEFAULTS:
        if entry not in values:
            raise AddressError(f"{entry}: missing")
        port = checked(entry, values[entry])
        if port in seen:
            raise AddressError(f"{entry}: same port as {seen[port]}")
        seen[port] = entry
    return {entry: values[entry] for entry in DEFAULTS}


def named(arguments):
    """Return the file the option names in `arguments`, or None when it is not given."""
    found = []
    for index, argument in enumerate(arguments):
        if argument == OPTION:
            if index + 1 == len(arguments):
                raise AddressError(f"{OPTION} needs a file")
            found.append(arguments[index + 1])
        elif argument.startswith(OPTION + "="):
            found.append(argument[len(OPTION) + 1:])
    if len(found) > 1:
        raise AddressError(f"{OPTION} is given more than once")
    if found and not found[0]:
        raise AddressError(f"{OPTION} needs a file")
    return found[0] if found else None


def load(arguments):
    """Return the addresses for a program started with `arguments`."""
    name = named(arguments)
    if name is None:
        return dict(DEFAULTS)
    try:
        with Path(name).open("rb") as source:
            data = source.read(MAX_BYTES + 1)
    except OSError:
        raise AddressError(f"cannot read {name}") from None
    if len(data) > MAX_BYTES:
        raise AddressError("the file is too large")
    try:
        return parse(data.decode("utf-8"))
    except UnicodeDecodeError:
        raise AddressError("not JSON") from None


def port(address):
    return urlsplit(address).port


try:
    ADDRESSES = load(sys.argv[1:])
except AddressError as error:
    sys.exit(f"addresses: {error}")
KEYCLOAK = ADDRESSES["keycloak"]
AUTHORIZATION_SERVER = ADDRESSES["authorization_server"]
GATEWAY = ADDRESSES["gateway"]
MCP_GATEWAY = ADDRESSES["mcp_gateway"]
MOCK_MODEL = ADDRESSES["mock_model"]
MOCK_TOOLS = ADDRESSES["mock_tools"]
