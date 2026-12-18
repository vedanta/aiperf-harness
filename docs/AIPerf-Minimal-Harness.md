# Minimal AIPerf harness
## Approach and architecture

**Goal** • Let an engineer ask an agent to benchmark one approved inference endpoint, compare runs and produce a Markdown report that another engineer can verify from the saved files.

**Design decision** • Start with one benchmark host, one active run and three MCP tools. AIPerf generates the load and measures performance. MCPShell exposes fixed commands. The agent follows a versioned procedure and writes the report in its own workspace.

## 1. Architecture

```mermaid
flowchart TB
    subgraph Client["Agent workspace"]
        S["SKILL.md and report template"] --> A["Agent with MCP client"]
        A --> R["report.md"]
    end
    subgraph Host["Benchmark host • one container"]
        M["MCPShell"] -->|Run approved profile| P["AIPerf CLI"]
        Y["Tool definitions and workload profiles"] --> M
        P -->|Write per run| D[("Mounted artifact directory")]
        M -->|Read by run ID| J["jq"]
        D -->|Summary JSON| J
        J -->|Selected metrics| M
    end
    A -->|MCP tool call over stdio| M
    M -->|Run ID and results| A
    P -->|Streaming inference requests| N["Existing NIM or vLLM endpoint"]
```

For the first deployment, the agent host launches the container locally over stdio. Only the inference endpoint needs to be remote. Mount a persistent directory at `/benchmarks` so results survive container replacement. The model receives selected metrics through MCP. It needs no direct mount or separate filesystem server.

## 2. Minimal tool contract

These are proposed tool names to register in MCPShell. Each invokes a fixed command or short shell script.

| Tool | Input | Behavior and result |
|---|---|---|
| `run_benchmark` | Approved profile and concurrency | Create a unique directory, execute one bounded AIPerf run and return its ID and outcome after exit. |
| `list_runs` | Optional result limit | List recent run IDs, profiles and outcomes from the mounted directory. |
| `get_summary` | Run ID | Validate the saved summary and return selected metrics, units, request counts and evidence path through jq. |

Keep the endpoint, model, tokenizer, credentials and workload settings under operator control. Accept only declared profiles and concurrency values. Restrict reads to server-generated run IDs within the mounted directory. Keep arbitrary shell text, URLs and filesystem paths out of tool inputs.

### Small amount of custom logic

Use a short launch script to acquire a single-run lock, allocate the run ID, enforce a runtime limit and record the exit status. Publish a completion marker only after a successful exit and a valid summary. A failed process, missing result or interrupted connection must never appear as a passing benchmark. Treat an unresolved run as incomplete and check the process before retrying.

Start synchronously. Verify that a short run fits inside the MCP client's timeout. If longer tests exceed it, add a supervised background process and a `get_run_status` tool. Verify job survival across client disconnects before relying on that mode. The first version needs no Kubernetes operator, database or queue.

## 3. Working procedure

1. **Establish the baseline.** Pin the AIPerf and MCPShell versions. Run a short streaming profile directly against a test endpoint. Verify the actual JSON fields, units and artifact paths before writing the jq filter.
2. **Repeat through MCP.** Register the three tools. Run the same profile and compare the returned metrics with the corresponding files from that run.
3. **Vary one parameter.** For example, run concurrency 1, 4, 8 and 16 sequentially. Keep model revision, endpoint, input and output lengths, request count, streaming and warmup policy fixed. Stop on errors or the agreed load limit.
4. **Generate the report.** Retrieve each summary, apply the agreed thresholds and cite each run ID. Recheck the best candidate and its nearest neighbor before making a capacity recommendation.

### Example engineering question

> Which tested concurrency delivers the highest output tokens per second while keeping p95 time to first token below 500 ms with zero failed requests?

The threshold and concurrency values are examples. Select the highest-throughput qualifying row. If none qualify, say so. If throughput is still rising at the last point, report that saturation was not established. A short smoke test validates the workflow only.

## 4. Evidence and reporting

| File under `/benchmarks/<run-id>/` | Owner | Purpose |
|---|---|---|
| `run.json` | Launch script | Profile revision, tool version, target alias, timestamps, exit status and outcome. Omit secrets. |
| `profile_export_aiperf.json` | AIPerf | Primary evidence for aggregate latency, throughput and request counts. |
| `profile_export_aiperf.csv` | AIPerf | Optional spreadsheet analysis. |
| `profile_export.jsonl` | AIPerf, records export | Investigate individual requests locally when needed. |

Keep raw prompts and responses disabled by default. Use jq to extract only the required fields. Preserve missing values as unavailable. Never interpret a missing latency measurement as zero. Verify how the pinned release represents zero errors.

The report should open with the best observed configuration and its limits, followed by one row per run.

| Run ID | Concurrency | Requests | Errors | TTFT p95 (ms) | ITL p95 (ms) | Output tokens/s | Decision |
|---|---:|---:|---:|---:|---:|---:|---|
| _Run reference_ | | | | | | | |

TTFT measures time to first token. ITL measures inter-token latency. These client-side measurements alone cannot establish a GPU bottleneck. Add time-aligned DCGM metrics through Prometheus only when the investigation requires GPU evidence.

## 5. Repository and acceptance checks

| Path | Responsibility |
|---|---|
| `Dockerfile` | Pin MCPShell, AIPerf, jq and shell utilities. |
| `mcp/tools.yaml` | Define the three tools and validation constraints. |
| `profiles/baseline.yaml` | Fix the benchmark workload and streaming settings. |
| `scripts/run.sh` and `filters/summary.jq` | Track execution and extract metrics. |
| `skills/benchmarking/SKILL.md` | Define the experiment procedure, stop conditions and comparison rules. |
| `templates/report.md` | Standardize the decision, evidence table and limitations. |

The MVP is complete when an engineer can verify all five checks.

- [ ] Two runs produce distinct directories that survive container replacement.
- [ ] The MCP summary matches the source JSON for each reported metric and unit.
- [ ] Invalid concurrency, unknown profiles and path traversal are rejected before execution.
- [ ] A failed or interrupted run is excluded from recommendations.
- [ ] The agent can regenerate the report from saved runs without sending new inference traffic.

## References

- [NVIDIA AIPerf CLI and workload profiles](https://github.com/ai-dynamo/aiperf)
- [AIPerf profile export formats](https://github.com/ai-dynamo/aiperf/blob/main/docs/tutorials/working-with-profile-exports.md)
- [MCPShell tool definitions and constraints](https://github.com/inercia/mcpshell)
