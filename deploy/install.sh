#!/usr/bin/env bash
# One-time server setup on a fresh Ubuntu/Debian VPS (run as root from the project folder):
#   bash deploy/install.sh
# Installs Docker, starts VidKeep behind Caddy (HTTPS), and schedules a weekly rebuild that
# pulls the newest yt-dlp + FFmpeg and re-runs the platform verification.
set -euo pipefail
cd "$(dirname "$0")/.."
if ! command -v docker >/dev/null; then
  curl -fsSL https://get.docker.com | sh
fi
[ -f .env ] || { cp .env.example .env; sed -i "s/^SESSION_SECRET=.*/SESSION_SECRET=$(openssl rand -hex 32)/" .env; echo "Edit .env (DOMAIN, ACCESS_CODE) then re-run."; exit 1; }
mkdir -p secrets && chmod 700 secrets
docker compose up -d --build
install -m 0755 deploy/update.sh /usr/local/bin/vidkeep-update
cat > /etc/systemd/system/vidkeep-update.service <<UNIT
[Unit]
Description=Rebuild VidKeep with the latest yt-dlp and verify platforms
[Service]
Type=oneshot
WorkingDirectory=$(pwd)
ExecStart=/usr/local/bin/vidkeep-update
UNIT
cat > /etc/systemd/system/vidkeep-update.timer <<UNIT
[Unit]
Description=Weekly VidKeep extractor update
[Timer]
OnCalendar=Sun 03:30
RandomizedDelaySec=1h
Persistent=true
[Install]
WantedBy=timers.target
UNIT
systemctl daemon-reload && systemctl enable --now vidkeep-update.timer
echo "VidKeep is running. Health: curl -s https://\$(grep ^DOMAIN= .env | cut -d= -f2)/api/health"
