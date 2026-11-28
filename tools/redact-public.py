#!/usr/bin/env python3
"""Produce the public twins of the address-bearing files, and check tracked files for leaks.

The repository is public, so anything tracked on GitHub is world readable forever. The
real operational files (host contract, inventory, migration record, DNS snippet, generated
map and hosts entries) stay on this machine only and are gitignored. This tool writes
redacted copies next to them; those copies are the only versions that get committed.

Usage:
    python3 -I tools/redact-public.py           # regenerate every public twin
    python3 -I tools/redact-public.py --check   # fail if a tracked file leaks an address
    python3 -I tools/redact-public.py --stdin   # filter stdin, used by git filter-branch

Only the Python standard library is used.
"""

from __future__ import annotations

import json
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
INVENTORY = ROOT / "infra" / "inventory.json"

# Real file -> public twin. Relative to the project root.
TWINS = {
    "host-CLAUDE.md": "host-CLAUDE.public.md",
    "infra/inventory.json": "infra/inventory.public.json",
    "nginx-subdomain-migration.md": "nginx-subdomain-migration.public.md",
    "dns/marceaub-subdomains.txt": "dns/marceaub-subdomains.public.txt",
    "personal-computer/hosts-entries.txt": "personal-computer/public/hosts-entries.txt",
    "personal-computer/service-map.html": "personal-computer/public/service-map.html",
}

# Exact strings, longest first, replaced before the generic patterns below. Never write
# a literal address in this file: it is tracked. They are derived from the inventory.
EXACT = {
    "<lan-subnet>": None,
    "<lan-ip>": None,
    "<gateway>": None,
    "<public-ipv6>": None,
    "<tailscale-host>": None,
    "<tailscale-ip>": None,
}


def exact_map() -> dict[str, str]:
    """Build the literal-to-placeholder map from the local inventory, when present."""
    mapping = {}
    try:
        with INVENTORY.open(encoding="utf-8") as fh:
            meta = json.load(fh).get("meta", {})
    except (OSError, json.JSONDecodeError):
        return mapping
    lan = str(meta.get("lan_ip", ""))
    if lan.count(".") == 3:
        base = lan.rsplit(".", 1)[0]
        mapping[f"{base}.0/24"] = "<lan-subnet>"
        mapping[f"{base}.1"] = "<gateway>"
        mapping[lan] = "<lan-ip>"
    tailscale = str(meta.get("tailscale_name", ""))
    if tailscale:
        mapping[tailscale] = "<tailscale-host>"
        tailnet = tailscale.split(".")[1] if "." in tailscale else ""
        if tailnet:
            mapping[tailnet] = "<tailnet>"
    if meta.get("tailscale_ip"):
        mapping[meta["tailscale_ip"]] = "<tailscale-ip>"
    if meta.get("public_ipv6"):
        mapping[meta["public_ipv6"]] = "<public-ipv6>"
    return mapping

# Ports that only exist on this network. 80/443/22 stay readable: they are universal.
STATIC_PORTS = [
    <port>, <port>, <port>, <port>, <port>, <port>, <port>, <port>, <port>, <port>, <port>, <port>,
    <port>, <port>, <port>, <port>, <port>, <port>, <port>, <port>, <port>, <port>, <port>, <port>,
    <port>, <port>, <port>, <port>, <port>, <port>, <port>, <port>, <port>, <port>, <port>,
    <port>, <port>,
]

# Patterns used by --check and applied by the redactor.
LEAK_PATTERNS = [
    r"\b192\.168\.\d{1,3}\.\d{1,3}\b",
    r"\b(?:2a04|fd[0-9a-f]{2}|fe80):[0-9a-fA-F:]{6,}",
    r"\b100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.\d{1,3}\.\d{1,3}\b",
    r"\.ts\.net\b",
]

# Obvious credential shapes, used by --scan-history and --stdin.
SECRET_PATTERNS = [
    r"(?:api[_-]?key|secret[_-]?key|token|password|passwd)\s*[:=]\s*['\"]?[^\s'\"]{12,}",
    r"AKIA[0-9A-Z]{16}",
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    r"gh[pousr]_[0-9A-Za-z]{36,}",
    r"xox[baprs]-[0-9A-Za-z-]{10,}",
]


def backend_ports() -> list[int]:
    """Ports published by services in the inventory, discovered at runtime."""
    ports = set(STATIC_PORTS)
    try:
        with INVENTORY.open(encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, json.JSONDecodeError):
        return sorted(ports)
    for node in data.get("nodes", []):
        for field in ("backend", "url", "details"):
            for match in re.finditer(r":(\d{2,5})\b", str(node.get(field, ""))):
                ports.add(int(match.group(1)))
    return sorted(ports)


def redact(text: str) -> tuple[str, int]:
    """Return the redacted text and the number of replacements made."""
    count = 0
    mapping = exact_map()
    for literal in sorted(mapping, key=len, reverse=True):
        if literal in text:
            count += text.count(literal)
            text = text.replace(literal, mapping[literal])

    # Any remaining private or documentation IP.
    text, n = re.subn(r"\b192\.168\.\d{1,3}\.\d{1,3}\b", "<lan-ip>", text)
    count += n
    text, n = re.subn(r"\b2a04:[0-9a-fA-F:]{6,}\b", "<public-ipv6>", text)
    count += n

    text, n = re.subn(r"\b(?:home\.tail[a-z0-9]+\.ts\.net|100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.\d{1,3}\.\d{1,3})\b",
                      "<tailscale>", text)
    count += n

    # A port attached to an address or wildcard: 127.0.0.1:<port>, *:<port>, <lan-ip>:<port>.
    text, n = re.subn(r"(?<=[:<>])\d{2,5}(?!\d)(?!\.\d)", "<port>", text)
    count += n
    # A port written as :<port> in running prose.
    text, n = re.subn(r"(?<![\w.]):\d{2,5}(?!\d)(?!\.\d)", ":<port>", text)
    count += n

    # Numeric literals inside JSON values: backend, port and network fields.
    text, n = re.subn(r'(?<=")(\d{2,5})(?="[,}\s])', r"<port>", text)
    count += n

    # Bare backend port numbers in prose and tables.
    for port in backend_ports():
        text, n = re.subn(rf"(?<![\w.:<]){port}(?![\w><])", "<port>", text)
        count += n
    return text, count


def scan_history() -> int:
    """Print every commit whose tree holds an address or an obvious credential.

    Git's own -G regex is POSIX flavoured, so the matching is done in Python against
    each commit's blobs instead of asking git to grep.
    """
    combined = re.compile("|".join(LEAK_PATTERNS + SECRET_PATTERNS))

    def git(*args: str) -> str:
        return subprocess.run(
            ["git", "-C", str(ROOT), *args], capture_output=True, text=True, check=False
        ).stdout

    commits = git("log", "--all", "--format=%h %s").splitlines()
    hits = 0
    for line in commits:
        sha = line.split(" ", 1)[0]
        for rel in git("ls-tree", "-r", "--name-only", sha).splitlines():
            blob = git("show", f"{sha}:{rel}")
            if len(blob) > 200_000 or "\x00" in blob[:<port>]:
                continue
            if combined.search(blob) or re.search(
                SECRET_PATTERNS[0], blob, re.IGNORECASE
            ):
                print(f"{line}  ({rel})")
                hits += 1
                break
    if hits:
        print(f"\n{hits} commit(s) contain addresses or credential-shaped text.")
        return 1
    print("History is clean.")
    return 0


def write_in_place() -> None:
    """Redact the given files on disk. Used by the history scrub, not by normal runs."""
    for name in sys.argv[1:]:
        path = pathlib.Path(name)
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        redacted, _ = redact(text)
        for pattern in SECRET_PATTERNS:
            redacted = re.sub(pattern, "<redacted-secret>", redacted)
        if redacted != text:
            path.write_text(redacted, encoding="utf-8")


def tracked_files() -> list[str]:
    out = subprocess.run(
        ["git", "-C", str(ROOT), "ls-files"], capture_output=True, text=True, check=True
    )
    return [line for line in out.stdout.splitlines() if line]


def check() -> int:
    """Report every tracked file that still contains a private address."""
    problems = 0
    combined = re.compile("|".join(LEAK_PATTERNS))
    for rel in tracked_files():
        path = ROOT / rel
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for lineno, line in enumerate(text.splitlines(), 1):
            if combined.search(line):
                print(f"{rel}:{lineno}: leaks address: {line.strip()[:<port>]}")
                problems += 1
    if problems:
        print(f"\n{problems} leaking line(s). Track public twins instead.")
        return 1
    print("No private addresses in tracked files.")
    return 0


def main(argv: list[str]) -> int:
    if "--stdin" in argv:
        text, _ = redact(sys.stdin.read())
        for pattern in SECRET_PATTERNS:
            text = re.sub(pattern, "<redacted-secret>", text)
        sys.stdout.write(text)
        return 0
    if "--in-place" in argv:
        write_in_place()
        return 0
    if "--scan-history" in argv:
        return scan_history()
    if "--check" in argv:
        return check()

    total = 0
    for source_rel, twin_rel in TWINS.items():
        source = ROOT / source_rel
        if not source.exists():
            print(f"skip {source_rel}: missing")
            continue
        twin = ROOT / twin_rel
        twin.parent.mkdir(parents=True, exist_ok=True)
        text, count = redact(source.read_text(encoding="utf-8"))
        header = (
            "<!-- Public twin: addresses and ports redacted. "
            "The real file is local only. -->\n"
        )
        if twin_rel.endswith(".json"):
            data = json.loads(text)
            data.setdefault("meta", {})["redacted"] = True
            twin.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        elif twin_rel.endswith(".md"):
            twin.write_text(header + text, encoding="utf-8")
        else:
            twin.write_text(text, encoding="utf-8")
        total += count
        print(f"wrote {twin_rel} ({count} redactions)")
    print(f"\n{total} redactions across {len(TWINS)} twins.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
