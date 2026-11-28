#!/usr/bin/env python3
"""Produce the public twins of the address-bearing files, and audit the repo for leaks.

The repository is public, so anything tracked on GitHub is world readable forever. The
real operational files (host contract, inventory, migration record, DNS snippet, generated
map and hosts entries) stay on this machine only and are gitignored. This tool writes
redacted copies next to them; those copies are the only versions that get committed.

Usage:
    python3 -I tools/redact-public.py              # regenerate every public twin
    python3 -I tools/redact-public.py --check      # fail if a tracked file leaks an address
    python3 -I tools/redact-public.py --scan-history   # list commits that leak
    python3 -I tools/redact-public.py --stdin      # filter stdin to stdout
    python3 -I tools/redact-public.py --in-place FILES  # used by tools/scrub-history.sh

Only the Python standard library is used.
"""

from __future__ import annotations

import json
import os
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
INVENTORY = ROOT / "infra" / "inventory.json"

# Real file -> public twin, relative to the project root.
TWINS = {
    "host-CLAUDE.md": "host-CLAUDE.public.md",
    "infra/inventory.json": "infra/inventory.public.json",
    "nginx-subdomain-migration.md": "nginx-subdomain-migration.public.md",
    "dns/marceaub-subdomains.txt": "dns/marceaub-subdomains.public.txt",
    "personal-computer/hosts-entries.txt": "personal-computer/public/hosts-entries.txt",
    "personal-computer/service-map.html": "personal-computer/public/service-map.html",
}

# The only files a scrub may rewrite. tools/ is deliberately absent: a history rewrite
# must never edit the code that performs it, and neither must any other tracked file
# outside this list.
REDACTABLE = {
    *TWINS,
    "README.md",
    "personal-computer/README.md",
    "CLAUDE.md",
}

# Universally meaningful ports: never redacted.
SAFE_PORTS = {22, 80, 443}

# Services kept off the public twins entirely. The ids live in meta.private_services in
# the gitignored inventory, so no service name appears in this tracked file.

# Patterns that identify an address in text. Used by --check and --scan-history.
LEAK_PATTERNS = [
    r"\b192\.168\.\d{1,3}\.\d{1,3}\b",
    r"\b(?:2a04|fd[0-9a-f]{2}|fe80):[0-9a-fA-F:]{6,}",
    r"\b[0-9a-fA-F]{1,4}(?::[0-9a-fA-F]{0,4}){2,}\b",
    r"\b100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.\d{1,3}\.\d{1,3}\b",
    r"\b[a-z0-9-]+\.ts\.net\b",
]

# Credential-shaped text, used by --scan-history and --stdin.
SECRET_PATTERNS = [
    r"(?:api[_-]?key|secret[_-]?key|token|password|passwd)\s*[:=]\s*['\"]?[^\s'\"]{12,}",
    r"AKIA[0-9A-Z]{16}",
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    r"gh[pousr]_[0-9A-Za-z]{36,}",
    r"xox[baprs]-[0-9A-Za-z-]{10,}",
]


def inventory_path() -> pathlib.Path:
    """The inventory is gitignored, so the scrub filter must find it from the repo root."""
    override = os.environ.get("CLAUDE_REDACT_INVENTORY")
    if override:
        return pathlib.Path(override)
    if INVENTORY.exists():
        return INVENTORY
    top = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True, check=False
    ).stdout.strip()
    if top:
        candidate = pathlib.Path(top) / "infra" / "inventory.json"
        if candidate.exists():
            return candidate
    return INVENTORY


def load_inventory() -> dict:
    try:
        with inventory_path().open(encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, json.JSONDecodeError):
        return {}


def exact_map(inventory: dict) -> dict[str, str]:
    """Literal address -> placeholder, derived from the local inventory only.

    No address may be written in this file: it is tracked.
    """
    mapping: dict[str, str] = {}
    meta = inventory.get("meta", {})
    lan = str(meta.get("lan_ip", ""))
    if lan.count(".") == 3:
        base = lan.rsplit(".", 1)[0]
        mapping[f"{base}.0/24"] = "<lan-subnet>"
        mapping[f"{base}.1"] = "<gateway>"
        mapping[lan] = "<lan-ip>"
    tailscale = str(meta.get("tailscale_name", ""))
    if "." in tailscale:
        mapping[tailscale] = "<tailscale-host>"
        mapping[tailscale.split(".")[1]] = "<tailnet>"
    if meta.get("tailscale_ip"):
        mapping[str(meta["tailscale_ip"])] = "<tailscale-ip>"
    if meta.get("public_ipv6"):
        mapping[str(meta["public_ipv6"])] = "<public-ipv6>"
    return mapping


def private_services(inventory: dict) -> set[str]:
    """Node ids and vhost labels that must never reach a twin."""
    ids = set(inventory.get("meta", {}).get("private_services", []))
    labels = set()
    for node in inventory.get("nodes", []):
        if node.get("id") in ids and node.get("label"):
            labels.add(str(node["label"]).split(".")[0])
    return ids | labels


def replace_names(text: str, inventory: dict) -> tuple[str, int]:
    """Replace private service names wherever they appear, for history rewrites."""
    count = 0
    for name in sorted(private_services(inventory), key=len, reverse=True):
        if not name:
            continue
        text, n = re.subn(
            rf"(?i)(?<![A-Za-z0-9]){re.escape(name)}(?![A-Za-z0-9])",
            "<private-service>",
            text,
        )
        count += n
    return text, count


def backend_ports(inventory: dict) -> list[int]:
    """Ports this network publishes, discovered at runtime so none sit in this file."""
    ports: set[int] = set()
    for port in inventory.get("meta", {}).get("retired_ports", []):
        ports.add(int(port))
    for node in inventory.get("nodes", []):
        for field in ("backend", "url", "details"):
            for match in re.finditer(r":(\d{2,5})\b", str(node.get(field, ""))):
                ports.add(int(match.group(1)))
    return sorted(ports - SAFE_PORTS)


def redact(text: str, inventory: dict | None = None) -> tuple[str, int]:
    """Return the redacted text and the number of replacements made."""
    inventory = inventory if inventory is not None else load_inventory()
    count = 0

    mapping = exact_map(inventory)
    for literal in sorted(mapping, key=len, reverse=True):
        if literal in text:
            count += text.count(literal)
            text = text.replace(literal, mapping[literal])

    # Any remaining private IPv4, documentation IPv6, or Tailscale name.
    text, n = re.subn(r"\b192\.168\.\d{1,3}\.\d{1,3}\b", "<lan-ip>", text)
    count += n
    text, n = re.subn(r"\b(?:2a04|fe80):[0-9a-fA-F:]{6,}\b", "<ipv6>", text)
    count += n
    text, n = re.subn(
        r"\b(?:[a-z0-9-]+\.tail[a-z0-9]+\.ts\.net|100\.(?:6[4-9]|[7-9]\d|1[01]\d|1[0-7]\d)\.\d{1,3}\.\d{1,3})\b",
        "<tailscale>",
        text,
    )
    count += n

    # Any remaining IPv6-shaped run, including address fragments and EUI-64 MACs.
    text, n = re.subn(r"\b[0-9a-fA-F]{1,4}(?::[0-9a-fA-F]{0,4}){2,}\b", "<ipv6>", text)
    count += n

    # Ports attached to an address or a wildcard: 127.0.0.1:5006, *:8920, <lan-ip>:8096.
    text, n = re.subn(r"(?<=[:<>])\d{2,5}(?!\d)(?!\.\d)", "<port>", text)
    count += n
    # Ports written as :8096 in running prose.
    text, n = re.subn(r"(?<![\w.]):\d{2,5}(?!\d)(?!\.\d)", ":<port>", text)
    count += n
    # Bare backend port numbers in prose and tables.
    for port in backend_ports(inventory):
        text, n = re.subn(rf"(?<![\w.:<]){port}(?![\w><])", "<port>", text)
        count += n
    return text, count


def redact_json(value, inventory: dict, counter: list[int] | None = None):
    """Redact every string inside a decoded JSON document, keeping the structure."""
    counter = counter if counter is not None else [0]
    if isinstance(value, dict):
        return {k: redact_json(v, inventory, counter) for k, v in value.items()}
    if isinstance(value, list):
        return [redact_json(v, inventory, counter) for v in value]
    if isinstance(value, str):
        text, count = redact(value, inventory)
        counter[0] += count
        return text
    return value


def strip_private_services(text: str, inventory: dict) -> tuple[str, int]:
    """Drop line entries and URLs that name a private service."""
    names = private_services(inventory)
    removed = 0
    kept = []
    for line in text.splitlines(keepends=True):
        lowered = line.lower()
        if any(name and name in lowered for name in names):
            removed += 1
            continue
        kept.append(line)
    return "".join(kept), removed


def scrub_secrets(text: str) -> str:
    for pattern in SECRET_PATTERNS:
        text = re.sub(pattern, "<redacted-secret>", text, flags=re.IGNORECASE)
    return text


def names_in_place(names: list[str]) -> None:
    """Replace private service names in the given files. Used by the history scrub."""
    inventory = load_inventory()
    for name in names:
        path = pathlib.Path(name)
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        replaced, _ = replace_names(text, inventory)
        if replaced != text:
            path.write_text(replaced, encoding="utf-8")


def tracked_files() -> list[str]:
    out = subprocess.run(
        ["git", "-C", str(ROOT), "ls-files"], capture_output=True, text=True, check=True
    )
    return [line for line in out.stdout.splitlines() if line]


def check() -> int:
    """Report every tracked file that still contains a private address."""
    combined = re.compile("|".join(LEAK_PATTERNS))
    name_re = re.compile(
        "|".join(
            rf"(?<![A-Za-z0-9]){re.escape(n)}(?![A-Za-z0-9])"
            for n in private_services(load_inventory()) if n
        ) or r"(?!x)x",
        re.IGNORECASE,
    )
    problems = 0
    for rel in tracked_files():
        try:
            text = (ROOT / rel).read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for lineno, line in enumerate(text.splitlines(), 1):
            if combined.search(line) or name_re.search(line):
                print(f"{rel}:{lineno}: leaks address: {line.strip()[:120]}")
                problems += 1
    if problems:
        print(f"\n{problems} leaking line(s). Track public twins instead.")
        return 1
    print("No private addresses or service names in tracked files.")
    return 0


def scan_history() -> int:
    """List every commit whose tree holds an address or an obvious credential.

    Matching happens in Python against each blob; git's own -G regex is POSIX flavoured
    and misses character classes such as \\d.
    """
    combined = re.compile("|".join(LEAK_PATTERNS))
    name_re = re.compile(
        "|".join(
            rf"(?<![A-Za-z0-9]){re.escape(n)}(?![A-Za-z0-9])"
            for n in private_services(load_inventory()) if n
        ) or r"(?!x)x",
        re.IGNORECASE,
    )

    def git(*args: str) -> str:
        return subprocess.run(
            ["git", "-C", str(ROOT), *args], capture_output=True, text=True, check=False
        ).stdout

    hits = 0
    for line in git("log", "--all", "--exclude=refs/original/*", "--format=%h %s").splitlines():
        sha = line.split(" ", 1)[0]
        for rel in git("ls-tree", "-r", "--name-only", sha).splitlines():
            blob = git("show", f"{sha}:{rel}")
            if (
                combined.search(blob)
                or scrub_secrets(blob) != blob
                or name_re.search(blob)
            ):
                print(f"{line}  ({rel})")
                hits += 1
                break
    if hits:
        print(f"\n{hits} commit(s) contain addresses or credential-shaped text.")
        return 1
    print("History is clean.")
    return 0


def write_in_place(names: list[str]) -> None:
    """Redact the given files, but only if they are on the redactable list."""
    inventory = load_inventory()
    allowed = {pathlib.Path(rel).as_posix() for rel in REDACTABLE}
    for name in names:
        path = pathlib.Path(name)
        if path.as_posix() not in allowed:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        redacted, _ = redact(text, inventory)
        redacted, _ = replace_names(redacted, inventory)
        redacted = scrub_secrets(redacted)
        if redacted != text:
            path.write_text(redacted, encoding="utf-8")


def write_twins() -> int:
    inventory = load_inventory()
    total = 0
    for source_rel, twin_rel in TWINS.items():
        source = ROOT / source_rel
        if not source.exists():
            print(f"skip {source_rel}: missing")
            continue
        twin = ROOT / twin_rel
        twin.parent.mkdir(parents=True, exist_ok=True)
        count = 0
        original = source.read_text(encoding="utf-8")
        if twin_rel.endswith(".json"):
            counter = [0]
            data = redact_json(json.loads(original), inventory, counter)
            names = private_services(inventory)
            data["nodes"] = [
                n for n in data.get("nodes", [])
                if n.get("id") not in names
                and n.get("label", "").split(".")[0] not in names
            ]
            kept_ids = {n.get("id") for n in data["nodes"]}
            data["edges"] = [
                e for e in data.get("edges", [])
                if e.get("from") in kept_ids and e.get("to") in kept_ids
            ]
            for internal in ("retired_ports", "message_replacements", "private_services"):
                data.get("meta", {}).pop(internal, None)
            data.setdefault("meta", {})["redacted"] = True
            twin.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
            count = counter[0]
        else:
            text, count = redact(original, inventory)
            text, removed = strip_private_services(text, inventory)
            count += removed
            if twin_rel.endswith(".md"):
                header = (
                    "<!-- Public twin: addresses and ports redacted. "
                    "The real file is local only. -->\n"
                )
                text = header + text
            twin.write_text(text, encoding="utf-8")
        total += count
        print(f"wrote {twin_rel} ({count} redactions)")
    print(f"\n{total} redactions across {len(TWINS)} twins.")
    return 0


def main(argv: list[str]) -> int:
    if "--stdin" in argv:
        text, _ = redact(sys.stdin.read())
        sys.stdout.write(scrub_secrets(text))
        return 0
    if "--in-place" in argv:
        write_in_place([arg for arg in argv if arg != "--in-place"])
        return 0
    if "--names-in-place" in argv:
        names_in_place([arg for arg in argv if arg != "--names-in-place"])
        return 0
    if "--scan-history" in argv:
        return scan_history()
    if "--check" in argv:
        return check()
    return write_twins()


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
