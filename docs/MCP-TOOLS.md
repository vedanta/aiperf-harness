# MCP tools reference

The `aiperf` MCP server is everything a coding agent can do with this harness. It is [MCPShell](https://github.com/inercia/MCPShell) running the definitions in [`mcp/tools.yaml`](../mcp/tools.yaml), over stdio. It exposes **seven tools and nothing else**: no shell, no file access (apart from `model_card` writing its Markdown cards when asked), no way to change the config.

| Tool | Purpose | Arguments | Time limit |
|---|---|---|---|
| [`list_models`](#list_models) | What can be benchmarked, and the rules | none | 20 s |
| [`preflight`](#preflight) | Is everything ready? With the fix for anything that isn't | `target`?, `quick`? | 10 min |
| [`endpoint_info`](#endpoint_info) | Every model each server offers, with details | `target`? | 60 s |
| [`model_card`](#model_card) | Model cards: server facts, Hugging Face metadata, benchmark history | `model`?, `target`?, `hub`?, `save`? | 3 min |
| [`run_benchmark`](#run_benchmark) | Run one benchmark and wait for it | `profile`, `concurrency`, `model`, `target`? | 30 min |
| [`list_runs`](#list_runs) | Recent runs, newest first | `limit`? | 15 s |
| [`get_summary`](#get_summary) | Key metrics for one completed run | `run_id` | 15 s |

All outputs are JSON. A typical session is `preflight` (quick), `list_models`, then `run_benchmark` (repeated), then `get_summary` for each run.

---

## How arguments are checked

Every call passes two gates before anything runs.

```text
tool call ──► Gate 1: MCP rules (mcp/tools.yaml)        ──► Gate 2: config check (scripts/cfg.py) ──► script runs
              format only: allowed characters, ranges       values only: must exist in harness.yaml
              fail → tool error "blocked by constraints"    fail → {"outcome":"rejected","reason":…}
```

- **Gate 1** runs inside MCPShell and uses [CEL](https://cel.dev) expressions. It stops malformed input, such as shell characters, path traversal or absurd numbers, before a process starts.
- **Gate 2** checks that the value is actually configured: a known target, a model approved for that target, a defined profile, and a concurrency in `policy.concurrency_levels`. The reason it returns tells the agent what to fix.
- Arguments reach the scripts single-quoted, after Gate 1 has ruled out quotes and other special characters, so they can't be run as shell code.

---

## `list_models`

**Call this first.** It returns the policy and the approved models, and checks which ones the endpoint actually serves.

**Arguments:** none.

**Returns:** JSON lines. The first line is the policy; then there is one line per approved model.

```json
{"policy": {"concurrency_levels": [1, 2, 4, 8], "ttft_p95_limit_ms": 500, "stop_ttft_p95_ms": 5000}, "profiles": ["baseline", "smoke"], "default_target": "local-ollama"}
{"target": "local-ollama", "model": "qwen2.5:0.5b", "available": true}
{"target": "local-ollama", "model": "llama3:latest", "available": true}
```

| Field | Meaning |
|---|---|
| `policy.concurrency_levels` | the only concurrency values `run_benchmark` accepts |
| `policy.ttft_p95_limit_ms` | the pass rule: a run passes with 0% errors and TTFT p95 below this |
| `policy.stop_ttft_p95_ms` | a sweep stops a model once TTFT p95 goes above this |
| `profiles` | workload names for `run_benchmark` |
| `available` | `true` if the endpoint lists the model at `/v1/models`, `false` if not, `null` if the endpoint couldn't be reached |

---

## `preflight`

Checks that everything is ready to benchmark, **without running a benchmark**. Call it at the start of a session (`quick: true`), and whenever a run fails or a model shows `available: false`.

| Argument | Type | Default | Rule |
|---|---|---|---|
| `target` | string | `""` (every target) | empty, or `^[A-Za-z0-9][A-Za-z0-9._:/-]{0,60}$`; must be a configured target |
| `quick` | boolean | `false` | `true` skips the tokenizer and 1-token request checks, so the model server gets no load |

| Check | Pass means | A failure suggests |
|---|---|---|
| `config` | `harness.yaml` loads and validates | fix the file, or re-run `./quickstart.sh` |
| `aiperf` | AIPerf runs from `.venv` | re-run `./quickstart.sh` |
| `data_dir`, `reports_dir` | folders are writable | permissions, or change the path |
| `disk` | at least 1 GB free (warning below that) | |
| `lock` | no benchmark running (a running one is a warning; a stale lock passes) | wait for the run to finish |
| `api_key` *(per target)* | the `api_key_env` variable is set | `export VAR=…` where the MCP server is started |
| `endpoint` *(per target)* | `GET /v1/models` answers (time in ms) | start the server, fix the URL, or check the key on HTTP 401/403 |
| `model` *(per model)* | the endpoint lists the model | `ollama pull <model>` or fix the model id |
| `tokenizer` *(per model)* | the Hugging Face tokenizer loads | set `HF_TOKEN` or use an open mirror |
| `request` *(per model)* | a 1-token chat or completions request succeeds; over 2 s is flagged as likely model load time | server logs, memory |

**Returns** `{ok, summary, checks[]}`. Each check has `check`, `status` (`pass`, `warn` or `fail`), `detail`, a `hint` with the fix when it doesn't pass, and `target` and `model` where they apply. This example is real and trimmed:

```json
{
 "ok": true,
 "summary": "ready to benchmark",
 "checks": [
  {"check": "config", "status": "pass", "detail": "/path/to/aiperf-harness/harness.yaml"},
  {"check": "aiperf", "status": "pass", "detail": "AIPerf 0.15.0"},
  {"check": "lock", "status": "pass", "detail": "no benchmark running"},
  {"check": "endpoint", "target": "local-ollama", "status": "pass", "detail": "http://localhost:11434/v1/models answered in 36 ms (2 models)"},
  {"check": "tokenizer", "target": "local-ollama", "model": "qwen2.5:0.5b", "status": "pass", "detail": "Qwen/Qwen2.5-0.5B-Instruct loads (882 ms)"},
  {"check": "request", "target": "local-ollama", "model": "llama3:latest", "status": "pass", "detail": "1-token chat request answered in 8176 ms (likely includes model load time)"}
 ]
}
```

These failures came from a real test config:

```json
{"check": "endpoint", "target": "local-ollama", "status": "fail", "detail": "cannot reach http://localhost:11434: [Errno 61] Connection refused", "hint": "Start Ollama: 'brew services start ollama' or 'ollama serve'."}
{"check": "model", "target": "local-ollama", "model": "mistral:7b", "status": "fail", "detail": "not in the endpoint's model list", "hint": "ollama pull mistral:7b"}
{"check": "api_key", "target": "keyed", "status": "fail", "detail": "$PREFLIGHT_TEST_KEY is not set", "hint": "export PREFLIGHT_TEST_KEY=... in the shell or agent config that starts the MCP server."}
```

The same check runs in a terminal as `scripts/preflight.sh [--quick] [target]`. It prints a ✔ / ▲ / ✖ checklist and exits 1 if anything fails, so it also works in CI.

---

## `endpoint_info`

Shows **everything each server offers**, not just the models in `harness.yaml`. It is read-only. Use it to answer "what models are available?" and to choose models to add.

| Argument | Type | Default | Rule |
|---|---|---|---|
| `target` | string | `""` (every target) | empty, or a configured target name |

**Returns** `{targets: [...]}`. Per target: `url`, `server` (`Ollama <version>` or `OpenAI-compatible`), `latency_ms`, API key status, `summary`, `configured_not_served`, and `models[]`. Per model it gives whatever the server reports:

| Field | From | Meaning |
|---|---|---|
| `configured`, `tokenizer` | `harness.yaml` | `true` = can be benchmarked |
| `owned_by`, `max_model_len`, `root` | `/v1/models` (vLLM reports `max_model_len`) | |
| `parameters`, `quantization`, `family`, `size_gb` | Ollama `/api/tags` | |
| `context_length`, `capabilities` | Ollama `/api/show` | |
| `loaded`, `memory_gb`, `vram_gb`, `unloads_at` | Ollama `/api/ps` | is it in memory now (the first request to an unloaded model is slow) |

A real example, trimmed:

```json
{"targets": [{
  "target": "local-ollama", "url": "http://localhost:11434", "default": true, "reachable": true,
  "latency_ms": 65, "server": "Ollama 0.12.9",
  "summary": "2 served, 2 configured, 2 loaded in memory",
  "models": [
    {"model": "llama3:latest", "configured": true, "tokenizer": "NousResearch/Meta-Llama-3-8B-Instruct",
     "parameters": "8.0B", "quantization": "Q4_0", "family": "llama", "size_gb": 4.66,
     "context_length": 8192, "capabilities": ["completion"], "loaded": true, "memory_gb": 5.88}
  ],
  "configured_not_served": []
}]}
```

In a terminal, `scripts/endpoint.sh [target]` prints the same as a table:

```text
local-ollama (default)  http://localhost:11434
  Ollama 0.12.9 · chat · answered in 65 ms
  2 served, 2 configured, 2 loaded in memory

     MODEL          PARAMS   QUANT   SIZE     CONTEXT  LOADED        TOKENIZER
  ●  llama3:latest  8.0B     Q4_0    4.66 GB  8192     yes, 5.88 GB  NousResearch/Meta-Llama-3-8B-Instruct
  ●  qwen2.5:0.5b   494.03M  Q4_K_M  0.4 GB   32768    yes, 1.31 GB  Qwen/Qwen2.5-0.5B-Instruct
```

---

## `model_card`

**Queries the endpoint and builds model cards.** It combines what the server reports about a model, public Hugging Face metadata and your benchmark history into one card. Pass a model to get one card; leave it empty to get a card for every model each endpoint serves, including models you haven't configured.

| Argument | Type | Default | Rule |
|---|---|---|---|
| `model` | string | `""` (every model) | empty, or `^[A-Za-z0-9][A-Za-z0-9._:/-]{0,120}$` |
| `target` | string | `""` | empty, or a configured target name |
| `hub` | boolean | `true` | `false` skips the Hugging Face lookup (offline) |
| `save` | boolean | `false` | `true` also writes `<reports_dir>/model-cards/<target>--<model>.md` and an index `README.md` |

| Section | Source | Contents |
|---|---|---|
| `server` | `/v1/models`; on Ollama also `/api/show`, `/api/tags`, `/api/ps` | served, architecture, parameters and exact count, quantization, format, context length, layers, heads, embedding size, vocabulary, capabilities, license, size on disk, loaded and memory; `max_model_len` on vLLM |
| `hub` | `huggingface.co/api/models/<tokenizer>` | repo link, license, task, base model, languages, downloads, likes, gated. This describes the tokenizer repo, usually the original model, not necessarily the exact build being served. |
| `profiles` | `harness.yaml` | each profile's `isl` + `osl` and whether it fits the context |
| `benchmarks` | completed runs in the data folder | per profile and concurrency: runs, median TTFT p95 and range, ITL p95, tok/s, how many passed, pass/fail, latest run; the best qualifying setting per profile with an evidence run; counts of excluded runs (not completed, output length ignored, older profile settings) |

The pass rule is the policy's: 0% errors and median TTFT p95 below `ttft_p95_limit_ms`. A real example, trimmed:

```json
{
 "model": "qwen2.5:0.5b", "target": "local-ollama", "configured": true,
 "server": {"served": true, "server": "Ollama 0.12.9", "architecture": "qwen2", "parameters": "494.03M",
            "parameter_count": 494032768, "quantization": "Q4_K_M", "context_length": 32768,
            "layers": 24, "capabilities": ["completion", "tools"], "size_gb": 0.4, "loaded": false},
 "hub": {"repo": "Qwen/Qwen2.5-0.5B-Instruct", "license": "apache-2.0", "task": "text-generation",
         "base_model": "Qwen/Qwen2.5-0.5B", "downloads": 3613887},
 "benchmarks": {
  "pass_rule": "0% errors and median TTFT p95 < 500 ms", "runs_used": 12,
  "points": [
   {"profile": "smoke", "concurrency": 1, "runs": 4, "ttft_p95_ms_median": 119.6, "ttft_p95_ms_range": [107, 145],
    "tok_s_median": 123.9, "passed": 4, "pass": true},
   {"profile": "smoke", "concurrency": 2, "runs": 3, "ttft_p95_ms_median": 547.4, "ttft_p95_ms_range": [490, 561],
    "tok_s_median": 138.7, "passed": 1, "pass": false}
  ],
  "best": {"smoke": {"concurrency": 1, "tok_s_median": 123.9, "ttft_p95_ms_median": 119.6, "runs": 4,
                     "evidence_run": "20261218T175244Z-qwen2.5-0.5b-smoke-c1-eda3"}}
 }
}
```

With `model` empty the result is `{"cards": [...]}`. With `save: true` it also has `"saved": [paths]`. Apart from those Markdown files the tool is read-only.

In a terminal, `scripts/card.sh <model>` prints the card, and `scripts/card.sh --all --save` writes Markdown cards for every model.

---

## `run_benchmark`

Runs one bounded AIPerf benchmark and **waits for it to finish**: about 20–90 s for `smoke`, longer for big models or profiles.

| Argument | Type | Required | Gate 1 (format) | Gate 2 (config) |
|---|---|---|---|---|
| `profile` | string | yes | `^[A-Za-z0-9_-]{1,40}$` | a name under `profiles:` |
| `concurrency` | number | yes | 1 – 1024 | one of `policy.concurrency_levels` |
| `model` | string | yes | `^[A-Za-z0-9][A-Za-z0-9._:/-]{0,120}$` | listed under the target's `models:` |
| `target` | string | no (default: `default_target`) | empty, or `^[A-Za-z0-9][A-Za-z0-9._:/-]{0,60}$` | a name under `targets:` |

**Returns** one JSON line:

```json
{"run_id":"20261218T175244Z-qwen2.5-0.5b-smoke-c1-eda3","outcome":"completed","exit_status":0,"target_alias":"local-ollama","model":"qwen2.5:0.5b","profile":"smoke","concurrency":1}
```

| `outcome` | When | What to do |
|---|---|---|
| `completed` | AIPerf exited cleanly **and** its results say complete and not cancelled. The run folder gets a `COMPLETED` marker. | Call `get_summary`. |
| `failed` | AIPerf errored, reported an incomplete run, hit the profile's `max_runtime_sec`, or the target's API key variable isn't set (`reason` says so) | Exclude it from results; check `benchmarks/<run_id>/console.log`. |
| `rejected` | Gate 2: the value isn't in `harness.yaml`. Nothing ran and no run folder was created. | Read `reason`, then pick a value from `list_models`. |
| `busy` | Another benchmark holds the lock. Includes the other `run_id`. | Wait and retry; runs never overlap. |

Real rejections:

```json
{"outcome": "rejected", "reason": "model 'gpt-9' is not approved for target 'local-ollama'"}
{"outcome": "rejected", "reason": "concurrency not allowed; use one of [1, 2, 4, 8]"}
```

And a Gate 1 block (the call `profile="smoke;echo PWNED"`) comes back as a **tool error**, not JSON:

```text
command execution blocked by constraints:
- Constraint 1: profile.matches('^[A-Za-z0-9_-]{1,40}$')
```

**What a run does:** it takes the lock and creates `benchmarks/<run_id>/` with `run.json`. It then runs `aiperf profile` with the model, URL, endpoint type, tokenizer, concurrency, request and warmup counts, ISL/OSL from the profile, `--streaming` if set, `max_tokens` if `send_max_tokens` is on, and the API key if configured. A watchdog kills AIPerf after `max_runtime_sec`. Finally it records the outcome and releases the lock. A lock left by a crashed run is cleared automatically on the next call.

**Run ID format:** `<UTC time>-<model slug>-<profile>-c<concurrency>-<4 hex>`, for example `20261218T175244Z-qwen2.5-0.5b-smoke-c1-eda3`.

---

## `list_runs`

| Argument | Type | Default | Rule |
|---|---|---|---|
| `limit` | number | 20 | 1 – 100 |

**Returns:** one JSON line per run, newest first, including failed runs:

```json
{"run_id":"20261218T175244Z-qwen2.5-0.5b-smoke-c1-eda3","target":"local-ollama","model":"qwen2.5:0.5b","profile":"smoke","concurrency":1,"outcome":"completed","started":"2026-12-18T17:52:44Z"}
{"run_id":"20261218T163131Z-llama3-latest-smoke-c4-8371","target":"local-ollama","model":"llama3:latest","profile":"smoke","concurrency":4,"outcome":"completed","started":"2026-12-18T16:31:31Z"}
```

Use it to find run IDs. The agent rules ([`AGENTS.md`](../AGENTS.md) and the skill) say never to make one up, and Gate 1 rejects anything that isn't in the run ID format.

---

## `get_summary`

| Argument | Type | Rule |
|---|---|---|
| `run_id` | string | `^[0-9]{8}T[0-9]{6}Z-[a-z0-9.-]+-c[0-9]+-[0-9a-f]{4}$` (this also blocks paths like `../../etc`) |

**Returns** for a completed run: the run record, the selected metrics and the evidence path. This is a real example, trimmed:

```json
{
  "run": {
    "run_id": "20261218T175244Z-qwen2.5-0.5b-smoke-c1-eda3",
    "target_alias": "local-ollama", "model": "qwen2.5:0.5b", "tokenizer": "Qwen/Qwen2.5-0.5B-Instruct",
    "profile": "smoke", "profile_settings": {"isl": 128, "osl": 64, "requests": 20, "warmup_requests": 2, "max_runtime_sec": 240},
    "concurrency": 1, "aiperf_version": "0.15.0",
    "started": "2026-12-18T17:52:44Z", "ended": "2026-12-18T17:53:03Z", "exit_status": 0, "outcome": "completed"
  },
  "metrics": {
    "is_complete": true, "was_cancelled": false,
    "requests_completed": 20, "request_error_rate_pct": 0, "error_summary": [],
    "ttft_ms":                {"value": 104.14, "p95": 107.31, "unit": "ms"},
    "itl_ms":                 {"value": 6.20,   "p95": 6.52,   "unit": "ms"},
    "request_latency_ms":     {"value": 462.31, "p95": 515.31, "unit": "ms"},
    "output_tokens_per_sec":  {"value": 126.21, "p95": null,   "unit": "tokens/sec"},
    "request_throughput":     {"value": 2.15,   "p95": null,   "unit": "requests/sec"},
    "output_sequence_length": {"value": 58.65,  "p95": 64,     "unit": "tokens"},
    "benchmark_duration_sec": 9.29
  },
  "evidence_path": "/path/to/aiperf-harness/benchmarks/20261218T175244Z-qwen2.5-0.5b-smoke-c1-eda3/profile_export_aiperf.json"
}
```

| Metric | Meaning | Notes |
|---|---|---|
| `ttft_ms` | time to first token | `value` is the mean; use `p95` for decisions |
| `itl_ms` | inter-token latency | flat while TTFT rises means the server is queueing requests |
| `request_latency_ms` | full request time | |
| `output_tokens_per_sec` | total generation throughput, all streams | per-user speed ≈ value ÷ concurrency |
| `request_throughput` | completed requests per second | |
| `output_sequence_length` | tokens generated per response | far above the profile's `osl` means the server ignored the limit |
| `request_error_rate_pct`, `error_summary` | failures | must be 0 to pass |
| `is_complete`, `was_cancelled` | AIPerf's own completion flags | |

`null` means **unavailable, never zero**. Which metrics are returned is set in [`filters/summary.jq`](../filters/summary.jq); the full set is in the evidence file.

For a run **without** `COMPLETED`, it returns a note instead of metrics:

```json
{"run_id":"…","outcome":"failed","note":"not completed; exclude from recommendations"}
```

---

## What the server deliberately does not expose

| Not exposed | Why |
|---|---|
| Free-form AIPerf flags or commands | keeps runs comparable and blocks injection; add a profile instead |
| Editing `harness.yaml` | what may run is your decision, not the agent's |
| Reading or deleting run files | evidence is append-only; the agent sees results only through `get_summary` (the optional `benchfs` server is separate) |
| Running in parallel | concurrent benchmarks distort each other |
| Your environment | each tool receives only the variables in its `env:` list (below) |

## Environment passed to tools

MCPShell passes only these variables; everything else in your shell is hidden from the scripts.

| Tool | Variables |
|---|---|
| all | `HARNESS_ROOT`, `AIPERF_HARNESS_CONFIG` |
| `preflight`, `model_card`, `run_benchmark`, `list_runs`, `get_summary` | `AIPERF_HARNESS_DATA_DIR` |
| `preflight`, `model_card` | `AIPERF_HARNESS_REPORTS_DIR` |
| `preflight`, `run_benchmark` | `HOME` (tokenizer cache), `HF_TOKEN` |
| `preflight`, `endpoint_info`, `model_card`, `run_benchmark` | `OPENAI_API_KEY`, `NVIDIA_API_KEY`, `NGC_API_KEY` |

If a target's `api_key_env` uses another variable name, add it to the `env:` lists of `preflight`, `endpoint_info`, `model_card` and `run_benchmark` in `mcp/tools.yaml`. Otherwise the run fails with "env var … is not set".

## Using the server

Any stdio MCP client can run it. **Claude Code is tested**, and the wizard sets it up. For other agents (Codex CLI, Gemini CLI, Cursor, VS Code / Copilot and others), see [agent setup](AGENTS-SETUP.md).

The server command, for any client:

```bash
/path/to/aiperf-harness/bin/MCPShell mcp --log-level error --tools /path/to/aiperf-harness/mcp/tools.yaml
# with env HARNESS_ROOT=/path/to/aiperf-harness
```

**Test a tool without any client:**

```bash
export HARNESS_ROOT="$PWD"
bin/MCPShell exe --log-level error --tools mcp/tools.yaml list_models
bin/MCPShell exe --log-level error --tools mcp/tools.yaml run_benchmark profile=smoke concurrency=1 model=qwen2.5:0.5b
bin/MCPShell exe --log-level error --tools mcp/tools.yaml get_summary run_id=<run_id>
```

## Adding or changing a tool

1. Add the tool to `mcp/tools.yaml`: description, `params`, CEL `constraints` for every parameter, `run.timeout`, a minimal `env:` list, and a `command` that calls a script with single-quoted `{{ .param }}` values.
2. In the script, check values against the config (`cfg` in `scripts/_lib.sh`). Print JSON and **exit 0** even on errors: MCPShell hides output from commands that exit non-zero, so the agent would only see the exit code.
3. Test it with `bin/MCPShell exe`, including bad input.
4. Add it to the `--allowedTools` list in `scripts/sweep.sh` and in `.claude/commands/sweep.md`, and describe it in the [benchmarking skill](../.claude/skills/benchmarking/SKILL.md).
