#!/usr/bin/env bash
# Installs (or updates) this app's schedule as /etc/cron.d/market-gossips, using wherever the repo lives.
#   bash deploy/install_cron.sh            turn the schedule on / refresh it after a git pull
#   bash deploy/install_cron.sh --off      turn it off (removes the file)
set -euo pipefail
cd "$(dirname "$0")/.."
TARGET=/etc/cron.d/market-gossips   # cron.d file names must not contain dots

if [ "${1:-}" = "--off" ]; then
  sudo rm -f "$TARGET" && echo "Schedule OFF (removed $TARGET)"
  exit 0
fi

mkdir -p logs
sed -e "s#__APP__#$(pwd)#g" -e "s#__USER__#$(whoami)#g" -e "s#__HOME__#$HOME#g" deploy/crontab.txt \
  | sudo tee "$TARGET" >/dev/null
sudo chmod 644 "$TARGET"
echo "Schedule ON: $TARGET (app at $(pwd), runs as $(whoami), clock $(date +%Z))"
grep -E '^[0-9]' "$TARGET" | awk '{printf "  %02d:%02d  %s %s\n", $2, $1, $(NF-4), $(NF-3)}'
