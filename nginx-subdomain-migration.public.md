<!-- Public twin: addresses and ports redacted. The real file is local only. -->
# Nginx migration to HTTPS subdomains (2026-11-28)

## Result

All nine services now answer at `https://{name}.marceaub.lat` with individually issued
Let's Encrypt certificates, on standard `80`/`443`, IPv4 and IPv6. HTTP 301s to HTTPS,
unknown hosts are dropped. Legacy high-port blocks are **still enabled** pending your sign-off.

| Host | Backend | Status |
|---|---|---|
| <private-service>.marceaub.lat | 127.0.0.1:<port> | 200 |
| dockge.marceaub.lat | 127.0.0.1:<port> | 200 |
| ntfy.marceaub.lat | 127.0.0.1:<port> | 404 on `/` (by design, `NTFY_WEB_ROOT=disable`); `/v1/health` = healthy |
| <private-service>.marceaub.lat | 127.0.0.1:<port> | 200 |
| pufferpanel.marceaub.lat | 127.0.0.1:<port> | 200 |
| jellyfin.marceaub.lat | <lan-ip>:<port> (wake socket) | 302 -> `web/` |
| dispatcharr.marceaub.lat | 127.0.0.1:<port> | 200 |
| aiostreams.marceaub.lat | 127.0.0.1:<port> | 200 |
| grafana.marceaub.lat | 127.0.0.1:<port> | 302 -> `/login` (200); restarted 2026-11-28 |
| server.marceaub.lat | placeholder text | 200, reserved for the dashboard |

## Backup

`~/backups/nginx-backup-20261128-210924` (mode 700, archives 600)

- `etc-nginx.tar.gz`, `etc-letsencrypt.tar.gz` (contains private keys; keep local)
- `grafana.ini`, `network.xml`, and the three compose files, plus `.pre-edit` copies of each
- `SHA256SUMS`

Verified with `tar -tzf` and `diff -rq` against extracted copies: exact match on both
trees before any change. Baseline `nginx -t` passed.

## What changed on the host

- `/etc/nginx/nginx.conf`: `server_tokens off`, `server_names_hash_bucket_size 64`,
  `ssl_protocols TLSv1.2 TLSv1.3` (TLS 1.0/1.1 dropped).
- New snippets: `proxy-xff.conf`, `proxy-websocket.conf`, `acme-webroot.conf`.
- New http-level file: `conf.d/<port>-upgrade-map.conf` (`$connection_upgrade`),
  `conf.d/<port>-<private-service>-limits.conf` (zone `<private-service>_login_https`).
- `00-default.conf`: `444` on 80, `ssl_reject_handshake` on 443 for unknown names.
- One vhost pair (80 redirect + 443 proxy) per host, symlinked from `sites-available`.
- `/var/www/letsencrypt/.well-known/acme-challenge` created as the renewal webroot.

## Certificates

Ten lineages, all `authenticator = webroot`, expiring 2027-02-26. The legacy
`server.marceaub.lat` cert was migrated off `authenticator = standalone` (which would
have broken the moment nginx bound port 80) and reissued once, then validated with a
staging dry-run through Cloudflare's proxy.

## App config applied and restarted (2026-11-28)

| File | Value now | Applied by |
|---|---|---|
| `/etc/grafana/grafana.ini` | `protocol = http`, `domain`/`root_url` = grafana.marceaub.lat | `systemctl restart grafana-server` |
| `/home/marceau/<private-service>/compose.yml` | `DOMAIN: https://<private-service>.marceaub.lat` | `docker compose up -d <private-service>` |
| `/home/marceau/minecraft/ntfy/compose.yaml` | `NTFY_BASE_URL=https://ntfy.marceaub.lat` | `docker compose up -d ntfy` |
| `/home/marceau/minecraft/aiostreams-local/compose.yaml` | `BASE_URL=https://aiostreams.marceaub.lat` | `docker compose up -d aiostreams` |
| `/etc/jellyfin/network.xml` | `KnownProxies` = 127.0.0.1, <lan-ip> | `systemctl restart jellyfin.service` |

Verified live: `DOMAIN`, `NTFY_BASE_URL`, `BASE_URL` present in the running containers; Grafana serves 302 → `/login` (200).

## Legacy retirement (2026-11-28)

- Symlinks removed for `<private-service>`, `dockge`, `ntfy`, `pufferpanel.conf`; the legacy
  `conf.d/<private-service>.conf` moved to `/etc/nginx/legacy-disabled/`. Source files remain in
  `sites-available/`, unlinked, for rollback. All high-port listeners are gone.
- UFW allows removed for <port>, <port>, <port>, <port>, <port>, <port>, <port>, <port>, <port>, <port>,
  <port>, <port>, <port>, <port>. Verified blocked from the public IPv6 address.
- Remaining UFW allows: 80/<port>, SSH, Tailscale, all of `<lan-ip>/<port>` (LAN-wide, pre-existing),
  Minecraft <port>, Plex <port>/<port>, Jellyfin <port>.
- LobeChat stopped and `restart=no`; port <port> closed.
- Grafana rebound to `127.0.0.1:<port>` (`http_addr`), so only nginx can reach it.

### LAN / TV access

- Jellyfin: `http://<lan-ip>:<port>` (LAN-only; UFW allows <lan-ip>/<port>, denies the rest).
- Jellyfin HTTPS wake socket: `http://<lan-ip>:<port>`.
- Note: the broad `<lan-ip>/<port>` UFW rule still permits LAN clients to reach backend
  ports such as <port>, <port>, <port>. That is LAN-only, not internet exposure.

## ntfy resetup (2026-11-28)

- Web UI enabled: `NTFY_WEB_ROOT=/` (was `disable`).
- Access model: `NTFY_AUTH_DEFAULT_ACCESS=read-only`. Admin user `marceau` kept with
  read-write on all topics; anonymous can subscribe but not publish.
- Verified: `/` 200 text/html, `/v1/health` healthy, anonymous publish 403,
  anonymous poll 200. `user.db` and `cache.db` untouched.
- To publish (scripts, curl), issue a token:
  `sudo docker exec -it ntfy ntfy token add marceau`, then
  `curl -H "Authorization: Bearer <token>" -d "msg" https://ntfy.marceaub.lat/<topic>`.
- Alert-wiring check: no config referenced the old `:<port>` URL. One stale reference found
  and fixed: `weekly-report` used `GRAFANA_URL=https://server.marceaub.lat:<port>`, now
  `http://127.0.0.1:<port>` (host network, Grafana loopback-bound). Grafana `/api/health`
  returns 200 from inside that container.

## JupyterLab (2026-11-28)

- `jupyterlab.marceaub.lat` was already in DNS; there was no vhost for it.
- `jupyter.service` changed from native HTTPS on `[::]:<port>` (using the `server.marceaub.lat`
  cert, wrong name) to plain HTTP on `127.0.0.1:<port>`; Nginx terminates TLS.
  Unit backup: `jupyter.service.pre-edit`.
- Vhost: 80 redirect + ACME, 443 proxy with WebSocket, `client_max_body_size 200m`,
  3600s timeouts. Cert `authenticator = webroot`, valid to 2027-02-26.
- Verified externally: `/` 302, `/lab` 302 -> `/login`, `/login` 200, valid chain.
- Security: the plaintext `IdentityProvider.token` was removed from the unit. The token now
  lives in `/etc/jupyter/token` (0640 root:marceau), referenced by
  `JUPYTER_TOKEN_FILE` in `/etc/jupyter/jupyter.env`. Rotated and verified: new token 200,
  old token 403, nothing in `ps`. Old token remains only in `jupyter.service.pre-edit`.

## Service inventory after migration

Proxied (11): <private-service>, dockge, ntfy, <private-service>, pufferpanel, jellyfin, dispatcharr,
aiostreams, grafana, jupyterlab, server.marceaub.lat (dashboard placeholder).

| Left over | Port | Exposure | Verdict |
|---|---|---|---|
| Jellyfin HTTPS wake socket | <port> | public IPv6, UFW allowed | only non-Nginx public listener; close if no remote TV |
| Plex | <port>/<port> | UFW rules exist, service inactive | stale rules, remove |
| Prometheus / node_exporter / mc-monitor | <port> / <port> / <port> | loopback or LAN only | internal metrics, do not expose |
| cAdvisor / VictoriaMetrics / exporters | <port> / <port> / <port> etc | loopback only | internal |
| Gluetun control API | <port> | LAN only | keep internal, consider loopback bind |
| torr-bridge | <port> | LAN only | internal helper |
| PufferPanel, dispatcharr, aiostreams direct | <port>/<port>, <port>, <port> | LAN only | proxied already; direct ports unused |
| LobeChat | <port> | stopped, `restart=no` | closed |
| SSH, SMB, DNS, Minecraft | 22, 139/<port>, 53, <port> | non-HTTP | keep |
| Pi-hole web admin | none | lighttpd inactive | DNS only |

Note: the broad UFW rule `<lan-ip>/<port> allow` means LAN clients can reach every port,
including metrics and the Gluetun control API. Public IPv6 is blocked for all of them.

## Open items

1. Rotate the plaintext `SECRET_KEY` in `aiostreams-local/compose.yaml` into `.env`.
2. Build the dashboard on `server.marceaub.lat` (currently placeholder text).
3. Jellyfin cold start after 15 min idle can take ~9 s; the first request may 502.
   Consider raising `proxy_read_timeout` on that vhost or disabling `--exit-idle-time`.
4. Confirm <private-service>/<private-service>/Dockge logins from a real client on mobile data.
