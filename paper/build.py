"""Render the markdown, vector chart and print version from the audited tables."""
from pathlib import Path
from html import escape
import json
import re
import sys
import math

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from analyze import DATA, read_csv, rate


def fields(summary):
    s = summary
    f = s['four']
    a = s['serial']
    assert f['total_tokens']==a['total_tokens']
    coverage = (f"{s['matched_batches']} of 25 pairs qualified. "
                f"The runner recorded {s['failed_attempts']} failed executions.")
    if s['excluded_batches']:
        coverage += ' Excluded batch IDs were '+', '.join(map(str,s['excluded_batches']))+'.'
    if not s['excluded_batches'] and not s['failed_attempts']:
        coverage = 'All 25 pairs qualified. No execution failed or required a retry.'
    q = s['exploratory_tests']
    refs = q['reference'].get('pass',0)
    passed = q['generated'].get('pass',0)
    counts = q['generated']
    other = 100-passed-counts.get('syntax',0)-counts.get('assertion',0)
    result = dict(total=s['matched_batches'],matches=s['matched_answers'],wins=s['batch_wins'],
                  wall_wins=s['wall_wins'],ratio=f"{s['ratio']:.3f}",
                  ci_low=f"{s['bootstrap95'][0]:.3f}",ci_high=f"{s['bootstrap95'][1]:.3f}",
                  gain=f"{100*(s['ratio']-1):.1f}",tokens=f"{f['total_tokens']:,}",
                  active25=f['active_over_25'],active_n=f['active_n'],cap=a['capped'],parsed=a['parsed'],
                  full_pct=f"{100*f['total_full_passes']/f['total_passes']:.1f}",
                  tail_pct=f"{100*(1-f['total_joint_passes']/f['total_passes']):.1f}",
                  dups=f"{100*f['total_duplicate_selections']/f['total_joint_selections']:.1f}",
                  wall_change=f"{100*abs(f['total_wall_s']/a['total_wall_s']-1):.1f}",
                  direction='reduced' if f['total_wall_s']<a['total_wall_s'] else 'increased',
                  serial_total_minutes=f"{a['total_wall_s']/60:.2f}",
                  four_total_minutes=f"{f['total_wall_s']/60:.2f}",
                  serial_outside=f"{a['total_wall_s']-a['total_decode_s']:.2f}",
                  four_outside=f"{f['total_wall_s']-f['total_decode_s']:.2f}",
                  swap_mib=f"{max(f['max_swap_growth_bytes'],a['max_swap_growth_bytes'])/2**20:.1f}",
                  coverage=coverage,passed=passed,refs=refs,other=other,
                  syntax=counts.get('syntax',0),assertion=counts.get('assertion',0),
                  cpu_change=f"{100*(1-f['total_cpu_s']/a['total_cpu_s']):.1f}",
                  shared=f"{f['total_duplicate_selections']:,}",requested=f"{f['total_joint_selections']:,}")
    for row in s['occupancy']:
        i=row['active']
        result[f'time{i}']=f"{row['share']:.1%}"
        result[f'speed{i}']=f"{row['tps']:.2f}"
        result[f'count{i}']=f"{row['steps']:,}"
        result[f'emitted{i}']=f"{row['tokens']:,}"
    for k,key in [('sf','serial_first'),('ff','four_first')]:
        result[k+'_ratio']=f"{s['order'][key]['ratio']:.3f}"
        result[k+'_n']=s['order'][key]['n']
    for name in ('serial','four'):
        z = s[name]
        for k,v in dict(tps=z['pooled_tps'],active=z['active_tps']['median'],
                        first=z['first_reply_s']['median'],service=z['first_s']['median'],
                        wall=z['wall_s']['median'],min=z['batch_tps']['min'],med=z['batch_tps']['median'],
                        max=z['batch_tps']['max'],decode_total=z['total_decode_s'],total=z['total_wall_s'],
                        cpu=z['total_cpu_s'],gb=z['total_logical_read_bytes']/1e9,peak=z['peak_rss_gb']).items():
            result[name+'_'+k]=f'{v:,.2f}'
        result[name+'_25']=z['above_25']
    return result


NAVY = '#112d40'
INK = '#203849'
MUTED = '#486173'
TEAL = '#006d69'
ORANGE = '#ab500e'
LINE = '#c9d6db'
PALE = '#edf5f5'
WHITE = '#ffffff'
W,H = 495,185


def chart(rows):
    """Produce drawing primitives once, using top-left coordinates in points."""
    items=[]
    def line(x1,y1,x2,y2,color=LINE,width=.65,dash=False):
        items.append(('line',x1,y1,x2,y2,color,width,dash))
    def txt(x,y,text,anchor='start',color=MUTED,bold=False,size=8):
        items.append(('text',x,y,str(text),anchor,color,bold,size))
    def dot(x,y,c,solid):
        items.append(('dot',x,y,c,solid))
    obs={(r['batch'],r['mode']):rate(r) for r in rows if r['matched']}
    low=min(15,5*math.floor(min(obs.values())/5))
    high=max(35,5*math.ceil(max(obs.values())/5))
    y=lambda v: 152-115*(v-low)/(high-low)
    x=lambda j: 35+(j-1)*18.5
    txt(2,13,'COMBINED TOKENS / SECOND',color=NAVY,bold=True,size=8.5)
    dot(315,10,ORANGE,False)
    txt(323,13,'Serial',color=INK)
    dot(367,10,TEAL,True)
    txt(375,13,'Four together',color=INK)
    for v in range(low,high+1,5):
        threshold = v==25
        line(25,y(v),490,y(v),MUTED if threshold else LINE,.9 if threshold else .55,threshold)
        txt(17,y(v)+3,v,'end',NAVY if threshold else MUTED,threshold)
    for j in range(1,26):
        if (j,'serial') in obs:
            y1,y2=y(obs[j,'serial']),y(obs[j,'four'])
            line(x(j),y1,x(j),y2,'#90aab4',1.45)
            dot(x(j),y1,ORANGE,False)
            dot(x(j),y2,TEAL,True)
        txt(x(j),166,j,'middle',MUTED,False,7.5)
    txt(256,181,'BATCH IN RUN ORDER','middle',MUTED,True,7.5)
    return items


def svg(items):
    lines=[f'<svg xmlns="http://www.w3.org/2000/svg" width="990" height="370" viewBox="0 0 {W} {H}" role="img">',
           '<title>Combined tokens per second for 25 Python batches</title>',
           '<desc>Orange circles are serial rates and filled teal circles show concurrent rates. The horizontal dashed line is 25 tokens per second.</desc>',
           '<rect width="100%" height="100%" fill="white"/>']
    for kind,*p in items:
        if kind=='text':
            x,y,t,anchor,c,b,size=p
            lines.append(f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-family="Arial,sans-serif" fill="{c}" font-weight="{700 if b else 400}" font-size="{size}">{escape(t)}</text>')
        if kind=='line':
            x1,y1,x2,y2,c,w,d=p
            dash=' stroke-dasharray="3,3"' if d else ''
            lines.append(f'<line x1="{x1}" y1="{y1:.3f}" x2="{x2}" y2="{y2:.3f}" stroke="{c}" stroke-width="{w}"{dash}/>')
        if kind=='dot':
            x,y,c,b=p
            lines.append(f'<circle cx="{x}" cy="{y:.3f}" r="2.85" fill="{c if b else WHITE}" stroke="{c}" stroke-width="1.25"/>')
    return '\n'.join(lines+['</svg>',''])


def main():
    summary=json.loads((DATA/'summary.json').read_text())
    text=(HERE/'manuscript.md.in').read_text().format_map(fields(summary))
    drawing=chart(read_csv(DATA/'runs.csv'))
    (HERE/'paper.md').write_text(text)
    (HERE/'paired.svg').write_text(svg(drawing))
    if '--pdf' in sys.argv:
        from print_paper import render
        render(text,drawing,HERE/'qwen-m4-python.pdf')


if __name__=='__main__':
    main()
