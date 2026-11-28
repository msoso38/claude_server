# claude_server

Documentation, topology and tooling for a self-hosted home lab built on an old laptop.
This repo is the working memory of an AI sysadmin: the server itself is remote, and
everything known about it lives here in version control.

> **Status:** documentation and tooling only. No server secrets, keys or `.env` files
> belong in this repo. See [Security notes](#security-notes) before adding anything.

## What this is

The host (`home`, `marceaub.lat`) runs Ubuntu 24.04 LTS behind SFR CGNAT with **no public
IPv4**. Public access is native **IPv6** only, fronted by Cloudflare (DNS-only AAAA
records); private access is **Tailscale**. On top of that sit nginx, a dozen Docker stacks
and a handful of systemd services: <private-service>, Jellyfin, Grafana, <private-service> Budget, ntfy,
JupyterLab, PufferPanel, Dispatcharr and AiOStreams, plus a Prometheus/Grafana monitoring
path and a wake-on-join Minecraft proxy.

Two files describe that world:

| File | Role |
|---|---|
| `host-CLAUDE.md` | Operating contract for the host. Canonical copy of `~/CLAUDE.md` on the server: constraints, firewall posture, service map, open issues. |
| `infra/inventory.json` | Machine-readable source of truth: every public host, backend port, internal service and dependency edge. |

Everything else is either generated from the inventory or a dated record of a migration.

## Repository layout

```
.
├── CLAUDE.md                        # Instructions for Claude Code working in this repo
├── host-CLAUDE.md                   # Canonical copy of the server's ~/CLAUDE.md
├── infra/
│   └── inventory.json               # Source of truth: nodes + edges + meta
├── tools/
│   └── generate-maps.py             # Inventory -> hosts entries + interactive map
├── dns/
│   └── marceaub-subdomains.txt      # Cloudflare BIND import snippet (AAAA records)
├── nginx-subdomain-migration.md     # 2026-11-28 migration record: high ports -> HTTPS subdomains
└── personal-computer/
    ├── README.md                    # How to use the generated files on a desktop
    ├── hosts-entries.txt            # GENERATED - LAN overrides for a Windows hosts file
    └── service-map.html             # GENERATED - self-contained interactive service map
```

## The inventory

`infra/inventory.json` has three top-level keys: `meta` (domain, server, LAN IP, public
IPv6, last-updated date) and two lists:

- **`nodes`** - `id`, `label`, `group`, `kind`, and optionally `backend`, `url`, `details`.
  Groups are `clients`, `proxy`, `public`, `internal`; they become the columns in the map.
- **`edges`** - `from` / `to` node ids plus a `label`, describing scrape targets,
  datasources, compose networks and request paths.

Change the inventory **first**, bump `meta.updated`, then regenerate.

## Regenerating the maps

```bash
python3 -I tools/generate-maps.py
```

This rewrites `personal-computer/hosts-entries.txt` and
`personal-computer/service-map.html` and prints node/edge/host counts. It needs only the
Python standard library. The generated files are committed, so a fresh clone has a working
map without running anything; treat them as build output and never hand-edit them.

After regenerating, check that the changed node appears with its edges, that the counts
moved as expected, and that the hosts file lists the right names.

## Service map

`personal-computer/service-map.html` is a single self-contained file: no CDN, no network,
no install. Open it with a double-click.

- Hover a node to highlight its connections.
- Click a node for its group, backend, notes and a link.
- Search filters by host, port or description.
- Group buttons toggle clients / proxy / public / internal.
- Drag to pan, wheel to zoom, reset view restores the framing.

## Hosts overrides

`personal-computer/hosts-entries.txt` points each `*.marceaub.lat` name at the LAN address
so a machine on the home network talks to the server over the LAN instead of the public
IPv6 path. On Windows, append the lines to
`C:\Windows\System32\drivers\etc\hosts` as Administrator, then run `ipconfig /flushdns`.

Use it only on a machine that normally sits on that LAN. Off the network the names point
at nothing; remove the lines before travelling. TLS still validates, because the
certificates cover those names.

## Working with the server

The contract is `host-CLAUDE.md`. The short version:

1. **Tailscale first.** `tailscale status`; if the host is not listed, `sudo tailscale up`.
2. **Reach it** with `ssh home` (user `marceau`, key auth, passwordless sudo).
3. **Read before touching.** Diagnose with `journalctl`, `docker logs`, `ss -tulpn`,
   `systemctl status` before proposing edits.
4. **Ask before `sudo` or destructive work**, back up and verify the backup first.
5. **Validate every change**: `sudo nginx -t` before reloads, `docker compose config`
   before stack restarts, and prove the service answers afterwards.

No public IPv4 exists. Do not propose router port-forwarding; IPv6 and Tailscale are the
only ingress paths.

## Adding or changing a service

1. Edit `infra/inventory.json` (node and any edges), bump `meta.updated`.
2. Run `python3 -I tools/generate-maps.py`.
3. Update `host-CLAUDE.md`, and push it to the host:
   `ssh home "tee ~/CLAUDE.md > /dev/null" < host-CLAUDE.md`
4. Update `dns/marceaub-subdomains.txt` if a name was added, and
   `nginx-subdomain-migration.md` if exposure or firewall posture changed.
5. Commit.

## Automatic sync on session end

`tools/sync-on-exit.sh` commits and pushes any changes when a Claude Code session in this
repo ends. It stages everything, commits with a timestamped message and pushes to
`origin main`; if there is nothing to commit or the push fails, it says so in the log and
leaves the working tree untouched. It skips sessions whose working directory is outside the
repo, aborts if an obvious secret is staged, and never force-pushes.

The script is inert until it is registered as a `SessionEnd` hook. Add this to
`.claude/settings.json` (project scope, shared) to activate it:

```json
{
  "hooks": {
    "SessionEnd": [
      {
        "matcher": "*",
        "hooks": [
          {
            "type": "command",
            "command": "${CLAUDE_PROJECT_DIR}/tools/sync-on-exit.sh",
            "timeout": 60
          }
        ]
      }
    ]
  }
}
```

- Log: `~/.claude/sync-on-exit.log`
- Test it: `echo '{"cwd":"'$PWD'","reason":"other"}' | ./tools/sync-on-exit.sh`
- Disable: remove the `SessionEnd` entry again

This is convenience, not a backup: it only runs when a session ends inside this repo, and
it never force-pushes or rewrites history.

## Security notes

The workstation IPs, LAN address and public IPv6 appear throughout these docs, and the
repository is currently **public**. That is not a credential leak, but it does publish your
home network's addressing, which is a choice worth making deliberately: a private repo is
the safer default for a document set that describes your firewall posture.

Before committing anything new, confirm it contains no `.env` files, tokens, private keys,
database dumps or password material. `.gitignore` already excludes `.env`, `.env.*`,
`*.local.json`, logs, backups and Claude local state. A secret that reaches git history
needs rotation, not just deletion.
