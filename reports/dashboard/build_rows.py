# Builds aiperf_runs.json from every harness run on 2026-12-18 (smoke profile, same workload).
# Excludes benchmarks/manual-smoke: run by hand before the max_tokens fix, so outputs were ~4.6x too long.
import json, pathlib, sys
import subprocess
_ROOT = pathlib.Path(__file__).resolve().parents[2]
BENCH = pathlib.Path(subprocess.check_output([str(_ROOT / ".venv/bin/python"), "-I", str(_ROOT / "scripts/cfg.py"), "path", "data_dir"], text=True).strip())
GROUPS = [  # (first run-id timestamp, last, id, label)
    ("20261218T160000Z", "20261218T161100Z", "harness-tests", "Harness tests"),
    ("20261218T161116Z", "20261218T162000Z", "sweep-1", "Sweep 1 (16:11 UTC)"),
    ("20261218T162723Z", "20261218T163500Z", "sweep-2", "Sweep 2 (16:27 UTC)"),
]
rows = []
for d in sorted(BENCH.iterdir()):
    if not (d / "run.json").is_file(): continue
    grp = next((g for g in GROUPS if g[0] <= d.name[:16] <= g[1]), None)
    if not grp: continue
    run = json.loads((d / "run.json").read_text())
    s = json.loads((d / "profile_export_aiperf.json").read_text())
    g = lambda k, f="avg": (s.get(k) or {}).get(f)  # missing -> null, never 0
    rows.append({
        "run_id": run["run_id"], "group": grp[2], "group_label": grp[3],
        "model": run["model"], "profile": run["profile"], "concurrency": run["concurrency"], "outcome": run["outcome"],
        "requests": g("completed_request_count"), "error_rate_pct": g("request_error_rate"),
        "ttft_p50_ms": g("time_to_first_token", "p50"), "ttft_p95_ms": g("time_to_first_token", "p95"),
        "itl_p95_ms": g("inter_token_latency", "p95"), "request_latency_p95_ms": g("request_latency", "p95"),
        "output_tokens_per_sec": g("output_token_throughput"), "output_len_avg": g("output_sequence_length"),
        "tps_per_request": g("output_token_throughput_per_user"),
        "request_latency_p50_ms": g("request_latency", "p50"),
        "benchmark_duration_sec": g("benchmark_duration"),
        "started": run["started"],
    })
out = {"rows": rows, "meta": [
    {"label": "build_rows.py", "value": pathlib.Path(__file__).read_text(), "type": "code", "lang": "python"},
    {"label": "Input", "value": "benchmarks/<run-id>/run.json and profile_export_aiperf.json (AIPerf 0.15.0)"},
    {"label": "Endpoint", "value": "Local Ollama 0.12.9 on Apple Silicon Mac (16 GB); smoke profile: 20 requests + 2 warmup, ISL 128, OSL 64 (max_tokens), streaming"}]}
json.dump(out, open(sys.argv[1], "w"), indent=1)
print(len(rows), "rows")
