# AIPerf harness

Benchmark LLM endpoints by asking Claude. This harness puts [NVIDIA AIPerf](https://github.com/ai-dynamo/aiperf) behind a small, locked-down MCP server, so Claude Code can run load tests, read the results and write a report. You can talk to it, or leave it running a sweep unattended.

```text
You: "Benchmark every model at concurrency 1, 2, 4 and 8 and tell me which one to use."
Claude → list_models → run_benchmark × N → get_summary × N → Markdown report with a recommendation
```

- **Simple to start:** one wizard installs everything and writes the config.
- **Safe to automate:** Claude can call only four tools. Every input is checked against your config before anything runs.
- **Evidence you can check:** every run keeps AIPerf's raw output next to a `run.json` record. Report numbers trace back to those files.

---

## Contents

1. [Quickstart](#quickstart)
2. [Typical workflow](#typical-workflow)
3. [How to use it](#how-to-use-it)
4. [How it works](#how-it-works)
5. [Configuration](#configuration)
6. [Results and evidence](#results-and-evidence)
7. [Detailed setup (without the wizard)](#detailed-setup-without-the-wizard)
8. [Considerations](#considerations)
9. [Limitations](#limitations)
10. [Troubleshooting](#troubleshooting)
11. [Reference](#reference)
12. [License](#license)

---

## Quickstart

### Prerequisites

| You need | Why | The wizard installs it? |
|---|---|---|
| macOS or Linux | the scripts are bash (they work with macOS's bash 3.2) | — |
| [Homebrew](https://brew.sh) on macOS; apt or dnf on Linux | to install the tools below | no, install it first |
| [Claude Code](https://claude.com/claude-code) | drives the benchmarks | no, install it first |
| curl, openssl, jq | downloads, run IDs, reading results | yes |
| [uv](https://docs.astral.sh/uv/) | installs AIPerf; also provides Python 3.12 | yes |
| Go | builds MCPShell, the MCP server | yes |
| A model server | something to benchmark | yes, Ollama if you want a local one |
| ~2 GB disk; internet access | Python packages, tokenizers, a model | — |

Node.js is needed only for the optional results file browser.

### Run the wizard

```bash
cd aiperf-harness
./quickstart.sh
```

It takes about five minutes and asks before installing anything. Press Enter to accept each default.

1. **Checks tools** and offers to install any that are missing.
2. **Installs AIPerf and MCPShell**, at pinned versions, inside this folder (`.venv/`, `bin/`).
3. **Sets up a model server.** If Ollama isn't installed, it offers to install it, start it, and download a starter model.
4. **Asks where results go.** The default is `./benchmarks` and `./reports`.
5. **Asks which endpoint and models to benchmark.** It suggests a tokenizer for each model and checks that it loads.
6. **Asks for the pass rule**: the concurrency levels and the latency limit. It then shows a review screen and saves `harness.yaml`.
7. **Connects Claude Code** by writing `.mcp.json`, then runs one test benchmark.

Options:

| Flag | Effect |
|---|---|
| `--yes` | accept every default, including installs (for CI or quick setups) |
| `--no-install` | only check and configure; never install |
| `--config PATH` | write the config somewhere other than `./harness.yaml` |

Re-run the wizard at any time; it backs up your existing config first.

### Your first benchmark

```bash
claude
```

The first time, Claude Code asks you to approve the `aiperf` MCP server; approve it. Then ask:

> Benchmark qwen2.5:0.5b with the smoke profile at concurrency 1 and summarise the result.

---

## Typical workflow

From a fresh clone to a decision you can defend. Steps 3–6 are all done by talking to Claude, or with `/sweep`, in a `claude` session in this folder.

| # | Step | What to do | Time |
|---|---|---|---|
| 1 | **Set up** | `./quickstart.sh`: installs everything, writes `harness.yaml`, runs one test benchmark | ~5 min |
| 2 | **Open Claude** | `claude` in this folder; approve the `aiperf` server the first time | — |
| 3 | **Check what's runnable** | "What models can I benchmark?" Confirms each model is configured *and* served | seconds |
| 4 | **Sanity-check** | "Run a smoke test of <model> at concurrency 1." Make sure the numbers look sane (0% errors, output length close to the profile's `osl`) | ~1 min |
| 5 | **Sweep** | `/sweep`: every model × every concurrency level, stopping each model when it overloads. For a long sweep, use `/sweep background` and check back with `/sweep status` | 10–20 min |
| 6 | **Confirm the shortlist** | "Repeat the best two settings 3 times each with the baseline profile and give medians and ranges." One smoke run is a signal, not a verdict | 10–30 min |
| 7 | **Review the evidence** | Read the report in `reports/`. Spot-check a number against `benchmarks/<run_id>/profile_export_aiperf.json` | 5 min |
| 8 | **Change and repeat** | Add a model, endpoint or workload to `harness.yaml` (or ask Claude to), then repeat from step 3. New runs never overwrite old ones, so before-and-after comparisons stay possible | — |

**A worked session:**

```text
$ ./quickstart.sh --yes                      # 1. setup with defaults
$ claude                                     # 2.
> what models can I benchmark?               # 3. → qwen2.5:0.5b, llama3:latest (both served)
> smoke test qwen2.5:0.5b at concurrency 1   # 4. → 103 ms TTFT p95, 130 tok/s, 0% errors
> /sweep                                     # 5. → report: qwen best at c1 (passes 500 ms), llama3 fails at all levels
> repeat qwen at c1 and c2 three times with baseline, give medians    # 6.
> which run backs the c2 number?             # 7. → run IDs and evidence paths
```

**Rules of thumb**

- Change one thing at a time between runs (model, endpoint, concurrency *or* profile) so differences can be explained.
- Keep the machine quiet during runs, especially with a local model.
- Decide with the `baseline` profile and repeats; use `smoke` only to explore.
- Record what changed on the server side (version, settings such as `OLLAMA_NUM_PARALLEL`), because the harness can't see it.

---

## How to use it

There are three ways in, from easiest to most hands-on. All three write the same run folders.

### 1. Ask Claude (interactive)

Run `claude` in this folder and ask in plain language:

- "What models can I benchmark?"
- "Run the smoke profile on llama3:latest at concurrency 1, 2 and 4, and compare them."
- "Show me the last five runs."
- "Which model gives the most throughput while keeping p95 time to first token under 500 ms?"

Claude uses the four [MCP tools](#mcp-tools). Each benchmark takes about 20–90 seconds with the `smoke` profile.

The repo ships a **`benchmarking` skill** (`.claude/skills/benchmarking/SKILL.md`). It teaches Claude the procedure, how to read the metrics, the pass rule and the report format, so ad-hoc questions get the same rigour as a sweep.

**The `/sweep` command** runs a full sweep in your session and saves the report:

| Command | Does |
|---|---|
| `/sweep` | every available model, `smoke` profile, every concurrency level; progress after each run |
| `/sweep baseline` | the same with another profile |
| `/sweep qwen2.5:0.5b` | only the models named |
| `/sweep background` | starts `scripts/sweep.sh` (headless; you can close Claude) |
| `/sweep status` | progress of background sweeps and recent runs |

### 2. Unattended sweep from a terminal (fire and forget)

```bash
scripts/sweep.sh      # starts a background Claude session; safe to close the terminal
scripts/status.sh     # RUNNING / DONE / FAILED, plus recent runs
```

The sweep follows [`prompts/sweep-all-models.md`](prompts/sweep-all-models.md):

- It benchmarks every available model at each concurrency level.
- It stops a model early when it is clearly overloaded.
- When it finishes, it writes `reports/<timestamp>-report.md`. The report has a summary, a results table, limitations and evidence paths.

To run your own instructions, use `scripts/sweep.sh path/to/prompt.md`.

### 3. Scripts by hand (no Claude)

The MCP tools are thin wrappers around these scripts, which you can call directly:

```bash
scripts/models.sh                                # policy, profiles, models and whether they're served
scripts/run.sh smoke 1 qwen2.5:0.5b              # profile, concurrency, model [, target]
scripts/list.sh 10                               # last 10 runs as JSON lines
scripts/summary.sh <run_id>                      # key metrics for a completed run
```

---

## How it works

```mermaid
flowchart LR
  U[You] -->|chat or sweep.sh| CC[Claude Code]
  CC -->|MCP stdio| MS[MCPShell<br/>mcp/tools.yaml]
  MS -->|validated args| S[scripts/*.sh]
  S --> CFG[(harness.yaml)]
  S -->|aiperf profile| AP[AIPerf]
  AP -->|OpenAI-compatible HTTP| EP[Model server<br/>Ollama · vLLM · NIM · ...]
  AP --> D[(benchmarks/run_id/)]
  S -->|jq filter| CC
```

| Layer | What it does |
|---|---|
| **Claude Code** | Decides what to run, reads summaries, writes the report. It can only call the four tools. |
| **MCPShell** (`mcp/tools.yaml`) | Exposes the tools over MCP. It checks each argument's shape (CEL rules) and passes only a fixed list of environment variables. |
| **Scripts** (`scripts/`) | Check every value against `harness.yaml` (known profile, model, target and concurrency level), take a lock so only one benchmark runs at a time, run AIPerf with a time limit, and record the outcome. |
| **Config** (`harness.yaml`) | The only place endpoints, models, workloads and the pass rule are defined. |
| **AIPerf** | Generates load against the endpoint and writes detailed metrics. |
| **Evidence** (`benchmarks/`) | One folder per run, never overwritten. |

**Design choices**

- **Claude never writes AIPerf commands.** It picks names from a list, and the scripts build the command. This keeps runs comparable and blocks injection.
- **A run counts only if it really completed.** AIPerf must exit cleanly, and its output must say it is complete and not cancelled. Only then does the run get a `COMPLETED` marker. Summaries of anything else are refused.
- **Reports quote tool output, not memory.** The sweep prompt asks Claude to call `get_summary` for every number it reports, and to say "unavailable" when a metric is missing.

The original design notes are in [`docs/AIPerf-Minimal-Harness.md`](docs/AIPerf-Minimal-Harness.md).

---

## Configuration

Everything lives in `harness.yaml`. It is created by the wizard, or you can copy [`harness.example.yaml`](harness.example.yaml). Paths are relative to the config file.

```yaml
data_dir: ./benchmarks          # one folder per run
reports_dir: ./reports          # sweep reports and logs
default_target: local-ollama

targets:
  local-ollama:
    url: http://localhost:11434 # base URL, without /v1
    endpoint_type: chat         # chat | completions | responses ...
    streaming: true             # needed for time-to-first-token metrics
    api_key_env: null           # name of an env var holding the key, e.g. OPENAI_API_KEY
    send_max_tokens: true       # send max_tokens (Ollama ignores max_completion_tokens)
    models:
      qwen2.5:0.5b:
        tokenizer: Qwen/Qwen2.5-0.5B-Instruct   # Hugging Face id, used to size prompts

profiles:
  smoke:    {isl: 128, osl: 64,  requests: 20, warmup_requests: 2, max_runtime_sec: 240}
  baseline: {isl: 256, osl: 128, requests: 40, warmup_requests: 4, max_runtime_sec: 480}

policy:
  concurrency_levels: [1, 2, 4, 8]
  ttft_p95_limit_ms: 500        # pass = 0% errors and p95 time to first token under this
  stop_ttft_p95_ms: 5000        # a sweep stops a model once it exceeds this
```

<details>
<summary><b>Common changes</b></summary>

**Add a model:** pull it (`ollama pull mistral:7b`), then add it under `models:` with a tokenizer:

```yaml
      mistral:7b:
        tokenizer: mistralai/Mistral-7B-Instruct-v0.3
```

**Add a remote endpoint** (vLLM, NIM, a hosted API):

```yaml
  prod-vllm:
    url: https://vllm.internal:8000
    endpoint_type: chat
    streaming: true
    api_key_env: VLLM_API_KEY     # export VLLM_API_KEY=... before running
    send_max_tokens: false
    models:
      meta-llama/Llama-3.1-8B-Instruct:
        tokenizer: unsloth/Meta-Llama-3.1-8B-Instruct
```

Then ask Claude to "benchmark prod-vllm", or set `default_target: prod-vllm`.

**Add a workload:** add an entry under `profiles:`. For example, `long-context: {isl: 4096, osl: 256, requests: 30, warmup_requests: 3, max_runtime_sec: 900}`.

**Choose a tokenizer:** use the Hugging Face tokenizer for the model family. For gated models such as Meta Llama, an open mirror (for example `NousResearch/...` or `unsloth/...`) works without a token. Alternatively, set `HF_TOKEN`. The wizard checks that each tokenizer loads.

**Check your edits:**

```bash
.venv/bin/python -I scripts/cfg.py check    # lists every problem at once
scripts/models.sh                           # shows which models the endpoint actually serves
```

</details>

<details>
<summary><b>Environment overrides</b></summary>

| Variable | Overrides |
|---|---|
| `AIPERF_HARNESS_CONFIG` | path to the config file |
| `AIPERF_HARNESS_DATA_DIR` | `data_dir` |
| `AIPERF_HARNESS_REPORTS_DIR` | `reports_dir` |
| `HF_TOKEN` | Hugging Face token, for gated tokenizers |
| the variable named in `api_key_env` | the endpoint's API key |

These are passed through the MCP server only if they appear in the `env:` list in `mcp/tools.yaml`. That list already includes the config overrides, `HF_TOKEN`, `OPENAI_API_KEY`, `NVIDIA_API_KEY` and `NGC_API_KEY`. Add your own key variable there if it has a different name.

</details>

---

## Results and evidence

```text
benchmarks/
  20261218T175244Z-qwen2.5-0.5b-smoke-c1-eda3/   # <UTC time>-<model>-<profile>-c<concurrency>-<random>
    run.json                     # harness record: target, model, profile, settings, versions, outcome
    COMPLETED                    # present only if the run fully succeeded
    profile_export_aiperf.json   # AIPerf summary metrics (the source of truth)
    profile_export_aiperf.csv    # same, as CSV
    profile_export.jsonl         # per-request records
    console.log                  # AIPerf's console output
    inputs.json, logs/, phases/  # AIPerf inputs and detailed logs
reports/
  20261218T161116Z-report.md     # report from a sweep
  20261218T161116Z.log / .pid    # sweep log and process id
```

**Key metrics** (`scripts/summary.sh` returns these; units are included):

| Metric | Meaning |
|---|---|
| TTFT p50 / p95 | time to first token: how long users wait before text starts |
| ITL | inter-token latency: the gap between streamed tokens |
| Request latency | total time per request |
| Output tokens/sec | total generation throughput across all concurrent requests |
| Error rate | percentage of failed requests; must be 0 to pass |

There is no database. To compare runs, ask Claude, read `profile_export_aiperf.json` with `jq`, or run AIPerf's own `aiperf plot` on run folders. `reports/dashboard/build_rows.py` turns runs into a JSON table for charts.

---

## Detailed setup (without the wizard)

<details>
<summary><b>Step-by-step manual install</b> (what <code>quickstart.sh</code> does)</summary>

```bash
# 1. Tools (macOS shown; use apt/dnf on Linux)
brew install jq uv go ollama

# 2. AIPerf, pinned, in a local virtual environment
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python aiperf==0.15.0
.venv/bin/aiperf --version

# 3. MCPShell, the MCP server, built into ./bin
GOBIN="$PWD/bin" go install github.com/inercia/MCPShell@v0.2.0

# 4. A model server (skip if you have one)
brew services start ollama          # or: ollama serve
ollama pull qwen2.5:0.5b
curl -s localhost:11434/v1/models | jq

# 5. Config
cp harness.example.yaml harness.yaml   # edit endpoints, models, tokenizers
.venv/bin/python -I scripts/cfg.py check

# 6. Try a run without Claude
scripts/run.sh smoke 1 qwen2.5:0.5b
scripts/summary.sh "$(scripts/list.sh 1 | jq -r .run_id)"
```

**Register with Claude Code.** Create `.mcp.json` in this folder, replacing the absolute paths:

```json
{
  "mcpServers": {
    "aiperf": {
      "type": "stdio",
      "command": "/abs/path/aiperf-harness/bin/MCPShell",
      "args": ["mcp", "--log-level", "error", "--tools", "/abs/path/aiperf-harness/mcp/tools.yaml"],
      "env": { "HARNESS_ROOT": "/abs/path/aiperf-harness" }
    }
  }
}
```

To use it from any folder, run `claude mcp add -s user aiperf ...` with the same command and arguments.

**Test a tool without Claude:**

```bash
bin/MCPShell exe --tools mcp/tools.yaml list_models
bin/MCPShell exe --tools mcp/tools.yaml run_benchmark profile=smoke concurrency=1 model=qwen2.5:0.5b
```

</details>

<details>
<summary><b>Optional: results file browser</b></summary>

The wizard can add the filesystem MCP server (`benchfs`), pointed at your data folder, so Claude can open raw run files. It needs Node. **Note:** that server can also write and delete files there. If you want it read-only, deny its write tools in `.claude/settings.json`:

```json
{ "permissions": { "deny": [
  "mcp__benchfs__write_file", "mcp__benchfs__edit_file", "mcp__benchfs__create_directory",
  "mcp__benchfs__move_file", "mcp__benchfs__delete_file", "mcp__benchfs__delete_directory"
] } }
```

</details>

<details>
<summary><b>Sharing this repo</b></summary>

`.gitignore` keeps the package and shared Claude Code skills and commands. It ignores data (`benchmarks/`, `reports/`), local installs (`.venv/`, `bin/`), machine-specific config (`harness.yaml`, `.mcp.json`) and Claude Code session files. Anyone who clones the repo runs `./quickstart.sh` to get their own setup.

</details>

---

## Considerations

**Getting trustworthy numbers**

- **Benchmark on a quiet machine.** With a local model, the harness, AIPerf and the model all share the CPU or GPU. Other apps add noise; expect around ±15% between repeated runs.
- **Repeat runs before deciding.** One smoke run is a signal, not a verdict. Run each setting at least three times, or use the `baseline` profile.
- **Compare like with like.** Only compare runs that share a profile and target. `run.json` records the settings, so you can check.
- **Watch output length.** If `output_sequence_length` is far above the profile's `osl`, the server is ignoring the length limit. Set `send_max_tokens: true`.
- **Small models flatter throughput.** A 0.5B model on a laptop says little about a 70B model on a GPU server. Benchmark what you plan to deploy.

**Security**

- Claude cannot run arbitrary commands through this server. It can only pick from names defined in `harness.yaml`, and every value is checked twice (the MCP rules, then the config).
- API keys stay out of the config; only the variable *name* is stored. AIPerf receives the key as a command-line argument, though, so other users on the same machine could see it in the process list. Use a dedicated machine for keyed endpoints.
- `sweep.sh` runs Claude headless with only the four aiperf tools allowed.
- Benchmarks put real load on the endpoint. Don't point this at shared production servers without agreement.

**Cost and time**

- A `smoke` run takes about 20–90 s; a full four-level sweep of two models takes about 10–15 minutes locally.
- Unattended sweeps use Claude Code tokens; a two-model sweep is a few dozen tool calls.

---

## Limitations

- **One benchmark at a time.** A lock prevents parallel runs, which would distort each other. A second request returns `busy`.
- **Concurrency sweeps only.** The tools expose fixed profiles at fixed concurrency. AIPerf can also do request-rate, ramp, trace replay, multi-turn and dataset-based tests; add them as new profiles and script options.
- **Synthetic prompts.** Inputs are random text sized by the tokenizer, not real user traffic, so cache and prefix effects aren't measured.
- **Client-side metrics only.** There is no GPU or server telemetry; AIPerf can collect it, but it isn't wired in.
- **Local Ollama may queue requests.** Depending on available memory, Ollama can serve as few as one request at a time per model. Our runs showed this: higher concurrency mostly added waiting time rather than throughput. `OLLAMA_NUM_PARALLEL` controls it.
- **Tested on macOS (arm64)** with Ollama. The Linux install paths and remote endpoints follow the same code, but haven't been tested as thoroughly.
- **No container image yet.** Installs are local to this folder.
- **The agent can still misread results.** Check the report against the evidence paths it lists, especially before making decisions.

---

## Troubleshooting

| Symptom | Fix |
|---|---|
| Claude doesn't show the aiperf tools | Run `claude` *in this folder* and approve the server; check with `/mcp`. Make sure `.mcp.json` has absolute paths. |
| `{"outcome":"rejected", ...}` | The value isn't in `harness.yaml`; the reason says which. Run `scripts/models.sh` to see what's allowed. |
| `{"outcome":"busy"}` | Another benchmark is running. Wait, or check `scripts/status.sh`. A lock left by a crashed run is cleared automatically. |
| Model shows `available: false` | The endpoint doesn't serve that name. Run `ollama list`, or `curl <url>/v1/models`. |
| Tokenizer fails to load | It may be gated (set `HF_TOKEN` or use a mirror), misspelt or private. |
| Run `failed` or `timeout` | Read `benchmarks/<run_id>/console.log` and `logs/aiperf.log`. Raise `max_runtime_sec` for slow models. |
| Sweep shows `FAILED` | Read `reports/<timestamp>.log`; usually Claude Code isn't logged in, or `.mcp.json` is missing. |
| Ollama not answering | Run `brew services start ollama` or `ollama serve`, then `curl localhost:11434/api/tags`. |
| Output far longer than `osl` | Set `send_max_tokens: true` for that target. |
| Wizard output looks garbled | Your terminal lacks Unicode or colour. Use `NO_COLOR=1 ./quickstart.sh`. |

Wizard logs are in `quickstart.log`.

---

## Reference

### MCP tools

| Tool | Arguments | Returns |
|---|---|---|
| `list_models` | — | first line: policy, profiles and default target; then one line per model with its target and whether it's served |
| `run_benchmark` | `profile`, `concurrency`, `model`, `target` (optional) | `run_id`, `outcome` (`completed` / `failed` / `timeout` / `rejected` / `busy`) and settings |
| `list_runs` | `limit` (1–100) | recent runs, newest first |
| `get_summary` | `run_id` | key metrics, run record and evidence path; refuses runs without `COMPLETED` |

### Project layout

```text
quickstart.sh              setup wizard
harness.example.yaml       example config (harness.yaml is yours, git-ignored)
mcp/tools.yaml             MCP tool definitions and input rules
scripts/                   cfg.py (config loader/validator), run, list, summary, models, sweep, status
.claude/skills/benchmarking/  Claude Code skill: procedure, metrics, reporting rules
.claude/commands/sweep.md  the /sweep command
filters/summary.jq         which metrics get_summary returns
prompts/                   prompts for unattended sweeps
reports/dashboard/         turns runs into chart data
docs/                      design notes
```

### Pinned versions

| Component | Version | Where to change it |
|---|---|---|
| AIPerf | 0.15.0 | `AIPERF_VERSION` in `quickstart.sh` |
| MCPShell | v0.2.0 | `MCPSHELL_VERSION` in `quickstart.sh` |
| Python | 3.12 | `PYTHON_VERSION` in `quickstart.sh` |

AIPerf's output format changes between versions. `run.json` records the version used, so mixed-version comparisons can be spotted.

### Uninstall

Everything is inside this folder, except anything the wizard installed with your package manager (jq, uv, Go, Ollama) and Hugging Face tokenizers cached in `~/.cache/huggingface`.

```bash
rm -rf .venv bin              # tools
rm -rf benchmarks reports     # results (keep them if you need the evidence)
ollama rm qwen2.5:0.5b        # downloaded models, if you no longer want them
```

---

## License

Licensed under the [Apache License, Version 2.0](LICENSE). See [`NOTICE`](NOTICE) for attribution.

The repo contains no third-party code. Tools that the wizard installs keep their own licenses: AIPerf (Apache-2.0), MCPShell (MIT), and optionally Ollama (MIT) and the filesystem MCP server (MIT). Models and tokenizers you download have their own terms. Check them before you publish benchmark results for a model.
