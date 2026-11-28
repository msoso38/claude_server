# Files for the personal computer

Everything here is generated from `../infra/inventory.json` by
`python3 -I tools/generate-maps.py`. Do not edit the generated files by hand.

## service-map.html

Self-contained interactive map of every domain and the links between services.
No internet, no CDN, no install: double-click it, or open it in any browser.
Works the same on Windows, macOS and Linux.

- Hover a node to highlight its connections.
- Click a node for its group, backend, notes and an Open link.
- Search filters by host, port or description.
- Group buttons toggle clients / proxy / public / internal.
- Drag to pan, wheel to zoom, "reset view" restores the framing.

## hosts-entries.txt

LAN overrides for the Windows hosts file. Each `*.marceaub.lat` name is pointed at
`<lan-ip>` so the PC talks to the server over the LAN instead of the public
IPv6 path.

Install (Windows, needs admin):

1. Open Notepad as Administrator.
2. Open `C:\Windows\System32\drivers\etc\hosts`.
3. Append the lines from `hosts-entries.txt` (skip the comment lines or keep them).
4. Save, then run `ipconfig /flushdns`.

Caveats:

- Only use this on a machine that normally sits on the home LAN. If it leaves the
  network, these names will point at an unreachable address. Remove the lines (or
  keep a second hosts version) before travelling.
- Do not add an `A` record for the public names in DNS. The server is behind SFR
  CGNAT and has no public IPv4; public access is IPv6-only via the AAAA records.
- TLS certificates are valid for every name, so `https://` works unchanged.

## Regenerating

From the project root:

```
python3 -I tools/generate-maps.py
```

Update `infra/inventory.json` first whenever a domain, vhost, backend port or
dependency edge changes. The project `CLAUDE.md` contains the maintenance rule.
