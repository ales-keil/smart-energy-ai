"""User-authored time intervals evaluated by the same constrained DP.
No actuator, no global setting change, no client-provided power.
"""
import copy
import datetime as dt
from .variant_scope import bounds
from .engine import energy_plan_policy as policy

def blocks_checked(blocks,now,days):
    if not isinstance(blocks,list) or len(blocks)>200:
        raise ValueError('Neplatné intervaly vlastního plánu')
    start,end,_=bounds(now,days)
    first=int(start//900)*900
    out=[]
    for row in blocks:
        if not isinstance(row,dict) or set(row)!={'start','end','mode'}:
            raise ValueError('Vlastní plán přijímá pouze čas a akci, nikoli výkon')
        a,b,mode=row['start'],row['end'],row['mode']
        if type(a) is not int or type(b) is not int or a%900 or b%900 or not first<=a<b<=end or mode not in ('charge','sell'):
            raise ValueError('Interval musí být v budoucím zvoleném dni a na hranici čtvrthodiny')
        out.append(dict(start=a,end=b,mode=mode))
    out.sort(key=lambda x:x['start'])
    if any(a['end']>b['start'] for a,b in zip(out,out[1:])):
        raise ValueError('Intervaly nabíjení a prodeje se překrývají')
    return out

def evaluate(s,h,prices,model,now,ctx):
    from .engine import ai_engine,energy_preferences as pref
    from .engine.economic_projection import evaluate as projection
    from .planning_history import calendar_days
    # BMS and learned SOC/temperature characteristics on a private copy.
    s=dict(s,**{pref.POWER:{'state':pref.ADAPT}})
    p=ai_engine.optimize(s,h,prices,copy.deepcopy(model),now,include_boost=False)
    days=calendar_days(now,prices,h)
    p['calendar_days']=days
    if not p.get('windows'):
        raise ValueError(p.get('reason') or 'Vlastní plán není proveditelný')
    if p.get('horizon_end')!=ctx['end'] or p['windows'][-1]['end']!=ctx['end']:
        raise ValueError('Chybí souvislé ceny do konce vybraného horizontu')
    if any(w.get('manual') or w.get('conditional') for w in p['windows']):
        raise ValueError('Kolize s ručním režimem; budoucí SOC nelze bezpečně určit')
    for day in days:
        for slot in day['slots']:
            if slot['end']>ctx['start'] and slot['start']<ctx['end'] and slot.get('known_seconds',0)<900:
                raise ValueError('Neúplný kalendář HDO ve zvoleném horizontu')
    p['approved_prices']={str(int(dt.datetime.fromisoformat(k).timestamp())):v for k,v in prices.items()}
    p['economics']=policy.economics(p,s)
    p['economic_projection']=projection(p,policy.sale_values)
    requested=sum((w['end']-max(w['start'],ctx['start']))/3600 for w in ctx['own_blocks'] if w['mode']=='charge')
    actual=sum((w['end']-w['start'])/3600 for w in p['windows'] if w['mode']=='charge')
    p['own_plan']=dict(charge_requested_hours=round(requested,6),charge_planned_hours=round(actual,6),
                       economics_ok=p['economics']['ok'],blocks=copy.deepcopy(ctx['own_blocks']),start=ctx['start'],end=ctx['end'],
                       days=copy.deepcopy(ctx['days']),forecast_only=True,can_confirm=False)
    p['reason']='Vlastní plán – časy určil uživatel; výkon, SOC a ekonomika jsou modelový odhad'
    if actual+1e-6<requested:p['reason']+='; nabíjení zkráceno dosažením cíle SOC nebo povoleným NT'
    return p
