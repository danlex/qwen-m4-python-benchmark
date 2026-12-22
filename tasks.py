"""Reconstruct the frozen workload from the upstream HumanEval archive."""
import gzip
import hashlib
import json
from pathlib import Path
import sys
import urllib.request

REVISION = "b9453e8f1865df0a0057a1383767caa400acfbcf"
URL = f"https://raw.githubusercontent.com/openai/human-eval/{REVISION}/data/HumanEval.jsonl.gz"
SHA256 = "b796127e635a67f93fb35c04f4cb03cf06f38c8072ee7cee8833d7bee06979ef"
PREFIX = ("Implement the specified function in Python. Return the complete function "
          "with any necessary imports, without a docstring, examples, Markdown or explanation.\n\n")
CAP = 97
CACHE_MIB = 10752
ROOT = Path(__file__).resolve().parent


def digest(b):
    return hashlib.sha256(b).hexdigest()


def load(path=None):
    raw = Path(path).read_bytes() if path else urllib.request.urlopen(URL, timeout=60).read()
    if digest(raw) != SHA256:
        raise ValueError("Wrong HumanEval archive")
    rows = [json.loads(line) for line in gzip.decompress(raw).splitlines()]
    assert len({r["task_id"] for r in rows}) == len(rows) == 164
    rows.sort(key=lambda r: digest(("python4-v1/"+r["task_id"]).encode()))
    return rows[:100]


def plan(rows):
    for i in range(25):
        group = rows[4*i:4*i+4]
        yield dict(batch=i+1, order=["serial","four"][::1 if i%2==0 else -1],
                   ids=[r["task_id"] for r in group],
                   prompt_sha256=[digest((PREFIX+r["prompt"]).encode()) for r in group])


if __name__ == "__main__":
    print(json.dumps(list(plan(load(*sys.argv[1:]))), indent=2))
