# Sample prompts

Things to ask your coding agent once the `aiperf` MCP server is connected. They work in any MCP-capable agent; Claude Code also has `/sweep`. Swap in your own model names, profiles and concurrency levels. `list_models` shows what's allowed.

The agent can only run what `harness.yaml` defines. If you ask for a model, profile or concurrency level that isn't configured, the tool rejects it, and a good agent will say so and offer to add it.

---

## Get oriented

- `/preflight` *(Claude Code)*, or: Run a preflight check and tell me what to fix before benchmarking.
- `/models` *(Claude Code)*, or: What models does the endpoint serve? Show size, context length, and which ones are configured.
- Which models on the server aren't in harness.yaml yet? Suggest tokenizers for them.
- `/model-card` *(Claude Code)*, or: Build model cards for every model the endpoint serves and compare them.
- Show me the model card for llama3:latest. What's its best setting, and how solid is that result?
- Build model cards for all models and save them as Markdown.
- What models can I benchmark, and are they all being served right now?
- What profiles and concurrency levels are allowed, and what's the pass rule?
- Show me my last 10 benchmark runs.
- Has anything failed recently? Show the failed runs and why.

## One quick benchmark

- Smoke test qwen2.5:0.5b at concurrency 1 and summarise the result.
- Run llama3:latest with the smoke profile at concurrency 2. Is the output length close to what the profile asks for?
- Benchmark the default target's first model at the lowest concurrency level and tell me whether it passes the pass rule.

## Sweeps

- `/sweep` *(Claude Code)*, or: Benchmark every available model at every allowed concurrency level with the smoke profile, then write a report with summary, results, limitations and evidence.
- `/sweep baseline qwen2.5:0.5b`, or: Sweep only qwen2.5:0.5b with the baseline profile.
- Sweep llama3:latest from concurrency 1 upwards and stop as soon as p95 time to first token goes over the stop limit.
- `/sweep background` *(Claude Code)*: start a sweep I can come back to later.

## Compare

- Compare qwen2.5:0.5b and llama3:latest at concurrency 1: TTFT p95, ITL, output tok/s and errors, in one table.
- How does qwen2.5:0.5b scale from concurrency 1 to 8? Show throughput and TTFT p95 at each level and say where it saturates.
- Which model gives the highest throughput while keeping p95 time to first token under 500 ms?
- Compare today's runs with the ones from the previous sweep for the same model and profile. Did anything get faster or slower?

## Make it trustworthy

- Repeat qwen2.5:0.5b at concurrency 1 and 2 three times each with the baseline profile. Report the median and range for TTFT p95 and tok/s.
- How much do my repeated runs vary? Is the difference between concurrency 2 and 4 bigger than that noise?
- Check the last sweep report against the evidence: pick three numbers and confirm them with get_summary.
- Which of my runs should be excluded from a recommendation, and why?

## Decide

- I need p95 time to first token under 300 ms for a chat app. Which model and concurrency should I use, based on completed runs?
- If I expect about 4 simultaneous users, which model should I serve? Show the runs that support the answer.
- Is llama3:latest usable on this machine at all, or should I stick with the smaller model? Be honest about what the data does and doesn't show.
- Write a one-paragraph recommendation for my team, with the run IDs it's based on.

## Look at the evidence

- Give me the evidence paths for every run in the last sweep.
- Show the full summary for run 20261218T175244Z-qwen2.5-0.5b-smoke-c1-eda3.
- Explain what TTFT, ITL and output tokens/sec mean for this run, in plain language.
- Why does throughput barely rise with concurrency while TTFT gets much worse? What does that say about the server?

## Change the setup *(the agent edits `harness.yaml`, with your approval)*

- Add mistral:7b to the local Ollama target with a suitable tokenizer, then check it's served.
- Add a target called prod-vllm at https://vllm.internal:8000 that reads its key from VLLM_API_KEY, with the model meta-llama/Llama-3.1-8B-Instruct.
- Add a long-context profile: 4,096 input tokens, 256 output tokens, 30 requests.
- Tighten the pass rule to 300 ms TTFT p95 and add concurrency 16.

## When something goes wrong

- Run a full preflight check on prod-vllm and explain each failure.
- Is my API key reaching the endpoint? Check with preflight.
- run_benchmark said "rejected". What's wrong and how do I fix it?
- The last run failed. Read its console log and tell me why.
- My model shows "available: false". What should I check?
- Output tokens per response are much higher than the profile's osl. Is the server ignoring the limit, and what should I change?
