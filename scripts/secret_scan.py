"""Find API keys before they reach git.

Usage:
    python scripts/secret_scan.py            # every tracked file
    python scripts/secret_scan.py FILE ...   # only these files (the pre-commit hook passes them)

It prints only "path:line pattern-name". It never prints the matched text.
A key file such as .ak is flagged by its name and never opened.
Exit code 1 when it finds something, else 0.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

PATTERNS: dict[str, re.Pattern[str]] = {
    "google-api-key": re.compile(r"AIza[0-9A-Za-z_\-]{35}"),
    "nvidia-api-key": re.compile(r"nvapi-[0-9A-Za-z_\-]{20,}"),
    "openai-style-key": re.compile(r"\bsk-(?:proj-|ant-)?[0-9A-Za-z_\-]{20,}"),
}
KEY_FILES = re.compile(r"(^|/)\.ak$|\.ak$|(^|/)\.env(\..+)?$")
EXAMPLE_FILES = re.compile(r"\.env\.example$")


def tracked() -> list[str]:
    out = subprocess.run(["git", "ls-files", "-z"], capture_output=True, check=True).stdout
    return [p for p in out.decode().split("\0") if p]


def scan(paths: list[str]) -> list[str]:
    found: list[str] = []
    for path in paths:
        if KEY_FILES.search(path) and not EXAMPLE_FILES.search(path):
            found.append(f"{path}:0 key-file (untrack it and rotate the key)")
            continue
        p = Path(path)
        if not p.is_file():
            continue
        data = p.read_bytes()
        if b"\0" in data[:8192]:
            continue
        for n, line in enumerate(data.decode("utf-8", "replace").splitlines(), 1):
            for name, pattern in PATTERNS.items():
                if pattern.search(line):
                    found.append(f"{path}:{n} {name}")
    return found


def main(argv: list[str]) -> int:
    found = scan(argv or tracked())
    for f in found:
        print(f)
    if found:
        print(f"secret scan: {len(found)} finding(s). Remove the key, rotate it, and commit again.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
