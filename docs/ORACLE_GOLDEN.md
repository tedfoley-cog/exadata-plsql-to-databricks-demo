# Regenerating the Oracle golden outputs (optional)

`golden/` and `exadata_snapshot/` are committed, so the demo never needs Oracle. To prove they came from a real Oracle
engine, or after changing a package or the seed:

```bash
docker run -d --name exa-free -p 1521:1521 -e ORACLE_PASSWORD -e APP_USER=KCV -e APP_USER_PASSWORD="$KCV_ORACLE_PASSWORD" \
  gvenzl/oracle-free:23-slim-faststart
.venv/bin/pip install -r requirements-oracle.txt
export KCV_ORACLE_PASSWORD=...        # never commit it
make golden                            # seed + ops evidence + oracle_golden.py
```

`tools/oracle_golden.py` drops and recreates the KCV schema objects, loads the seed, replays the 2026-11-29 close to
produce `exadata_snapshot/`, applies the PowerCenter mappings to the 2026-11-30 landing files with
`tools/informatica_emulator.py`, runs `pkg_daily_close.run(DATE '2026-11-30')` and exports the seven outputs to `golden/`.
Scheduler jobs are created as exported and then disabled so nothing fires on its own.
