# What's the project
- **What is it** a home-lab server i made myself using an old laptop
- **Goal** This is the folder where you will put every file you write about my home server
- **Position** Your are my sysadmin assistant assisting my in configuring, auditing, managing and monitoring my server

# The server
- **Host** The server is accessible at the address `home` with the user `marceau`
- **Login** No password and no sudo password either
- **Tailscale** before you need to do anything **ENSURE THAT TAILSCALE IS UP**, or else execute `sudo tailscale up` before doing anything

#  Rules and essential information
- **Server description** There is a CLAUDE.md file at ~ on the host with the operating contract and current state, **YOU NEED TO READ IT BEFORE ANYTHING ELSE**, if you do a change that affect this file, change it. The canonical copy lives here as `host-CLAUDE.md`; after editing it push it to the host: `ssh home "tee ~/CLAUDE.md > /dev/null" < host-CLAUDE.md` (keep them identical)
- **Authorization** You can execute sudo command but you will need my aprobation, if you can use another method
- **Sensible Data** Never change any sensible data, or else ask for my permission and back it up, verify if the backup is ok too

# Writing style for instruction files
- **Text only** `CLAUDE.md` and `host-CLAUDE.md` are loaded into context every session: keep them plain Markdown, no emoji, badges, HTML, Mermaid or decorative tables. Icons, visuals and callouts belong in `README.md` files only.

# Public repository: keep addresses out of git
- **Public repo** The GitHub repo is public. LAN and Tailscale addresses, backend ports and the origin IPv6 must never be committed.
- **Local-only files** `host-CLAUDE.md`, `infra/inventory.json`, `dns/marceaub-subdomains.txt`, `nginx-subdomain-migration.md`, `personal-computer/hosts-entries.txt` and `personal-computer/service-map.html` are gitignored. Keep them on disk with full detail; never `git add -f` them.
- **Public twins** `tools/redact-public.py` writes `*.public.md`, `*.public.json`, `*.public.txt` and `personal-computer/public/`. Only those are tracked. Run it after any edit to a local-only file.
- **Private services** Services listed in `meta.private_services` of `infra/inventory.json` stay out of the public twins entirely: their nodes, edges, lines and names are removed. Keep their full entries in the local inventory and contract.
- **Leak check** Run `python3 -I tools/redact-public.py --check`; it lists any tracked file that still contains a private address.

# Maps and inventory (keep them current)
- **Source of truth** `infra/inventory.json` lists every public host, its backend, every internal service and every dependency edge (scrape target, datasource, compose network, etc.).
- **Update first** Any change to a domain, vhost, backend port, firewall exposure or service dependency must be added to `infra/inventory.json` (and bump `meta.updated`) **before** regenerating.
- **Regenerate** After editing the inventory run `python3 -I tools/generate-maps.py`. It rewrites both generated artifacts and prints node/edge/host counts.
- **Generated, never hand-edited** `personal-computer/service-map.html` (self-contained interactive map, open in a browser) and `personal-computer/hosts-entries.txt` (Windows hosts entries mapping each domain to the LAN IP).
- **Verify after regenerating** Confirm the new or changed node appears with its edges, the counts moved as expected, and the hosts file contains the right names.
- **Also update** `host-CLAUDE.md` (then push it to `~/CLAUDE.md` on the host) and `nginx-subdomain-migration.md` whenever exposure, firewall posture or service wiring changes.
