Benchmark every available model with the aiperf MCP tools, then write a report.

Procedure:
0. Call preflight with quick=true. If ok is false, output only a short report listing each failing check and its hint, and stop.
1. Call list_models. Its first line is the policy: concurrency_levels, ttft_p95_limit_ms (L) and stop_ttft_p95_ms (S).
   Benchmark only models with "available": true (pass their target); list skipped models in the report.
2. For each model, call run_benchmark with profile "smoke" (unless told otherwise) at each of concurrency_levels in ascending order, one call at a time.
   - Stop that model's sweep early if a run fails, returns an error rate above 0, or TTFT p95 exceeds S; note why.
   - If run_benchmark returns "busy", call list_runs, wait for the other run to finish, then retry once.
3. Call get_summary for every run_id you produced. Use only runs with outcome "completed".
   Treat null as unavailable, never as zero.

Decision rule (per model): the highest output tokens/s among completed runs with TTFT p95 < L and error rate 0.
If none qualify, say so. If throughput is still rising at the highest tested concurrency, say saturation was not established.

Output ONLY the report in Markdown, no preamble:
# AIPerf sweep report: <UTC date>
## Summary
One line per model: best qualifying concurrency and its output tok/s, or why none qualified.
Then one line comparing models at their best qualifying points.
## Results
| Target | Model | Run ID | Concurrency | Requests | Error rate % | TTFT p95 (ms) | ITL p95 (ms) | Output tok/s | Decision |
One row per run, including failed runs (marked as excluded).
## Limitations
Single short runs per point; client-side metrics only; name each target and where it runs (from list_models).
Note any skipped models or early-stopped sweeps.
## Evidence
The evidence_path for each run.
