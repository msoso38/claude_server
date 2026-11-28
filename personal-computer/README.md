# 🖥️ Files for the personal computer

These are **local-only**. They are produced from `../infra/inventory.json` by the project
tooling and contain the LAN address and backend ports, so they are gitignored: the
repository is public. Only redacted twins live under [`public/`](public/).

```bash
python3 -I tools/generate-maps.py   # run from the project root
```

| File | What it is |
|---|---|
| 🗺️ `service-map.html` | Interactive map of every domain and the links between services |
| 🌐 `hosts-entries.txt` | LAN overrides for the Windows hosts file |
| 🔒 `public/` | Redacted twins of both, safe to commit |

## 🗺️ service-map.html

One self-contained file. No internet, no CDN, no install. Double-click it.

`hover` connections · `click` details + link · `search` host/port/description
`toggles` show or hide clients / proxy / public / internal · `drag/wheel` pan and zoom

## 🌐 hosts-entries.txt

Points each `*.marceaub.lat` name at the LAN address so a machine on the home LAN talks to
the server over the LAN instead of the public IPv6 path.

Install on Windows (admin):

1. Notepad as **Administrator** → `C:\Windows\System32\drivers\etc\hosts`
2. Append the lines from `hosts-entries.txt`
3. Save, then `ipconfig /flushdns`

> [!CAUTION]
> Only on a machine that normally sits on the home LAN. Off the network these names point
> at nothing; remove the lines before travelling. TLS still validates, `https://` works
> unchanged. Never add a public `A` record: there is no IPv4, access is IPv6-only.

Maintenance rule lives in the project [`CLAUDE.md`](../CLAUDE.md): change the inventory
first, then regenerate, then rebuild the public twins.
