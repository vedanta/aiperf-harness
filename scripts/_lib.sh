# Shared helpers. Source from scripts: . "$(dirname "$0")/_lib.sh"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PY="$ROOT/.venv/bin/python"
cfg() { "$PY" -I "$ROOT/scripts/cfg.py" "$@"; }
