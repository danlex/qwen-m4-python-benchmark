# Four Python requests on an Apple M4 CPU

An empirical study of serial and concurrent decoding with a single local Qwen3-30B-A3B model. We compare total throughput, time per answer, and batch completion time. The experiment uses prompts from [HumanEval](https://github.com/openai/human-eval). It is a systems measurement, not an official HumanEval score.

The first commit freezes the [protocol](PROTOCOL.md), [batch order](data/plan.json) and [input builder](tasks.py) before inference. Measurements, analysis and a working paper will follow. The original code and documentation here are MIT licensed. No model weights, third-party dataset, or private inference engine are distributed.
