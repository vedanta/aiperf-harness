#!/usr/bin/env bash
# Start an unattended benchmark sweep in the background. Survives closing the terminal.
# Usage: scripts/sweep.sh [prompt-file]    (default: prompts/sweep-all-models.md)
set -euo pipefail
. "$(dirname "$0")/_lib.sh"; cd "$ROOT"
PROMPT="${1:-prompts/sweep-all-models.md}"
REPORTS=$(cfg path reports_dir); mkdir -p "$REPORTS"
TS=$(date -u +%Y%m%dT%H%M%SZ)

# Start a local Ollama only if the default target is local and not answering.
URL=$(cfg url)
if [[ "$URL" == *localhost:11434* ]] && ! curl -s --max-time 3 "$URL/api/tags" >/dev/null; then
  echo "Starting Ollama..."; nohup ollama serve > "$REPORTS/ollama.log" 2>&1 &
  for _ in $(seq 1 20); do sleep 1; curl -s --max-time 2 "$URL/api/tags" >/dev/null && break; done
fi

TOOLS="mcp__aiperf__list_models,mcp__aiperf__preflight,mcp__aiperf__endpoint_info,mcp__aiperf__model_card,mcp__aiperf__run_benchmark,mcp__aiperf__list_runs,mcp__aiperf__get_summary"
nohup claude -p "$(cat "$PROMPT")" \
  --mcp-config .mcp.json --strict-mcp-config --allowedTools "$TOOLS" \
  > "$REPORTS/$TS-report.raw.md" 2> "$REPORTS/$TS.log" < /dev/null &
PID=$!; echo $PID > "$REPORTS/$TS.pid"
# When done, drop anything before the report's first heading.
( while kill -0 $PID 2>/dev/null; do sleep 5; done
  awk 'f||/^# /{f=1; print}' "$REPORTS/$TS-report.raw.md" > "$REPORTS/$TS-report.md" ) >/dev/null 2>&1 &
echo "Sweep started (pid $PID)."
echo "  Report (written when done): $REPORTS/$TS-report.md"
echo "  Progress:                   scripts/status.sh"
