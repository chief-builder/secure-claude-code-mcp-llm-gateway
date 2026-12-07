"""Show that each property test can fail: break the code on purpose and run the test.

Reads a list of mutants. A mutant is one deliberate mistake: a piece of text in one
application file, and the text to put in its place. For each one, the mistake is
made in a temporary copy of the components, the tests named for it are run there,
and they must fail. The working tree is never changed.

    uv run python .claude/skills/verify-properties/scripts/mutants.py
    uv run python .claude/skills/verify-properties/scripts/mutants.py --only M-NONCE-1a M-B64-1a

Exit status 0 means every mutant was caught.
"""

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
DEFAULT_LIST = REPO / "workflow/verification/properties/mutants.toml"
# The directories `uv sync` puts on the import path (see pyproject.toml). In the copy
# they are named ahead of the installed ones, so a mutant in one component is also
# what the other components import.
IMPORTABLE = ("mock-mcp", "oauth-lab", "oauth-as", "gateway", "broker")


def run_tests(copy, mutant):
    test_file = copy / mutant["tests"]
    command = [sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider",
               str(test_file), "-k", mutant["select"]]
    env = {**os.environ, "CI": "1", "PYTHONDONTWRITEBYTECODE": "1",
           "PYTHONPATH": os.pathsep.join(str(copy / "components" / name) for name in IMPORTABLE)}
    try:
        done = subprocess.run(command, cwd=test_file.parent.parent, env=env,
                              capture_output=True, text=True, timeout=600)
    except subprocess.TimeoutExpired:
        return -1, "The tests did not finish in ten minutes."
    return done.returncode, done.stdout[-2000:] + done.stderr[-2000:]


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("list", nargs="?", type=Path, default=DEFAULT_LIST)
    parser.add_argument("--only", nargs="+", metavar="ID", help="Run these mutants only")
    parser.add_argument("--show", action="store_true", help="Print the test output of every mutant")
    args = parser.parse_args()
    mutants = tomllib.loads(args.list.read_text())["mutant"]
    ids = [mutant["id"] for mutant in mutants]
    if len(set(ids)) != len(ids):
        sys.exit("Two mutants share an ID")
    if args.only:
        unknown = set(args.only) - set(ids)
        if unknown:
            sys.exit(f"No such mutant: {', '.join(sorted(unknown))}")
        mutants = [mutant for mutant in mutants if mutant["id"] in args.only]

    problems = 0
    with tempfile.TemporaryDirectory() as directory:
        copy = Path(directory)
        shutil.copytree(REPO / "components", copy / "components",
                        ignore=shutil.ignore_patterns("__pycache__", ".hypothesis", ".pytest_cache", ".build"))
        for name in ("conftest.py", "pyproject.toml"):
            shutil.copy(REPO / name, copy / name)

        # A test that already fails proves nothing by failing on a mutant.
        healthy = {}
        for mutant in mutants:
            selection = (mutant["tests"], mutant["select"])
            if selection not in healthy:
                status, output = run_tests(copy, mutant)
                healthy[selection] = status == 0
                if status != 0:
                    print(f"NOT RUN   {mutant['tests']} -k {mutant['select']!r} does not pass "
                          f"on the unchanged code (pytest status {status})\n{output}")

        for mutant in mutants:
            label = f"{mutant['id']:<16} {mutant['rule']:<14} {mutant['file']}"
            if not healthy[(mutant["tests"], mutant["select"])]:
                problems += 1
                print(f"NOT RUN   {label}")
                continue
            target = copy / mutant["file"]
            original = target.read_text()
            if original.count(mutant["find"]) != 1:
                problems += 1
                print(f"BAD LIST  {label}: the text to change occurs "
                      f"{original.count(mutant['find'])} times, not once")
                continue
            target.write_text(original.replace(mutant["find"], mutant["replace"]))
            try:
                status, output = run_tests(copy, mutant)
            finally:
                target.write_text(original)
            # pytest: 0 all passed, 1 some test failed, anything else is not a verdict.
            if status == 1:
                print(f"caught    {label}")
            elif status == 0:
                problems += 1
                print(f"SURVIVED  {label}")
            else:
                problems += 1
                print(f"ERROR     {label} (pytest status {status})\n{output}")
            if args.show and status in (0, 1):
                print(output)

    print(f"\n{len(mutants)} mutants, {len(mutants) - problems} caught, {problems} not.")
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
