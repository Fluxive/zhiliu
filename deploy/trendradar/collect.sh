#!/bin/bash
set -euo pipefail
cd /opt/zhiliu-trendradar
docker run --rm --name zhiliu-trendradar -v "$PWD:/app:ro" -v "$PWD/output:/app/output" -v "$PWD/config/zhiliu.yaml:/app/config/config.yaml:ro" -w /app ghcr.io/astral-sh/uv:python3.13-bookworm-slim /app/.venv/bin/python -m trendradar
python3 - <<'PY' | docker compose --project-directory /opt/zhiliu exec -T backend python -c '
import json, pathlib, sys
rows = json.load(sys.stdin)
if not rows:
    raise SystemExit("No RSS candidates")
tmp = pathlib.Path("/data/trendradar.tmp")
tmp.write_text(json.dumps(rows))
tmp.replace("/data/trendradar.json")
print("TrendRadar candidates:", len(rows))
'
import json, sqlite3
from datetime import datetime
from zoneinfo import ZoneInfo
day = datetime.now(ZoneInfo("Asia/Shanghai")).date()
db = sqlite3.connect(f"file:output/rss/{day}.db?mode=ro", uri=True)
rows = db.execute("""SELECT feed_id, title, url, published_at FROM rss_items
    WHERE datetime(published_at) >= datetime('now','-7 days')
    AND datetime(published_at) <= datetime('now','+8 hours')
    AND url LIKE 'https://%' ORDER BY published_at DESC LIMIT 500""")
print(json.dumps(rows.fetchall()))
PY
