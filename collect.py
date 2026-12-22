"""Run the fixed design through an external shared_experts.py-compatible CLI.
Use a private working directory outside the release. Never run model output.
"""
import argparse
from datetime import datetime, timezone
import fcntl
import json
from pathlib import Path
import subprocess
import sys
import time

from tasks import CAP, CACHE_MIB, ROOT, PREFIX, load, plan


def now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def save(file, obj):
    tmp = file.with_suffix('.tmp')
    tmp.write_text(json.dumps(obj, allow_nan=False)+'\n')
    tmp.replace(file)


def command(cli, item, group):
    cmd = [sys.executable, '-u', str(cli), '--cache', str(CACHE_MIB), '--threads', '4',
           '--batch-threads', '4', '--tokens', str(CAP), '--stream-pipeline', 'semaphore',
           '--pair-fuse', '--protected-pct', '85', '--depth', '0', '--compare']
    if item['order'][0] == 'serial':
        cmd.append('--serial-first')
    return cmd + ['--prompt-'+lane+'='+PREFIX+r['prompt'] for lane,r in zip('abcd',group,strict=True)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--engine-root', type=Path, required=True)
    parser.add_argument('--work', type=Path, required=True)
    parser.add_argument('--archive', type=Path)
    args = parser.parse_args()
    work = args.work.resolve()
    if work == ROOT or ROOT in work.parents:
        parser.error('Choose a private working directory outside the repository')
    work.mkdir(parents=True, mode=0o700, exist_ok=True)
    lock = (work/'run.lock').open('a')
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    rows = load(args.archive)
    manifest = list(plan(rows))
    assert manifest == json.loads((ROOT/'data/plan.json').read_text())
    cli = args.engine_root.resolve()/'research'/'shared_experts.py'
    for i, item in enumerate(manifest):
        batch = item['batch']
        out = work/f'{batch:02}.json'
        if out.exists():
            continue
        if (work/'STOP').exists():
            break
        cmd = command(cli,item,rows[4*i:4*i+4])
        for attempt in range(2):
            start = now()
            print(start, 'starting', batch, item['order'], flush=True)
            result = subprocess.run(cmd, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            end = now()
            lines = result.stdout.splitlines()
            report_path = Path(lines[0]) if lines else None
            report = json.loads(report_path.read_text()) if report_path and report_path.is_file() else {}
            if report and 'exact_token_match' in report:
                assert report['order'] == [a if a=='serial' else 'dual' for a in item['order']]
                assert report['args']['cache'] == CACHE_MIB and report['args']['tokens'] == CAP
                save(out,dict(start=start,end=end,plan=item,attempt=attempt+1,report=report))
                print(end, 'finished', batch, report['exact_token_match'],
                      [round(report[k]['result']['aggregate_decode_tps'],2) for k in ('serial','dual')], flush=True)
                break
            failure = dict(batch=batch,attempt=attempt+1,start=start,end=end,exit=result.returncode,
                           detail=report.get('stopped',result.stderr[-700:]))
            save(work/f'failed-{batch:02}-{time.time_ns()}.json',failure)
            print('execution failure', failure, flush=True)
            if attempt or 'swap grew' in str(failure):
                raise SystemExit('Paused after failure. Keep the same settings on resumption.')
            time.sleep(45)


if __name__ == '__main__':
    main()
