"""Settings for the property tests, shared by every component's suite.

In continuous integration the generated inputs are the same on every run, so a
pull request cannot fail by chance. Elsewhere they are random, which is how new
inputs get found. Signing and SQLite make single examples slow at times, so no
example is failed for its duration.
"""

import os

from hypothesis import settings

settings.register_profile("ci", derandomize=True, deadline=None, print_blob=True)
settings.register_profile("dev", deadline=None, print_blob=True)
settings.load_profile("ci" if os.environ.get("CI") else "dev")
