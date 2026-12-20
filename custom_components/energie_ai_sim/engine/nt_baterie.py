"""Price and HDO parsers from the production planner."""
import datetime as dt, json, math
from zoneinfo import ZoneInfo
TZ=ZoneInfo('Europe/Prague')
_TRACE=None
PREFIX='deye_stridac_'
SOC='sensor.'+PREFIX+'battery'
BP='sensor.'+PREFIX+'battery_power'
NT='binary_sensor.cez_hdo_lowtariffactive_2850_601d25h2190000000001_1'
DUR='sensor.cez_hdo_lowtariffduration_2850_601d25h2190000000001_1'
ENABLE='input_boolean.nt_baterie_zapnuto'
def number(x,default=None):
    try:
        v=float(x)
        return v if math.isfinite(v) else default
    except (ValueError,TypeError):return default
def journal(x):
    try:
        r=json.loads(x[3:] if x.startswith('v1:') else x)
        return r if isinstance(r,dict) else {}
    except (ValueError,TypeError,AttributeError):return {}

HDO_SCHEDULE='sensor.cez_hdo_schedule_2850_601d25h2190000000001_1'
HDO_VALID='sensor.cez_hdo_data_valid_until_2850_601d25h2190000000001_1'
HDO_START='sensor.cez_hdo_lowtariffstart_2850_601d25h2190000000001_1'
HDO_END='sensor.cez_hdo_lowtariffend_2850_601d25h2190000000001_1'
def timestamp(value):
    try:
        d=dt.datetime.fromisoformat(str(value))
        return d.timestamp() if d.tzinfo is not None else None
    except (ValueError,TypeError):return None

def price_data(states):
    """One validated price feed for optimization, runtime and visualization."""
    result={}
    for entity,ordered in [('sensor.tomorrow_sell_electricity_15min_order',True),('sensor.current_sell_electricity_price_15min',False)]:
        entry=states.get(entity,{})
        if entry.get('state')=='unavailable' or (not ordered and entry.get('state')=='unknown'):continue
        attrs=entry.get('attributes',{})
        if attrs.get('unit_of_measurement') not in (('Kč/MWh',None) if ordered else ('Kč/MWh',)):continue
        for key,value in attrs.items():
            stamp=timestamp(key)
            if stamp is None or stamp%900:continue
            if ordered:
                if not isinstance(value,list) or len(value)<2:continue
                value=value[1]
            v=number(value)
            if v is not None:result[dt.datetime.fromtimestamp(stamp,TZ).isoformat()]=v
    return result


def duration(value,unit=None):
    n=number(value)
    if n is not None:
        scale={'s':1/60,'min':1,'h':60}.get(unit)
        return n*scale if scale is not None and n>=0 else None
    try:
        parts=str(value).split(':')
        if len(parts) not in (2,3) or int(parts[0])<0 or not 0<=int(parts[1])<60:return None
        seconds=int(parts[2]) if len(parts)==3 else 0
        if not 0<=seconds<60:return None
        return int(parts[0])*60+int(parts[1])+seconds/60
    except (ValueError,TypeError):return None

def hdo_info(states,now):
    get=lambda e:states.get(e,{}).get('state','unknown')
    expiry=timestamp(get(HDO_VALID))
    raw=states.get(HDO_SCHEDULE,{}).get('attributes',{}).get('schedule')
    valid=expiry is not None and expiry>now and isinstance(raw,list) and bool(raw)
    intervals=[]; malformed=False
    for item in raw if isinstance(raw,list) else []:
        if not isinstance(item,dict):malformed=True;continue
        a=timestamp(item.get('start'));b=timestamp(item.get('end'))
        if a is None or b is None or b<=a or item.get('tariff') not in ('NT','VT'):
            malformed=True;continue
        intervals.append(dict(start=a,end=b,tariff=item['tariff']))
    intervals.sort(key=lambda i:i['start'])
    if any(b['start']<a['end'] for a,b in zip(intervals,intervals[1:])):malformed=True
    valid=valid and not malformed and bool(intervals)
    remaining=duration(get(DUR),states.get(DUR,{}).get("attributes",{}).get("unit_of_measurement"))
    nt=get(NT)=='on'
    current_end=now+remaining*60 if nt and remaining is not None else None
    # HH:MM are corroborating values; countdown/active sensors remain authoritative.
    clock_end=None;clock_start=None
    local=dt.datetime.fromtimestamp(now,TZ)
    try:
        hs,ms=map(int,get(HDO_START).split(':'));he,me=map(int,get(HDO_END).split(':'))
        cs=local.replace(hour=hs,minute=ms,second=0,microsecond=0)
        ce=local.replace(hour=he,minute=me,second=0,microsecond=0)
        if nt:
            if cs.timestamp()>now:cs-=dt.timedelta(days=1)
            if ce.timestamp()<=cs.timestamp():ce+=dt.timedelta(days=1)
        else:
            if cs.timestamp()<now:cs+=dt.timedelta(days=1)
            if ce.timestamp()<=cs.timestamp():ce+=dt.timedelta(days=1)
        clock_start=cs.timestamp();clock_end=ce.timestamp()
    except (ValueError,TypeError):pass
    conflict=False
    current=next((i for i in intervals if i['start']<=now<i['end']),None)
    if valid and current and get(NT) in ('on','off'):
        conflict=(current['tariff']=='NT')!=nt
        if nt and current_end is not None and abs(current['end']-current_end)>120:conflict=True
    if nt and current_end is not None and clock_end is not None and abs(clock_end-current_end)>120:conflict=True
    # Never use an expired/conflicting forecast to assert a live tariff. Live sensors still work.
    windows=[dict(start=max(i['start'],now),end=min(i['end'],expiry)) for i in intervals if valid and not conflict and i['tariff']=='NT' and i['end']>now and i['start']<expiry]
    windows=[w for w in windows if w['end']>w['start']]
    source='rozvrh + aktuální senzory' if valid and not conflict else 'pouze aktuální senzory NT'
    # Display the published NT schedule, including earlier periods today, without using it to override live control.
    days=[]
    if valid and not conflict:
        for offset in range(6):
            day=local.date()+dt.timedelta(days=offset)
            a=dt.datetime.combine(day,dt.time(),TZ).timestamp();b=dt.datetime.combine(day+dt.timedelta(days=1),dt.time(),TZ).timestamp()
            known=[v for v in intervals if v['start']<b and v['end']>a and v['start']<expiry]
            if not known:continue
            spans=[];total=0
            for v in known:
                x=max(a,v['start']);y=min(b,v['end'],expiry)
                if v['tariff']!='NT' or y<=x:continue
                start_label=dt.datetime.fromtimestamp(x,TZ).strftime('%H:%M');end_label='24:00' if y==b else dt.datetime.fromtimestamp(y,TZ).strftime('%H:%M')
                spans.append(start_label+'–'+end_label);total+=y-x
            days.append(dict(date=day.strftime('%d.%m.%Y'),intervals=', '.join(spans) or 'Bez NT v dostupných datech',hours=round(total/3600,2)))
    return dict(valid=bool(valid),conflict=conflict,expiry=expiry,remaining=remaining,nt=nt,current_end=current_end,
        clock_start=clock_start,clock_end=clock_end,windows=windows,source=source,days=days,
        calendar_intervals=[dict(start=i['start'],end=min(i['end'],expiry),tariff=i['tariff']) for i in intervals if valid and not conflict and i['start']<expiry],
        last_update=states.get(HDO_SCHEDULE,{}).get('attributes',{}).get('last_update'))





def live_hdo_info(states, now):
    """Same tariff parser for execution, but live readings must be fresh."""
    from .energy_coordination import fresh
    h = hdo_info(states, now)
    live_fresh = fresh(states, NT, now, 180) and fresh(states, DUR, now, 180)
    h['live_fresh'] = live_fresh
    if not live_fresh:
        h.update(remaining=None, nt=False, current_end=None)
    return h
