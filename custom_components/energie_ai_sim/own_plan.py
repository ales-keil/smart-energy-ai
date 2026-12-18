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
    requested=sum((w['end']-max(w['start'],ctx['start']))/3600 for w in ctx['own_blocks'] if w['mode']=='charge')
    actual=sum((w['end']-w['start'])/3600 for w in p['windows'] if w['mode']=='charge')
    p['own_plan']=dict(charge_requested_hours=round(requested,6),charge_planned_hours=round(actual,6),
                       blocks=copy.deepcopy(ctx['own_blocks']),start=ctx['start'],end=ctx['end'],
                       days=copy.deepcopy(ctx['days']),forecast_only=True,can_confirm=True)
    # Explicit time-only intent, separate from the projected DC trajectory.
    # Include charge time that the forecast leaves idle at 99%: actual SOC
    # tomorrow may be lower. Never authorize time outside known NT or margin.
    from .engine import energy_charge
    ceiling=energy_charge.cfg(s,'nabijeni_kw',0)
    if not 0<ceiling<=15:raise ValueError('Neplatný nabíjecí limit')
    intents=[]
    for b in ctx['own_blocks']:
        if b['mode']!='charge':continue
        for nt in h.get('calendar_intervals',[]):
            if nt.get('tariff')!='NT':continue
            a=max(ctx['start'],b['start'],nt['start'])
            end=min(ctx['end'],b['end'],nt['end']-60*energy_charge.cfg(s,'pred_koncem_nt',5))
            if a>=end:continue
            # A device timer never crosses local midnight.
            for lo,hi in ((a,min(end,ctx['mid'])),(max(a,ctx['mid']),end)):
                if lo<hi:intents.append(dict(mode='charge',start=lo,end=hi,power=0.,end_soc=99,charge_command_ceiling_kw=ceiling))
    p['own_plan']['charge_intents']=sorted(intents,key=lambda w:w['start'])
    p['economics']=policy.economics(p,s)
    p['own_plan']['economics_ok']=p['economics']['ok']
    p['economic_projection']=projection(p,policy.sale_values)
    p['reason']='Vlastní plán – časy určil uživatel; výkon, SOC a ekonomika jsou modelový odhad. Nabíjení v povoleném okně do 99 % podle živých limitů.'
    if actual+1e-6<requested:p['reason']+='; nabíjení zkráceno dosažením cíle SOC nebo povoleným NT'
    return p

def selected_window(info,w):
    """Only time/action pairs explicitly selected by the user."""
    if w.get('mode') not in ('charge','sell') or w.get('manual'):return False
    if not info['start']<=w['start']<w['end']<=info['end']:return False
    cursor=w['start']
    for b in info['blocks']:
        if b['end']<=cursor:continue
        if b['start']>cursor or b['mode']!=w['mode']:return False
        cursor=min(w['end'],b['end'])
        if cursor>=w['end']:return True
    return False

def validate_selection(p,record):
    info=p.get('own_plan')
    if record.get('variant_method')!='own' or not isinstance(info,dict) or info.get('can_confirm') is not True:
        raise ValueError('Není vyhodnocený vlastní plán')
    days=record['variant_days'];start,end,_=bounds(record['now'],days)
    blocks=blocks_checked(record['own_blocks'],record['now'],days)
    if info.get('approved') or info.get('days')!=days or info.get('start')!=start or info.get('end')!=end or info.get('blocks')!=blocks:
        raise ValueError('Neshodný vlastní plán')
    selected=[w for w in p['windows'] if w['start']<end and w['end']>start]
    if not selected or selected[0]['start']!=start or selected[-1]['end']!=end or any(a['end']!=b['start'] for a,b in zip(selected,selected[1:])):
        raise ValueError('Neúplný horizont vlastního plánu')
    if any(w.get('manual') or (w['mode']!='hold' and not selected_window(info,w)) for w in selected):
        raise ValueError('Akce mimo vlastní schválený interval')
    # No economic exception for an unrelated retained day.
    return info

def locked(p,t):
    x=p.get('own_plan')
    return isinstance(x,dict) and x.get('approved') is True and type(x.get('end')) in (int,float) and t<x['end']

def approved_window(p,w,t):
    x=p.get('own_plan')
    if not locked(p,t) or not w or not w['start']<=t<w['end']:return False
    try:return selected_window(x,w)
    except (TypeError,KeyError,ValueError):return False

def accounting_windows(p):
    """Own charge upper bound covers all explicitly approved eligible NT time,
    including forecast hold at 99%. Never count the projected charge twice.
    Ordinary/older plans retain their existing accounting."""
    info=p.get('own_plan') or {}
    if 'charge_intents' not in info:return p.get('windows',[])
    rows=[w for w in p.get('windows',[]) if not (w.get('mode')=='charge' and selected_window(info,w))]
    rows+=info['charge_intents']
    return sorted(rows,key=lambda w:w['start'])

def runtime_view(p,t):
    """Ephemeral execution view. The approved forecast, ID and economic
    projection stay untouched; never use a projected SOC as a measurement."""
    info=p.get('own_plan')
    if not locked(p,t) or 'charge_intents' not in info:return p
    if not info['start']<=t<info['end']:return p
    w=next((x for x in info['charge_intents'] if x['start']<=t<x['end'] and selected_window(info,x)),None)
    if w is None:return p
    # Preserve the nonselected day and all other original actions. Only
    # charge/hold segments inside this approved intent may be replaced.
    rows=[]
    for old in p.get('windows',[]):
        if old['end']<=w['start'] or old['start']>=w['end']:
            rows.append(old);continue
        if old.get('manual') or old['mode']=='sell':return p
        if old['start']<w['start']:rows.append(dict(old,end=w['start']))
        if old['end']>w['end']:rows.append(dict(old,start=w['end']))
    rows.append(dict(w,power=w['charge_command_ceiling_kw'],runtime_intent=True))
    return dict(p,windows=sorted(rows,key=lambda x:x['start']))


def free_days(p,now):
    """Absolute approval boundaries survive a restart and civil-day rollover."""
    info=p['own_plan']
    _,end,mid=bounds(now,[0,1])
    if info.get('can_confirm') is not True:return []
    if info['start']<=now and info['end']==mid:return [1]
    if info['start']==mid and info['end']==end:return [0]
    return []


def retained_approval(reference,now,days):
    """A one-day selection cannot silently remove protection on the other day."""
    if days==[0,1] or not locked(reference,now):return None
    free=free_days(reference,now)
    if not free:raise ValueError('Vlastní plán chrání oba dny, pro změnu vyber oba')
    if free!=days:return None
    info=reference['own_plan']
    rows=[w for w in reference['windows'] if w['start']<info['end'] and w['end']>info['start']]
    if (not rows or rows[0]['start']!=info['start'] or rows[-1]['end']!=info['end']
            or any(a['end']!=b['start'] for a,b in zip(rows,rows[1:]))
            or any(w.get('manual') or (w['mode']!='hold' and not selected_window(info,w)) for w in rows)):
        raise ValueError('Neúplný nebo konfliktní vlastní plán')
    return copy.deepcopy(info)
