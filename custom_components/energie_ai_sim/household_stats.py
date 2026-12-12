"""Conservative measured UPS allocation and independent household FIFO.
No command authority; no changes to the existing LIVE trade ledger.
Only coherent, attributable AC/DC intervals are assigned. Unknown opening
inventory, ambiguous sources, meter changes and gaps never become free energy.
"""
from .engine import site_stats as site, energy_accounts as fifo

METRICS=('nt_kwh','vt_kwh','battery_kwh','grid_cost','battery_cost','saving')
KEYS=('grid','house','battery','pv')
EPS=1e-8

def add_metric(row,key,value,seconds,missing=False):
    x=row.setdefault('household',{}).setdefault(key,dict(value=0.,seconds=0.,missing=False))
    if value is not None:
        x['value']+=value
        x['seconds']+=seconds
    if missing:x['missing']=True

def opening(obs):
    cap=site.num(obs.get('house_capacity_kwh'))
    soc=(obs.get('states',{}).get('soc') or {})
    value=site.num(soc.get('value'))
    if cap is None or not 0<cap<=1000 or value is None or not 0<=value<=100 or not site.fresh(obs.get('ts',0),soc.get('reported'),180):
        return None
    return cap*value/100

def classify(m):
    """AC shares at an endpoint, using the same UPS boundary as trade accounting.
    Do not add optional EV or TUV meters. No invented priority in mixed flows.
    Return direct grid W, battery-to-house AC W, and battery charge AC from grid.
    None is ambiguous. Battery/PV powers are as reported, battery is DC.
    """
    g,h,b,p=(m[k]['w'] for k in KEYS)
    if abs(b)<=1:
        if p<=1 and abs(g-h)<=1 and g>=0:return max(0,g),0.,None
        if g<=0:return 0.,0.,None
        return None,0.,None
    if b< -1:
        if p<=1 and g>=h and g-h>0 and .65<=-b/(g-h)<=1.05:return h,0.,g-h
        if g<=0:return 0.,0.,None
        return None,0.,None
    if p<=1:
        ac=h-g
        if ac>0 and .65<=ac/b<=1.05:
            # Positive grid serves the rest of UPS; negative grid is export.
            return max(0,g),min(h,ac),None
    return (0. if g<=0 else None),None,None

def segment(ledger,row,old,new,start,end,tariff,rate):
    from .actual_energy import compatible,meter_scope
    left,right=old.get('evidence') or {},new.get('evidence') or {}
    lm,rm=left.get('meters',{}),right.get('meters',{})
    a,b=old['t'],new['t'];seconds=end-start
    inv=ledger.setdefault('household_fifo',{})
    valid=all(compatible(lm.get(k),rm.get(k),a,b) for k in KEYS)
    left_scope,right_scope=meter_scope(left),meter_scope(right)
    if valid:
        valid=left_scope is not None and left_scope==right_scope and all(max(m[k]['reported'] for k in KEYS)-min(m[k]['reported'] for k in KEYS)<=30 for m in (lm,rm))
    if not valid:
        inv.clear()
        return
    # A DC direction change within the physical reporting interval makes
    # ordering of provenance uncertain even when a tariff boundary splits it.
    if lm['battery']['w']*rm['battery']['w']<0:
        inv.clear()
        return
    g0,g1=lm['grid']['w'],rm['grid']['w']
    if g0*g1<0:
        zero=a+(b-a)*(-g0)/(g1-g0)
        if start+EPS<zero<end-EPS:
            segment(ledger,row,old,new,start,zero,tariff,rate)
            segment(ledger,row,old,new,zero,end,tariff,rate)
            return
    scope=left_scope
    cap=site.num(left.get('house_capacity_kwh'))
    if cap is None or not 0<cap<=1000 or cap!=site.num(right.get('house_capacity_kwh')):cap=None
    if inv.get('end')!=start or inv.get('scope')!=scope or inv.get('capacity')!=cap or (start==a and not inv.get('initialized')):
        inv.clear()
        initial=opening(left) if cap is not None and start==a else None
        inv.update(scope=scope,capacity=cap,initialized=initial is not None,lots=[])
        if initial is not None:fifo.add(inv,initial,None)
    inv['end']=end
    def at(t):
        return {k:dict(w=lm[k]['w']+(rm[k]['w']-lm[k]['w'])*(t-a)/(b-a)) for k in KEYS}
    m0,m1=at(start),at(end)
    # Sign-crossing/ambiguous interval invalidates provenance rather than guessing
    # charging/discharging order. Direct allocations can resume next coherent pair.
    if m0['battery']['w']*m1['battery']['w']<0:
        inv.clear()
        return
    h=seconds/7200000
    direct0,bat0,charge0=classify(m0)
    direct1,bat1,charge1=classify(m1)
    direct_mid,bat_mid,charge_mid=classify(at((start+end)/2))
    def energy(x,y):return (x+y)*h if x is not None and y is not None else None
    direct=energy(direct0,direct1) if direct_mid is not None else None
    delivered=energy(bat0,bat1) if bat_mid is not None else None
    if direct is not None:
        for key,t in (('nt_kwh','on'),('vt_kwh','off')):
            if tariff in ('on','off') or direct<=EPS:
                add_metric(row,key,direct if tariff==t else 0.,seconds)
        add_metric(row,'grid_cost',direct*rate if rate is not None else 0. if direct<=EPS else None,seconds,rate is None and direct>EPS)
    dc=(m0['battery']['w']+m1['battery']['w'])*h
    consumed=None
    if dc< -EPS and inv.get('initialized'):
        ac=energy(charge0,charge1) if charge_mid is not None else None
        # Pure PV origin only when neither endpoint imports and measured PV
        # can supply house, export and battery DC (losses remain unpriced).
        pure_pv=all(m['grid']['w']<=0 and m['pv']['w']>0 and m['pv']['w']+1>=m['house']['w']-m['grid']['w']-m['battery']['w'] for m in (m0,m1))
        cost=ac*rate if ac is not None and rate is not None else 0. if pure_pv else None
        fifo.add(inv,-dc,cost)
    elif dc>EPS and inv.get('initialized'):
        consumed=fifo.take(inv,dc)
    if delivered is not None:
        add_metric(row,'battery_kwh',delivered,seconds)
        cost=None
        if delivered<=EPS:cost=0.
        elif dc>EPS and consumed and consumed['known']>=dc-EPS:
            # DC FIFO has already included measured charging losses. Divide
            # by total measured AC output only to allocate house vs export;
            # never multiply again by configured round-trip efficiency.
            output=energy(m0['house']['w']-m0['grid']['w'],m1['house']['w']-m1['grid']['w'])
            if output is not None and output>=delivered-EPS and output>EPS:
                cost=consumed['cost']*min(1.,delivered/output)
        add_metric(row,'battery_cost',cost,seconds,cost is None and delivered>EPS)
        saving=0. if delivered<=EPS else delivered*rate-cost if rate is not None and cost is not None else None
        add_metric(row,'saving',saving,seconds,saving is None and delivered>EPS)
    # Keep unknown opening inventory conservative and reset on large unexplained
    # mismatch with fresh SOC (only at the actual endpoint, not tariff splits).
    if end==b and inv.get('initialized'):
        observed=opening(right)
        stored=sum(x['dc'] for x in inv.get('lots',[]))
        if observed is not None and cap is not None and abs(stored-observed)>max(.25,cap*.05):
            inv.clear()

def period(rows,span):
    out={}
    for key in METRICS:
        cells=[r.get('household',{}).get(key,{}) for r in rows]
        seconds=sum(x.get('seconds',0) for x in cells)
        missing=any(x.get('missing',False) for x in cells)
        out[key]=dict(value=round(sum(x.get('value',0) for x in cells),4) if seconds and not missing else None,
                      seconds=seconds,complete=bool(span>0 and seconds>=span-1 and not missing),missing_price_or_origin=missing)
    return out
