"""Say whether the broker would read the client key in a folder, and if not, why.

For the by-hand check of this task: the broker itself prints no reason when it
refuses a key. Give the client folder as the one argument.
"""

import sys
from pathlib import Path

import broker

try:
    broker.read_exchange_key(Path(sys.argv[1]))
except (ValueError, OSError) as error:
    print("REFUSED:", type(error).__name__, error.args[0] if isinstance(error, ValueError) else "")
else:
    print("ACCEPTED")
