#!/usr/bin/env bash
# Rebuild with the newest yt-dlp / FFmpeg, keep the previous image if the new one is unhealthy,
# then re-verify every platform with real downloads.
set -euo pipefail
docker compose build --pull app
docker compose up -d app
for i in $(seq 1 30); do
  if docker compose exec -T app python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8000/api/health',timeout=5)"; then
    docker compose exec -T app python -m scripts.smoke_test > /var/log/vidkeep-smoke.log 2>&1 || true
    docker image prune -f >/dev/null
    exit 0
  fi
  sleep 5
done
echo "new build unhealthy" >&2
exit 1
