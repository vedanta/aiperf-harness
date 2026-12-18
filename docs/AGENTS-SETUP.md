# Connecting a coding agent

The harness is a standard **stdio MCP server**. Any coding agent that supports MCP can use its seven tools. Each agent just needs to be told how to start the server.

| Agent | Status |
|---|---|
| Claude Code | ✅ **tested**: the wizard sets it up |
| Codex CLI, Gemini CLI, Cursor, VS Code / GitHub Copilot, others | ⚠️ **not yet tested**: the configs below follow each agent's documented MCP format; check your agent's docs if one doesn't work |

Everything an agent needs:

| What | Value |
|---|---|
| Transport | stdio |
| Command | `/abs/path/aiperf-harness/bin/MCPShell` |
| Arguments | `mcp --log-level error --tools /abs/path/aiperf-harness/mcp/tools.yaml` |
| Environment | `HARNESS_ROOT=/abs/path/aiperf-harness` (plus `AIPERF_HARNESS_CONFIG` if your config isn't `./harness.yaml`) |
| Rules for the agent | [`AGENTS.md`](../AGENTS.md) (procedure, outcomes, metrics, report format) |
| Sweep instructions | [`prompts/sweep-all-models.md`](../prompts/sweep-all-models.md) |

Run `./quickstart.sh` first so `bin/MCPShell`, `.venv` and `harness.yaml` exist. Use **absolute paths** everywhere; agents often start servers from another working directory.

---

## Claude Code ✅ tested

The wizard writes `.mcp.json` in the repo:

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

- Run `claude` in the repo and approve the `aiperf` server the first time; check it with `/mcp`.
- Extras that only Claude Code gets: the `benchmarking` skill (`.claude/skills/`), the `/sweep` command (`.claude/commands/`), and `scripts/sweep.sh`, which runs a sweep headless:

```bash
claude -p "$(cat prompts/sweep-all-models.md)" --mcp-config .mcp.json --strict-mcp-config \
  --allowedTools "mcp__aiperf__list_models,mcp__aiperf__preflight,mcp__aiperf__endpoint_info,mcp__aiperf__model_card,mcp__aiperf__run_benchmark,mcp__aiperf__list_runs,mcp__aiperf__get_summary"
```

- To use it from any folder: `claude mcp add -s user aiperf -e HARNESS_ROOT=/abs/path/aiperf-harness -- /abs/path/aiperf-harness/bin/MCPShell mcp --log-level error --tools /abs/path/aiperf-harness/mcp/tools.yaml`

---

## Other agents ⚠️ not yet tested

### Codex CLI

`~/.codex/config.toml`:

```toml
[mcp_servers.aiperf]
command = "/abs/path/aiperf-harness/bin/MCPShell"
args = ["mcp", "--log-level", "error", "--tools", "/abs/path/aiperf-harness/mcp/tools.yaml"]
env = { HARNESS_ROOT = "/abs/path/aiperf-harness" }
```

Codex reads `AGENTS.md` in the repo automatically.

### Gemini CLI

`.gemini/settings.json` in the repo (or `~/.gemini/settings.json`):

```json
{
  "mcpServers": {
    "aiperf": {
      "command": "/abs/path/aiperf-harness/bin/MCPShell",
      "args": ["mcp", "--log-level", "error", "--tools", "/abs/path/aiperf-harness/mcp/tools.yaml"],
      "env": { "HARNESS_ROOT": "/abs/path/aiperf-harness" }
    }
  }
}
```

To have it read the rules, add `"context": { "fileName": ["AGENTS.md", "GEMINI.md"] }`, or ask it to read `AGENTS.md`.

### Cursor

`.cursor/mcp.json` in the repo. It takes the same `mcpServers` block as Gemini CLI above. Cursor reads `AGENTS.md`, or you can add the rules as a project rule.

### VS Code (GitHub Copilot agent mode)

`.vscode/mcp.json` in the repo. Note that the top-level key is `servers`:

```json
{
  "servers": {
    "aiperf": {
      "type": "stdio",
      "command": "/abs/path/aiperf-harness/bin/MCPShell",
      "args": ["mcp", "--log-level", "error", "--tools", "/abs/path/aiperf-harness/mcp/tools.yaml"],
      "env": { "HARNESS_ROOT": "/abs/path/aiperf-harness" }
    }
  }
}
```

### Any other MCP client

Give it the command, arguments and environment from the table at the top. Then start with:

> Read AGENTS.md, then follow prompts/sweep-all-models.md.

---

## Check that it works

In any agent, ask **"Run a preflight check"**. It should call `preflight` and report `ready to benchmark`. Then ask **"What models does the endpoint serve?"** (`endpoint_info`) and **"Show me the model cards"** (`model_card`). Then ask for one smoke run at concurrency 1 and check that a new folder appears in `benchmarks/`.

Without any agent, the same tools can be run directly:

```bash
HARNESS_ROOT="$PWD" bin/MCPShell exe --log-level error --tools mcp/tools.yaml list_models
```

## Safety notes for any agent

- Allow only the seven `aiperf` tools for unattended runs. Most agents have an allow-list or an approval mode.
- The server never gives the agent a shell, but your agent may have its own shell tool. For benchmarking sessions, consider turning that off or requiring approval for it.
- API keys are read from environment variables named in `harness.yaml`. Make sure the agent's MCP config passes them through (`env`), and add any name other than `OPENAI_API_KEY`, `NVIDIA_API_KEY` or `NGC_API_KEY` to the `env:` lists of `preflight`, `endpoint_info`, `model_card` and `run_benchmark` in `mcp/tools.yaml`.

Tested another agent? Please open an issue or PR with what worked, so the status table can be updated.
