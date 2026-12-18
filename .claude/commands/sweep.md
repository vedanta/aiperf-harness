---
description: Benchmark every available model across the concurrency levels and write a report
argument-hint: "[background | status] [profile] [model ...]"
allowed-tools: mcp__aiperf__list_models, mcp__aiperf__preflight, mcp__aiperf__endpoint_info, mcp__aiperf__model_card, mcp__aiperf__run_benchmark, mcp__aiperf__list_runs, mcp__aiperf__get_summary, Bash(scripts/sweep.sh:*), Bash(scripts/status.sh:*), Write(reports/**)
---

Arguments: `$ARGUMENTS`

Interpret the arguments (all optional, any order):
- `background` → don't run the sweep here. Run `scripts/sweep.sh` with Bash, show the user its output (pid, report path), tell them to check progress with `scripts/status.sh` or `/sweep status`, and stop. Ignore any other arguments in that case and say so if there were any (the background sweep uses `prompts/sweep-all-models.md` as written).
- `status` → run `scripts/status.sh`, summarise it in two or three lines, and stop.
- a word matching a profile name from `list_models` → use that profile instead of `smoke`.
- anything else → model names; benchmark only those (report any that aren't in `list_models` as skipped).

Otherwise run the sweep in this session, following the instructions below (and the benchmarking skill). Before starting, tell the user in one line what will run: models, profile, concurrency levels and a rough time estimate (about 30–90 s per run for `smoke`). Give a one-line progress update after each run (model, concurrency, TTFT p95, tok/s, pass/fail).

When finished, show the report in your reply and also save it to the `reports_dir` path from `harness.yaml` (default `reports/`) as `<UTC timestamp like 20261218T161116Z>-report.md`, and give its path.

---

@prompts/sweep-all-models.md
