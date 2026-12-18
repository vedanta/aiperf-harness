#!/usr/bin/env bash
# AIPerf harness quickstart wizard.
#
# Checks and installs prerequisites, installs pinned AIPerf and MCPShell, asks a few
# questions, writes harness.yaml, optionally connects Claude Code, runs a preflight check and a test benchmark.
#
# Usage: ./quickstart.sh [--yes] [--no-install] [--config PATH]
#   --yes          accept every default, including installs (non-interactive)
#   --no-install   never install anything; only check and configure
#   --config PATH  write the config somewhere other than ./harness.yaml
#
# Works with the bash 3.2 that ships with macOS. Long steps log to ./quickstart.log.

set -uo pipefail

AIPERF_VERSION="0.15.0"
MCPSHELL_VERSION="v0.2.0"
PYTHON_VERSION="3.12"
TOTAL_STEPS=7

ROOT="$(cd "$(dirname "$0")" && pwd)"
LOG="$ROOT/quickstart.log"
YES=0; NO_INSTALL=0; CONFIG="$ROOT/harness.yaml"
while [ $# -gt 0 ]; do
  case "$1" in
    -y|--yes) YES=1 ;;
    --no-install) NO_INSTALL=1 ;;
    --config) CONFIG="$2"; shift ;;
    -h|--help) sed -n '2,13p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "Unknown option: $1 (try --help)" >&2; exit 2 ;;
  esac
  shift
done
: > "$LOG"

# ───────────────────────── look and feel ─────────────────────────
if [ -t 1 ] && [ "${NO_COLOR:-}" = "" ]; then
  B=$'\033[1m'; D=$'\033[2m'; I=$'\033[3m'; G=$'\033[32m'; Y=$'\033[33m'; R=$'\033[31m'; C=$'\033[36m'; M=$'\033[35m'; N=$'\033[0m'
  TTY=1
else B=""; D=""; I=""; G=""; Y=""; R=""; C=""; M=""; N=""; TTY=0; fi

COLS=$( (tput cols 2>/dev/null || echo 80) | awk '{print ($1>88)?88:($1<60?60:$1)}')
rule() { local ch="${1:-─}" n="${2:-$COLS}" s=""; while [ ${#s} -lt "$n" ]; do s="$s$ch"; done; printf '%s' "$s"; }

banner() {
  local w=$((COLS-2))
  printf '\n%s╭%s╮%s\n' "$C" "$(rule ─ $w)" "$N"
  printf '%s│%s  %s⚡ AIPerf harness · quickstart%s\n' "$C" "$N" "$B" "$N"
  printf '%s│%s  %sBenchmark LLM endpoints with AIPerf, driven from Claude Code over MCP%s\n' "$C" "$N" "$D" "$N"
  printf '%s╰%s╯%s\n' "$C" "$(rule ─ $w)" "$N"
}
STEP=0
section() {   # section "Title" "one-line explanation"
  STEP=$((STEP+1))
  local bar="" i=1
  while [ $i -le $TOTAL_STEPS ]; do if [ $i -le $STEP ]; then bar="${bar}●"; else bar="${bar}○"; fi; i=$((i+1)); done
  printf '\n%s%s%s  %sStep %d of %d%s  %s%s%s\n' "$C" "$bar" "$N" "$D" "$STEP" "$TOTAL_STEPS" "$N" "$B" "$1" "$N"
  [ -n "${2:-}" ] && printf '   %s%s%s\n' "$D" "$2" "$N"
  printf '%s%s%s\n' "$D" "$(rule ┄ $COLS)" "$N"
}
ok()    { printf '   %s✔%s %s\n' "$G" "$N" "$1"; }
info()  { printf '   %s•%s %s\n' "$C" "$N" "$1"; }
warn()  { printf '   %s▲%s %s\n' "$Y" "$N" "$1"; }
fail()  { printf '   %s✖%s %s\n' "$R" "$N" "$1"; }
hint()  { printf '     %s%s%s\n' "$D" "$1" "$N"; }
WIZ_PID=$$
die()   { fail "$1" >&2; [ -s "$LOG" ] && hint "Details: $LOG" >&2; printf '\n' >&2; [ "$BASHPID" != "$WIZ_PID" ] 2>/dev/null && kill -TERM "$WIZ_PID"; exit 1; }
trap 'exit 1' TERM
trap 'printf "\n%s  Stopped. Nothing after this point was changed.%s\n" "$Y" "$N"; exit 130' INT

# spin "message" cmd args...  — runs cmd, logs output, shows a spinner and elapsed time
spin() {
  local msg="$1"; shift
  local start=$SECONDS i=0
  local frames=(⠋ ⠙ ⠹ ⠸ ⠼ ⠴ ⠦ ⠧ ⠇ ⠏)
  printf '\n### %s\n$ %s\n' "$msg" "$*" >> "$LOG"
  "$@" >> "$LOG" 2>&1 &
  local pid=$!
  if [ "$TTY" = 1 ]; then
    while kill -0 $pid 2>/dev/null; do
      printf '\r   %s%s%s %s %s(%ss)%s' "$M" "${frames[$i]}" "$N" "$msg" "$D" $((SECONDS-start)) "$N"
      i=$(( (i+1) % 10 )); sleep 0.1
    done
    printf '\r\033[K'
  else
    printf '   … %s\n' "$msg"
  fi
  wait $pid; local rc=$?
  if [ $rc -eq 0 ]; then ok "$msg ${D}($((SECONDS-start))s)${N}"
  else fail "$msg failed"; tail -n 4 "$LOG" | grep -v '^\$ \|^###' | sed "s/^/     ${D}│${N} /"; fi
  return $rc
}

# ───────────────────────── questions ─────────────────────────
# ask "Question" "default" ["hint"] ["regex" "error"]  → echoes the answer
ask() {
  local q="$1" def="${2:-}" h="${3:-}" re="${4:-}" err="${5:-That is not a valid answer.}" a
  while :; do
    [ -n "$h" ] && hint "$h" >&2
    if [ "$YES" = 1 ]; then printf '   %s?%s %s %s%s%s\n' "$C" "$N" "$q" "$G" "${def:-<empty>}" "$N" >&2; a="$def"
    else
      printf '   %s?%s %s' "$C" "$N" "$q" >&2; [ -n "$def" ] && printf ' %s(%s)%s' "$D" "$def" "$N" >&2; printf ' %s›%s ' "$C" "$N" >&2
      IFS= read -r a || a=""; a="${a:-$def}"
    fi
    if [ -z "$re" ] || printf '%s' "$a" | grep -Eq "$re"; then echo "$a"; return 0; fi
    printf '     %s%s%s\n' "$R" "$err" "$N" >&2; h=""
    [ "$YES" = 1 ] && die "Default answer is not valid: $a"
  done
}
# confirm "Question" Y|N
confirm() {
  local q="$1" def="${2:-Y}" a opts="Y/n"
  [ "$def" = "N" ] && opts="y/N"
  if [ "$YES" = 1 ]; then printf '   %s?%s %s %s%s%s\n' "$C" "$N" "$q" "$G" "$( [ "$def" = Y ] && echo yes || echo no)" "$N"; [ "$def" = "Y" ]; return; fi
  while :; do
    printf '   %s?%s %s %s[%s]%s %s›%s ' "$C" "$N" "$q" "$D" "$opts" "$N" "$C" "$N"
    IFS= read -r a || a=""; a="${a:-$def}"
    case "$a" in y|Y|yes|Yes|YES) return 0 ;; n|N|no|No|NO) return 1 ;; esac
    printf '     %sPlease answer y or n.%s\n' "$R" "$N"
  done
}
# choose "Question" default_index "Option one" "Option two" ...  → echoes chosen index (1-based)
choose() {
  local q="$1" def="$2"; shift 2
  local i=1 n=$#
  printf '   %s?%s %s\n' "$C" "$N" "$q" >&2
  for o in "$@"; do
    if [ $i -eq "$def" ]; then printf '     %s%d)%s %s %s(default)%s\n' "$B" $i "$N" "$o" "$D" "$N" >&2
    else printf '     %s%d)%s %s\n' "$B" $i "$N" "$o" >&2; fi
    i=$((i+1))
  done
  ask "Choose 1-$n:" "$def" "" "^[1-$n]$" "Type a number from 1 to $n."
}
# pick "Question" "item1 item2 ..." → echoes the chosen items (space-separated)
pick() {
  local q="$1" items="$2" i=1 a out=""
  printf '   %s?%s %s\n' "$C" "$N" "$q" >&2
  for it in $items; do printf '     %s%d)%s %s\n' "$B" $i "$N" "$it" >&2; i=$((i+1)); done
  while :; do
    a=$(ask "Numbers or names, comma- or space-separated, or 'all':" "all")
    if [ "$a" = "all" ]; then echo "$items"; return; fi
    out=""; local bad=""
    for tok in $(echo "$a" | tr ',' ' '); do
      if echo "$tok" | grep -Eq '^[0-9]+$'; then
        local v; v=$(echo $items | awk -v k="$tok" '{print $k}')
        [ -n "$v" ] && out="$out $v" || bad="$tok"
      else out="$out $tok"; fi
    done
    if [ -n "$bad" ] || [ -z "$(echo $out)" ]; then printf '     %sThere is no option %s.%s\n' "$R" "${bad:-there}" "$N" >&2; [ "$YES" = 1 ] && die "Invalid selection"; continue; fi
    echo $out; return
  done
}
have() { command -v "$1" >/dev/null 2>&1; }
yq_str() { printf '%s' "$1" | jq -Rs .; }   # a JSON-quoted string is valid YAML

# ───────────────────────── platform ─────────────────────────
OS="$(uname -s)"; ARCH="$(uname -m)"; PKG=""
if [ "$OS" = "Darwin" ]; then have brew && PKG=brew
elif have apt-get; then PKG=apt
elif have dnf; then PKG=dnf; fi

pkg_install() {   # pkg_install <command> <brew-name> <apt-name> <dnf-name> "<what it's for>"
  local cmd="$1" b="$2" a="$3" d="$4" why="${5:-}"
  have "$cmd" && return 0
  warn "$cmd is not installed${why:+ — needed $why}"
  if [ "$NO_INSTALL" = 1 ]; then hint "Re-run without --no-install, or install it yourself."; return 1; fi
  case "$PKG" in
    brew) confirm "Install it with Homebrew (brew install $b)?" Y && spin "Installing $cmd" brew install "$b" ;;
    apt)  confirm "Install it with apt (sudo apt-get install -y $a)?" Y && sudo -v && spin "Installing $cmd" sh -c "sudo apt-get update -qq && sudo apt-get install -y $a" ;;
    dnf)  confirm "Install it with dnf (sudo dnf install -y $d)?" Y && sudo -v && spin "Installing $cmd" sudo dnf install -y "$d" ;;
    *)    hint "No supported package manager found. Install $cmd yourself, then re-run." ;;
  esac
  have "$cmd"
}

banner
printf '   %sThis wizard will:%s\n' "$B" "$N"
printf '   %s1%s check tools   %s2%s install AIPerf & MCPShell   %s3%s set up a model server (Ollama)\n' "$C" "$N" "$C" "$N" "$C" "$N"
printf '   %s4%s choose folders   %s5%s pick endpoint & models   %s6%s set the pass rule   %s7%s connect, preflight & test\n' "$C" "$N" "$C" "$N" "$C" "$N" "$C" "$N"
printf '   %sIt asks before installing anything. Press Enter to accept a default, Ctrl-C to stop.%s\n' "$D" "$N"
printf '   %s%s %s · %s · AIPerf %s · MCPShell %s%s\n' "$D" "$OS" "$ARCH" "${PKG:-no package manager}" "$AIPERF_VERSION" "$MCPSHELL_VERSION" "$N"

# ───────────────────────── 1. prerequisites ─────────────────────────
section "Checking your tools" "Command-line tools the harness relies on."
for c in curl openssl; do
  if have "$c"; then ok "$c"; else pkg_install "$c" "$c" "$c" "$c" "for downloads and run IDs" && ok "$c" || die "$c is required."; fi
done
if have jq; then ok "jq ${D}$(jq --version 2>/dev/null)${N}"
else pkg_install jq jq jq jq "to read benchmark results" && ok "jq" || die "jq is required."; fi

if have uv; then ok "uv ${D}$(uv --version | awk '{print $2}')${N}"
else
  warn "uv is not installed — needed to install AIPerf (it also provides Python $PYTHON_VERSION)"
  [ "$NO_INSTALL" = 1 ] && die "Install uv: https://docs.astral.sh/uv/"
  if [ "$PKG" = brew ]; then confirm "Install it with Homebrew (brew install uv)?" Y && spin "Installing uv" brew install uv
  elif confirm "Install it with the official installer (astral.sh/uv)?" Y; then
    spin "Installing uv" sh -c "curl -LsSf https://astral.sh/uv/install.sh | sh"; export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"
  fi
  have uv && ok "uv installed" || die "uv is required."
fi

if have go; then ok "go ${D}$(go version | awk '{print $3}' | sed 's/^go//')${N}"
else pkg_install go go golang-go golang "to build MCPShell, the MCP server" && ok "go installed" || die "Go is required to build MCPShell."; fi

# ───────────────────────── 2. tools ─────────────────────────
section "Installing AIPerf and MCPShell" "Pinned versions, installed inside this folder (.venv and bin/)."
VENV="$ROOT/.venv"; PY="$VENV/bin/python"
CUR=$([ -x "$VENV/bin/aiperf" ] && "$VENV/bin/aiperf" --version 2>/dev/null | tail -1)
if [ "$CUR" = "$AIPERF_VERSION" ]; then ok "AIPerf $AIPERF_VERSION ${D}(already installed)${N}"
elif [ "$NO_INSTALL" = 1 ]; then die "AIPerf $AIPERF_VERSION is not installed in .venv."
else
  [ -d "$VENV" ] || spin "Creating Python $PYTHON_VERSION environment" uv venv -q --python "$PYTHON_VERSION" "$VENV" || die "Could not create .venv."
  spin "Installing AIPerf $AIPERF_VERSION" uv pip install -q --python "$PY" "aiperf==$AIPERF_VERSION" || die "AIPerf install failed."
fi
if [ -x "$ROOT/bin/MCPShell" ]; then ok "MCPShell ${D}(already built)${N}"
elif [ "$NO_INSTALL" = 1 ]; then die "MCPShell is not built."
else
  mkdir -p "$ROOT/bin"
  spin "Building MCPShell $MCPSHELL_VERSION" env GOBIN="$ROOT/bin" go install "github.com/inercia/MCPShell@$MCPSHELL_VERSION" || die "MCPShell build failed."
fi

# ───────────────────────── 3. model server ─────────────────────────
OLLAMA_URL="http://localhost:11434"; OLLAMA_READY=0
ollama_up()   { curl -s --max-time 2 "$OLLAMA_URL/api/tags" >/dev/null; }
wait_ollama() { local i=0; while [ $i -lt 30 ]; do ollama_up && return 0; sleep 1; i=$((i+1)); done; return 1; }
ollama_models() { curl -s --max-time 5 "$OLLAMA_URL/api/tags" | jq -r '.models[] | .name' | tr '\n' ' '; }

install_ollama() {
  [ "$NO_INSTALL" = 1 ] && { warn "Skipping install (--no-install)."; return 1; }
  if [ "$PKG" = brew ]; then
    confirm "Install Ollama with Homebrew (brew install ollama)?" Y && spin "Installing Ollama" brew install ollama
  elif [ "$OS" = Linux ]; then
    confirm "Install Ollama with its official script (ollama.com/install.sh, uses sudo)?" Y && sudo -v \
      && spin "Installing Ollama" sh -c "curl -fsSL https://ollama.com/install.sh | sh"
  else
    hint "Download it from https://ollama.com/download, then re-run this wizard."
  fi
  have ollama
}

start_ollama() {
  local how
  how=$(choose "How should Ollama run?" 1 \
    "As a background service ${D}(keeps running after you close the terminal or log out)${N}" \
    "Just for now ${D}(runs until you restart this machine)${N}")
  if [ "$how" = 1 ]; then
    if [ "$PKG" = brew ] && brew list --formula ollama >/dev/null 2>&1; then spin "Starting the Ollama service" brew services start ollama
    elif [ -d /Applications/Ollama.app ]; then spin "Opening the Ollama app" open -a Ollama
    elif have systemctl; then spin "Starting the Ollama service" sudo systemctl enable --now ollama
    else warn "No service manager found; starting it for now instead."; nohup ollama serve >> "$LOG" 2>&1 & fi
  else
    nohup ollama serve >> "$LOG" 2>&1 &
  fi
  spin "Waiting for Ollama to answer" wait_ollama
}

pull_model() {   # offers a short menu of starter models
  local c name
  c=$(choose "Which model would you like to download?" 1 \
    "qwen2.5:0.5b   ${D}≈0.4 GB · fastest; ideal for trying the harness${N}" \
    "llama3.2:1b    ${D}≈1.3 GB · small and capable${N}" \
    "qwen2.5:7b     ${D}≈4.7 GB · realistic quality; needs 8 GB+ memory${N}" \
    "Another model  ${D}(type its Ollama name)${N}" \
    "Skip")
  case "$c" in
    1) name="qwen2.5:0.5b" ;; 2) name="llama3.2:1b" ;; 3) name="qwen2.5:7b" ;;
    4) name=$(ask "Ollama model name" "" "Browse names at https://ollama.com/library, e.g. mistral:7b" '^[A-Za-z0-9][A-Za-z0-9._:/-]*$' "Use a name like mistral:7b.") ;;
    *) return 1 ;;
  esac
  spin "Downloading $name (this can take a few minutes)" ollama pull "$name"
}

setup_ollama() {
  if have ollama; then ok "Ollama is installed ${D}$(ollama --version 2>/dev/null | tail -1 | awk '{print $NF}')${N}"
  else
    warn "Ollama is not installed."
    install_ollama || { warn "Ollama was not installed."; return 1; }
    ok "Ollama installed"
  fi
  if ollama_up; then ok "Ollama is running at $OLLAMA_URL"
  else
    info "Ollama isn't running yet."
    start_ollama || { fail "Ollama did not start. Try 'ollama serve' in another terminal."; return 1; }
  fi
  local have_models; have_models=$(ollama_models)
  if [ -z "$(echo $have_models)" ]; then
    info "No models downloaded yet — let's get one."
    pull_model || true
  else
    ok "Models on this machine: $have_models"
    while confirm "Download another model?" N; do pull_model || break; done
  fi
  have_models=$(ollama_models)
  [ -n "$(echo $have_models)" ] || { warn "There are no models to benchmark yet. Run 'ollama pull <name>' later."; return 1; }
  if curl -s --max-time 5 "$OLLAMA_URL/v1/models" | jq -e '.data | length > 0' >/dev/null 2>&1; then
    ok "OpenAI-compatible endpoint ready at ${B}$OLLAMA_URL/v1${N}"
    OLLAMA_READY=1
  else fail "Ollama is running but $OLLAMA_URL/v1/models returned no models."; return 1; fi
}

section "Model server" "AIPerf needs a running model endpoint. Ollama serves models on this machine."
if have ollama || ollama_up; then setup_ollama || warn "You can still point the harness at another server in step 5."
else
  info "No local model server (Ollama) was found."
  SRV=$(choose "Set one up now?" 1 \
    "Yes — install Ollama and serve a model on this machine ${D}(recommended)${N}" \
    "No — I'll benchmark a server that's already running elsewhere")
  if [ "$SRV" = 1 ]; then setup_ollama || warn "Ollama isn't ready; you can still use another server in step 5."
  else info "Skipped. You'll enter your server's address in step 5."; fi
fi

# ───────────────────────── 4. storage ─────────────────────────
section "Where results go" "Each benchmark run gets its own folder; sweeps write Markdown reports."
if [ -f "$CONFIG" ]; then
  warn "You already have a config: ${B}$CONFIG${N}"
  if ! confirm "Replace it? The current one is backed up first." N; then
    printf '\n   %sKept your existing config. Everything else is installed.%s\n\n' "$G" "$N"; exit 0
  fi
fi
DATA_DIR=$(ask "Benchmark data folder" "./benchmarks" "Relative to the config file, or an absolute path. ~ works." '^[^[:cntrl:]]+$')
REPORTS_DIR=$(ask "Reports folder" "./reports" "" '^[^[:cntrl:]]+$')

# ───────────────────────── 4. endpoint and models ─────────────────────────
section "Endpoint and models" "What to benchmark. Only models you list here can be run."
if [ "$OLLAMA_READY" = 1 ]; then KDEF=1; OLAB="Ollama on this machine ${D}(ready at $OLLAMA_URL)${N}"
else KDEF=2; OLAB="Ollama on this machine ${D}(not set up yet — the wizard will set it up)${N}"; fi
KIND=$(choose "Which endpoint should be benchmarked?" "$KDEF" "$OLAB" \
  "Another OpenAI-compatible server ${D}(vLLM, NIM, SGLang, a hosted API…)${N}")

suggest_tokenizer() {   # best-effort mapping to an ungated Hugging Face tokenizer
  case "$1" in
    qwen2.5:0.5b*) echo "Qwen/Qwen2.5-0.5B-Instruct" ;;   qwen2.5:1.5b*) echo "Qwen/Qwen2.5-1.5B-Instruct" ;;
    qwen2.5:3b*)   echo "Qwen/Qwen2.5-3B-Instruct" ;;     qwen2.5:14b*)  echo "Qwen/Qwen2.5-14B-Instruct" ;;
    qwen2.5*)      echo "Qwen/Qwen2.5-7B-Instruct" ;;     qwen3*)        echo "Qwen/Qwen3-8B" ;;
    llama3.2:1b*)  echo "unsloth/Llama-3.2-1B-Instruct" ;; llama3.2*)    echo "unsloth/Llama-3.2-3B-Instruct" ;;
    llama3.1*)     echo "unsloth/Meta-Llama-3.1-8B-Instruct" ;; llama3*)  echo "NousResearch/Meta-Llama-3-8B-Instruct" ;;
    mistral*)      echo "mistralai/Mistral-7B-Instruct-v0.3" ;; gemma3*) echo "unsloth/gemma-3-4b-it" ;;
    gemma2*)       echo "unsloth/gemma-2-9b-it" ;;        phi3*|phi-3*)  echo "microsoft/Phi-3-mini-4k-instruct" ;;
    phi4*)         echo "microsoft/phi-4" ;;               *) echo "" ;;
  esac
}
check_tokenizer() {
  "$PY" -I - "$1" <<'PYEOF'
import sys, transformers
transformers.logging.set_verbosity_error()
try:
    transformers.AutoTokenizer.from_pretrained(sys.argv[1])
except Exception as e:
    msg = str(e).strip().splitlines()[0] if str(e).strip() else type(e).__name__
    print(f"Could not load {sys.argv[1]}: {msg[:160]}")
    sys.exit(1)
PYEOF
}

TARGET_NAME=""; URL=""; ENDPOINT_TYPE="chat"; API_KEY_ENV=""; SEND_MAX_TOKENS="false"; MODELS=""
URL_RE='^https?://[^[:space:]]+$'
if [ "$KIND" = "1" ]; then
  if [ "$OLLAMA_READY" != 1 ]; then setup_ollama || die "Ollama isn't ready. Fix the issue above and re-run, or choose another server."; fi
  TARGET_NAME="local-ollama"; SEND_MAX_TOKENS="true"; URL="$OLLAMA_URL"
  LOCAL=$(ollama_models)
  curl -s "$URL/api/tags" | jq -r '.models[] | "\(.name)\t\(.size/1e9*10|floor/10) GB\t\(.details.parameter_size // "")"' \
    | while IFS="	" read -r n sz ps; do hint "$n  ·  $sz  ·  $ps"; done
  MODELS=$(pick "Which models should be benchmarked?" "$LOCAL")
else
  TARGET_NAME=$(ask "A short name for this endpoint" "my-endpoint" "Used in run records, e.g. prod-vllm or nim-a100." '^[A-Za-z0-9][A-Za-z0-9._-]{0,40}$' "Letters, digits, . _ - only.")
  URL=$(ask "Base URL (without /v1)" "http://localhost:8000" "" "$URL_RE" "Use a URL like https://host:8000")
  ET=$(choose "Which API does it expose?" 1 "Chat completions ${D}(/v1/chat/completions)${N}" "Completions ${D}(/v1/completions)${N}" "Responses ${D}(/v1/responses)${N}")
  ENDPOINT_TYPE=$(echo "chat completions responses" | awk -v k="$ET" '{print $k}')
  if confirm "Does it need an API key?" N; then
    API_KEY_ENV=$(ask "Name of the environment variable holding the key" "OPENAI_API_KEY" "The key itself is never written to the config." '^[A-Za-z_][A-Za-z0-9_]*$' "Use a variable name like OPENAI_API_KEY.")
    if [ -z "${!API_KEY_ENV:-}" ]; then warn "\$$API_KEY_ENV isn't set in this shell — export it before running benchmarks."
    else ok "\$$API_KEY_ENV is set"; fi
  fi
  confirm "Does the server ignore max_completion_tokens? (Ollama and some others do)" N && SEND_MAX_TOKENS="true"
  SERVED=$(curl -s --max-time 5 ${API_KEY_ENV:+-H "Authorization: Bearer ${!API_KEY_ENV:-}"} "$URL/v1/models" | jq -r '.data[].id' 2>/dev/null | tr '\n' ' ')
  if [ -n "$(echo $SERVED)" ]; then ok "Found $(echo $SERVED | wc -w | tr -d ' ') model(s) at $URL/v1/models"; MODELS=$(pick "Which models should be benchmarked?" "$SERVED")
  else warn "Couldn't list models at $URL/v1/models"; MODELS=$(ask "Model names to benchmark (space-separated)" "" "" '[^[:space:]]' "Enter at least one model name."); fi
fi

printf '\n'; info "Each model needs a Hugging Face tokenizer, used to size the synthetic prompts."
TOKS=""
for m in $MODELS; do
  sug=$(suggest_tokenizer "$m")
  while :; do
    t=$(ask "Tokenizer for ${B}$m${N}" "$sug" "" '^[A-Za-z0-9][A-Za-z0-9._/-]+$' "Use a Hugging Face id like Qwen/Qwen2.5-7B-Instruct.")
    if spin "Checking $t loads" check_tokenizer "$t"; then break; fi
    hint "It may be gated (set HF_TOKEN), misspelt, or private. Try another id."
    [ "$YES" = 1 ] && die "Tokenizer $t did not load."
    sug=""
  done
  TOKS="$TOKS$m	$t
"
done

# ───────────────────────── 5. rules ─────────────────────────
section "Workload and pass rule" "How hard to push, and what counts as good enough."
LEVELS=$(ask "Concurrency levels to test" "1,2,4,8" "Simultaneous requests per run. A sweep steps through these in order." '^[0-9]+( *, *[0-9]+)*$' "Use numbers separated by commas, like 1,2,4,8.")
LEVELS=$(echo "$LEVELS" | tr -d ' ')
LIMIT=$(ask "Pass rule: p95 time to first token under (ms)" "500" "A run passes when it has 0% errors and its p95 TTFT is below this." '^[0-9]+$' "Use a whole number of milliseconds.")
STOP=$(ask "Stop a model's sweep once p95 TTFT exceeds (ms)" "5000" "Saves time once a model is clearly overloaded." '^[0-9]+$' "Use a whole number of milliseconds.")

# review
printf '\n   %sReview%s\n' "$B" "$N"
row() { printf '   %s│%s %-22s %s\n' "$D" "$N" "$1" "$2"; }
row "Config file" "$CONFIG"
row "Data / reports" "$DATA_DIR  ·  $REPORTS_DIR"
row "Endpoint" "$TARGET_NAME → $URL ($ENDPOINT_TYPE)"
[ -n "$API_KEY_ENV" ] && row "API key from" "\$$API_KEY_ENV"
printf '%s' "$TOKS" | while IFS="	" read -r m t; do [ -n "$m" ] && row "Model" "$m  ${D}($t)${N}"; done
row "Concurrency" "$LEVELS"
row "Pass / stop rule" "TTFT p95 < $LIMIT ms  ·  stop above $STOP ms"
confirm "Save this configuration?" Y || die "Nothing was saved. Re-run ./quickstart.sh to start over."

if [ -f "$CONFIG" ]; then BK="$CONFIG.bak.$(date +%Y%m%d%H%M%S)"; cp "$CONFIG" "$BK"; info "Backed up the old config to ${D}$BK${N}"; fi
{
  echo "# AIPerf harness configuration — written by quickstart.sh on $(date -u +%FT%TZ)."
  echo "# Paths are relative to this file. Env overrides: AIPERF_HARNESS_CONFIG,"
  echo "# AIPERF_HARNESS_DATA_DIR, AIPERF_HARNESS_REPORTS_DIR."
  echo
  echo "data_dir: $(yq_str "$DATA_DIR")        # one folder per run"
  echo "reports_dir: $(yq_str "$REPORTS_DIR")"
  echo
  echo "default_target: $(yq_str "$TARGET_NAME")"
  echo
  echo "# Endpoints the agent may benchmark. Only models listed here can be run."
  echo "targets:"
  echo "  $(yq_str "$TARGET_NAME"):"
  echo "    url: $(yq_str "$URL")"
  echo "    endpoint_type: $(yq_str "$ENDPOINT_TYPE")"
  echo "    streaming: true"
  if [ -n "$API_KEY_ENV" ]; then echo "    api_key_env: $(yq_str "$API_KEY_ENV")   # the key is read from this env var"
  else echo "    api_key_env: null"; fi
  echo "    send_max_tokens: $SEND_MAX_TOKENS        # send max_tokens = profile osl"
  echo "    models:"
  printf '%s' "$TOKS" | while IFS="	" read -r m t; do
    [ -n "$m" ] || continue
    echo "      $(yq_str "$m"):"
    echo "        tokenizer: $(yq_str "$t")"
  done
  cat <<EOF

# Fixed workloads. The agent picks one by name.
profiles:
  smoke:
    isl: 128                  # mean input tokens
    osl: 64                   # output tokens per response
    requests: 20              # measured requests per run
    warmup_requests: 2
    max_runtime_sec: 240
  baseline:
    isl: 256
    osl: 128
    requests: 40
    warmup_requests: 4
    max_runtime_sec: 480

policy:
  concurrency_levels: [$LEVELS]
  ttft_p95_limit_ms: $LIMIT        # pass: 0% errors and TTFT p95 under this
  stop_ttft_p95_ms: $STOP       # stop a model's sweep above this
EOF
} > "$CONFIG"

CHECK=$(AIPERF_HARNESS_CONFIG="$CONFIG" "$PY" -I "$ROOT/scripts/cfg.py" check) || die "The config didn't validate: $CHECK"
ok "Saved ${B}$CONFIG${N}"
DATA_ABS=$(echo "$CHECK" | jq -r .data_dir); REPORTS_ABS=$(echo "$CHECK" | jq -r .reports_dir)
mkdir -p "$DATA_ABS" "$REPORTS_ABS" && ok "Folders ready"

# ───────────────────────── 6. Claude Code and test ─────────────────────────
section "Connect Claude Code and test" "Make the benchmark tools available to your agent, check everything works, then try one run."
MCP_ENV=$(jq -n --arg r "$ROOT" --arg c "$CONFIG" \
  'if $c == ($r + "/harness.yaml") then {HARNESS_ROOT:$r} else {HARNESS_ROOT:$r, AIPERF_HARNESS_CONFIG:$c} end')
AIPERF_SERVER=$(jq -n --arg r "$ROOT" --argjson env "$MCP_ENV" \
  '{type:"stdio", command:($r+"/bin/MCPShell"), args:["mcp","--log-level","error","--tools",($r+"/mcp/tools.yaml")], env:$env}')
MCP_DONE=0
if confirm "Add the aiperf tools to Claude Code for this folder (.mcp.json)?" Y; then
  if [ -f "$ROOT/.mcp.json" ]; then
    jq --argjson s "$AIPERF_SERVER" '.mcpServers.aiperf = $s' "$ROOT/.mcp.json" > "$ROOT/.mcp.json.new" && mv "$ROOT/.mcp.json.new" "$ROOT/.mcp.json"
  else jq -n --argjson s "$AIPERF_SERVER" '{mcpServers:{aiperf:$s}}' > "$ROOT/.mcp.json"; fi
  ok "Added ${B}aiperf${N} to .mcp.json"; MCP_DONE=1
  if confirm "Also add a file browser for results? (filesystem MCP server; needs Node; note it can also edit files)" N; then
    if pkg_install npx node nodejs nodejs "for the filesystem MCP server"; then
      jq --arg d "$DATA_ABS" '.mcpServers.benchfs = {type:"stdio", command:"npx", args:["-y","@modelcontextprotocol/server-filesystem",$d], env:{}}' \
        "$ROOT/.mcp.json" > "$ROOT/.mcp.json.new" && mv "$ROOT/.mcp.json.new" "$ROOT/.mcp.json" && ok "Added ${B}benchfs${N}"
    fi
  fi
fi
if have claude; then ok "Claude Code ${D}$(claude --version 2>/dev/null | awk '{print $1}')${N}"
else warn "Claude Code isn't installed — you'll need it to drive benchmarks: https://claude.com/claude-code"; fi

# Preflight: config, AIPerf, folders, endpoint, API key, models, tokenizers, a 1-token request
PF_OK=1; PF_SUMMARY=""
PFF="$(mktemp "${TMPDIR:-/tmp}/aiperf-pf.XXXXXX")"
spin "Preflight check (endpoint, models, tokenizers, a 1-token request)" \
  sh -c "AIPERF_HARNESS_CONFIG='$CONFIG' '$ROOT/scripts/preflight.sh' --json > '$PFF'"
PF_SUMMARY=$(jq -r '.summary // empty' "$PFF" 2>/dev/null); PF_SUMMARY="${PF_SUMMARY:-preflight could not run}"
if [ "$(jq -r '.ok' "$PFF" 2>/dev/null)" = "true" ]; then
  ok "Preflight: $PF_SUMMARY"
else
  PF_OK=0
  fail "Preflight: $PF_SUMMARY"
fi
jq -r '.checks[]? | select(.status != "pass") | "\(.status)\t\((.check) + (if .model then " · " + .model else "" end))\t\(.detail)\t\(.hint // "")"' "$PFF" 2>/dev/null \
  | while IFS="	" read -r st what det hn; do
      if [ "$st" = "fail" ]; then fail "$what: $det"; else warn "$what: $det"; fi
      [ -n "$hn" ] && hint "→ $hn"
    done
rm -f "$PFF"

FIRST_MODEL=$(echo $MODELS | awk '{print $1}'); FIRST_LEVEL=$(echo "$LEVELS" | cut -d, -f1)
SMOKE=""
if [ "$PF_OK" = 0 ]; then
  info "Skipping the test benchmark until the problems above are fixed. Re-check with: scripts/preflight.sh"
elif confirm "Run a test benchmark now? ($FIRST_MODEL, concurrency $FIRST_LEVEL, about a minute)" Y; then
  OUTF="$(mktemp "${TMPDIR:-/tmp}/aiperf-qs.XXXXXX")"
  spin "Benchmarking $FIRST_MODEL" sh -c "AIPERF_HARNESS_CONFIG='$CONFIG' '$ROOT/scripts/run.sh' smoke '$FIRST_LEVEL' '$FIRST_MODEL' > '$OUTF'"
  OUT=$(cat "$OUTF"); rm -f "$OUTF"
  ID=$(echo "$OUT" | jq -r '.run_id // empty' 2>/dev/null)
  if [ "$(echo "$OUT" | jq -r .outcome 2>/dev/null)" = "completed" ]; then
    SMOKE=$(AIPERF_HARNESS_CONFIG="$CONFIG" "$ROOT/scripts/summary.sh" "$ID" | jq -r \
      '"\(.metrics.ttft_ms.p95 | floor) ms TTFT p95 · \(.metrics.output_tokens_per_sec.value * 10 | floor / 10) tok/s · \(.metrics.requests_completed) requests · \(.metrics.request_error_rate_pct)% errors"')
    ok "$SMOKE"; hint "Saved in $DATA_ABS/$ID"
  else
    fail "The test run didn't complete: $(echo "$OUT" | jq -r '.reason // .outcome' 2>/dev/null || echo "$OUT")"
    [ -n "$ID" ] && hint "See $DATA_ABS/$ID/console.log"
  fi
fi

# ───────────────────────── done ─────────────────────────
w=$((COLS-2))
line() { printf '%s│%s %s\n' "$G" "$N" "$1"; }
printf '\n%s╭%s╮%s\n' "$G" "$(rule ─ $w)" "$N"
if [ "$PF_OK" = 1 ]; then line "✔ You're set up."; else line "▲ Set up, but the preflight check found problems (see above)."; fi
line ""
line "Config     $CONFIG"
line "Results    $DATA_ABS"
if [ "$PF_OK" = 1 ]; then line "Preflight  ✔ $PF_SUMMARY"; else line "Preflight  ✖ $PF_SUMMARY (run scripts/preflight.sh)"; fi
[ -n "$SMOKE" ] && line "Test run   $SMOKE"
line ""
line "Next:"
if [ "$MCP_DONE" = 1 ]; then
  line "  1. cd $ROOT && claude"
  line "     Approve the aiperf server, then ask: \"benchmark $FIRST_MODEL\""
else
  line "  1. Add the aiperf server to Claude Code (re-run this wizard)"
fi
line "  2. Unattended sweep of every model:  scripts/sweep.sh"
line "  3. Check progress:                   scripts/status.sh"
line "  4. Change endpoints or models:       edit harness.yaml"
printf '%s╰%s╯%s\n\n' "$G" "$(rule ─ $w)" "$N"
