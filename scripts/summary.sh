#!/usr/bin/env bash
. "$(dirname "$0")/_lib.sh"
ID="$1"
[[ "$ID" =~ ^[0-9]{8}T[0-9]{6}Z-[a-z0-9.-]+-c[0-9]+-[0-9a-f]{4}$ ]] || { echo '{"error":"invalid run id"}'; exit 0; }
BENCH=$(cfg path data_dir) || exit 1
D="$BENCH/$ID"
[[ -f "$D/run.json" ]] || { echo '{"error":"run not found"}'; exit 0; }
if [[ ! -f "$D/COMPLETED" ]]; then jq -c '{run_id, outcome, note:"not completed; exclude from recommendations"}' "$D/run.json"; exit 0; fi
jq -n --slurpfile r "$D/run.json" --slurpfile s <(jq -f "$ROOT/filters/summary.jq" "$D/profile_export_aiperf.json") \
  --arg ev "$D/profile_export_aiperf.json" '{run: $r[0], metrics: $s[0], evidence_path: $ev}'
