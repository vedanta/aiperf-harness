Build model cards with the aiperf MCP tool model_card. Don't run any benchmarks.

1. Call model_card. Pass a model to get one card; leave it empty for a card for every model the
   endpoint serves. Pass save=true if the user wants files (Markdown in reports/model-cards/).
2. For each card, present:
   - a title line: model · parameters · quantization, then configured / served / loaded;
   - "Model": architecture, context length, layers and heads, vocabulary, capabilities, size, license;
   - "Hugging Face": repo link, license, task, base model, downloads. Say it describes the tokenizer
     repo (usually the original model), not necessarily the exact build served;
   - "Benchmarks": the points table (profile, concurrency, runs, median TTFT p95 with range, ITL p95,
     tok/s, pass), then the best qualifying setting per profile with its evidence run. If none passes,
     say so. If a point has fewer than 3 runs, say it's not a firm result. Mention excluded runs.
   Leave out rows the server didn't report; never guess a value.
3. With several cards, end with a comparison table: Model | Params | Quant | Context | Best setting | tok/s | TTFT p95.
4. Notes worth calling out: a profile that exceeds the context, a model that isn't configured
   (offer to add it to harness.yaml with a tokenizer, but ask first), a model configured but not served,
   licenses that differ between the server and Hugging Face.
5. If files were saved, list their paths.
