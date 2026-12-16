#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ ! -e .env ]]; then
  (umask 077; printf 'LAB_DB_PASSWORD=%s\n' "$(openssl rand -hex 24)" > .env)
fi
docker compose config --quiet
docker compose up -d --build --wait
