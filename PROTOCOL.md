# Protocol v1 · 22 December 2026

**Question.** On one 24 GiB Apple M4 MacBook Air, what is the change in combined generation rate when four independent Python requests share a forward pass instead of running in sequence? Can a higher aggregate rate coexist with slower individual answers?

## Fixed design

- Use the first 100 HumanEval IDs in ascending hexadecimal SHA-256 order of the UTF-8 string `python4-v1/` followed by the exact task ID. Partition into 25 consecutive groups of four. See [the complete manifest](data/plan.json). The input builder checks the archive digest and prepends a fixed instruction to the public prompt only. No canonical solutions or tests go to the model. The first 100 were checked for length before inference.
- Use one Qwen3-30B-A3B Q4_K_M model, four M4 CPU workers, greedy non-thinking chat, a cold application expert cache of 10,752 MiB with 85% protection, original routing, independent attention histories and no speculative positions. Leave OS file caching alone. Cap each output at 97 generated tokens, retaining early stops. Use the same order within each batch. Run each configuration once per batch in a fresh process. Odd batches run serial first and even batches run parallel first.
- **Serial** processes all four requests one at a time in one process, retaining its expert cache. **Four** runs all four independent requests together in one process with a semaphore-based ready queue. This compares two complete configurations. It does not isolate a causal effect of the semaphore, domain grouping or cache size. Earlier exploratory runs informed these choices and are excluded from this sample.
- One active model process. Stop a run at abnormal macOS memory pressure, 256 MiB swap growth or a 16,000,000,000-byte sampled resident or physical footprint limit. Do not delete slow batches or substitute prompts. Record failed attempts, including exact output discrepancies. Retry only an interrupted or failed execution under unchanged settings, disclosing failures. A pair needs two valid runs with identical token IDs and stop flags for the primary comparison. If a batch cannot be completed, disclose it and report partial coverage.

## Outcomes and analysis

Primary outcome is the ratio of pooled four-stream to pooled serial decode throughput on matched pairs. For each configuration divide total emitted tokens after each answer’s first token by summed decode seconds, including the final single-stream tail. Report the two absolute rates. Show a descriptive 95% paired percentile bootstrap interval for the ratio, resampling whole four-prompt batches with replacement 10,000 times using Python random.Random(20261222). No significance test or optional stopping.

Report median, minimum and maximum batch rates, number of batches above 25 combined tokens/s and number of paired wins. Also report summed prompt-inclusive time and the rate per active answer from its first to last token where defined. Include memory, logical expert reads, time to first token, CPU time, order effects and exact token/stop agreement. Engine time excludes process creation and model opening. No change in summary metric based on results.

Report how often the response reaches the token cap, and parse the first Python or unlabelled fenced block, otherwise the response, using Python ast.parse. Count successfully parsed modules containing the requested top-level function. This static diagnostic is not functional correctness. Do not execute generated code on the host. A test-based score, if performed in isolation, is exploratory and separate. No claim about general chat, unseen training data or performance on another device.

## Provenance

[HumanEval](https://github.com/openai/human-eval) by OpenAI, [Chen et al. (2021)](https://arxiv.org/abs/2107.03374). Revision and SHA-256 are in [tasks.py](tasks.py). [Qwen checkpoint](https://huggingface.co/Qwen/Qwen3-30B-A3B-GGUF/tree/e4d4bafdfb96a411a163846265362aceb0b9c63a), file Qwen3-30B-A3B-Q4_K_M.gguf, SHA-256 `0d003f6662faee786ed5da3e31b29c978de5ae5d275c8794c606a7f3c01aa8f5`. The host runs macOS 15.5 arm64. Measurements use a custom Rust/ggml engine whose source is outside this release.
