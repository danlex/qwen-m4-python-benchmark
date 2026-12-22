# Additional quality check

This secondary check was designed after the first few timing batches. It does not change the frozen throughput comparison. It is not the standard HumanEval completion protocol. A model receives a chat request for a complete function, with a limit of 97 generated tokens. Some answers are incomplete.

Use the serial response once per task. Take the first Python, py, or unlabelled fenced block, otherwise the whole response. Strip surrounding whitespace. An unfinished fence is retained to the cap. Do not repair syntax, retry generations, fill in imports, prepend the prompt to model code, or discard a response that hit the cap. Evaluate the provided check function against that module's named entry point. Run the upstream prompt plus canonical solution independently as a positive control on every task. Report any reference failures. Keep all tasks in the denominator. The test scripts use the same archive pinned by [tasks.py](tasks.py).

## Isolation

Model output and upstream tests are untrusted. Do not use a host Python interpreter to execute them. The optional evaluator sends strings as guest arguments to [CPython 3.12.0 built for WASI](https://github.com/vmware-archive/webassembly-language-runtimes/releases/tag/python%2F3.12.0%2B20231211-040d5a6). It uses the [Wasmtime Python API](https://github.com/bytecodealliance/wasmtime-py) with a new store and instance per test, a 128 MiB linear memory limit, 1.5 billion fuel units, no preopened directories or inherited descriptors, and a bounded output buffer. The runtime binary is not distributed here. Its SHA-256 is checked before use. Assertions are enabled. This check is intended for ordinary generated solutions, not adversarial grading. Runtime limitations and truncated generations can both affect results.

## Repeating this stage with fresh private traces

Install wasmtime 51.0.0 in a separate Python environment. Download the file named python-3.12.0.wasm from the linked release. The evaluator does not download the interpreter. Run after the timed measurements have finished.

```sh
python3 isolated_tests.py "$WORK" --wasm "$WASM" --smoke
python3 isolated_tests.py "$WORK" --wasm "$WASM" --archive "$ARCHIVE"
```

The public quality file contains outcome categories and response digests. The analyzer checks these against the serial digests. Regenerating code or testing it independently requires fresh traces. The report does not include raw generations.

## Sensitivity check after observing one failed control

One canonical solution, HumanEval/75, returned limit_or_trap under the original fuel setting. We kept [the original scores](data/quality.csv) and repeated the same 200 checks using a fresh instance per case with a 15 billion fuel allowance. Add `--sensitivity` to the evaluator command to create [the second table](data/quality_10x.csv). The only outcome that changed was the canonical solution for that task. It passed. All generated outcomes were identical. No response was regenerated.
