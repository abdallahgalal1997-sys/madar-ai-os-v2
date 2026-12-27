#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
mode="${1:---serve}"
if [[ "$mode" != "--serve" && "$mode" != "--smoke" ]]; then echo 'Use --serve or --smoke'; exit 2; fi
command -v docker >/dev/null
docker compose version >/dev/null
python3 -c 'import sys; assert sys.version_info[:2] == (3,12), "Python 3.12 required"'
# Fixed local-only ports, distinct transient containers, no production DSN accepted.
project="madar-preview-$$"
compose=(docker compose -p "$project" -f preview/compose.yaml)
cleanup() { "${compose[@]}" down -v --remove-orphans >/dev/null 2>&1 || true; }
trap cleanup EXIT
trap 'exit 130' INT TERM
"${compose[@]}" up -d --wait --wait-timeout 120
venv="${MADAR_PREVIEW_VENV:-.madar-preview-venv}"
python3 -m venv "$venv"
"$venv/bin/python" -m pip install --disable-pip-version-check -r requirements-postgres.txt -r requirements-push.txt -r requirements-excel.txt playwright
if [[ "$mode" == "--smoke" ]]; then
  if [[ "${CI:-}" == "true" ]]; then
    "$venv/bin/python" -m playwright install --with-deps chromium
  else
    "$venv/bin/python" -m playwright install chromium
  fi
fi
export MADAR_ENV=test MADAR_DATABASE_ENGINE=sqlite MADAR_DISPOSABLE_TEST_CLUSTERS=yes
export MADAR_TEST_POSTGRES_DSN=postgresql://postgres:madar-preview-internal-only@127.0.0.1:55432/madar_ci_source
export MADAR_TEST_POSTGRES_RESTORE_DSN=postgresql://postgres:madar-preview-internal-only@127.0.0.1:55433/madar_ci_restore
export PYTHONPATH=tests:. PYTHONDONTWRITEBYTECODE=1
unset OPENROUTER_API_KEY GITHUB_TOKEN GH_TOKEN
"$venv/bin/python" preview/launch.py "$mode"
