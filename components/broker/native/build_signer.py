"""Build the Secure Enclave helper for the lab's addresses.

The helper signs only for four addresses, and they are compiled into it. With
`--addresses FILE` the list is made from that file; without it the helper is built
from the source as it is, for the lab's own addresses.
"""

import argparse
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import lab_addresses
from hardware_signer import SIGNS

SOURCE = Path(__file__).with_name("SecureSigner.swift")
LIST = re.compile(r"let endpoints = \[.*?\]\n", re.DOTALL)


def source():
    """The helper's source with its list of addresses replaced by this run's."""
    entries = ",\n                 ".join(f"{json.dumps(address)}: {json.dumps(token)}"
                                       for address, token in SIGNS.items())
    text, count = LIST.subn(lambda match: f"let endpoints = [{entries}]\n", SOURCE.read_text())
    if count != 1:
        raise SystemExit("build_signer: the list of addresses was not found in SecureSigner.swift")
    return text


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0], allow_abbrev=False)
    lab_addresses.option(parser)
    parser.add_argument("-o", "--output", type=Path, required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as directory:
        copy = Path(directory) / SOURCE.name
        copy.write_text(source())
        return subprocess.run(["xcrun", "swiftc", str(copy), "-o", str(args.output)]).returncode


if __name__ == "__main__":
    sys.exit(main())
