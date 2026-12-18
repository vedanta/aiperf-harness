#!/usr/bin/env bash
# Preflight: is everything ready to benchmark? Checks the harness, each endpoint and each model.
# Usage: scripts/preflight.sh [--quick] [--json] [target]
#   --quick  skip the tokenizer and 1-token request checks (no load on the model server)
#   --json   machine-readable output (always exits 0); otherwise exits 1 if anything fails
. "$(dirname "$0")/_lib.sh"
for a in "$@"; do
  case "$a" in
    --quick|--json|"") ;;
    -*) echo '{"outcome":"rejected","reason":"unknown option"}'; exit 0 ;;
    *) [[ "$a" =~ ^[A-Za-z0-9][A-Za-z0-9._:/-]{0,60}$ ]] || { echo '{"outcome":"rejected","reason":"invalid target name"}'; exit 0; } ;;
  esac
done
exec "$PY" -I "$ROOT/scripts/preflight.py" "$@"
