#!/usr/bin/env bash
# Installs (or restarts) the phone-friendly status page as a service that starts with the server.
#   bash deploy/install_dashboard.sh          install / restart after a git pull
#   bash deploy/install_dashboard.sh --off    stop and remove it
# Port: DASHBOARD_PORT in .env (default 8080). Password: DASHBOARD_PASSWORD in .env (created if missing).
# The port must also be open in the server's AWS security group (inbound TCP, ideally from your IP only).
set -euo pipefail
cd "$(dirname "$0")/.."
NAME=market-gossips-dashboard
TARGET=/etc/systemd/system/$NAME.service

if [ "${1:-}" = "--off" ]; then
  sudo systemctl disable --now "$NAME" 2>/dev/null || true
  sudo rm -f "$TARGET" && sudo systemctl daemon-reload && echo "Dashboard OFF"
  exit 0
fi

touch .env && chmod 600 .env
if ! grep -q '^DASHBOARD_PASSWORD=.\{8,\}' .env; then
  echo "DASHBOARD_PASSWORD=$(.venv/bin/python -c 'import secrets; print(secrets.token_urlsafe(12))')" >> .env
  echo "Created DASHBOARD_PASSWORD in .env"
fi
PORT=$(grep -oP '^DASHBOARD_PORT=\K\d+' .env || echo 8080)

sed -e "s#__APP__#$(pwd)#g" -e "s#__USER__#$(whoami)#g" deploy/dashboard.service | sudo tee "$TARGET" >/dev/null
sudo systemctl daemon-reload
sudo systemctl enable "$NAME" >/dev/null 2>&1
sudo systemctl restart "$NAME"
sleep 2
systemctl is-active --quiet "$NAME" && echo "Dashboard ON (port $PORT)" || { echo "Dashboard FAILED to start:"; sudo journalctl -u "$NAME" -n 20 --no-pager; exit 1; }
IP=$(curl -s -m 3 https://checkip.amazonaws.com || echo "<server-ip>")
echo "Open http://$IP:$PORT on your phone (any user name, password = DASHBOARD_PASSWORD in .env)"
