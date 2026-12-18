#!/usr/bin/env bash
# Show sweep progress and recent runs.
. "$(dirname "$0")/_lib.sh"
BENCH=$(cfg path data_dir) || exit 1; REPORTS=$(cfg path reports_dir) || exit 1
for p in "$REPORTS"/*.pid; do
  [[ -f "$p" ]] || continue; ts=$(basename "$p" .pid); pid=$(cat "$p")
  if kill -0 "$pid" 2>/dev/null; then echo "RUNNING  $ts  (pid $pid)"
  elif [[ -s "$REPORTS/$ts-report.md" ]]; then echo "DONE     $ts  -> $REPORTS/$ts-report.md"
  else echo "FAILED   $ts  (see $REPORTS/$ts.log)"; fi
done
[[ -d "$BENCH/.lock" ]] && echo "Benchmark in progress: $(cat "$BENCH/.lock/run_id" 2>/dev/null)"
echo; echo "Recent runs ($BENCH):"
"$ROOT/scripts/list.sh" 12 | jq -r '[.run_id, (.target // "-"), .model, .profile, ("c" + (.concurrency|tostring)), .outcome] | @tsv' | column -t
