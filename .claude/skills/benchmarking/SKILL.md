---
name: benchmarking
description: Run and interpret LLM endpoint benchmarks with this repo's aiperf MCP tools (list_models, preflight, endpoint_info, model_card, run_benchmark, list_runs, get_summary). Use whenever the user asks to benchmark, load-test, compare or size a model or endpoint, asks about latency, TTFT, throughput, tokens per second or concurrency, asks what models can be benchmarked or what an endpoint serves, wants a model card or details about a model, wants a preflight or connectivity check, or asks about past benchmark runs and results in this harness — even if they don't say "aiperf".
---

# Benchmarking with the AIPerf harness

This repo exposes AIPerf through seven MCP tools on the `aiperf` server. Everything that can be run is defined in `harness.yaml`; the tools refuse anything else. Never build or run `aiperf` commands yourself, and never edit `benchmarks/` — runs are evidence.

## Tools

| Tool | Use it to |
|---|---|
| `list_models` | Start here. Line 1 is the policy: `concurrency_levels`, `ttft_p95_limit_ms` (L), `stop_ttft_p95_ms` (S), the profiles and `default_target`. Then one line per model with its `target` and `available` (is it actually served right now). |
| `preflight(target?, quick?)` | Check everything is ready without benchmarking: config, AIPerf, folders, lock; per target the API key and endpoint; per model served, tokenizer, and a 1-token request. Each failing check has a `hint` with the fix. `quick: true` skips the tokenizer and request checks. |
| `endpoint_info(target?)` | Everything each server offers, not only configured models: parameters, quantization, size, context length, whether it's loaded in memory (Ollama), `max_model_len` (vLLM). `configured: true` means it can be benchmarked. Use it for "what models are available?" and to suggest models to add. |
| `model_card(model?, target?, hub?, save?)` | Query the endpoint and build model cards: server facts (architecture, parameters, quantization, context, license), Hugging Face metadata, and benchmark history with the best qualifying setting. Empty `model` = every served model. `save: true` writes Markdown to `reports/model-cards/`. Use it for "tell me about this model" or "compare the models". |
| `run_benchmark(profile, concurrency, model, target?)` | Run one benchmark and wait for it (20 s to several minutes). Returns `run_id` and `outcome`. |
| `list_runs(limit?)` | Recent runs, newest first. Use it to find run IDs — never guess or construct one. |
| `get_summary(run_id)` | Metrics for a **completed** run, plus `evidence_path`. Every number you report must come from here. |

## Procedure

1. Call `list_models` first, every session. Use only the names, targets, profiles and concurrency levels it returns. Skip models with `available: false` and say so.
   Before the first benchmark of a session, call `preflight` with `quick: true`. If `ok` is false, report each failing check with its `hint` and don't benchmark until it's fixed. When a run fails or a model is unavailable, call the full `preflight` (or `endpoint_info`) to find out why.
   For questions about a model ("tell me about X", "compare the models", "what's X's best setting so far?") call `model_card` instead of benchmarking. Its history uses completed runs only, but a point with fewer than 3 runs is still not a firm result.
2. Pick the workload:
   - Quick check or first look: profile `smoke`.
   - Anything someone will act on: `baseline`, and repeat each point at least 3 times; report the median and the range.
   - Compare models or concurrency levels only within the same profile and target.
3. Run one benchmark at a time, concurrency in ascending order. Stop going higher for a model when a run fails, has errors, or TTFT p95 exceeds S.
4. Call `get_summary` for every run you cite.
5. Report (format below), with evidence paths.

## Handling outcomes

| `outcome` | Meaning | Do |
|---|---|---|
| `completed` | Run finished cleanly | Call `get_summary`. |
| `rejected` | Input not allowed by `harness.yaml` (or a tool error saying "blocked by constraints": the argument's format was invalid) | Read `reason`; fix the argument from `list_models`. If the user wants a new model, target or profile, offer to add it to `harness.yaml` (ask first). |
| `busy` | Another benchmark is running | Call `list_runs`, wait, retry once. Don't run in parallel. |
| `failed` | Run didn't complete (error, AIPerf reported it incomplete, or it hit the profile's time limit) | Exclude it from results; report it with its run ID. Point the user to `benchmarks/<run_id>/console.log`. Don't retry more than once. |

`get_summary` refusing a run means it has no `COMPLETED` marker — treat it as excluded, not as zero.

## Reading the metrics

- **TTFT** (time to first token) is what users feel as responsiveness. Use p95 for decisions; p50 for the typical case.
- **Output tokens/s** is total throughput across all concurrent requests. Per-user speed is roughly throughput ÷ concurrency.
- **ITL** (inter-token latency) is streaming smoothness. If ITL stays flat while TTFT grows with concurrency, the server is queueing requests rather than batching them.
- **Error rate** must be 0 for a run to pass.
- If `output_sequence_length` is far above the profile's `osl`, the server ignored the length limit and throughput is inflated — say so and suggest `send_max_tokens: true` for that target.
- Treat `null` as unavailable, never as zero.

**Decision rule** (unless the user gives another): the best setting is the highest output tok/s among completed runs with 0% errors and TTFT p95 < L. If none qualify, say so. If throughput was still rising at the highest level tested, say saturation was not reached.

## Reporting

Lead with the answer, then the evidence:

1. **Summary** — one line per model: best qualifying concurrency and its tok/s, or why none qualified; then one comparative line.
2. **Results table** — `| Target | Model | Run ID | Profile | Concurrency | Requests | Error % | TTFT p95 (ms) | ITL p95 (ms) | Output tok/s | Pass? |`, one row per run including excluded ones.
3. **Limitations** — run count per point, profile used, client-side metrics only, where the target runs, anything skipped or stopped early.
4. **Evidence** — the `evidence_path` of each run.

Round sensibly (ms to whole numbers, tok/s to one decimal). Don't present a single smoke run as a firm conclusion.

## Longer or unattended work

- `/sweep` runs a full sweep of every available model in this session.
- `/sweep background` (or `scripts/sweep.sh` in a terminal) runs it headless; progress via `scripts/status.sh`, report in `reports/<timestamp>-report.md`.

## Commands and prompts

| Claude Code | Any agent (prompt) | Does |
|---|---|---|
| `/preflight [quick] [target]` | [`prompts/preflight.md`](../../../prompts/preflight.md) | readiness check; reports each failure with its fix |
| `/models [target]` | [`prompts/endpoint-models.md`](../../../prompts/endpoint-models.md) | every model the endpoint serves, with details |
| `/model-card [model] [target] [save]` | [`prompts/model-cards.md`](../../../prompts/model-cards.md) | model cards and a comparison |
| `/sweep [profile] [models] [background]` | [`prompts/sweep-all-models.md`](../../../prompts/sweep-all-models.md) | full sweep and report |
