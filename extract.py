"""Audit private traces and export whitelisted numeric fields and digests only."""
import argparse
import ast
import csv
import json
import math
from pathlib import Path
import re
import warnings

from tasks import CACHE_MIB, CAP, PREFIX, ROOT, digest, load, plan


def read(path):
    return json.loads(path.read_text())


def write(path, rows):
    with path.open('w', newline='') as f:
        out = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator='\n')
        out.writeheader()
        out.writerows(rows)


def code_block(text):
    # Keep an unfinished fence up to the cap. Never repair truncated code.
    m = re.search(r'(?im)^[ \t]*```(?:python|py)?[ \t]*\r?\n', text)
    return (text[m.end():].split('```',1)[0] if m else text).strip()


def syntax(text, name):
    with warnings.catch_warnings():
        warnings.simplefilter('ignore', SyntaxWarning)
        try:
            tree = ast.parse(code_block(text))
        except (ValueError, SyntaxError):
            return False
    return any(isinstance(n, (ast.FunctionDef,ast.AsyncFunctionDef)) and n.name == name
               for n in tree.body)


def trace_check(d):
    """Check all four live ranges including EOS-only steps and single-lane tails."""
    steps = d['chain_steps']
    assert len(steps) == d['decode_passes']
    assert abs(sum(step[5] for step in steps)-d['decode_s']) < 1e-5
    cursors = d['prompt_tokens'].copy()
    emitted = [1]*4
    done = [False]*4
    joint_steps = joint_rows = joint_tokens = all_four = 0
    for pos, guesses, accepted, counts, joint, seconds in steps:
        assert guesses == accepted == [0]*4 and seconds > 0
        active = sum(x>0 for x in pos)
        assert active >= 1 and (active>1)==joint
        if joint:
            joint_steps += 1
            joint_rows += active
            joint_tokens += sum(counts)
        all_four += active==4
        for lane in range(4):
            if done[lane]:
                assert not pos[lane] and not counts[lane]
                continue
            assert pos[lane] == cursors[lane] and counts[lane] in (0,1)
            emitted[lane] += counts[lane]
            cursors[lane] += counts[lane]
            done[lane] = not counts[lane] or emitted[lane]==CAP
    assert emitted == [q['tokens'] for q in d['answers']] and all(done)
    assert joint_steps == d['pair_steps'] and joint_tokens==d['pair_tokens']
    assert sum(d['overlap_histogram']) == joint_steps*48
    assert d['shared_experts'] == sum(i*n for i,n in enumerate(d['overlap_histogram']))
    requested = 8*48*joint_rows
    assert 3*(requested-d['shared_experts']) == d['pair_hits']+d['pair_misses']
    return requested,all_four


def extract(work, archive, partial=False, occupancy=None):
    rows = load(archive)
    design = list(plan(rows))
    assert design == read(ROOT/'data/plan.json')
    runs, answers = [], []
    for i, group in enumerate(design):
        source = work / f"{group['batch']:02}.json"
        if not source.exists():
            if partial:
                continue
            raise FileNotFoundError(source)
        item = read(source)
        assert group==item['plan']
        record = item['report']
        tasks = rows[4*i:4*i+4]
        args = record['args']
        assert [args['prompt_'+c] for c in 'abcd']==[PREFIX+t['prompt'] for t in tasks]
        assert record['model']=='Qwen3-30B-A3B-Q4_K_M.gguf'
        assert args['threads']==args['batch_threads']==4 and args['cache']==CACHE_MIB
        assert args['tokens']==CAP and args['protected_pct']==85 and args['pair_fuse']
        assert args['stream_pipeline']=='semaphore' and not args['frontier'] and not args['popular_first']
        assert not args['previous'] and not args['warm_profile'] and not args['in_pairs']
        assert record['order']==['dual' if x=='four' else x for x in group['order']]
        ref = record['serial']['result']['answers']
        four = record['dual']['result']['answers']
        same = [a['ids']==b['ids'] and a['stop']==b['stop'] for a,b in zip(ref,four,strict=True)]
        assert same == record['exact_token_match']
        for pos,mode in enumerate(group['order']):
            serial = mode=='serial'
            guard = record['serial' if serial else 'dual']
            assert guard['samples'] and guard['pressure']==1 and guard['exit']==0
            assert max(guard['peak_footprint'],guard['peak_rss'])<guard['effective_budget']<=16_000_000_000
            assert guard['peak_swap_growth_bytes'] < 256*1024**2
            d = guard['result']
            assert len(d['answers'])==4 and d['serial']==serial
            assert d['batch_width']==(1 if serial else 4) and d['depths']==[0]*4
            assert 0<=CACHE_MIB*1024**2-d['cache_bytes']<3*1024**2
            assert not d['counter'] and not d['shared_route'] and d['protected_pct']==85
            assert d['prompt_tokens']==record['serial']['result']['prompt_tokens']
            sched = d['stream_schedule'] or {}
            assert sched.get('mode',0)==(0 if serial else 4)
            assert not d['warm_bytes'] and not d['warm_s']
            selections,full = (0,0) if serial else trace_check(d)
            if not serial and occupancy is not None:
                for width in range(1,5):
                    spans = [step for step in d['chain_steps'] if sum(p>0 for p in step[0])==width]
                    occupancy.append(dict(batch=i+1,active=width,steps=len(spans),
                                          tokens=sum(sum(t[3]) for t in spans),
                                          seconds=sum(t[5] for t in spans)))
            tokens = sum(a['tokens']-1 for a in d['answers'])
            assert math.isclose(tokens,d['decode_s']*d['aggregate_decode_tps'],abs_tol=1e-5)
            assert d['wall_s']>=d['decode_s']>0
            runs.append(dict(batch=i+1,mode=mode,position=pos+1,matched=int(all(same)),
                tokens=tokens,decode_s=d['decode_s'],wall_s=d['wall_s'],process_s=guard['process_wall_s'],
                cpu_s=d['decode_cpu_s'],logical_read_bytes=d['decode_bytes'],
                read_join_s=d['decode_wait_s'],queue_idle_s=sched.get('queue_idle_s',0),
                passes=d['decode_passes'],joint_passes=d['pair_steps'],full_passes=full,
                joint_tokens=d['pair_tokens'],joint_selections=selections,
                duplicate_selections=d['shared_experts'],actual_cache_bytes=d['cache_bytes'],
                peak_rss_bytes=guard['peak_rss'],peak_footprint_bytes=guard['peak_footprint'],
                swap_growth_bytes=guard['peak_swap_growth_bytes'],samples=guard['samples']))
            for lane,(task,a) in enumerate(zip(tasks,d['answers'],strict=True)):
                n = a['tokens']
                assert n == len(a['ids']) and 1<=n<=CAP and (a['stop'] or n==CAP)
                assert 0<=a['first_s']<=a['last_s']<=d['wall_s']
                if n>1:
                    assert math.isclose((n-1)/(a['last_s']-a['first_s']),a['decode_tps'])
                answers.append(dict(batch=i+1,mode=mode,lane=lane+1,task=task['task_id'],
                    prompt_tokens=d['prompt_tokens'][lane],tokens=n,stop=int(a['stop']),
                    first_s=a['first_s'],last_s=a['last_s'],matched=int(same[lane]),
                    parsed=int(syntax(a['text'],task['entry_point'])),
                    token_sha256=digest(json.dumps(a['ids'],separators=(',',':')).encode()),
                    text_sha256=digest(a['text'].encode())))
    return runs,answers


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('work', type=Path)
    parser.add_argument('--archive', type=Path)
    parser.add_argument('--check-partial',action='store_true')
    args = parser.parse_args()
    if not __debug__:
        raise RuntimeError('Run without -O to keep integrity checks enabled')
    occupancy = []
    runs,answers = extract(args.work,args.archive,args.check_partial,occupancy)
    failures = [read(f) for f in sorted(args.work.glob('failed-*.json'))]
    print(len(runs),'runs,',len(answers),'observations,',len(failures),'failed attempts')
    if not args.check_partial:
        write(ROOT/'data/runs.csv',runs)
        write(ROOT/'data/answers.csv',answers)
        write(ROOT/'data/occupancy.csv',occupancy)
        public = [{k:v[k] for k in ('batch','attempt','start','end','exit')} for v in failures]
        (ROOT/'data/failures.json').write_text(json.dumps(public,indent=2)+'\n')
