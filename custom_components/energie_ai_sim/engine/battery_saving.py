"""Opt-in model tradeoff. No inferred wear price, no physical derating."""
import math
PROFILES=('LOW','MED','HIGH','EXTRA HIGH')
PROFILE='input_select.nt_baterie_battery_saving'
BUDGET='input_number.nt_baterie_battery_saving_budget'
SHARE=dict(zip(PROFILES,(0.,1/3,2/3,1.)))

def settings(s):
    profile=s.get(PROFILE,{}).get('state','LOW')
    if profile not in PROFILES:raise ValueError('Neplatné šetření baterie')
    try:budget=float(s.get(BUDGET,{}).get('state',0))
    except (ValueError,TypeError):raise ValueError('Neplatný ekonomický rozpočet šetření')
    if not math.isfinite(budget) or not 0<=budget<=10000:raise ValueError('Neplatný ekonomický rozpočet šetření')
    return profile,budget*SHARE[profile]

def finite(v):return type(v) in (int,float) and math.isfinite(v)

def metrics(p):
    q=p.get('economic_projection') or {}
    through=q.get('battery_throughput_dc_kwh');cap=p.get('capacity_kwh')
    sales=[w for w in p.get('windows',[]) if w.get('mode')=='sell']
    min_soc=min((w.get('end_soc',0) for w in sales),default=None)
    return dict(value_kc=q.get('total_value_kc'),trade_kc=p.get('economics',{}).get('net'),
                throughput_dc_kwh=through,efc=round(through/(2*cap),5) if finite(through) and finite(cap) and cap>0 else None,
                sale_blocks=q.get('sale_blocks'),sale_setpoints=q.get('sale_setpoints'),sale_kwh=q.get('sale_kwh'),
                minimum_sale_soc=min_soc,house_avoided_kc=q.get('house_avoided_kc'),complete=q.get('complete') is True)

def preserves_readiness(base,candidate):
    # Do not buy less energy merely to lower cycling: protect the previously
    # achievable night and weekly readiness, household benefit and final stock.
    old=base.get('night_readiness') or {};new=candidate.get('night_readiness') or {}
    checkpoints={r['end']:r.get('soc') for r in new.get('checkpoints',[])}
    for row in old.get('checkpoints',[]):
        a,b=row.get('soc'),checkpoints.get(row['end'])
        if finite(a) and (not finite(b) or b+1e-6<a):return False
    if base.get('weekly95',{}).get('planned') and not candidate.get('weekly95',{}).get('planned'):return False
    for field in ('house_avoided_kc','closing_usable_dc_kwh'):
        a=(base.get('economic_projection') or {}).get(field);b=(candidate.get('economic_projection') or {}).get(field)
        if not finite(a) or not finite(b) or b+1e-6<a:return False
    return True

def choose(base,alternatives,profile,budget,strict):
    b=metrics(base);rows=[];valid=[('původní',base,b)]
    for label,p in alternatives:
        m=metrics(p);reason='přípustná'
        if not b['complete'] or not m['complete'] or not all(finite(m[k]) and finite(b[k]) for k in ('value_kc','trade_kc','throughput_dc_kwh','sale_blocks','sale_setpoints','sale_kwh')):
            reason='neúplná ekonomika'
        elif p.get('horizon_end')!=base.get('horizon_end') or p.get('analysis_only',False)!=base.get('analysis_only',False):reason='jiný horizont nebo typ plánu'
        elif strict and (p.get('economics',{}).get('ok') is not True or m['trade_kc']+budget+1e-6<b['trade_kc']):reason='přísná ekonomika'
        elif m['value_kc']+budget+1e-6<b['value_kc']:reason='mimo povolený ekonomický kompromis'
        elif not preserves_readiness(base,p):reason='nižší připravenost, zásoba nebo úspora domu'
        else:valid.append((label,p,m))
        rows.append(dict(label=label,reason=reason,**m))
    def rank(row):
        m=row[2]
        if profile=='MED':return (-m['sale_blocks'],-m['sale_setpoints'],m['value_kc'],-m['throughput_dc_kwh'])
        if profile=='HIGH':return (-m['sale_kwh'],m['minimum_sale_soc'] if m['minimum_sale_soc'] is not None else 100,-m['sale_blocks'],m['value_kc'])
        return (-m['throughput_dc_kwh'],-m['sale_blocks'],m['value_kc'])
    selected=valid[0] if len(valid)==1 or profile=='LOW' else max(valid,key=rank)
    info=dict(profile=profile,budget_kc=round(budget,6),baseline=b,selected=selected[0],effective=selected[2],alternatives=rows,
              model_only=True,wear_cost_kc=None)
    return selected[1],info
