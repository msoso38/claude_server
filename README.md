<div align="center">

# 🏠 claude_server

**The brain of a home lab running on an old laptop.**
Topology, contracts and tooling, versioned. The server is remote; everything known about it lives here.

![OS](https://img.shields.io/badge/OS-Ubuntu_24.04.5_LTS-E95420?logo=ubuntu&logoColor=white)
![proxy](https://img.shields.io/badge/edge-nginx-009639?logo=nginx&logoColor=white)
![dns](https://img.shields.io/badge/DNS-Cloudflare_AAAA-F38020?logo=cloudflare&logoColor=white)
![vpn](https://img.shields.io/badge/private-Tailscale-242938?logo=tailscale&logoColor=white)
![stacks](https://img.shields.io/badge/workloads-Docker-2496ED?logo=docker&logoColor=white)
![doc](https://img.shields.io/badge/IPv4-none,_CGNAT-lightgrey)

</div>

> [!WARNING]
> Documentation and tooling only. No secrets, keys or `.env` files in this repo.
> See [Security](#-security).

---

## 🗺️ The shape of it

```mermaid
flowchart LR
    I((🌍 Internet<br/>IPv6 only)) -->|AAAA| CF[☁️ Cloudflare DNS]
    CF --> NG[🛡️ nginx :<port>/:<port><br/>TLS · HSTS · UFW · CrowdSec]
    L(💻 LAN) --> NG
    T(🔒 Tailscale) --> NG
    NG --> S1[🔑 <private-service>]
    NG --> S2[🎬 Jellyfin]
    NG --> S3[📊 Grafana]
    NG --> S4[💰 <private-service> Budget]
    NG --> S5[🔔 ntfy]
    NG --> S6[🧪 JupyterLab]
    S3 -.scrape.-> P[📈 Prometheus]
```

Native IPv6 ingress, Tailscale for private access, nginx as the only public door.
No public IPv4 exists, so port-forwarding is never the answer.

## 🚦 Service surface

| | Host | Backend |
|---|---|---|
| 🔑 | [<private-service>](https://<private-service>.marceaub.lat) | `127.0.0.1:<port>` |
| 🎬 | [jellyfin](https://jellyfin.marceaub.lat) | `<lan-ip>:<port>` (wake-on-demand) |
| 📊 | [grafana](https://grafana.marceaub.lat) | `127.0.0.1:<port>` |
| 💰 | [<private-service>](https://<private-service>.marceaub.lat) | `127.0.0.1:<port>` (rate-limited login) |
| 🔔 | [ntfy](https://ntfy.marceaub.lat) | `127.0.0.1:<port>` (read-only default) |
| 🧪 | [jupyterlab](https://jupyterlab.marceaub.lat) | `127.0.0.1:<port>` |
| 🐳 | [dockge](https://dockge.marceaub.lat) | `127.0.0.1:<port>` |
| 🎮 | [pufferpanel](https://pufferpanel.marceaub.lat) | `127.0.0.1:<port>` |
| 📺 | [dispatcharr](https://dispatcharr.marceaub.lat) | `127.0.0.1:<port>` |
| 🎞️ | [aiostreams](https://aiostreams.marceaub.lat) | `127.0.0.1:<port>` |
| 🌐 | [server](https://server.marceaub.lat) | static placeholder |

Everything else (Prometheus, exporters, VictoriaMetrics, Gluetun, Minecraft) listens
inside the LAN or a container network and is **not reachable from the internet by design**.

## 📂 Layout

| Path | What |
|---|---|
| 📜 `host-CLAUDE.md` | The operating contract. Canonical copy of `~/CLAUDE.md` on the host |
| 🧭 `infra/inventory.json` | Source of truth: nodes, edges, meta |
| ⚙️ `tools/generate-maps.py` | Inventory → hosts file + interactive map |
| 🌍 `dns/marceaub-subdomains.txt` | Cloudflare BIND import (AAAA) |
| 🧾 `nginx-subdomain-migration.md` | 2026-11-28 migration record |
| 🖥️ `personal-computer/` | Generated map + Windows hosts overrides |

## ✨ Interactive service map

`personal-computer/service-map.html` is one self-contained file. No CDN, no install.

`hover` connections · `click` details · `search` anything · `drag/wheel` pan and zoom

## ⚡ Quick start

```bash
tailscale status              # if home is missing: sudo tailscale up
ssh home                      # key auth, passwordless sudo
cat ~/CLAUDE.md               # read the contract first

python3 -I tools/generate-maps.py   # rebuild map + hosts entries
```

Full map: see [Hosts overrides](personal-computer/README.md) for the Windows side.

## 📏 Rules of the house

1. 🛡️ **Tailscale first**, always.
2. 👀 **Read before touching**: `journalctl`, `docker logs`, `ss -tulpn`.
3. 🙋 **Ask before `sudo`** or anything destructive; back up, then verify the backup.
4. ✅ **Validate**: `nginx -t`, `docker compose config`, then prove it answers.
5. 🧭 **Inventory first**, regenerate second, commit third.

## 🔄 Adding a service

```bash
# 1. edit infra/inventory.json, bump meta.updated
python3 -I tools/generate-maps.py                      # 2. regenerate
ssh home "tee ~/CLAUDE.md > /dev/null" < host-CLAUDE.md # 3. push contract
git commit -am "service: …"                             # 4. commit
```

Generated files are build output. Never hand-edit them.

<details>
<summary>🤖 <b>Auto-sync on session end</b> (hook setup)</summary>

`tools/sync-on-exit.sh` commits and pushes when a Claude Code session ends inside this
repo. Inert until registered as a `SessionEnd` hook in `.claude/settings.json`:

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

Log: `~/.claude/sync-on-exit.log` · Test: `echo '{"cwd":"'$PWD'","reason":"other"}' | ./tools/sync-on-exit.sh`

Convenience, not backup. Never force-pushes, never rewrites history.
</details>

## 🔐 Security

The repo is currently **public** and these docs contain the LAN address, public IPv6 and
firewall posture. Not a credential leak, but a deliberate choice to reconsider: a private
repo is the safer default. `.gitignore` already blocks `.env*`, `*.local.json`, logs,
backups and local Claude state. A secret that lands in git history needs rotation.
