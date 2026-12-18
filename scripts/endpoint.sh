#!/usr/bin/env bash
# Inspect endpoints: every model each server offers, with details, and which are configured.
# Usage: scripts/endpoint.sh [--json] [target]
. "$(dirname "$0")/_lib.sh"
for a in "$@"; do
  case "$a" in
    --json|"") ;;
    -*) echo '{"outcome":"rejected","reason":"unknown option"}'; exit 0 ;;
    *) [[ "$a" =~ ^[A-Za-z0-9][A-Za-z0-9._:/-]{0,60}$ ]] || { echo '{"outcome":"rejected","reason":"invalid target name"}'; exit 0; } ;;
  esac
done
exec "$PY" -I "$ROOT/scripts/endpoint.py" "$@"
