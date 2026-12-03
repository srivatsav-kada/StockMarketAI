#!/usr/bin/env bash
# Server setup for Ubuntu 24.04 (safe to re-run after every git pull).
#   cd ~/apps/StockMarketAI && bash deploy/setup_server.sh
set -euo pipefail
cd "$(dirname "$0")/.."
echo "== Setting up $(pwd)"

echo "== System packages (Python venv + the libraries headless Chrome needs to render videos)"
sudo apt-get update -qq
sudo apt-get install -y -qq python3-venv python3-pip git \
  libnss3 libatk1.0-0t64 libatk-bridge2.0-0t64 libcups2t64 libxkbcommon0 libxcomposite1 \
  libxdamage1 libxfixes3 libxrandr2 libgbm1 libasound2t64 libpango-1.0-0 libcairo2 libdrm2 \
  libxshmfence1 fonts-noto-color-emoji fonts-liberation

echo "== Clock: India time (cron runs on it)"
sudo timedatectl set-timezone Asia/Kolkata

echo "== Python packages"
[ -d .venv ] || python3 -m venv .venv
.venv/bin/python -m pip install -q --upgrade pip
.venv/bin/python -m pip install -q -r requirements.txt

echo "== Remotion (video renderer) + its headless Chrome"
(cd VIDEO_ENGINE && (npm ci --no-audit --no-fund || npm install --no-audit --no-fund) && npx remotion browser ensure)

echo "== Folders and permissions"
mkdir -p logs SECRETS DATA_CACHE
chmod 700 SECRETS
[ -f .env ] && chmod 600 .env

echo "== Checks"
echo "time:    $(date '+%Y-%m-%d %H:%M %Z')"
echo "python:  $(.venv/bin/python --version)"
echo "node:    $(node --version)"
echo "claude:  $(command -v claude >/dev/null && claude --version || echo 'NOT FOUND (curl -fsSL https://claude.ai/install.sh | bash)')"
(cd VIDEO_ENGINE && npx remotion compositions src/index.ts >/dev/null 2>&1 && echo "render:  OK (Chrome starts)" || echo "render:  FAILED: run 'cd VIDEO_ENGINE && npx remotion compositions src/index.ts' to see why")
[ -f SECRETS/youtube_token.json ] && echo "youtube: login file present" || echo "youtube: MISSING SECRETS/youtube_token.json (copy it from the laptop)"
[ -f .env ] && grep -q '^IG_ACCESS_TOKEN=.\+' .env && echo "insta:   token present" || echo "insta:   MISSING .env with IG_ACCESS_TOKEN (copy it from the laptop)"
[ -f .env ] && grep -q '^CLAUDE_CODE_OAUTH_TOKEN=.\+' .env && echo "claude:  automation token present" || echo "claude:  add CLAUDE_CODE_OAUTH_TOKEN to .env (run: claude setup-token)"
echo "== Done. When the checks above are all OK, turn the schedule on: bash deploy/install_cron.sh"
