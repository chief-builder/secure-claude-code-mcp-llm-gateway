"""The Windows form of the tests' stand-in for `claude`.

On a Mac the stand-in is a `/bin/sh` script that becomes the Python program. Windows
has no such thing: a command file starts Python and waits for it, so the stand-in is
two processes there, as a real program that starts helpers is.
"""

import sys


def windows_stand_in(tmp_path, body):
    program, script = tmp_path / "client.py", tmp_path / "client.cmd"
    program.write_text(body)
    script.write_text(f'@"{sys.executable}" "{program}" %*\r\n')
    return str(script)
