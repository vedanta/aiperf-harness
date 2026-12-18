#!/usr/bin/env bash
# Usage: run.sh <profile> <concurrency> <model> [target]
# Every input is validated against harness.yaml before anything runs.
set -uo pipefail
. "$(dirname "$0")/_lib.sh"
ENV_OUT=$(cfg run-env "${1:-}" "${2:-}" "${3:-}" "${4:-}") || { echo "$ENV_OUT"; exit 0; }
eval "$ENV_OUT"
AIPERF="$ROOT/.venv/bin/aiperf"
mkdir -p "$BENCH"

# Single-run lock (mkdir is atomic). Stale lock: owner PID recorded inside.
LOCK="$BENCH/.lock"
if ! mkdir "$LOCK" 2>/dev/null; then
  owner=$(cat "$LOCK/pid" 2>/dev/null)
  if [[ -n "$owner" ]] && kill -0 "$owner" 2>/dev/null; then
    echo "{\"outcome\":\"busy\",\"reason\":\"run in progress\",\"run_id\":\"$(cat "$LOCK/run_id" 2>/dev/null)\"}"; exit 0
  fi
  rm -rf "$LOCK"; mkdir "$LOCK" || exit 3
fi
trap 'rm -rf "$LOCK"' EXIT
echo $$ > "$LOCK/pid"

SLUG=$(echo "$MODEL" | tr "A-Z" "a-z" | tr -c "a-z0-9.\n" "-")
RUN_ID="$(date -u +%Y%m%dT%H%M%SZ)-${SLUG}-${PROFILE}-c${CONC}-$(openssl rand -hex 2)"
DIR="$BENCH/$RUN_ID"; mkdir -p "$DIR"; echo "$RUN_ID" > "$LOCK/run_id"
START=$(date -u +%FT%TZ)
write_meta() { jq -n --arg id "$RUN_ID" --arg p "$PROFILE" --argjson c "$CONC" --arg t "$TARGET" \
  --arg m "$MODEL" --arg tok "$TOKENIZER" --arg v "$("$AIPERF" --version 2>/dev/null | tail -1)" --arg s "$START" \
  --arg e "$(date -u +%FT%TZ)" --argjson pj "$PROFILE_JSON" --arg cf "$CONFIG" --argjson x "$1" --arg o "$2" \
  '{run_id:$id, target_alias:$t, model:$m, tokenizer:$tok, profile:$p, profile_settings:$pj, concurrency:$c,
    aiperf_version:$v, config:$cf, started:$s, ended:$e, exit_status:$x, outcome:$o}' > "$DIR/run.json"; }
write_meta null running

ARGS=(profile --model "$MODEL" --url "$URL" --endpoint-type "$ENDPOINT_TYPE"
  --tokenizer "$TOKENIZER" --concurrency "$CONC" --request-count "$REQUEST_COUNT"
  --warmup-request-count "$WARMUP_REQUESTS" --isl "$ISL" --osl "$OSL" --ui none --artifact-dir "$DIR")
[[ "$STREAMING" == 1 ]] && ARGS+=(--streaming)
[[ "$SEND_MAX_TOKENS" == 1 ]] && ARGS+=(--extra-inputs "max_tokens:$OSL")
if [[ -n "$API_KEY_ENV" ]]; then
  KEY="${!API_KEY_ENV:-}"
  [[ -n "$KEY" ]] || { write_meta null failed; echo "{\"run_id\":\"$RUN_ID\",\"outcome\":\"failed\",\"reason\":\"env var $API_KEY_ENV is not set\"}"; exit 0; }
  ARGS+=(--api-key "$KEY")
fi

"$AIPERF" "${ARGS[@]}" > "$DIR/console.log" 2>&1 &
APID=$!
( sleep "$MAX_RUNTIME_SEC"; kill -TERM "$APID" 2>/dev/null ) & WD=$!
wait "$APID"; RC=$?
pkill -P "$WD" 2>/dev/null; kill "$WD" 2>/dev/null; wait "$WD" 2>/dev/null

J="$DIR/profile_export_aiperf.json"
if [[ $RC -eq 0 ]] && jq -e '.is_complete == true and .was_cancelled == false' "$J" >/dev/null 2>&1; then
  OUT=completed; touch "$DIR/COMPLETED"
else
  OUT=failed
fi
write_meta "$RC" "$OUT"
jq -c '{run_id, outcome, exit_status, target_alias, model, profile, concurrency}' "$DIR/run.json"
