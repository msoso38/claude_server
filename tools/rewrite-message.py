#!/usr/bin/env python3
"""Rewrite commit messages so private service names never appear in public history.

The replacement table lives in infra/inventory.json (gitignored), under
meta.message_replacements, so this file names nothing. Used by tools/scrub-messages.sh
as a git filter-branch --msg-filter: read a message on stdin, write the replacement.
"""

from __future__ import annotations

import json
import pathlib
import re
import sys

INVENTORY = pathlib.Path(__file__).resolve().parent.parent / "infra" / "inventory.json"


def replacements() -> dict[str, str]:
    try:
        with INVENTORY.open(encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, json.JSONDecodeError):
        return {}
    return {
        str(name): str(repl)
        for name, repl in data.get("meta", {}).get("message_replacements", {}).items()
    }


def main() -> None:
    text = sys.stdin.read()
    for name, repl in sorted(replacements().items(), key=lambda kv: -len(kv[0])):
        text = re.sub(re.escape(name), repl, text, flags=re.IGNORECASE)
    sys.stdout.write(text)


if __name__ == "__main__":
    main()
