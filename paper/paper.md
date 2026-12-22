# Four Python requests on one Apple M4

**Throughput and latency in CPU-only Qwen3 inference**

danlex   /   Independent research   /   22 December 2026   /   Working paper 1

## Abstract

A developer with four pending programming requests can process them in sequence or generate four answers together. We measured both choices on a 24 GiB Apple M4 MacBook Air running a quantized Qwen3-30B-A3B model. We fixed 100 HumanEval prompts in 25 groups before collecting timings. The concurrent configuration produced **28.12 tokens/s combined**, compared with **22.18 tokens/s** in sequence. The paired throughput ratio was 1.268 (95% bootstrap interval 1.231 to 1.305). Concurrent generation finished 25 of 25 matched groups sooner. Its median active rate per answer was 8.41 tokens/s, versus 23.17 in sequence. We observed 100 exact matches in 100 token-sequence and stop-flag comparisons. This is a measurement of one machine, two complete runtime configurations and one fixed distribution of short coding requests.

## 1. Which clock matters?

Suppose four requests arrive at once. The person waiting for the first visible token, the person reading one answer as it appears, and the service waiting for all four solutions care about different clocks. A higher total generation rate can accompany a slower stream. We measure each clock separately.

| Outcome | Serial | Four together |
|---|---:|---:|
| Confirmed decode tokens per second | 22.18 | 28.12 |
| Active tokens per second, median answer | 23.17 | 8.41 |
| First visible token of the batch, median seconds | 5.01 | 11.28 |
| All four answers complete, median seconds | 25.40 | 20.11 |

*Table 1. The first row pools decode tokens and seconds. Answer medians give each stream equal weight. The last two rows include prompt processing and exclude process startup.*

Over the measured workload, the serial engine took 10.65 minutes to process prompts and generate answers. The concurrent engine took 8.31 minutes. These sums omit setup between independent runs. The experiment addresses an existing queue of four requests. It does not measure the extra time a service might spend waiting for enough requests to form a batch.

<!-- page -->

## 2. Experimental design

### Inputs fixed before the run

We adapted the Python tasks from HumanEval [1] to a chat interface. We sorted all 164 task identifiers by the SHA-256 digest of a fixed prefix and the identifier, selected the first 100 and kept consecutive groups of four. The [public protocol](https://github.com/danlex/qwen-m4-python-benchmark/commit/ebf1f4dbf39a0c68e31573f6f3eceef8387ee70b) records the prompts by digest, their order, the metrics, eligibility checks and analysis seed. We checked lengths in advance. No task was chosen based on its timing. Earlier pilot runs on different prompts informed the configuration but do not enter these results.

Each user message requested a complete Python function and needed imports, without explanation, followed by the original prompt. Solutions and tests were withheld. We used greedy generation with thinking disabled, no speculative positions and a limit of 97 generated tokens per answer. Early stops remained in the sample. This chat adaptation differs from completing a function body in the original benchmark.

### Model and host

The official Q4_K_M GGUF checkpoint [2, 3] occupied 18.56 GB. Qwen3-30B-A3B has 48 layers and selects eight of 128 experts per layer [3]. A custom Rust engine with native CPU kernels built on ggml used four compute workers on macOS 15.5. We used no GPU. Each model process had one nominal 10.5 GiB expert cache, with 85% protection for repeat hits. The router was unchanged. Each request retained its own key and value history.

### Paired schedules

**Serial.** A fresh process served four requests in order. It finished each answer before starting the next and retained the expert cache across requests.

**Four together.** A separate process consumed the same prompts in the same order. It batched their prompt passes and then generated one token per active request per step. Workers claimed ready expert operations and could wait on semaphores. A finished request left the group without moving the others. We timed the remaining work down to the last answer.

We used one model process at a time. Serial ran first in odd groups and second in even groups. Application caches started empty. We left the operating system file cache intact. A sampled guard enforced normal memory pressure, less than 256 MiB of swap growth per comparison and a 16 GB application memory ceiling.

<!-- page -->

## 3. Throughput across batches

We counted visible tokens after the first token of each response. For each configuration, we divided their total by total decode seconds, including the final step when an answer stopped. This weights batches by elapsed time. The primary ratio divides the four-stream rate by the serial rate. We required paired outputs to agree on every token ID and stop flag. All 25 pairs qualified. No execution failed or required a retry.

![Paired throughput measured for each of the 25 groups](paired.svg)

*Figure 1. Each pair of points represents the same four tasks. The dashed line marks 25 combined tokens/s. Batch order follows the frozen task list.*

| Combined tokens/s | Minimum | Median | Maximum | Above 25 |
|---|---:|---:|---:|---:|
| Serial | 16.23 | 22.03 | 25.23 | 1/25 |
| Four together | 23.68 | 28.11 | 33.08 | 22/25 |

*Table 2. Per-batch summaries. A batch that clears the threshold can still contain four individually slower answers.*

### Variation and order

The four-stream configuration had the higher decode rate in 25 of 25 pairs. Its pooled gain was 26.8%. The ratio was 1.268 when serial ran first (13 pairs) and 1.267 when four ran first (12 pairs). These subsets have different tasks. They describe order sensitivity without identifying a causal effect of order.

We drew 10,000 bootstrap samples of the matched batches with replacement, keeping both schedules and all four answers together. The 2.5th and 97.5th percentiles of the recomputed ratios give the interval in the abstract. It describes variation across these batches, not repeatability across devices, operating temperatures or days.

<!-- page -->

## 4. Latency, work and output checks

### Time to read and time to finish

Active speed divides the tokens after the first by the interval between the first and last visible tokens of that answer. Its median changed from 23.17 to 8.41 tokens/s. The four-stream rate exceeded 25 tokens/s for 0 of 100 individual answers with a measurable interval. Summing active rates would mix different time windows as short answers finish.

For the first response to an arriving group we compare the first lane in both modes. Across all requests, median time to first token after service began was 3.52 seconds in serial mode and 11.28 seconds in four-stream mode. The serial clock resets at each request and excludes the wait behind earlier requests. The parallel clock includes all four prompts. Full batch time includes prompt processing for both schedules.

| Work across 25 paired batches | Serial | Four together |
|---|---:|---:|
| Visible tokens after first tokens | 5,626 | 5,626 |
| Decode seconds | 253.64 | 200.07 |
| Prompt-inclusive elapsed seconds | 639.09 | 498.40 |
| Decode CPU seconds, summed over threads | 974.01 | 686.97 |
| Logical expert reads during decode, GB | 174.82 | 172.42 |
| Peak sampled resident memory, GB | 12.34 | 12.52 |

*Table 3. CPU seconds can exceed elapsed time. Logical read volume includes requests served from the operating system cache. Peak sampled swap growth was 0.0 MiB.*

### Interpreting the counters

Concurrent decoding used 29.5% fewer CPU seconds across threads. This difference covers the generation loop, including the time spent finishing the longest answer. The CPU counter does not measure electrical power. The application guard sampled the model worker and launcher, excluding the operating system file cache.

On steps with at least two active streams, 551,050 of 2,008,704 expert selections (27.4%) repeated a selection in the same layer and step. Workers can retrieve the same expert weights for multiple requests, but each request still needs its own arithmetic. This counter measures an opportunity for sharing, not the number of seconds it saved.

<!-- page -->

## 5. Live streams and code checks

### How often were all four requests active?

Groups started with four requests. Once a response finished, its slot stayed empty until the entire group finished. All four streams remained active for 39.4% of decode steps and 56.3% of decode time. Only one stream remained for 23.1% of steps and 10.5% of time.

| Live streams | Steps | Tokens | Time share | Tokens/s |
|---|---:|---:|---:|---:|
| Four | 824 | 3,271 | 56.3% | 29.03 |
| Three | 365 | 1,069 | 18.5% | 28.86 |
| Two | 420 | 817 | 14.7% | 27.83 |
| One | 483 | 469 | 10.5% | 22.34 |

*Table 4. Exploratory analysis of the parallel trace. Each step belongs to the number of active requests at its start. The last column divides emitted tokens by seconds within that row.*

These are different stages of the same batches. A step with two streams generally occurs later, after shorter answers have finished and the cache has changed. A controlled comparison of two versus four streams would require assigning the same requests to each schedule.

### Did the programs work?

12 of 100 serial responses reached the cap. The Python parser found the requested top-level function in 96. Token agreement measures fidelity to the serial baseline. Both configurations can reproduce an incorrect program.

In an additional exploratory check, **77 of 100 generated responses** passed the supplied HumanEval tests. Among generated responses, 15 failed an assertion, 4 produced a syntax error and 4 raised runtime errors. None of the 12 capped answers passed. Harder tasks may also require longer answers, so this association cannot establish how many failures a larger cap would prevent.

Canonical solutions passed 99 of 100 in the first check. HumanEval/75 hit a runtime limit or trap. We repeated every test with ten times the instruction allowance. All 100 canonical solutions then passed, with no change to any generated outcome.

For each allowance, we tested the serial answer once. We used the first Python or unlabelled fenced block, otherwise the whole response. We made no repairs. Each candidate and reference ran in a separate CPython 3.12 WebAssembly instance with bounded memory and instruction fuel [7]. This check was designed after timing began. The chat adaptation, execution environment and length limit preclude comparison with standard HumanEval scores.

<!-- page -->

## 6. Interpretation and limits

### When to batch

For a queue of four requests, the parallel configuration reduced total prompt-inclusive time by 22.0%. Time outside the measured decode loop, including prompt processing, totaled 298.32 seconds in parallel and 385.46 in sequence. The first visible token of a group arrived after a median of 11.28 seconds, compared with 5.01 in sequence. An interactive editor should weigh time to first suggestion and reading speed against the time saved completing a queue.

### Relationship to prior work

MoE-Infinity uses activation history to manage caching and prefetching for local inference [4]. Fiddler studies how to divide expert work between CPU and GPU [5]. SERE changes expert assignments to reduce redundancy during batched inference [6]. We keep the original expert choices and measure two CPU-only schedules on paired programming prompts. These different systems and workloads provide context rather than comparable speed rankings.

### What the data cannot establish

The treatment changes batching, prompt processing and the worker queue together. We cannot assign the gain to one component. Both arms use Python requests, so the data cannot establish that grouping by programming language caused the gain. A direct test would hold the request pool fixed and change only how the same requests are grouped.

One run per mode and group leaves thermal drift, file caching and background load as possible influences. The 97-token limit favors short implementations. HumanEval is public and prior training exposure is unknown. We measured one laptop and one checkpoint. Exact reruns require a private engine. The [data and analysis](https://github.com/danlex/qwen-m4-python-benchmark) allow independent verification of the published arithmetic.

### References

[1] M. Chen et al. [Evaluating Large Language Models Trained on Code](https://arxiv.org/abs/2107.03374). 2021. [HumanEval archive](https://github.com/openai/human-eval/tree/b9453e8f1865df0a0057a1383767caa400acfbcf).

[2] A. Yang et al. [Qwen3 Technical Report](https://arxiv.org/abs/2505.09388). 2025.

[3] Qwen Team. [Model configuration](https://huggingface.co/Qwen/Qwen3-30B-A3B) and [GGUF checkpoint](https://huggingface.co/Qwen/Qwen3-30B-A3B-GGUF/tree/e4d4bafdfb96a411a163846265362aceb0b9c63a). 2025.

[4] L. Xue et al. [MoE-Infinity](https://arxiv.org/abs/2401.14361). 2024, revised 2025.

[5] K. Kamahori et al. [Fiddler](https://arxiv.org/abs/2402.07033). 2024, revised 2025.

[6] J. Wu et al. [SERE](https://arxiv.org/abs/2602.07616). 2026.

[7] VMware Labs. [CPython for WASI](https://github.com/vmware-archive/webassembly-language-runtimes/releases/tag/python%2F3.12.0%2B20231211-040d5a6). 2023. Bytecode Alliance. [Wasmtime Python API](https://github.com/bytecodealliance/wasmtime-py).

*Working draft, not peer reviewed. AI assistance was used for experiment orchestration, analysis code, figures and drafting. This independent project has no institutional affiliation.*
