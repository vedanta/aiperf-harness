<h1 align="center">aiperf-harness</h1>

<p align="center">
  <em>Ask your coding agent to benchmark your LLM endpoints. Get a report you can check.</em>
</p>

<p align="center">
  <a href="#install"><img src="https://img.shields.io/badge/quickstart-./quickstart.sh-2ea44f?style=for-the-badge&logo=gnubash&logoColor=white" alt="Quickstart: run ./quickstart.sh"></a>
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-Apache_2.0-blue.svg" alt="License: Apache 2.0"></a>
  <a href="https://github.com/ai-dynamo/aiperf"><img src="https://img.shields.io/badge/AIPerf-0.15.0-76b900" alt="AIPerf 0.15.0"></a>
  <img src="https://img.shields.io/badge/MCP-any_coding_agent-6e56cf" alt="MCP: any coding agent">
  <a href="https://claude.com/claude-code"><img src="https://img.shields.io/badge/tested_with-Claude_Code-d97757" alt="Tested with Claude Code"></a>
  <img src="https://img.shields.io/badge/platform-macOS_%7C_Linux-lightgrey" alt="macOS | Linux">
</p>

**aiperf-harness** lets an AI coding agent run real load tests on any OpenAI-compatible model server, such as Ollama, vLLM, NIM, SGLang or a hosted API. It puts [NVIDIA AIPerf](https://github.com/ai-dynamo/aiperf) behind a small, locked-down MCP server that any MCP-capable agent can use. It is tested with Claude Code, which also gets a ready-made skill and a `/sweep` command. The agent picks *what* to run from a list you define; the harness runs it, keeps the raw evidence and hands back the numbers. You get a recommendation in plain English, and every figure traces back to a file on disk.

```bash
./quickstart.sh      # install, configure and test (about 5 minutes; asks before installing anything)
claude               # or any MCP-capable coding agent; then type:
/sweep               # every model × every concurrency level → reports/<time>-report.md
                     # (other agents: "benchmark every model and write a report")
```

You ask the question. The harness measures. The evidence stays on disk.

### What you get

A real sweep of two local models, written by the agent (Claude Code) from the measured runs:

> **qwen2.5:0.5b**: the best qualifying point is **concurrency 1 at 121.6 output tok/s** (TTFT p95 127.6 ms). Throughput peaked at concurrency 4, so it saturates there.
> **llama3:latest**: **no run qualified**. TTFT p95 was over 500 ms at every concurrency level; the sweep stopped early at concurrency 4 (7,921 ms).
>
> | Model | Concurrency | Errors | TTFT p95 (ms) | Output tok/s | Decision |
> |---|---|---|---|---|---|
> | qwen2.5:0.5b | 1 | 0% | 127.6 | 121.6 | **Best qualifying** |
> | qwen2.5:0.5b | 4 | 0% | 1,394.2 | 142.6 | Highest throughput; too slow to start |
> | llama3:latest | 1 | 0% | 695.9 | 24.5 | Not qualifying |
>
> *…plus limitations, and the evidence path for every run.*

## What it is not

It is **not** a load generator; AIPerf does the measuring. It is **not** a monitoring system or a public leaderboard. It does **not** give the agent a shell: the agent can only call four tools, with names and values taken from your config. It is a thin, auditable layer that makes benchmarking something you can ask for.

## How it works

The harness keeps three things apart:

- **What may run** is defined in `harness.yaml`: endpoints, models, workloads (profiles), concurrency levels and the pass rule. The agent can't change it through the tools.
- **How it runs** is up to the scripts. They check every value against the config, take a lock so only one benchmark runs at a time, build the AIPerf command, enforce a time limit and record the outcome.
- **What happened** goes into `benchmarks/<run_id>/`: AIPerf's raw output plus a `run.json` record. Nothing is overwritten, and a run counts only if it fully completed.

### Architecture

```mermaid
%%{init: {"flowchart": {"htmlLabels": false, "nodeSpacing": 24, "rankSpacing": 34, "padding": 8, "curve": "basis"}}}%%
flowchart LR
    you(["You"])
    skill["Skill /
    AGENTS.md"]
    agent["Coding
    agent"]

    subgraph H["aiperf-harness (safety boundary)"]
        direction LR
        mcp["MCP server
        4 tools"]
        scripts["Scripts
        check · lock
        run · record"]
        cfg[("harness.yaml")]
    end

    aiperf["AIPerf"]
    server[("Model
    server")]
    ev[("benchmarks/
    run_id")]

    you -->|①| agent
    skill -.-> agent
    agent -->|②| mcp
    mcp -->|③| scripts
    cfg -.-> scripts
    scripts -->|④| aiperf
    aiperf <-->|⑤| server
    aiperf -->|⑥| ev
    ev -.->|⑦| mcp
    agent -.->|⑧| you

    classDef person fill:#fff4e5,stroke:#e8a33d,color:#1f2328
    classDef ai fill:#fbe9e3,stroke:#d97757,color:#1f2328
    classDef guard fill:#e7efff,stroke:#4a6fd6,color:#1f2328
    classDef measure fill:#edf7e1,stroke:#5e9400,color:#1f2328
    classDef store fill:#f2f2f2,stroke:#8c959f,color:#1f2328
    class you person
    class agent,skill ai
    class mcp,scripts,cfg guard
    class aiperf,server measure
    class ev store
    style H fill:#f7f9ff,stroke:#4a6fd6,stroke-width:2px,stroke-dasharray:6 4,color:#1f2328
```

| Step | What happens | Where to look |
|---|---|---|
| ① | You ask in chat, type `/sweep`, or start `scripts/sweep.sh` | [`.claude/commands/sweep.md`](.claude/commands/sweep.md) |
| ② | Claude calls one of four tools: `list_models`, `run_benchmark`, `list_runs` or `get_summary` | [`.claude/skills/benchmarking/SKILL.md`](.claude/skills/benchmarking/SKILL.md) |
| ③ | The MCP server checks each argument's shape; anything malformed is rejected before a script runs | [`mcp/tools.yaml`](mcp/tools.yaml) |
| ④ | The scripts check values against `harness.yaml`, take the run lock and build the AIPerf command | [`scripts/run.sh`](scripts/run.sh), [`scripts/cfg.py`](scripts/cfg.py) |
| ⑤ | AIPerf sends the workload to the endpoint and measures every request | your `harness.yaml` target |
| ⑥ | Results land in a new run folder, marked `COMPLETED` only if the run fully succeeded | `benchmarks/<run_id>/` |
| ⑦ | `get_summary` reads the run folder and returns the key metrics and evidence path through the MCP server; it refuses incomplete runs | [`scripts/summary.sh`](scripts/summary.sh), [`filters/summary.jq`](filters/summary.jq) |
| ⑧ | The agent answers with the report (summary, results, limitations, evidence) and saves it | `reports/<time>-report.md` |

### A sweep, step by step

```mermaid
%%{init: {"sequence": {"mirrorActors": false, "actorMargin": 50, "boxMargin": 6, "noteMargin": 8, "messageMargin": 28}}}%%
sequenceDiagram
    autonumber
    actor You
    participant A as Agent
    participant H as aiperf tools
    participant S as Model server

    You->>A: /sweep
    A->>H: list_models
    H-->>A: policy, profiles, models
    loop each model × concurrency 1 → 8
        A->>H: run_benchmark
        alt not in harness.yaml
            H-->>A: rejected
        else run in progress
            H-->>A: busy (retry once)
        else accepted
            H->>S: AIPerf load test
            H-->>A: run_id, outcome
            A->>H: get_summary
            H-->>A: metrics + evidence path
        end
        Note over A,H: stop early on failure,<br/>errors or slow TTFT
    end
    A-->>You: report
```

## Works with your coding agent

The harness is a standard **stdio MCP server**, so any agent that supports MCP can use the four tools. The rules the agent should follow are plain Markdown in [`AGENTS.md`](AGENTS.md), which many agents read automatically.

| Agent | Status | What you get |
|---|---|---|
| **Claude Code** | ✅ tested | wizard registers the server (`.mcp.json`) · `benchmarking` skill · `/sweep` command · unattended `scripts/sweep.sh` |
| Codex CLI, Gemini CLI, Cursor, VS Code / GitHub Copilot, other MCP clients | ⚠️ should work, not yet tested | the four tools; add the server to your agent's MCP config ([setup](docs/AGENTS-SETUP.md)) and use [`AGENTS.md`](AGENTS.md) and the [sweep prompt](prompts/sweep-all-models.md) |

Tried it with another agent? Please open an issue or PR so this table can be updated.

## MCP tools

The agent gets exactly four tools, and nothing else: no shell, no file access, no way to change the config.

| Tool | Arguments | Returns |
|---|---|---|
| `list_models` | — | the policy (concurrency levels, pass and stop limits), profile names, default target; then each approved model and whether the endpoint is serving it |
| `run_benchmark` | `profile`, `concurrency`, `model`, `target`? | runs one benchmark and waits (time limit 30 min); returns `run_id` and `outcome`: `completed` · `failed` · `rejected` (with a reason) · `busy` |
| `list_runs` | `limit`? (1–100, default 20) | recent runs, newest first, with their outcome |
| `get_summary` | `run_id` | TTFT, ITL, request latency (mean and p95), output tok/s, output length, errors, the run record and the evidence path; refuses runs that didn't complete |

Every argument passes **two checks**: format rules in the MCP server (blocks shell characters, path traversal and out-of-range numbers), then a check that the value exists in `harness.yaml`. Each tool also receives only an allow-listed set of environment variables. **[Full reference →](docs/MCP-TOOLS.md)**, with real outputs for every tool.

## Commands

```bash
# In Claude Code (run `claude` in this folder); other agents: ask in plain language
/sweep                          # every available model, smoke profile, every concurrency level
/sweep baseline                 # the same with another profile
/sweep qwen2.5:0.5b llama3      # only these models
/sweep background               # run headless (Claude Code); you can close the session
/sweep status                   # progress of background sweeps and recent runs
# …or just ask: "smoke test llama3 at concurrency 2", "show my last 5 runs",
#   "which model stays under 500 ms TTFT at the highest throughput?"

# Setup
./quickstart.sh                 # interactive wizard (--yes for defaults, --no-install to only check)

# Terminal, without an agent
scripts/sweep.sh                # start an unattended sweep in the background
scripts/status.sh               # RUNNING / DONE / FAILED and recent runs
scripts/models.sh               # what's configured and whether it's served
scripts/run.sh smoke 1 qwen2.5:0.5b    # one benchmark: profile, concurrency, model [, target]
scripts/list.sh 10              # last 10 runs
scripts/summary.sh <run_id>     # key metrics for a completed run
```

## Sample prompts

Ask in plain language. These work in any MCP-capable agent:

| Goal | Try |
|---|---|
| Get oriented | "What models can I benchmark, and are they being served right now?" |
| Quick check | "Smoke test qwen2.5:0.5b at concurrency 1 and tell me if it passes." |
| Full sweep | `/sweep` (Claude Code), or "Benchmark every available model at every concurrency level and write a report." |
| Compare | "Compare my models at concurrency 1: TTFT p95, ITL, tok/s and errors in one table." |
| Scaling | "How does qwen2.5:0.5b scale from concurrency 1 to 8? Where does it saturate?" |
| Decide | "I need p95 time to first token under 300 ms. Which model and concurrency should I use?" |
| Rigour | "Repeat the best two settings 3 times with the baseline profile and give medians and ranges." |
| Evidence | "Check three numbers from the last report against get_summary and give me the evidence paths." |
| Setup | "Add mistral:7b to the Ollama target with a suitable tokenizer." |
| Troubleshoot | "The last run failed. Read its console log and tell me why." |

More, grouped by task: **[sample prompts](docs/SAMPLE-PROMPTS.md)**.

## Typical workflow

| | Step | How | Time |
|---|---|---|---|
| 1 | Set up | `./quickstart.sh`: installs everything, writes `harness.yaml`, runs a test | ~5 min |
| 2 | Check what's runnable | open your agent (`claude`), then "what models can I benchmark?" | seconds |
| 3 | Sanity-check | "smoke test \<model\> at concurrency 1": 0% errors? output length close to the profile? | ~1 min |
| 4 | Sweep | `/sweep` (or `/sweep background` and come back later) | 10–20 min |
| 5 | Confirm | "repeat the best two settings 3× with the baseline profile, give medians" | 10–30 min |
| 6 | Check the evidence | open the report; compare a number with `benchmarks/<run_id>/profile_export_aiperf.json` | 5 min |
| 7 | Change one thing, repeat | add a model, endpoint or profile in `harness.yaml`, then go back to step 2 | — |

## Example end-to-end flow

```bash
# One-time setup
git clone https://github.com/vedanta/aiperf-harness && cd aiperf-harness
./quickstart.sh                       # installs tools, sets up Ollama if you want, writes harness.yaml

# Benchmark
claude                                # approve the "aiperf" MCP server the first time
> what models can I benchmark?
> /sweep
#   → reports/20261218T162723Z-report.md

# Add a remote endpoint and compare
#   harness.yaml → targets: prod-vllm: { url: https://…, api_key_env: VLLM_API_KEY, models: … }
export VLLM_API_KEY=…
claude                                # or your agent
> /sweep baseline
```

## Configuration

One file, `harness.yaml`, written by the wizard (see [`harness.example.yaml`](harness.example.yaml)):

```yaml
data_dir: ./benchmarks
default_target: local-ollama
targets:
  local-ollama:
    url: http://localhost:11434
    send_max_tokens: true                         # Ollama ignores max_completion_tokens
    models:
      qwen2.5:0.5b: { tokenizer: Qwen/Qwen2.5-0.5B-Instruct }
profiles:
  smoke: { isl: 128, osl: 64, requests: 20, warmup_requests: 2, max_runtime_sec: 240 }
policy:
  concurrency_levels: [1, 2, 4, 8]
  ttft_p95_limit_ms: 500                          # pass = 0% errors and TTFT p95 under this
  stop_ttft_p95_ms: 5000                          # a sweep gives up on a model above this
```

Remote endpoints, API keys, new workloads and environment overrides are covered in the [user guide](docs/USER-GUIDE.md#configuration).

## Documentation

- **[User guide](docs/USER-GUIDE.md)**: configuration, manual setup without the wizard, results and evidence, considerations, limitations, troubleshooting, uninstalling.
- **[Benchmarking skill](.claude/skills/benchmarking/SKILL.md)**: the rules Claude follows: procedure, outcomes, metric meanings, pass rule, report format.
- **[`/sweep` command](.claude/commands/sweep.md)** and the **[sweep prompt](prompts/sweep-all-models.md)** it shares with `scripts/sweep.sh`.
- **[MCP tools reference](docs/MCP-TOOLS.md)**: every tool's arguments, input rules, real example outputs, outcomes and environment; plus what is deliberately *not* exposed.
- **[Sample prompts](docs/SAMPLE-PROMPTS.md)**: what to ask, grouped by task.
- **[Agent setup](docs/AGENTS-SETUP.md)**: connecting Claude Code (tested) and other MCP-capable agents.
- **[`AGENTS.md`](AGENTS.md)**: agent-neutral benchmarking rules.
- **[Design notes](docs/AIPerf-Minimal-Harness.md)**: the original minimal-harness design and acceptance checks.

## Install

**Prerequisites:** macOS or Linux, an MCP-capable coding agent ([Claude Code](https://claude.com/claude-code) is tested and set up by the wizard; others are [configured by hand](docs/AGENTS-SETUP.md)), and Homebrew (macOS) or apt/dnf (Linux). The wizard handles everything else and asks before each install:

| Installed by `quickstart.sh` | For |
|---|---|
| curl, openssl, jq | downloads, run IDs, reading results |
| [uv](https://docs.astral.sh/uv/) + Python 3.12 | AIPerf 0.15.0, in `.venv/` |
| Go | building [MCPShell](https://github.com/inercia/MCPShell) v0.2.0 into `bin/` |
| [Ollama](https://ollama.com) + a starter model *(optional)* | a local endpoint to benchmark |

```bash
git clone https://github.com/vedanta/aiperf-harness && cd aiperf-harness
./quickstart.sh
```

Prefer doing it by hand? See [manual setup](docs/USER-GUIDE.md#detailed-setup-without-the-wizard).

## Status

**Working, early.** Tested end to end on macOS (arm64) with Ollama:
- the wizard, from a fresh copy;
- two unattended sweeps (18 completed runs, 0 errors);
- rejection of bad input, including injection and path traversal attempts.

The Linux install paths and remote endpoints use the same code but haven't been tested as thoroughly.

**Known limits:** one benchmark at a time; concurrency sweeps with synthetic prompts only (AIPerf can do request-rate, trace replay, multi-turn and more, but those aren't wired in yet); client-side metrics only; a single smoke run is a signal, not a verdict. Details are under [considerations and limitations](docs/USER-GUIDE.md#considerations).

## Tech

Bash (works with macOS's 3.2) · [AIPerf](https://github.com/ai-dynamo/aiperf) · [MCPShell](https://github.com/inercia/MCPShell) (YAML-defined MCP tools with CEL checks) · Python + PyYAML (config loading and validation) · jq · [MCP](https://modelcontextprotocol.io) for any agent · [Claude Code](https://claude.com/claude-code) skills, slash commands and headless mode · [uv](https://docs.astral.sh/uv/).

## License

Licensed under the [Apache License 2.0](LICENSE). Third-party tools installed by the wizard keep their own licenses; see [NOTICE](NOTICE).
