---
description: Build model cards (server facts, Hugging Face metadata, benchmark history) for one model or every served model
argument-hint: "[model] [target] [save]"
allowed-tools: mcp__aiperf__model_card
---

Arguments: `$ARGUMENTS`

- A model name → one card for that model. No model → a card for every model the endpoint serves.
- A word that is a target name → only that target.
- `save` → call model_card with save=true (writes Markdown to reports/model-cards/).
- `offline` → hub=false (no Hugging Face lookup).

@prompts/model-cards.md
