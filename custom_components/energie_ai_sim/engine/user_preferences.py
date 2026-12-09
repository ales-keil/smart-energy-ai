"""User choice evidence, entirely separate from physical battery learning."""
import math
from collections import Counter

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

