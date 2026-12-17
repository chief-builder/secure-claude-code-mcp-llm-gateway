"""Show how the broker ends when its signing helper stops, beside how it ends when a person stops it.

    uv run python workflow/releases/0.18.0/broker-helper-death-exit-code/probe.py kill,bad,term,int 3

Runs `probe_child.py` with a fixed prompt, then on a pretend terminal, and prints the lines that matter.
"""
import os
import pty
import select
import subprocess
import sys
import time
from pathlib import Path

CHILD = str(Path(__file__).with_name("probe_child.py"))
TELLING = ("EXIT", "session_", "stopped:", "is over", "Traceback", "Error")


def fixed_prompt(how):
    done = subprocess.run([sys.executable, CHILD, how, "fixed"], capture_output=True, text=True,
                          timeout=40, start_new_session=True)
    return done.stdout + done.stderr


def interactive(how):
    pid, terminal = pty.fork()
    if pid == 0:
        os.execv(sys.executable, [sys.executable, CHILD, how, "interactive"])
    shown, end = b"", time.time() + 30
    while time.time() < end:
        if select.select([terminal], [], [], 1)[0]:
            try:
                piece = os.read(terminal, 65536)
            except OSError:
                break
            if not piece:
                break
            shown += piece
    else:
        os.kill(pid, 9)
    os.waitpid(pid, 0)
    os.close(terminal)
    return shown.decode()


for session in (fixed_prompt, interactive):
    for case in sys.argv[1].split(","):
        for _ in range(int(sys.argv[2])):
            lines = [line.strip()[:150] for line in session(case).splitlines()
                     if any(word in line for word in TELLING)]
            print(session.__name__, case, "|", " | ".join(lines))
