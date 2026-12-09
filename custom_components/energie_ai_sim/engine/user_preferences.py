"""User choice evidence, entirely separate from physical battery learning."""
import math

AXES=('value','throughput','switching','reserve')
FIELDS=('total_value_kc','battery_throughput_dc_kwh','sale_blocks','closing_usable_dc_kwh')
MIN_SAMPLES=5
MAX_SAMPLES=60
MAX_AGE=90*86400
EPS=(.01,.01,0,.01)

def finite(x):
    return type(x) in (int,float) and math.isfinite(x)

def features(metrics):
    if not isinstance(metrics,dict) or metrics.get('complete') is not True:
        return None
    values=[metrics.get(k) for k in FIELDS]
    if not all(finite(x) for x in values):
        return None
    return (values[0],-values[1],-values[2],values[3])

def vote(selected,offered):
    """Only a genuine tradeoff yields evidence; one choice contributes <=1."""
    a=features(selected)
    others=[features(x) for x in offered]
    if a is None or not others or any(x is None for x in others):
        return {}
    wins=set()
    for b in others:
        diff=[x-y for x,y in zip(a,b)]
        positive={k for k,d,e in zip(AXES,diff,EPS) if d>e}
        negative=any(d<-e for d,e in zip(diff,EPS))
        if negative and not positive:return {} # a dominated choice is ambiguous
        if positive and negative:
            wins.update(positive)
    return {k:1/len(wins) for k in AXES if k in wins} if wins else {}

def summarize(state,context,now):
    rows=[r for r in state['samples'] if r['context']==context and 0<=now-r['at']<=MAX_AGE]
    scores={k:round(sum(r['votes'].get(k,0) for r in rows),6) for k in AXES}
    n=len(rows)
    order=sorted(AXES,key=lambda k:scores[k],reverse=True)
    best,second=order[:2]
    # Two distinct civil days prevent rapid repeated choices from becoming a
    # stable preference; no percentage is represented as calibrated confidence.
    days=len({r['day'] for r in rows})
    learned=best if n>=MIN_SAMPLES and days>=2 and scores[best]>=.6*n and scores[best]-scores[second]>=2 else None
    return dict(samples=n,days=days,scores=scores,learned=learned,
                strength='dostatek opakovaných důkazů' if learned else 'nedostatek jednoznačných důkazů',
                last_at=max((r['at'] for r in rows),default=None),
                weight=round(min(1.,max(0.,(n-MIN_SAMPLES+1)/10)),3) if learned else 0.)


KEY='__user_plan_preference__'

def explanation(model,settings,reason=None):
    from . import energy_preferences as pref
    evidence=model.get(KEY)
    if not isinstance(evidence,dict):return None
    configured=pref.state(settings,pref.SALE)
    out=dict(evidence,configured=configured,applied=False,used=None,
             reason=reason or 'Bez přípustné alternativy s prokázaným přínosem')
    if not evidence.get('enabled'):out['reason']=evidence.get('reason') or 'Učení vypnuto'
    elif configured!=pref.AI:out['reason']='Ruční strategie prodeje má přednost'
    elif pref.state(settings,'input_select.nt_baterie_battery_saving','LOW')!='LOW':
        out['reason']='Výslovně nastavené šetření baterie má přednost'
    elif pref.state(settings,'input_select.nt_baterie_ai_autonomy','Vlastní')=='LOW':
        out['reason']='Samostatnost LOW; preference neaplikována'
    elif evidence.get('learned') not in AXES:out['reason']='Nedostatek jednoznačných důkazů'
    return out

def select(base,alternatives,model,settings,strict,complete):
    """Choose only equally valuable executable plans; no extra economic compromise."""
    from .battery_saving import preserves_readiness
    from .economic_projection import rank
    from . import energy_preferences as pref
    info=explanation(model,settings)
    if info is None:return base,None
    axis=info.get('learned');weight=info.get('weight')
    if (not info.get('enabled') or info['configured']!=pref.AI or axis not in AXES
            or not finite(weight) or not 0<weight<=1
            or pref.state(settings,'input_select.nt_baterie_battery_saving','LOW')!='LOW'
            or pref.state(settings,'input_select.nt_baterie_ai_autonomy','Vlastní')=='LOW'):
        return base,info
    if not complete or settings.get('__sale_length_experiment__') or settings.get('__sale_power_scenario__') or settings.get('__variant_trade_penalty__'):
        info['reason']='Neúplné nebo experimentální srovnání; původní doporučení'
        return base,info
    if axis=='value':
        info['reason']='Naučený důraz na ekonomiku odpovídá původnímu pořadí'
        return base,info
    b=base[1];bm=b.get('economic_projection',{});br=rank(b)
    if br is None or features(bm) is None:return base,info
    valid=[base]
    for row in alternatives:
        p=row[1];m=p.get('economic_projection',{});r=rank(p)
        if row[0]==base[0] or p.get('analysis_only') or not p.get('windows') or not b.get('windows'):continue
        if p.get('horizon_end')!=b.get('horizon_end') or p['windows'][0]['start']!=b['windows'][0]['start']:continue
        if r is None or features(m) is None or abs(m['total_value_kc']-bm['total_value_kc'])>1e-6:continue
        if strict and (p.get('economics',{}).get('ok') is not True or
                p.get('economics',{}).get('net',-1e20)<b.get('economics',{}).get('net',0)-1e-6):continue
        if not preserves_readiness(b,p):continue
        if any(w.get('analysis_only') or (w.get('mode')=='sell' and w.get('power',1e20)>4.6+1e-8) for w in p['windows']):continue
        valid.append(row)
    if len(valid)==1:
        info['reason']='Žádný další srovnatelný plán bez ekonomické ztráty a snížení připravenosti'
        return base,info
    i=AXES.index(axis)
    learned=[features(x[1]['economic_projection'])[i] for x in valid]
    switching=[-x[1]['economic_projection']['sale_blocks'] for x in valid]
    def normalize(v):
        lo,hi=min(v),max(v)
        return [(x-lo)/(hi-lo) if hi>lo else 0. for x in v]
    l,d=normalize(learned),normalize(switching)
    scores=[weight*x+(1-weight)*y for x,y in zip(l,d)]
    idx=max(range(len(valid)),key=lambda i:(round(scores[i],9),i==0))
    picked=valid[idx]
    if idx and learned[idx]>learned[0]:
        info.update(applied=True,used=axis,reason='Naučená preference mezi rovnocennými přípustnými plány',
                    original_strategy=base[0],selected_strategy=picked[0])
        return picked,info
    return base,info
