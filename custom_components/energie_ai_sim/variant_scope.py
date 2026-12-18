"""Civil-day variant scope. Never silently rewrite the unselected day."""
import copy
import datetime as dt
import math
from .engine import energy_plan_policy as policy
from .engine.economic_projection import evaluate

def checked(days,method):
    if not isinstance(days,list) or not days or any(type(x) is not int or x not in (0,1) for x in days) or len(set(days))!=len(days):
        raise ValueError('Vyber Dnes, Zítra nebo oba dny')
    if method not in ('ai','combinations','own'):
        raise ValueError('Neplatný způsob generování')
    return sorted(days),method

def bounds(now,days):
    day=dt.datetime.fromtimestamp(now,policy.TZ).date()
    mid=dt.datetime.combine(day+dt.timedelta(days=1),dt.time(),policy.TZ).timestamp()
    end=dt.datetime.combine(day+dt.timedelta(days=2),dt.time(),policy.TZ).timestamp()
    return (mid if days==[1] else now,mid if days==[0] else end,mid)

def finite(x):
    return type(x) in (int,float) and math.isfinite(x)

def context(now,days,reference):
    start,end,mid=bounds(now,days)
    ws=reference.get('windows') or []
    if days==[0,1]:return dict(start=start,end=end,mid=mid,retained=[],soc=None,days=days)
    if any(w['start']<mid<w['end'] for w in ws):
        raise ValueError('Aktuální okno přechází přes půlnoc bez doloženého mezilehlého SOC; vyber oba dny')
    from .own_plan import retained_approval
    protected=retained_approval(reference,now,days)
    before=[w for w in ws if w['end']<=mid]
    after=[w for w in ws if w['start']>=mid]
    boundary=before[-1].get('end_soc') if before and before[-1]['end']==mid else None
    if days==[1]:
        future=[w for w in before if w['end']>now]
        if not future or future[0]['start']>now or future[-1]['end']!=mid or any(a['end']!=b['start'] for a,b in zip(future,future[1:])) or any(w.get('manual') or (w.get('conditional') and not protected) for w in future) or not finite(boundary) or not 0<=boundary<=99:
            raise ValueError('Chybí souvislý dnešní plán s doloženým odhadem SOC o půlnoci; vyber oba dny')
        return dict(start=start,end=end,mid=mid,protected=protected,retained=copy.deepcopy(before),soc=boundary,days=days)
    if after and (after[0]['start']!=mid or not finite(boundary) or any((w.get('conditional') and not protected) or w.get('manual') for w in after)):
        raise ValueError('Zítřejší plán nemá ověřitelnou návaznost SOC; vyber oba dny')
    return dict(start=start,end=end,mid=mid,protected=protected,retained=copy.deepcopy(after),soc=None,target_soc=boundary if after else None,days=days)

def merge(segment,ctx,reference,s,prices):
    days=ctx['days'];ws=segment.get('windows') or []
    if not ws:return segment
    if days!=[0,1] and (ws[0]['start']!=ctx['start'] or segment.get('horizon_end')!=ctx['end'] or ws[-1]['end']!=ctx['end']):
        raise ValueError('Chybí souvislé ceny nebo celý zvolený den; jednodenní plán nelze bezpečně spojit')
    segment['variant_scope']=dict(days=days,start=ctx['start'],end=ctx['end'],opening_soc=ctx['soc'] if days==[1] else None,conditional_future=days==[1],complete=segment.get('horizon_end')==ctx['end'])
    retained=ctx['retained']
    if not retained:return segment
    if any(a['end']!=b['start'] for a,b in zip(ws,ws[1:])):
        raise ValueError('Nesouvislý návrh plánu')
    if ctx.get('protected') and segment.get('own_plan'):
        raise ValueError('Pro vlastní plán na oba dny vyber oba dny současně')
    if days==[0] and ws[-1].get('end_soc')!=ctx['target_soc']:
        raise ValueError('Koncové SOC dnes nenavazuje na zachovaný zítřejší plán')
    q=copy.deepcopy(segment);old_prices=reference.get('approved_prices') or {}
    approved={str(int(dt.datetime.fromisoformat(k).timestamp())):v for k,v in prices.items()}
    for w in retained:
        if w['mode']=='sell':
            for t in range(int(w['start']//900)*900,math.ceil(w['end']/900)*900,900):
                k=str(t)
                if k not in old_prices or (t>=int(ctx['start']//900)*900 and approved.get(k)!=old_prices[k]):
                    raise ValueError('Cena zachovaného prodejního okna chybí nebo se změnila')
    e=reference.get('economics') or {};new=segment.get('economics') or {}
    for key in ('strategy','scope','minimum','buy_price','enabled'):
        if e.get(key)!=new.get(key):raise ValueError('Ekonomické podmínky zachovaného dne se liší; vyber oba dny')
    if reference.get('sale_floor')!=segment.get('sale_floor'):
        raise ValueError('Rezerva SOC zachovaného dne se liší; vyber oba dny')
    if days==[1]:
        # Same conditional convention as existing extend_plan; no promise of
        # executable future SOC until runtime revalidation.
        q['windows']=retained+[dict(w,conditional=True,appended=True) for w in ws]
    else:q['windows']=ws+retained
    if policy.strict(s):
        for i,w in enumerate(q['windows']):
            if w.get('reserve_charge') and any(v['mode']=='sell' for v in q['windows'][i+1:]):
                if segment.get('own_plan'):
                    q['own_plan']['combined_warning']='Rezervní nákup nelze při spojení považovat za bezplatnou obchodní zásobu; společná ekonomika neověřena.'
                else:raise ValueError('Rezervní nákup by mohl být započten jako bezplatná obchodní zásoba; vyber oba dny')
    q['horizon_end']=q['windows'][-1]['end']
    q['approved_prices']={**approved,**old_prices}
    q['approved_prices'].update({k:v for k,v in approved.items() if ctx['start']//900*900<=int(k)<ctx['end']})
    if ctx.get('protected'):q['own_plan']=copy.deepcopy(ctx['protected'])
    q['economics']=policy.economics(q,s)
    if policy.strict(s) and not q['economics']['ok'] and not segment.get('own_plan'):raise ValueError('Spojený plán nesplňuje ekonomickou podmínku')
    q['scope_projection']=copy.deepcopy(segment.get('economic_projection'))
    q['scope_readiness']=copy.deepcopy(segment.get('night_readiness'))
    q['scope_weekly95']=copy.deepcopy(segment.get('weekly95'))
    # Segment resources cannot be presented as the combined inventory/value.
    for key in ('resource_estimates','economic_projection','peak_summary','sale_comparison','sale_comparison_complete','night_readiness','battery_saving','weekly95','charge_interval_preference','sale_duration_comparison'):
        q.pop(key,None)
    q['economic_projection']=evaluate(q,policy.sale_values)
    if q.get('own_plan',{}).get('combined_warning'):
        q['economics']['ok']=False
        q['economic_projection'].update(complete=False,total_value_kc=None)
    q['reason']=segment.get('reason','')+'; zachován nezvolený den'+('; zítřejší SOC podmíněný' if days==[1] else '')
    q['nt_notes']=[w for w in reference.get('nt_notes',[]) if (w['end']<=ctx['mid'] if days==[1] else w['start']>=ctx['mid'])]+segment.get('nt_notes',[])
    return q

def validate_retained(plan,now,reference,days):
    if days==[0,1]:return
    ctx=context(now,days,reference);mid=ctx['mid'];ws=plan.get('windows',[])
    kept=[w for w in ws if (w['end']<=mid if days==[1] else w['start']>=mid)]
    if kept!=ctx['retained'] or any(w['start']<mid<w['end'] for w in ws):
        raise ValueError('Nezvolený den byl změněn')
    selected=[w for w in ws if (w['start']>=mid if days==[1] else w['end']<=mid)]
    if not selected or selected[0]['start']!=ctx['start'] or selected[-1]['end']!=ctx['end'] or any(a['end']!=b['start'] for a,b in zip(selected,selected[1:])):
        raise ValueError('Nesouhlasí zvolený horizont')
    if days==[0] and kept and selected[-1].get('end_soc')!=ctx['target_soc']:
        raise ValueError('Nesouhlasí SOC na půlnoci')
    if days==[1] and (plan.get('variant_scope',{}).get('opening_soc')!=ctx['soc'] or any(not w.get('conditional') for w in selected)):
        raise ValueError('Nesouhlasí podmíněný zítřejší odhad SOC')
