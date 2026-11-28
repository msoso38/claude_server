# 🖥️ Files for the personal computer

Everything here is generated from [`../infra/inventory.json`](../infra/inventory.json):

```bash
python3 -I tools/generate-maps.py   # run from the project root
```

> [!NOTE]
> Generated. Do not edit by hand.

| File | What it is |
|---|---|
| 🗺️ [`service-map.html`](service-map.html) | Interactive map of every domain and the links between services |
| 🌐 [`hosts-entries.txt`](hosts-entries.txt) | LAN overrides for the Windows hosts file |

## 🗺️ service-map.html

One self-contained file. No internet, no CDN, no install. Double-click it.

`hover` connections · `click` details + link · `search` host/port/description
`toggles` show or hide clients / proxy / public / internal · `drag/wheel` pan and zoom

## 🌐 hosts-entries.txt

Points each `*.marceaub.lat` name at `<lan-ip>` so a machine on the home LAN talks to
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
first, then regenerate.
