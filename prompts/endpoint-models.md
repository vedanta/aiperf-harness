Show what the model servers offer, using the aiperf MCP tool endpoint_info. Don't run any benchmarks.

1. Call endpoint_info (all targets, unless told to look at one).
2. Per target, start with one line: name, URL, server and version, and its summary.
   If it isn't reachable, say so with the error and stop for that target.
3. Then a table of its models: Model | Configured | Params | Quant | Size | Context | Loaded.
   Put configured models first. Leave a cell as "-" when the server doesn't report it.
4. Below the table:
   - models in harness.yaml that the server doesn't serve (configured_not_served), with the fix
     (for Ollama: `ollama pull <model>`);
   - served models that aren't configured yet. If the user wants to benchmark one, offer to add it to
     harness.yaml with a suitable Hugging Face tokenizer (ask first; don't edit without agreement).
5. Note anything that affects benchmarks: small context lengths compared with the profiles' isl + osl,
   and models that aren't loaded in memory (their first request will be slow).
