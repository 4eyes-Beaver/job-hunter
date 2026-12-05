"""Load the TypeSafe (JEV) API key into TYPESAFE_API_KEY at runtime. Never prints the key.

Order: TYPESAFE_API_KEY, then JEV_API_KEY (both also read from .env.local and .env), then the
key file: its line whose name starts with TYPESAFE or TYEPSAFE (the owner's file spells it that way),
or its only line when the file holds just the key.
The key file is TYPESAFE_KEY_FILE when set (a path, never the key; relative to this folder), else .ak here.
Another checkout or a demo copy points TYPESAFE_KEY_FILE at the owner's .ak; the key stays in one place.
"""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
ENV = "TYPESAFE_API_KEY"
KEY_FILE_ENV = "TYPESAFE_KEY_FILE"


def load(ak: Path | None = None) -> bool:
    for name in (".env.local", ".env"):
        load_dotenv(ROOT / name)
    if ak is None:
        ak = Path(os.environ.get(KEY_FILE_ENV) or ROOT / ".ak").expanduser()
        ak = ak if ak.is_absolute() else ROOT / ak
    if os.environ.get(ENV):
        return True
    if os.environ.get("JEV_API_KEY"):
        os.environ[ENV] = os.environ["JEV_API_KEY"]
        return True
    if ak.is_file():
        lines = [line.strip() for line in ak.read_text(encoding="utf-8").splitlines() if line.strip()]
        for line in lines:
            name, sep, value = line.partition("=")
            if sep and name.strip().upper().startswith(("TYPESAFE", "TYEPSAFE")):
                os.environ[ENV] = value.strip().strip("'\"")
                return True
        if len(lines) == 1 and "=" not in lines[0] and " " not in lines[0]:
            os.environ[ENV] = lines[0].strip("'\"")
            return True
    return False
