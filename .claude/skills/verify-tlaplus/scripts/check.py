r"""Run the model checker on every configuration and compare with what its name expects.

  <Model>.cfg                 every rule in it must hold
  <Model>.holds-<what>.cfg    the same, under another setting
  <Model>.weak-<what>.cfg     a protection is switched off: a rule must break
  <Model>.reach-<what>.cfg    claims a situation never happens: it must break
  <Model>.finding-<id>.cfg    a rule that breaks on the model of today's code

A first line `\* expects: <Rule>` names the rule that must break; any other
broken rule is then reported as not expected.

Usage: check.py [--show] [name ...]   names select configurations by substring;
--show prints the checker's output for each.
"""
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
MODELS = HERE.parents[3] / "workflow" / "verification" / "tlaplus" / "models"
IMAGE = "verify-tlaplus:1.7.4"


def outcome(text):
    if "No error has been found" in text:
        return "holds"
    broken = re.search(r"Invariant (\w+) is violated|(Deadlock) reached|(Temporal properties) were violated", text)
    if broken:
        return "broken: " + next(name for name in broken.groups() if name)
    return "ERROR"


def main(arguments):
    show = "--show" in arguments
    wanted = [name for name in arguments if name != "--show"]
    build = subprocess.run(["docker", "build", "-q", "-t", IMAGE, str(HERE)], capture_output=True, text=True)
    if build.returncode:
        print(build.stderr, file=sys.stderr)
        return 2
    wrong = total = 0
    for config in sorted(MODELS.glob("*.cfg")):
        if wanted and not any(name in config.name for name in wanted):
            continue
        total += 1
        model, _, kind = config.stem.partition(".")
        run = subprocess.run(
            ["docker", "run", "--rm", "--network", "none", "-v", f"{MODELS}:/models:ro", IMAGE,
             "-config", config.name, model + ".tla"], capture_output=True, text=True, timeout=1800)
        text = run.stdout + run.stderr
        result = outcome(text)
        expected = "holds" if not kind or kind.startswith("holds-") else "broken"
        named = re.match(r"\\\* expects: (\w+)", config.read_text())
        if named:
            expected = "broken: " + named.group(1)
        states = re.findall(r"([\d,]+) distinct states found", text)
        good = result.startswith(expected)
        wrong += not good
        print(f"{'ok ' if good else 'NOT'}  {config.name:<44} {result:<34} "
              f"{states[-1] if states else '?':>11} states")
        if show or not good:
            print(text)
    print(f"\n{total} checks, {total - wrong} as expected, {wrong} not.")
    return 1 if wrong or not total else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
