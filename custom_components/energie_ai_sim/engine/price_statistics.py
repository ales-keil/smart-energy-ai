"""Bounded local statistics of published prices, never measured export or a forecast.

Only completed, fully covered civil days enter ratios. Epoch keys preserve DST
folds; missing data are not zeros. This uses the existing model persistence.
"""
import datetime as dt
import math
from zoneinfo import ZoneInfo
TZ=ZoneInfo('Europe/Prague')
DAYS=90
KEY='published_price_history'
BANDS=('night','morning','midday','evening')

def day_bounds(day):
    return (int(dt.datetime.combine(day,dt.time(),TZ).timestamp()),
            int(dt.datetime.combine(day+dt.timedelta(days=1),dt.time(),TZ).timestamp()))

def points(prices):
    out={}
    for k,v in prices.items():
        try:
            t=dt.datetime.fromisoformat(k);price=float(v)
            if t.tzinfo is None or t.timestamp()%900 or not math.isfinite(price):continue
            out[int(t.timestamp())]=price
        except (ValueError,TypeError,OverflowError):continue
    return out

def observe(model,prices,now):
    """Deduplicate by civil date + epoch; do not revise previously elapsed prices.
    Feed freshness/units are validated by the caller (trusted_prices)."""
    today=dt.datetime.fromtimestamp(now,TZ).date()
    lo=today-dt.timedelta(days=DAYS);hi=today+dt.timedelta(days=1)
    data=model.get(KEY)
    if not isinstance(data,dict):data={}
    data={k:v for k,v in data.items() if isinstance(k,str) and lo.isoformat()<=k<=hi.isoformat() and isinstance(v,dict)}
    # Valid rows produced here are at most 100 quarters per civil day. Older
    # restored/corrupt rows are not permitted to grow without bound.
    for key,row in list(data.items()):
        if len(row)<=100:continue
        try:a,b=day_bounds(dt.date.fromisoformat(key))
        except ValueError:data.pop(key);continue
        data[key]={str(t):row[str(t)] for t in range(a,b,900) if str(t) in row}
    for t,price in points(prices).items():
        date=dt.datetime.fromtimestamp(t,TZ).date()
        if not lo<=date<=hi:continue
        row=data.setdefault(date.isoformat(),{})
        key=str(t)
        if key not in row or t>=now:row[key]=price
    if data:model[KEY]=data

def band(t):
    hour=dt.datetime.fromtimestamp(t,TZ).hour
    return 'night' if hour<6 or hour>=22 else 'morning' if hour<10 else 'midday' if hour<16 else 'evening'

def summary(model,now,minimum):
    today=dt.datetime.fromtimestamp(now,TZ).date()
    rows={k:dict(quarters=0,above_15=0,pairs=0,above_30=0,total=0.) for k in BANDS}
    complete=partial=missing=0
    data=model.get(KEY,{})
    if not isinstance(data,dict):data={}
    for i in range(DAYS,0,-1):
        day=today-dt.timedelta(days=i);a,b=day_bounds(day)
        day_data=data.get(day.isoformat())
        if not isinstance(day_data,dict):missing+=1;continue
        ts=list(range(a,b,900))
        values=[]
        for t in ts:
            v=day_data.get(str(t))
            if type(v) not in (int,float) or not math.isfinite(v):break
            values.append(v/1000)
        if len(values)!=len(ts):partial+=1;continue
        complete+=1
        for index,(t,v) in enumerate(zip(ts,values)):
            row=rows[band(t)];row['quarters']+=1;row['above_15']+=int(v>=minimum);row['total']+=v
            if index+1<len(values):
                row['pairs']+=1;row['above_30']+=int((v+values[index+1])/2>=minimum)
    for row in rows.values():
        q=row['quarters'];pairs=row['pairs']
        row['mean_kwh']=round(row.pop('total')/q,4) if q else None
        row['pct_15']=round(100*row['above_15']/q,2) if q else None
        row['pct_30']=round(100*row['above_30']/pairs,2) if pairs else None
    return dict(days=complete,partial_days=partial,missing_days=missing,period_days=DAYS,minimum_kwh=minimum,
                from_date=(today-dt.timedelta(days=DAYS)).isoformat(),to_date=(today-dt.timedelta(days=1)).isoformat(),
                bands=rows,source='published_prices_only',pair_basis='adjacent complete quarters within same local day; assigned by start; no cross-midnight pairs')

def daylight(prices,day):
    """Published data availability for 06:00–22:00, not a synthetic forecast."""
    a=int(dt.datetime.combine(day,dt.time(6),TZ).timestamp())
    b=int(dt.datetime.combine(day,dt.time(22),TZ).timestamp())
    keys=range(a,b,900)
    known=sum(t in prices for t in keys)
    return dict(date=day.isoformat(),known_quarters=known,expected_quarters=len(keys),complete=known==len(keys))
