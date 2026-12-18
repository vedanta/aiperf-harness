# User guide

The detail behind the [README](../README.md): configuration, manual setup, results, considerations, limitations and troubleshooting.

## Contents

1. [Configuration](#configuration)
2. [Results and evidence](#results-and-evidence)
3. [Detailed setup (without the wizard)](#detailed-setup-without-the-wizard)
4. [Considerations](#considerations)
5. [Limitations](#limitations)
6. [Troubleshooting](#troubleshooting)
7. [Reference](#reference)

---

## Configuration

Everything lives in `harness.yaml`. It is created by the wizard, or you can copy [`harness.example.yaml`](../harness.example.yaml). Paths are relative to the config file.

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

### Common changes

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

Then ask your agent to "benchmark prod-vllm", or set `default_target: prod-vllm`.

**Add a workload:** add an entry under `profiles:`. For example, `long-context: {isl: 4096, osl: 256, requests: 30, warmup_requests: 3, max_runtime_sec: 900}`.

**Choose a tokenizer:** use the Hugging Face tokenizer for the model family. For gated models such as Meta Llama, an open mirror (for example `NousResearch/...` or `unsloth/...`) works without a token. Alternatively, set `HF_TOKEN`. The wizard checks that each tokenizer loads.

**Check your edits:**

```bash
.venv/bin/python -I scripts/cfg.py check    # lists every problem at once
scripts/models.sh                           # shows which models the endpoint actually serves
```


### Protected endpoints (API keys and tokens)

For a server that needs a token, put the **name** of an environment variable in the target. The key itself never goes in the config:

```yaml
  prod-vllm:
    url: https://vllm.internal:8000
    api_key_env: VLLM_API_KEY
```

Every request then carries `Authorization: Bearer <key>`: the benchmark (passed to AIPerf as `--api-key`), `list_models`, `preflight`, `endpoint_info` and `model_card`. If the variable isn't set, the run fails at once with "env var … is not set", and `preflight` reports it with the fix.

For the key to reach the tools:

1. Export it where your agent is started (`export VLLM_API_KEY=…`), or set it in the agent's MCP config `env` block.
2. MCPShell passes only allow-listed variables to the tools. `OPENAI_API_KEY`, `NVIDIA_API_KEY` and `NGC_API_KEY` are already on the list. For any other name, add it to the `env:` lists of `preflight`, `endpoint_info`, `model_card` and `run_benchmark` in `mcp/tools.yaml`.
3. Check with `scripts/preflight.sh prod-vllm`. An HTTP 401/403 means the key reached the server but was refused.

**Not supported yet:** other authentication schemes. These include a custom header such as Azure's `api-key:`, AWS SigV4 signing, and OAuth tokens that need refreshing. AIPerf itself supports `--header` and `--auth-type sigv4`, so these could be added as per-target options.

### Environment overrides

| Variable | Overrides |
|---|---|
| `AIPERF_HARNESS_CONFIG` | path to the config file |
| `AIPERF_HARNESS_DATA_DIR` | `data_dir` |
| `AIPERF_HARNESS_REPORTS_DIR` | `reports_dir` |
| `HF_TOKEN` | Hugging Face token, for gated tokenizers |
| the variable named in `api_key_env` | the endpoint's API key |

These are passed through the MCP server only if they appear in the `env:` list in `mcp/tools.yaml`. That list already includes the config overrides, `HF_TOKEN`, `OPENAI_API_KEY`, `NVIDIA_API_KEY` and `NGC_API_KEY`. Add your own key variable there if it has a different name.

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
  model-cards/                   # Markdown model cards (model_card save=true, or scripts/card.sh --all --save)
    README.md                    # index of all cards
    local-ollama--qwen2.5-0.5b.md
```

**Key metrics** (`scripts/summary.sh` returns these; units are included):

| Metric | Meaning |
|---|---|
| TTFT p50 / p95 | time to first token: how long users wait before text starts |
| ITL | inter-token latency: the gap between streamed tokens |
| Request latency | total time per request |
| Output tokens/sec | total generation throughput across all concurrent requests |
| Error rate | percentage of failed requests; must be 0 to pass |

**Model cards** sum up each model in one place: what the server reports (architecture, parameters, quantization, context length, license, memory), public Hugging Face metadata, and its benchmark history, with medians, ranges, pass/fail and the best qualifying setting. Only completed runs are used; runs that ignored the output length or used older profile settings are left out and counted. Ask for "model cards for all models", type `/model-card`, or run `scripts/card.sh <model>`.

There is no database. To compare runs, ask your agent, read `profile_export_aiperf.json` with `jq`, or run AIPerf's own `aiperf plot` on run folders. `reports/dashboard/build_rows.py` turns runs into a JSON table for charts.

## Detailed setup (without the wizard)

### Step-by-step manual install (what `quickstart.sh` does)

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

# 6. Check everything, then try a run without an agent
scripts/preflight.sh                  # endpoint, API key, models, tokenizers, a 1-token request
scripts/run.sh smoke 1 qwen2.5:0.5b
scripts/summary.sh "$(scripts/list.sh 1 | jq -r .run_id)"
```

**Register with Claude Code** (other agents: see [agent setup](AGENTS-SETUP.md)). Create `.mcp.json` in this folder, replacing the absolute paths:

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

**Test a tool without an agent:**

```bash
bin/MCPShell exe --tools mcp/tools.yaml list_models
bin/MCPShell exe --tools mcp/tools.yaml preflight quick=true
bin/MCPShell exe --tools mcp/tools.yaml model_card model=qwen2.5:0.5b
bin/MCPShell exe --tools mcp/tools.yaml run_benchmark profile=smoke concurrency=1 model=qwen2.5:0.5b
```


### Optional: results file browser

The wizard can add the filesystem MCP server (`benchfs`), pointed at your data folder, so Claude can open raw run files. It needs Node. **Note:** that server can also write and delete files there. If you want it read-only, deny its write tools in `.claude/settings.json`:

```json
{ "permissions": { "deny": [
  "mcp__benchfs__write_file", "mcp__benchfs__edit_file", "mcp__benchfs__create_directory",
  "mcp__benchfs__move_file", "mcp__benchfs__delete_file", "mcp__benchfs__delete_directory"
] } }
```


### Sharing this repo

`.gitignore` keeps the package and shared Claude Code skills and commands. It ignores data (`benchmarks/`, `reports/`), local installs (`.venv/`, `bin/`), machine-specific config (`harness.yaml`, `.mcp.json`) and Claude Code session files. Anyone who clones the repo runs `./quickstart.sh` to get their own setup.

## Considerations

**Getting trustworthy numbers**

- **Benchmark on a quiet machine.** With a local model, the harness, AIPerf and the model all share the CPU or GPU. Other apps add noise; expect around ±15% between repeated runs.
- **Repeat runs before deciding.** One smoke run is a signal, not a verdict. Run each setting at least three times, or use the `baseline` profile.
- **Compare like with like.** Only compare runs that share a profile and target. `run.json` records the settings, so you can check.
- **Watch output length.** If `output_sequence_length` is far above the profile's `osl`, the server is ignoring the length limit. Set `send_max_tokens: true`.
- **Small models flatter throughput.** A 0.5B model on a laptop says little about a 70B model on a GPU server. Benchmark what you plan to deploy.

**Security**

- The agent cannot run arbitrary commands through this server. It can only pick from names defined in `harness.yaml`, and every value is checked twice (the MCP rules, then the config).
- API keys stay out of the config; only the variable *name* is stored. AIPerf receives the key as a command-line argument, though, so other users on the same machine could see it in the process list. Use a dedicated machine for keyed endpoints.
- `sweep.sh` runs Claude Code headless with only the seven aiperf tools allowed.
- Benchmarks put real load on the endpoint. Don't point this at shared production servers without agreement.

**Cost and time**

- A `smoke` run takes about 20–90 s; a full four-level sweep of two models takes about 10–15 minutes locally.
- Agent sessions and unattended sweeps use model tokens; a two-model sweep is a few dozen tool calls.

## Limitations

- **One benchmark at a time.** A lock prevents parallel runs, which would distort each other. A second request returns `busy`.
- **Concurrency sweeps only.** The tools expose fixed profiles at fixed concurrency. AIPerf can also do request-rate, ramp, trace replay, multi-turn and dataset-based tests; add them as new profiles and script options.
- **Synthetic prompts.** Inputs are random text sized by the tokenizer, not real user traffic, so cache and prefix effects aren't measured.
- **Client-side metrics only.** There is no GPU or server telemetry; AIPerf can collect it, but it isn't wired in.
- **Local Ollama may queue requests.** Depending on available memory, Ollama can serve as few as one request at a time per model. Our runs showed this: higher concurrency mostly added waiting time rather than throughput. `OLLAMA_NUM_PARALLEL` controls it.
- **Tested on macOS (arm64)** with Ollama. The Linux install paths and remote endpoints follow the same code, but haven't been tested as thoroughly.
- **No container image yet.** Installs are local to this folder.
- **The agent can still misread results.** Check the report against the evidence paths it lists, especially before making decisions.

## Troubleshooting

| Symptom | Fix |
|---|---|
| Not sure what's wrong | Run `scripts/preflight.sh`. It checks the config, AIPerf, folders, each endpoint, API key, model and tokenizer, and prints the fix for anything that fails. |
| Which models can I add? | Run `scripts/endpoint.sh`: every model the server offers, with size, context length and whether it's configured. |
| What do we know about a model? | Run `scripts/card.sh <model>` for its model card: server facts, Hugging Face metadata and benchmark history. `scripts/card.sh --all --save` writes Markdown cards to `reports/model-cards/`. |
| The agent doesn't show the aiperf tools | Claude Code: run `claude` *in this folder*, approve the server, check with `/mcp`. Other agents: check their MCP config ([agent setup](AGENTS-SETUP.md)). Paths must be absolute. |
| `{"outcome":"rejected", ...}` | The value isn't in `harness.yaml`; the reason says which. Run `scripts/models.sh` to see what's allowed. |
| `{"outcome":"busy"}` | Another benchmark is running. Wait, or check `scripts/status.sh`. A lock left by a crashed run is cleared automatically. |
| Model shows `available: false` | The endpoint doesn't serve that name. Run `scripts/endpoint.sh` to see what it does serve (or `ollama list`), then pull the model or fix the name. |
| Tokenizer fails to load | It may be gated (set `HF_TOKEN` or use a mirror), misspelt or private. `scripts/preflight.sh` tests each one. |
| HTTP 401/403 from the endpoint | The key reached the server but was refused. Check the value of the `api_key_env` variable and see [protected endpoints](#protected-endpoints-api-keys-and-tokens). |
| First run of a model is much slower | The model was loading into memory. `scripts/endpoint.sh` shows what's loaded; the preflight 1-token request warms it up. |
| Run `failed` (including hitting the time limit) | Read `benchmarks/<run_id>/console.log` and `logs/aiperf.log`. Raise `max_runtime_sec` for slow models. |
| Sweep shows `FAILED` | Read `reports/<timestamp>.log`; usually Claude Code isn't logged in, or `.mcp.json` is missing. |
| Ollama not answering | Run `brew services start ollama` or `ollama serve`, then `curl localhost:11434/api/tags`. |
| Output far longer than `osl` | Set `send_max_tokens: true` for that target. |
| Wizard output looks garbled | Your terminal lacks Unicode or colour. Use `NO_COLOR=1 ./quickstart.sh`. |

Wizard logs are in `quickstart.log`.

## Reference

### MCP tools

See the [MCP tools reference](MCP-TOOLS.md): parameters, input rules, example outputs, outcomes, timeouts and environment.

### Project layout

```text
quickstart.sh              setup wizard
harness.example.yaml       example config (harness.yaml is yours, git-ignored)
mcp/tools.yaml             MCP tool definitions and input rules
scripts/                   cfg.py (config loader/validator), run, list, summary, models, sweep, status,
                           preflight (readiness check), endpoint (what servers offer), card (model cards)
.claude/skills/benchmarking/  Claude Code skill: procedure, metrics, reporting rules
.claude/commands/          /sweep, /preflight, /models, /model-card
filters/summary.jq         which metrics get_summary returns
prompts/                   agent-neutral prompts: sweep, preflight, endpoint models, model cards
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

