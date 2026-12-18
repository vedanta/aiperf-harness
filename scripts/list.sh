#!/usr/bin/env bash
. "$(dirname "$0")/_lib.sh"
LIMIT="${1:-20}"; [[ "$LIMIT" =~ ^[0-9]+$ ]] || exit 2
BENCH=$(cfg path data_dir) || exit 1
ls -1d "$BENCH"/2*/ 2>/dev/null | sort -r | head -n "$LIMIT" | while read -r d; do
  if [[ -f "$d/run.json" ]]; then jq -c '{run_id, target: (.target_alias // null), model, profile, concurrency, outcome, started}' "$d/run.json"
  else echo "{\"run_id\":\"$(basename "$d")\",\"outcome\":\"unknown\"}"; fi
done
