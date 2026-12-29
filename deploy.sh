#!/usr/bin/env bash
# Run on the server from the repo root: bash deploy.sh
# Safe to run again: laws already loaded are skipped.
set -euo pipefail
cd "$(dirname "$0")"

for key in SARVAM_API_KEY DOMAIN ADMIN_USERS; do
  grep -q "^$key=." .env 2>/dev/null || { echo "Set $key in .env first (see README, Deploy)."; exit 1; }
done

command -v docker >/dev/null || curl -fsSL https://get.docker.com | sudo sh

mkdir -p laws data
sudo docker compose build
if compgen -G "laws/*.pdf" >/dev/null; then
  sudo docker compose stop app  # one writer at a time for SQLite and Chroma
  sudo docker compose run --rm app python -m app.ingest_acts laws
fi
sudo docker compose up -d
echo "Running. Open your domain (from DOMAIN in .env) over https."
