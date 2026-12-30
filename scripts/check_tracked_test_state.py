"""Prevent browser sessions and generated fixture credentials entering future commits.

Inspect filenames only: never print the contents of authentication artifacts.
"""

from pathlib import PurePosixPath
import subprocess
import sys

paths = subprocess.check_output(["git", "ls-files", "-z"]).decode().split("\0")
forbidden = []
for name in filter(None, paths):
    path = PurePosixPath(name)
    if ".auth" in path.parts or ".msp-test-state" in path.parts or path.name == ".journey.json":
        forbidden.append(name)

if forbidden:
    print("Generated test authentication state is tracked; remove these paths:")
    print("\n".join(forbidden))
    sys.exit(1)

print("No generated authentication state is tracked.")
