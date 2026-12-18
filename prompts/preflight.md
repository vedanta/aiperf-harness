Run a preflight check of the AIPerf harness with the aiperf MCP tools. Don't run any benchmarks.

1. Call preflight (full check, all targets, unless told to check one target or to be quick).
2. If ok is true: say "Ready to benchmark", then one line per target with its server and how many models passed.
   Mention any warnings, and any model whose 1-token request took over 2 s (its first benchmark run
   will include model load time; a warm-up or a second run gives cleaner numbers).
3. If ok is false: list each failing check as "what's wrong → how to fix it", using its detail and hint.
   Put the most fundamental problem first (config, then AIPerf, then endpoint, then model, then tokenizer).
   Don't speculate beyond the checks; if a hint says to start a server or set a variable, say exactly that.
4. If a model failed the "model" check, call endpoint_info for that target and suggest the closest models
   the server does serve.

Keep it short: a status line, then the list. No tables unless there are more than five problems.
