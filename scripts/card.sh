#!/usr/bin/env bash
# Model card: server details, Hugging Face metadata and benchmark history for one model.
# Usage: scripts/card.sh [--json] [--no-hub] [--save] <model> [target]   or   scripts/card.sh [--json] [--no-hub] [--save] --all [target]
#   --all   a card for every model each endpoint serves   --save  also write Markdown cards to reports/model-cards/
. "$(dirname "$0")/_lib.sh"
for a in "$@"; do
  case "$a" in
    --json|--no-hub|--all|--save|"") ;;
    -*) echo '{"outcome":"rejected","reason":"unknown option"}'; exit 0 ;;
    *) [[ "$a" =~ ^[A-Za-z0-9][A-Za-z0-9._:/-]{0,120}$ ]] || { echo '{"outcome":"rejected","reason":"invalid model or target name"}'; exit 0; } ;;
  esac
done
exec "$PY" -I "$ROOT/scripts/card.py" "$@"
