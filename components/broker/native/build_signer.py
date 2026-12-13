"""Build the signing helper for the lab's addresses.

On a Mac it is the Secure Enclave helper, built with `swiftc`; on Windows the TPM
helper, built with the C# compiler that is part of Windows. The helper signs only
for four addresses, and they are compiled into it. With `--addresses FILE` the list
is made from that file; without it the helper is built from the source as it is,
for the lab's own addresses.
"""

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import lab_addresses
from hardware_signer import SIGNS

WINDOWS = sys.platform == "win32"
SWIFT = Path(__file__).with_name("SecureSigner.swift")
CSHARP = Path(__file__).with_name("TpmSigner.cs")
LIST = re.compile(r"let endpoints = \[.*?\]\n", re.DOTALL)
CSHARP_LIST = re.compile(r"Endpoints = new Dictionary<string, bool> \{.*?\};\n", re.DOTALL)


def source(windows=WINDOWS):
    """The helper's source with its list of addresses replaced by this run's."""
    if windows:
        entries = ",\n        ".join(f"{{ {json.dumps(address)}, {json.dumps(token)} }}"
                                     for address, token in SIGNS.items())
        text, count = CSHARP_LIST.subn(
            lambda match: f"Endpoints = new Dictionary<string, bool> {{\n        {entries}\n    }};\n",
            CSHARP.read_text())
    else:
        entries = ",\n                 ".join(f"{json.dumps(address)}: {json.dumps(token)}"
                                           for address, token in SIGNS.items())
        text, count = LIST.subn(lambda match: f"let endpoints = [{entries}]\n", SWIFT.read_text())
    if count != 1:
        raise SystemExit("build_signer: the list of addresses was not found in the helper's source")
    return text


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0], allow_abbrev=False)
    lab_addresses.option(parser)
    parser.add_argument("-o", "--output", type=Path, required=True)
    args = parser.parse_args()
    if WINDOWS and args.output.suffix.lower() != ".exe":
        # Windows starts a program by a name that ends in .exe.
        parser.error("on Windows the output's name must end in .exe")
    with tempfile.TemporaryDirectory() as directory:
        copy = Path(directory) / (CSHARP if WINDOWS else SWIFT).name
        copy.write_text(source(), encoding="utf-8")
        if WINDOWS:
            compiler = Path(os.environ["WINDIR"]) / "Microsoft.NET" / "Framework64" / "v4.0.30319" / "csc.exe"
            return subprocess.run([str(compiler), "/nologo", "/optimize+", f"/out:{args.output}", str(copy)]).returncode
        return subprocess.run(["xcrun", "swiftc", str(copy), "-o", str(args.output)]).returncode


if __name__ == "__main__":
    sys.exit(main())
