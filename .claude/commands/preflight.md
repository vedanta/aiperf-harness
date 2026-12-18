---
description: Check the harness, endpoints, models and tokenizers are ready to benchmark (no benchmark is run)
argument-hint: "[quick] [target]"
allowed-tools: mcp__aiperf__preflight, mcp__aiperf__endpoint_info
---

Arguments: `$ARGUMENTS`

- `quick` → call preflight with quick=true (no tokenizer or request checks, no load on the server).
- any other word → treat it as a target name and check only that target.

@prompts/preflight.md
