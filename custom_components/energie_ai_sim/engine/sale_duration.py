"""Read-only candidate comparison; never an executable schedule."""
import copy
import math

def finite(v):
    return type(v) in (int,float) and math.isfinite(v)

def comparison_row(plan):
    e=plan.get('economics',{})
    sales=[w for w in plan.get('windows',[]) if w.get('mode')=='sell' and not w.get('manual')]
    return dict(horizon_end=plan.get('horizon_end'),objective_score=plan.get('objective_score'),
                cashflow_kc=e.get('net'),reserve_cost_kc=e.get('reserve_cost'),economic_ok=e.get('ok'),
                sale_kwh=round(sum((w['end']-w['start'])*w['power']/3600 for w in sales),4),
                sale_blocks=len(sales),terminal_soc=plan['windows'][-1].get('end_soc') if plan.get('windows') else None,
                conditional=any(w.get('manual') or w.get('conditional') for w in plan.get('windows',[])),
                complete=bool(plan.get('windows')) and plan.get('sale_comparison_complete') is not False)

def alternative(plan,baseline):
    row=comparison_row(plan);base=comparison_row(baseline)
    row['duration']='15 min';row['analysis_only']=True
    row['windows']=[dict(copy.deepcopy(w),analysis_only=True) for w in plan.get('windows',[])]
    row['complete']=bool(row['complete'] and base['complete'] and row['horizon_end']==base['horizon_end']
                         and not row['conditional'] and not base['conditional']
                         and (not plan.get('economics',{}).get('enabled') or row['economic_ok'] is True)
                         and (not baseline.get('economics',{}).get('enabled') or base['economic_ok'] is True))
    row['objective_delta']=round(row['objective_score']-base['objective_score'],4) if row['complete'] and finite(row['objective_score']) and finite(base['objective_score']) else None
    return row
