# Lightweight Charts bundle — self-host fallback (DEC-045 module 40 v2.0)

`lightweight-charts.standalone.production.js` — TradingView Lightweight
Charts v4.2.0, Apache 2.0 (redistributable per LICENSE).

## Source

Downloaded from
https://unpkg.com/lightweight-charts@4.2.0/dist/lightweight-charts.standalone.production.js

Size: 163 551 bytes.
SRI: `sha384-OK7vELvjHdhUFi31JYioPIcRHTROLdcDa6ZsNWgvgLaKj+9JqhU0Ad8g4wz3CXjA`

## Why self-host

RFC-4 Round 2 module 40 v2.0 — CDN `unpkg.com` is primary delivery
mechanism (with SRI integrity), this self-host bundle is the
**fallback** triggered automatically if the CDN load fails (browser
offline, CDN downtime, firewall blocking unpkg). Apache 2.0 makes
redistribution legal.

## Refresh

When bumping Lightweight Charts version (e.g. 4.3.x), re-run :

```bash
python -c "
import urllib.request, hashlib, base64
url = 'https://unpkg.com/lightweight-charts@<NEW_VERSION>/dist/lightweight-charts.standalone.production.js'
data = urllib.request.urlopen(url, timeout=30).read()
print('SRI: sha384-' + base64.b64encode(hashlib.sha384(data).digest()).decode())
"
```

Then update `templates/signal_detail.html` `integrity=` attribute.

## PH5-D24 policy exception

Phase 5 `dashboard/endpoints/web.py:18` lock — "Static assets via CDN
only — NO `static/` dir" — formally extended by **PH5-D24-bis
exception** (RFC-1 acquittement Round 2 module 40 v2.0) : `static/`
allowed UNIQUEMENT pour assets TradingView Lightweight Charts.
Bootstrap/jQuery/Plotly/DataTables restent CDN-only.
