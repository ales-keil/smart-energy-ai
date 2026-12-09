"""Read-only baseline for N14-06. No HA, controller, database writes or new solver."""
import copy
import datetime as dt
import math
from .compare import calculate, inputs, state, digest
from .engine import energy_plan_policy as policy, energy_preferences as pref
from .live import trusted_prices

def number(v):
    try:
        v=float(v)
        return v if math.isfinite(v) else None
    except (ValueError,TypeError):
        return None

def quarters(prices):
    result={}
    for k,v in prices.items():
        try:
            t=dt.datetime.fromisoformat(k)
            p=number(v)
            if t.tzinfo is not None and t.timestamp()%900==0 and p is not None:
                result[int(t.timestamp())]=p/1000
        except (ValueError,TypeError,OverflowError):
            continue
    return result

def summarize(plan,prices,now,minimum,trace=(),*,single_quarter=False,dynamic_power=False):
    """Projected AC sales only; pair prices are opportunities, not feasibility."""
    q=quarters(prices); end=number(plan.get('horizon_end'))
    windows=plan.get('windows',[])
    if end is None or end<=now or end-now>3*86400 or not windows:
        return dict(complete=False,reason='missing_or_invalid_horizon')
    sales=[w for w in windows if w.get('mode')=='sell' and not w.get('manual')]
    conditional=any(w.get('conditional') or w.get('manual') for w in windows)
    by_slot={}
    for detail in trace:
        if detail.get('kind')!='solver_detail':continue
        for row in detail.get('slots',[]):
            by_slot.setdefault(row.get('start'),set()).update(str(r) for r in row.get('sale_reasons',[]))
    energy=revenue=0.; gaps=0; missed=[]; over=False
    for t in range(int(now//900)*900,math.ceil(end/900)*900,900):
        seconds=max(0,min(t+900,end)-max(t,now))
        if not seconds:continue
        sold=0.
        for w in sales:
            overlap=max(0,min(w['end'],t+900,end)-max(w['start'],t,now))
            if overlap:
                power=number(w.get('power'))
                if power is None or power<0:return dict(complete=False,reason='invalid_sale_power')
                over|=power>4.6+1e-8
                sold+=overlap*power/3600
        energy+=sold
        if t not in q:gaps+=1;continue
        revenue+=sold*q[t]
        if sold<=1e-8 and q[t]>=minimum:
            pairs=[(q[a]+q[a+900])/2 for a in (t-900,t)
                   if a>=now and a+1800<=end and a in q and a+900 in q]
            best=max(pairs,default=None)
            reasons=sorted(by_slot.get(t,()))
            missed.append(dict(start=t,price_kwh=q[t],best_adjacent_pair=best,
                               reason='no_eligible_30min_pair' if not single_quarter and not dynamic_power and (best is None or best<minimum) else 'not_selected_feasibility_unproven',
                               variant_local_reasons=reasons))
    econ=plan.get('economics',{})
    incomplete=plan.get('sale_comparison_complete') is False
    complete=not (gaps or conditional or over or incomplete)
    return dict(complete=complete,horizon_end=end,missing_price_slots=gaps,
                conditional_or_manual=conditional,above_contract=over,
                incomplete_strategy_search=incomplete,planned_export_kwh=round(energy,4),
                projected_revenue_kc=None if gaps else round(revenue,4),
                weighted_price_kwh=round(revenue/energy,4) if energy and not gaps else None,
                trade_cashflow_kc=number(econ.get('net')),reserve_cost_kc=number(econ.get('reserve_cost')),
                economic_ok=econ.get('ok'),economic_gate_required=econ.get('enabled',False),economic_projection=plan.get('economic_projection'),terminal_soc=number(windows[-1].get('end_soc')),
                sale_windows=len(sales),unselected_high_price_count=len(missed),
                unselected_high_price_slots=sorted(missed,key=lambda x:(-x['price_kwh'],x['start']))[:12])

def analyze_snapshot(states,now,model,hdo,prices,stored=None,stored_trace=()):
    """Same as-of inputs, current baseline solver. Comparisons are not measured profit."""
    before=digest([states,now,model,hdo,prices])
    econ=state(states,policy.ECON); strategy=pref.state(states,pref.SALE)
    if econ not in policy.MODES:raise ValueError('invalid economic mode')
    minimum=policy.num(state(states,'input_number.nt_baterie_min_cena'),7)
    cases=[(econ,strategy)]
    for case in [(e,strategy) for e in policy.MODES]+[(econ,s) for s in (pref.LEGACY,pref.CONT,pref.PEAK,pref.MIX,pref.AI)]:
        if case not in cases:cases.append(case)
    results=[]
    for e,s in cases:
        snapshot=copy.deepcopy(states)
        snapshot[policy.ECON]={'state':e}
        snapshot[pref.SALE]={'state':s}
        trace=[]
        try:
            plan=calculate(snapshot,now,model,hdo,prices,trace)
            result=summarize(plan,prices,now,minimum,trace)
        except (TimeoutError,ValueError) as exc:
            result=dict(complete=False,reason=type(exc).__name__+': '+str(exc))
        results.append(dict(economy=e,strategy=s,**result))
    baseline=results[0]
    for r in results:
        comparable=(baseline['complete'] and r['complete'] and
                    r.get('horizon_end')==baseline.get('horizon_end') and
                    r.get('trade_cashflow_kc') is not None and baseline.get('trade_cashflow_kc') is not None and
                    r.get('economic_ok') is not False and baseline.get('economic_ok') is not False)
        r['delta_trade_cashflow_kc']=round(r['trade_cashflow_kc']-baseline['trade_cashflow_kc'],4) if comparable else None
        b=baseline.get('economic_projection') or {};q=r.get('economic_projection') or {}
        eligible=(baseline['complete'] and r['complete'] and baseline.get('horizon_end')==r.get('horizon_end') and b.get('complete') and q.get('complete') and all(not x.get('economic_gate_required') or x.get('economic_ok') is True for x in (baseline,r)))
        r['delta_model_value_kc']=round(q['total_value_kc']-b['total_value_kc'],6) if eligible else None
    assert before==digest([states,now,model,hdo,prices]),'replay mutated input'
    return dict(as_of=now,input_digest=before,kind='model_only',baseline=baseline,variants=results,
                stored=summarize(stored,prices,now,minimum,stored_trace) if stored else None,
                note='Trade cashflow and model value are distinct; neither is realized profit. Pair prices assume equal power; solver reasons are variant-local, not proof of global infeasibility.')

def analyze_record(record):
    if record.get('trigger') not in ('candidate_tick','manual_candidate') or record.get('attempted') is False:
        raise ValueError('Only completed candidate calculation snapshots are supported')
    states=record['states'];now=record['now'];model=record['model']
    _,hdo,_,_,errors=inputs(states,now)
    prices=trusted_prices(states,now)
    if errors or not prices:raise ValueError('Snapshot missing valid inputs: '+', '.join(errors))
    stored=record.get('stored_result') or record.get('plan') or record.get('result')
    if stored and 'plan' in stored:stored=stored['plan']
    return analyze_snapshot(states,now,model,hdo,prices,stored,record.get('stored_variants') or record.get('variants') or [])

def observed_sales(plan_id,plan,rows):
    """Observed site AC export, matched to approved LIVE plan; no battery-profit attribution.
    Estimate only between adjacent valid, distinct meter reports within 90 seconds.
    """
    if not plan_id:raise ValueError('approved plan id required')
    rows=sorted(rows,key=lambda r:r['ts'])
    results=[]
    for w in plan.get('windows',[]):
        if w.get('mode')!='sell' or w.get('manual') or w.get('conditional'):continue
        a,b=w['start'],w['end'];coverage=energy=0.;first=None;previous=None;seen_idle=False
        for r in rows:
            t=r['ts']
            if t<a or t>=b:continue
            g=number(r.get('grid'));bp=number(r.get('battery'))
            ages=r.get('measured_ages') or {}
            ga=number(ages.get('grid'));ba=number(ages.get('battery'))
            if (r.get('mode')!='LIVE' or r.get('live_plan_id')!=plan_id or
                'battery_ai' not in (r.get('live_owners') or []) or
                None in (g,bp,ga,ba) or not 0<=ga<=180 or not 0<=ba<=180):
                previous=None;continue
            flow=r.get('live_phase')=='run' and r.get('live_action')=='sell' and g<-.1 and bp>.1
            if not flow and first is None:seen_idle=True
            if flow and first is None:first=t
            if previous and flow and previous[3] and 0<t-previous[0]<=90 and t-ga>previous[2]:
                d=t-previous[0];coverage+=d;energy+=d*(-g-previous[1])/7200
            previous=(t,g,t-ga,flow)
        results.append(dict(start=a,end=b,first_observed_flow_delay_s=None if first is None else first-a,
                            observed_nonflow_before_start=seen_idle and first is not None,
                            covered_flow_s=coverage,site_export_kwh_estimate=round(energy,4) if coverage else None))
    return dict(kind='observed_site_export_not_battery_profit',plan_id=plan_id,windows=results)
