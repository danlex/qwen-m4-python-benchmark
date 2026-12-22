"""Recompute the paper's measures with only the Python standard library."""
import argparse
import csv
import json
import math
from pathlib import Path
import random
from statistics import median

from tasks import CAP, ROOT

DATA = ROOT/'data'
MODES = ('serial','four')


def read_csv(path):
    def number(x):
        if x.isdigit():
            return int(x)
        try:
            return float(x)
        except ValueError:
            return x
    with path.open(newline='') as f:
        return [{k:number(v) for k,v in row.items()} for row in csv.DictReader(f)]


def rate(r):
    return r['tokens']/r['decode_s']


def pooled(rows):
    return sum(r['tokens'] for r in rows)/sum(r['decode_s'] for r in rows)


def distribution(values):
    return dict(min=min(values),median=median(values),max=max(values))


def quantile(xs,p):
    x = p*(len(xs)-1)
    lo = int(x)
    return xs[lo]+(x-lo)*(xs[math.ceil(x)]-xs[lo])


def bootstrap(pairs):
    # Resample intact experimental units. Never resample individual streams.
    rng = random.Random(20261222)
    ratios = []
    for _ in range(10_000):
        sample = rng.choices(pairs,k=len(pairs))
        rates = [pooled([p[k] for p in sample]) for k in MODES]
        ratios.append(rates[1]/rates[0])
    ratios.sort()
    return [quantile(ratios,q) for q in (.025,.975)]


def validate(runs,answers,design):
    batch_ids = {d['batch'] for d in design}
    assert len(batch_ids)==len(design)
    assert len(runs)==2*len(design) and len(answers)==8*len(design)
    index = {(r['batch'],r['mode']):r for r in runs}
    assert len(index)==len(runs)
    by_lane = {(a['batch'],a['mode'],a['lane']):a for a in answers}
    assert len(by_lane)==len(answers)
    pairs = []
    for spec in design:
        b = spec['batch']
        pair = {k:index[b,k] for k in MODES}
        matches = []
        for j,task in enumerate(spec['ids'],1):
            x,y = (by_lane[b,k,j] for k in MODES)
            assert x['task']==y['task']==task and x['prompt_tokens']==y['prompt_tokens']
            eq = (x['token_sha256'],x['stop'])==(y['token_sha256'],y['stop'])
            assert x['matched']==y['matched']==int(eq)
            if eq:
                assert all(x[f]==y[f] for f in ('text_sha256','tokens','parsed'))
            matches.append(eq)
        for k,r in pair.items():
            group = [by_lane[b,k,j] for j in range(1,5)]
            assert r['matched']==int(all(matches)) and spec['order'][r['position']-1]==k
            assert r['tokens']==sum(a['tokens']-1 for a in group)
            assert 0<r['decode_s']<=r['wall_s']<=r['process_s']
            assert max(r['peak_rss_bytes'],r['peak_footprint_bytes'])<16_000_000_000
            assert r['samples']>0 and 0<=r['swap_growth_bytes']<256*1024**2
            assert r['full_passes']<=r['joint_passes']<=r['passes']
            for a in group:
                assert 1<=a['tokens']<=CAP and (a['stop'] or a['tokens']==CAP)
                assert a['prompt_tokens']+CAP-1<=512
                assert 0<=a['first_s']<=a['last_s']<=r['wall_s']
        if all(matches):
            pairs.append(pair)
    return pairs


def summarize_mode(rows,answers):
    rates = [rate(r) for r in rows]
    valid = [a for a in answers if a['tokens']>1]
    active = [(a['tokens']-1)/(a['last_s']-a['first_s']) for a in valid]
    result = dict(pooled_tps=pooled(rows),batch_tps=distribution(rates),
                  above_25=sum(v>25 for v in rates),
                  active_tps=distribution(active),active_n=len(active),
                  active_over_25=sum(v>25 for v in active),
                  first_s=distribution([a['first_s'] for a in answers]),
                  first_reply_s=distribution([a['first_s'] for a in answers if a['lane']==1]),
                  wall_s=distribution([r['wall_s'] for r in rows]),
                  peak_rss_gb=max(r['peak_rss_bytes'] for r in rows)/1e9,
                  peak_footprint_gb=max(r['peak_footprint_bytes'] for r in rows)/1e9,
                  max_swap_growth_bytes=max(r['swap_growth_bytes'] for r in rows))
    for k in ('tokens','decode_s','wall_s','process_s','cpu_s','logical_read_bytes','read_join_s',
              'queue_idle_s','passes','joint_passes','full_passes','joint_tokens',
              'joint_selections','duplicate_selections'):
        result['total_'+k] = sum(r[k] for r in rows)
    return result


def compare(runs,answers,design):
    pairs = validate(runs,answers,design)
    ids = {p['four']['batch'] for p in pairs}
    data = dict(planned=len(design),matched_batches=len(pairs),
                matched_answers=sum(a['matched'] for a in answers if a['mode']=='four'),
                excluded_batches=[d['batch'] for d in design if d['batch'] not in ids])
    for key in MODES:
        obs = [a for a in answers if a['mode']==key]
        results = summarize_mode([p[key] for p in pairs],[a for a in obs if a['batch'] in ids])
        results.update(capped=sum(a['tokens']==CAP for a in obs),
                       parsed=sum(a['parsed'] for a in obs),
                       ended=sum(a['stop'] for a in obs))
        data[key] = results
    data['ratio'] = data['four']['pooled_tps']/data['serial']['pooled_tps']
    data['bootstrap95'] = bootstrap(pairs)
    data['batch_wins'] = sum(rate(p['four'])>rate(p['serial']) for p in pairs)
    data['wall_wins'] = sum(p['four']['wall_s']<p['serial']['wall_s'] for p in pairs)
    data['order'] = {}
    for key in MODES:
        block = [p for p in pairs if p[key]['position']==1]
        if block:
            speeds = {k:pooled([p[k] for p in block]) for k in MODES}
            data['order'][key+'_first'] = dict(n=len(block),ratio=speeds['four']/speeds['serial'],**speeds)
    return data


def describe_occupancy(runs,bins):
    """Exploratory breakdown by live streams at the start of each decode step."""
    parallel = [r for r in runs if r['mode']=='four']
    assert len(bins)==4*len(parallel)
    for r in parallel:
        group = [b for b in bins if b['batch']==r['batch']]
        assert sorted(b['active'] for b in group)==[1,2,3,4]
        assert sum(b['steps'] for b in group)==r['passes']
        assert sum(b['tokens'] for b in group)==r['tokens']
        assert math.isclose(sum(b['seconds'] for b in group), r['decode_s'],abs_tol=1e-6)
        assert sum(b['steps'] for b in group if b['active']==4)==r['full_passes']
        assert sum(b['steps'] for b in group if b['active']>1)==r['joint_passes']
    valid = {r['batch'] for r in parallel if r['matched']}
    seconds = sum(r['decode_s'] for r in parallel if r['matched'])
    results = []
    for k in range(1,5):
        group = [b for b in bins if b['batch'] in valid and b['active']==k]
        obs = {key:sum(b[key] for b in group) for key in ('tokens','seconds','steps')}
        results.append(dict(active=k,share=obs['seconds']/seconds,
                            tps=obs['tokens']/obs['seconds'] if obs['seconds'] else None,**obs))
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check',action='store_true',help='Check the committed summary without overwriting it')
    args = parser.parse_args()
    if not __debug__:
        raise RuntimeError('Run without -O')
    design = json.loads((DATA/'plan.json').read_text())
    assert len(design)==25 and len({t for g in design for t in g['ids']})==100
    runs,answers = (read_csv(DATA/p) for p in ('runs.csv','answers.csv'))
    data = compare(runs,answers,design)
    data['occupancy'] = describe_occupancy(runs,read_csv(DATA/'occupancy.csv'))
    data['failed_attempts'] = len(json.loads((DATA/'failures.json').read_text()))
    for key,name in [('exploratory_tests','quality.csv'),('tests_10x_fuel','quality_10x.csv')]:
        quality = DATA/name
        if not quality.exists():
            continue
        scores = read_csv(quality)
        refs = {a['task']:a for a in answers if a['mode']=='serial'}
        assert len(scores)==len(refs) and {r['task'] for r in scores}==set(refs)
        assert all(r['text_sha256']==refs[r['task']]['text_sha256'] for r in scores)
        data[key] = {k:{v:sum(r[k]==v for r in scores)
            for v in sorted({r[k] for r in scores})} for k in ('reference','generated')}
        data[key]['capped_pass'] = sum(r['generated']=='pass' and refs[r['task']]['tokens']==CAP
                                        for r in scores)
    output = DATA/'summary.json'
    if args.check:
        assert data==json.loads(output.read_text()), 'Computed summary differs'
    else:
        output.write_text(json.dumps(data,indent=2,sort_keys=True,allow_nan=False)+'\n')
    print(f"{data['matched_batches']}/25 matched batches, {data['matched_answers']}/100 answers")
    for mode in MODES:
        print(mode, f"{data[mode]['pooled_tps']:.3f} t/s, {data[mode]['total_wall_s']:.2f} s wall")
    print(f"Ratio {data['ratio']:.4f}, 95% paired bootstrap {data['bootstrap95']}")


if __name__=='__main__':
    main()
