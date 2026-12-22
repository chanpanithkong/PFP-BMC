# Restore drill and health probes (NFR-04)

22 December 2026, demo data, development laptop. Total time: 11 seconds. The limit is four hours.

```
account: 5 restored, 5 when the backup began ok
listing: 13 restored, 13 when the backup began ok
offer: 10 restored, 10 when the backup began ok
media: 5 restored, 5 when the backup began ok
event: 89 restored, 89 when the backup began ok
private files opened: 5
Restore check passed for 20261222T095611Z
```

| Probe | Normal | Redis stopped |
|---|---|---|
| /health | `{"status":"ok"} HTTP 200` | `{"status":"ok"} HTTP 200` |
| /ready | `{"status":"ready","database":"ok","redis":"ok","storage":"ok"} HTTP 200` | `{"status":"not_ready","database":"ok","redis":"down","storage":"ok"} HTTP 503` |
