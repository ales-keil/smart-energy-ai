#!/usr/bin/env python3
"""Offline, private diagnostic replay. No extraction, HA connection or writes."""
import argparse, ast, csv, io, json, pathlib, sys, types, zipfile
base=pathlib.Path(__file__).resolve().parents[1]/'custom_components'/'energie_ai_sim'
if 'energie_ai_sim' not in sys.modules:
    m=types.ModuleType('energie_ai_sim');m.__path__=[str(base)];sys.modules[m.__name__]=m
from energie_ai_sim.peak_replay import analyze_record, observed_sales, number

def records(z,name):
    with z.open(name) as f:
        while True:
            line=f.readline(32*1024*1024+1)
            if not line:break
            if len(line)>32*1024*1024:raise ValueError('oversized diagnostic record')
            yield json.loads(line)

def literal(s,default):
    if not s or len(s)>10000:return default
    try:
        v=ast.literal_eval(s)
        return v if isinstance(v,type(default)) else default
    except (ValueError,SyntaxError):return default

def report(z,run_id=None,live_plan_id=None):
    if len(z.namelist())!=len(set(z.namelist())):raise ValueError('ambiguous ZIP member')
    selected=None
    for r in records(z,'plan_runs.jsonl'):
        if r.get('trigger') not in ('candidate_tick','manual_candidate') or r.get('attempted') is False:continue
        if run_id is not None and r.get('run_id')!=run_id:continue
        if selected is None or r.get('now',0)>selected.get('now',0):selected=r
    if selected is None:raise ValueError('No matching candidate snapshot')
    result={'run_id':selected.get('run_id'),'replay':analyze_record(selected)}
    if live_plan_id:
        plan=None
        for item in records(z,'plany.jsonl'):
            approved=item.get('data',{}).get('approved_live') or {}
            if approved.get('id')==live_plan_id:plan=approved.get('plan');break
        if not plan:raise ValueError('No matching approved LIVE plan')
        rows=[]
        with z.open('porovnani.csv') as raw:
            for r in csv.DictReader(io.TextIOWrapper(raw,encoding='utf-8-sig'),delimiter=';'):
                t=number(r.get('ts'))
                if t is None:continue
                if not any(w['start']<=t<w['end'] for w in plan.get('windows',[]) if w.get('mode')=='sell'):continue
                r['ts']=t;r['measured_ages']=literal(r.get('measured_ages'),{})
                r['live_owners']=literal(r.get('live_owners'),[]);rows.append(r)
        result['actual_separate_approved_plan']=observed_sales(live_plan_id,plan,rows)
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('zip');p.add_argument('--run-id');p.add_argument('--live-plan-id')
    a=p.parse_args()
    with zipfile.ZipFile(a.zip) as z:print(json.dumps(report(z,a.run_id,a.live_plan_id),ensure_ascii=False,indent=2,allow_nan=False))
if __name__=='__main__':main()
