# Four Python requests on one Apple M4

**[Working paper (PDF)](paper/qwen-m4-python.pdf)** · [Read online](paper/paper.md) · [Frozen protocol](PROTOCOL.md) · [Data](data/) · [Methods](METHODS.md)

We measured 100 fixed Python tasks with one Qwen3-30B-A3B Q4_K_M model, four CPU workers and a shared 10.5 GiB expert cache on a 24 GiB MacBook Air. We ran each of 25 groups of four tasks in both modes. The four-stream configuration delivered **28.12 combined tokens/s** against **22.18** in sequence. That is a **26.8% throughput gain** with a paired bootstrap ratio interval of 1.231 to 1.305 (95%).

| Metric | Serial | Four together |
|---|---:|---:|
| Pooled decode tokens/s | 22.18 | **28.12** |
| Median active tokens/s per answer | 23.17 | 8.41 |
| Median seconds to the group's first token | 5.01 | 11.28 |
| Median seconds to finish a group, including prompt processing | 25.40 | 20.11 |
| Groups above 25 combined tokens/s | 1/25 | 22/25 |
| Peak sampled resident memory, GB | 12.34 | 12.52 |

![Paired combined throughput across 25 fixed Python batches](paper/paired.svg)

**The tradeoff.** The concurrent configuration finished 25 of 25 groups sooner. Individual streams typically ran more slowly. The combined rate measures completed work across the group. It is not the speed of a single response.

**Output checks.** 100 of 100 outputs matched the serial token IDs and stop flags. 12 serial answers reached the 97-token cap. In a separate [isolated check](TESTING.md), 77 of 100 generated responses passed the supplied tests, compared with 99 of 100 canonical solutions. A second check with ten times the instruction allowance passed all 100 reference solutions and left every generated outcome unchanged. None of the 12 capped answers passed. We used HumanEval prompts in a chat format and kept capped responses in the denominator. This is not a standard HumanEval score.

## Verify the numbers offline

The analysis requires only standard-library Python. We used Python 3.14.7.

```sh
python3 analyze.py --check
python3 -m unittest -v
```

[Batch measurements](data/runs.csv) · [Answer metrics](data/answers.csv) · [Active streams](data/occupancy.csv) · [Test outcomes](data/quality.csv) · [Summary](data/summary.json)

The [first commit](https://github.com/danlex/qwen-m4-python-benchmark/commit/ebf1f4dbf39a0c68e31573f6f3eceef8387ee70b) fixed task IDs, run order and analysis rules before timing. Use `python3 tasks.py` to recreate the plan from the pinned [HumanEval archive](https://github.com/openai/human-eval/tree/b9453e8f1865df0a0057a1383767caa400acfbcf). The live-stream breakdown and functional tests are exploratory. Each prompt appeared once per configuration. Earlier exploratory workloads are excluded.

## Scope and reuse

This is an independent, AI-assisted working draft with no peer review. Both arms use Python requests. The comparison changes batching and scheduling together and cannot isolate the effect of grouping by language. The [public adapter and trace audit](METHODS.md) describe the runtime interface. **The custom inference engine is private.** You can reproduce the statistical analysis from this repository, but exact hardware reruns require that engine. We distribute no weights, upstream tasks, raw model responses or private source files.

The original code, documentation and measurement tables in this repository are released under the [MIT License](LICENSE). Third-party artifacts keep their own licenses. For citation, see [CITATION.cff](CITATION.cff).
