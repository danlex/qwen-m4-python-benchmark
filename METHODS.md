# Reproduction guide and data dictionary

## What the public release supports

The primary result can be recomputed offline from the committed CSVs using only Python's standard library. The numerical analysis does not import the inference engine. The initial protocol commit is [ebf1f4d](https://github.com/danlex/qwen-m4-python-benchmark/commit/ebf1f4dbf39a0c68e31573f6f3eceef8387ee70b). It fixes the selection rule, treatment order, metric, exclusions and bootstrap. These choices were recorded after earlier exploratory experiments on other inputs.

```sh
python3 analyze.py --check
python3 -m unittest -v
```

Reconstructing inputs is also public. This command downloads the pinned archive, verifies its digest and recomputes all task identifiers and prompt digests. Optionally pass a local path to tasks.py.

```sh
python3 tasks.py | diff -u data/plan.json -
```

**Limit on replication.** The private engine is not in this repository. Independent labs can audit the arithmetic and reuse the public design, but cannot repeat this exact runtime from this repository alone. The export excludes raw prompts, generated source, local paths and model weights. Token and text digests support paired consistency checks. They do not authenticate the original timings.

## Hardware and software

- Apple M4 MacBook Air, 24 GiB unified memory, 4 performance cores and 6 efficiency cores, macOS 15.5 arm64. Four model compute workers for both prompt processing and generation. System dispatch threads can service read requests. No GPU or neural engine, process affinity, background workload controls or direct energy measurement.
- [Qwen3-30B-A3B](https://huggingface.co/Qwen/Qwen3-30B-A3B), official [Q4_K_M GGUF](https://huggingface.co/Qwen/Qwen3-30B-A3B-GGUF/tree/e4d4bafdfb96a411a163846265362aceb0b9c63a), 18,556,685,824 bytes. Model SHA-256 in [PROTOCOL.md](PROTOCOL.md). Greedy decoding, no speculative positions, original 8 of 128 experts per layer. One application cache per fresh process retains weights across all four requests. Both modes use a nominal 10,752 MiB cache, with 85 percent protection for repeat hits. Application budget includes the model worker and launcher, separate from the OS file cache.
- Custom Rust engine with native CPU kernels built against a modified [ggml from llama.cpp](https://github.com/ggml-org/llama.cpp/tree/d2413cefa0463c8ca4750225398f711067d46bd1/ggml). Separate key/value histories, one reader. In the parallel schedule workers take available expert operations and can park on a semaphore. In the serial schedule one request runs to completion before the next starts. CPU measurements come from engine counters, not a simulator. No drafts, learned predictions or expert rerouting.
- Python 3.14.7 orchestrates the trial. A user turn contains the fixed English instruction in tasks.py followed verbatim by the upstream task prompt. It contains neither tests nor a canonical solution. The chat template uses a closed empty thinking block. Each prompt plus generated history fits 512 positions. Outputs can end before the cap.

### Binary fingerprints

| Artifact | SHA-256 |
| --- | --- |
| Rust engine | `f4d83079c9cc5e6158a30965151e8383cc9bce8937c2d04f7d86d94bf329ed7c` |
| ggml CPU | `6fec9a6fb3f9b32ea7bf8f86908c3db88eceb11de4ee7e8af823c1087e9950d6` |
| ggml base | `f1ec057f204f7e7987634b0dba8c5465a83cccdc6fcbd6bbe2ecb77b82fe5c75` |

## Interface for repeating a run

The public driver expects an external checkout with a compatible `research/shared_experts.py` adapter, the pinned weights, and the memory guards described in the protocol. It sends four prompts as separate arguments. The first stdout line must identify a local JSON report containing the two modes, settings, guard counters and per-token accounting read by extract.py. See collect.command for the exact CLI. The adapter runs both subprocesses sequentially. Inference failures produce a local failure record. Stop between pairs by creating a file named STOP in the private working directory.

```sh
python3 collect.py --engine-root "$ENGINE" --work "$WORK" --archive "$ARCHIVE"
python3 extract.py "$WORK" --archive "$ARCHIVE"
# Optional additional check described in TESTING.md
python3 isolated_tests.py "$WORK" --archive "$ARCHIVE" --wasm "$WASM"
python3 analyze.py
```

Use a fresh working directory and copy the project before replacing the published CSVs. Remove stale quality.csv and quality_10x.csv files if skipping the optional checks. The input archive is [OpenAI HumanEval](https://github.com/openai/human-eval/blob/b9453e8f1865df0a0057a1383767caa400acfbcf/data/HumanEval.jsonl.gz). The engine and the upstream artifacts retain their own licenses.

## Files and units

**data/plan.json** contains the batch ID, execution order, task IDs and prompt SHA-256 values. The hash uses UTF-8 bytes before applying the chat template. **data/failures.json** records technical failures, separately from output disagreement.

**data/runs.csv** has one record per batch and mode. Mode names are serial and four. Position is 1 or 2 within a comparison. Matched equals 1 when all four token sequences and stop flags agree.

- tokens counts visible generated tokens after the first token of each answer. decode_s is summed generation time in seconds, including steps that emit a stop and all single-stream tails. Group throughput is tokens divided by decode_s. The pooled rate uses sums of numerators and denominators.
- wall_s spans all four requests including prompt processing. It excludes process startup, model opening and tokenization. process_s includes launcher-observed model process lifetime. cpu_s sums process CPU time across threads during decoding. It can exceed elapsed time.
- logical_read_bytes counts decode-time bytes requested from the expert reader. The operating system may supply cached data. read_join_s and queue_idle_s describe time waiting for reads and a worker's queue idle counter. The schedulers differ, so neither field alone measures physical storage latency.
- passes counts decode steps, including steps that emit stops. joint_passes, full_passes and joint_tokens track steps with at least two active streams, steps with all four streams and tokens emitted during joint steps. joint_selections counts 8 expert choices per active stream per layer on joint steps. duplicate_selections counts choices beyond the first request for each expert in each joint layer. Serial runs have no joint steps.
- actual_cache_bytes reflects allocation rounding. Peak resident size and physical footprint are in bytes, sampled with the launcher at roughly 25 ms intervals. samples counts observations. swap_growth_bytes tracks system swap growth from the start of each pair. The monitor cannot exclude brief peaks between samples.

**data/answers.csv** contains the task ID, batch, mode and lane, counts including the first token, stop flag, exact-match flag and parsing diagnostic. first_s and last_s start at the start of that request's generation group. For serial mode this excludes queue time behind earlier requests. For four streams it includes the joint prompt pass. Compare lane 1 for the first visible response to the group. Active rate is (tokens - 1) / (last_s - first_s) for answers with at least two tokens. These rates are not additive. Token digests use a compact JSON array of integer IDs. Text digests cover the UTF-8 model response. Stop flags are stored separately.

**data/quality.csv** contains a separate isolated test outcome per task. See [TESTING.md](TESTING.md). **data/summary.json** is generated by [analyze.py](analyze.py). Percentile bounds use linear interpolation on the sorted bootstrap draws. Their interpretation is conditional on this one device, workload and schedule.

**data/occupancy.csv** is an additional exploratory export. It aggregates each parallel trace by the number of active requests at the start of each decode step. A step producing only a stop flag still contributes elapsed time. The analyzer reconciles the four bins with the original run's time, steps and emitted tokens. Requests are never replaced within a group. The resulting bins describe different phases of the same workload.

## Rebuilding the manuscript

Run `python3 paper/build.py` to recreate the Markdown and the SVG plot from the committed results. With ReportLab 4.5.1 installed, add `--pdf` to generate the print version. The editable prose lives in `paper/manuscript.md.in`. The prose interprets this release specifically. Review it before applying it to other measurements.
