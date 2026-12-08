"""Physical measurement quality and incremental efficiency evidence."""
import math

def number(value):
    try:
        n=float(value)
        return n if math.isfinite(n) else None
    except (ValueError,TypeError,OverflowError):
        return None

def physical(s,key,now,units,lo,hi,age=180):
    row=s.get(key,{})
    value=number(row.get('state'));stamp=number(row.get('reported'))
    if value is None or stamp is None or not lo<=value<=hi or not 0<=now-stamp<=age or row.get('attributes',{}).get('unit_of_measurement') not in units:
        return None
    return value,stamp

def coherent(*rows,skew=30):
    return all(r is not None for r in rows) and max(r[1] for r in rows)-min(r[1] for r in rows)<=skew

EFF_KEYS=('charge_ac','charge_dc','discharge_ac','discharge_dc')

def efficiency_update(model,before,after,now):
    """Only newly accepted ledger evidence; a reset never reimports old totals."""
    delta={k:number(after.get(k,0)) for k in EFF_KEYS}
    for k in EFF_KEYS:
        old=number(before.get(k,0))
        if old is None or delta[k] is None or delta[k]<old:return False
        delta[k]-=old
    if not any(delta.values()):return False
    for a,d in (('charge_ac','charge_dc'),('discharge_dc','discharge_ac')):
        if delta[a]==0 and delta[d]==0:continue
        if not delta[a]>0 or not .65<=delta[d]/delta[a]<=1:return False
    totals=model.setdefault('physical_efficiency',dict.fromkeys(EFF_KEYS,0.))
    for k in EFF_KEYS:totals[k]+=delta[k]
    totals['at']=now
    # Require at least 5 kWh of independent measured input in each direction.
    if min(totals['charge_ac'],totals['discharge_dc'])>=5:
        charge=totals['charge_dc']/totals['charge_ac']
        discharge=totals['discharge_ac']/totals['discharge_dc']
        model['efficiency_cycle']=round(100*charge*discharge,4)
        totals['charge_ratio']=round(charge,6);totals['discharge_ratio']=round(discharge,6)
    return True
