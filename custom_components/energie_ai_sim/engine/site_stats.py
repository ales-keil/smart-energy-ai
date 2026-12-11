"""Independent, read-only grid cash-flow estimate. No device control.
Input: base64 JSON snapshot of grid W (positive import), tariff and prices.
Output: JSON rolling closed-day summaries. Unknown data are never priced as zero.
"""
import base64
import bisect
import sqlite3
import time
import datetime as dt
import fcntl
import json
import math
import os
import sys
import tempfile
from pathlib import Path
from zoneinfo import ZoneInfo

TZ = ZoneInfo('Europe/Prague')
PERIODS = (1, 7, 30, 60)
MAX_GAP = 90
GRID = 'sensor.deye_stridac_external_power'
HDO = 'binary_sensor.cez_hdo_lowtariffactive_2850_601d25h2190000000001_1'
PRICE = 'sensor.current_sell_electricity_price_15min'
HISTORY_GAP = 180
SCHEDULE = 'sensor.cez_hdo_schedule_2850_601d25h2190000000001_1'
EXPIRY = 'sensor.cez_hdo_data_valid_until_2850_601d25h2190000000001_1'
NT_PRICE = 'input_number.nt_baterie_nakup_cena'
VT_PRICE = 'input_number.energie_bilance_cena_vt'

def epoch(v):
    if isinstance(v,(int,float)):return num(v)
    try:
        d=dt.datetime.fromisoformat(v)
        return d.timestamp() if d.tzinfo else None
    except (ValueError,TypeError):return None

def schedule_intervals(raw,expiry,t):
    until=epoch(expiry)
    if until is None or t>=until or not isinstance(raw,list):return []
    out=[]
    for r in raw:
        if not isinstance(r,dict):return []
        a,b=epoch(r.get('start')),epoch(r.get('end'));tariff=r.get('tariff')
        if a is None or b is None or b<=a or tariff not in ('NT','VT'):return []
        if a<min(b,until):out.append((a,min(b,until),'on' if tariff=='NT' else 'off'))
    out.sort()
    if any(b[0]<a[1] for a,b in zip(out,out[1:])):return []
    return out

def scheduled(intervals,t):
    return next((v for a,b,v in intervals if a<=t<b),None)

def price_points(attrs,t=None):
    if not isinstance(attrs,dict) or attrs.get('unit_of_measurement')!='Kč/MWh':return {}
    out={}
    for k,v in attrs.items():
        if k=='unit_of_measurement':continue
        a=epoch(k);n=num(v)
        if a is not None and n is not None and a%900==0 and (t is None or abs(a-t)<=1800):out[str(int(a//900))]=n/1000
    return out

def tariff_add(row,tariff,imp):
    row['import_nt_kwh' if tariff=='on' else 'import_vt_kwh' if tariff=='off' else 'import_unknown_tariff_kwh']+=imp

def upgrade_row(row):
    # Old schema knew total import but did not separately persist tariff split.
    if 'import_nt_kwh' not in row:
        row.update(import_nt_kwh=0.,import_vt_kwh=0.,import_unknown_tariff_kwh=row.get('import_kwh',0.))
    for k,v in blank().items():row.setdefault(k,v)
    return row


def num(x):
    try:
        v = float(x)
        return v if math.isfinite(v) else None
    except (ValueError, TypeError):
        return None


def fresh(t, reported, limit):
    r = num(reported)
    return r is not None and 0 <= t-r <= limit


def local_day(t):
    return dt.datetime.fromtimestamp(t, TZ).date()


def midnight(day):
    return dt.datetime.combine(day, dt.time(), TZ).timestamp()


def day_parts(start,end):
    """Split real elapsed seconds at Prague calendar midnights (23/25 h days)."""
    while start<end:
        day=local_day(start)
        until=min(end,midnight(day+dt.timedelta(days=1)))
        yield day.isoformat(),until-start
        start=until

def record_gap(ledger,start,end):
    for day,seconds in day_parts(start,end):
        row=upgrade_row(ledger.setdefault('days',{}).setdefault(day,blank()))
        row['gap_seconds']+=seconds

def sample(raw):
    t = num(raw['time'])
    if t is None or t < 0:
        raise ValueError('invalid time')
    w = num(raw.get('grid_w'))
    if raw.get('grid_unit') != 'W' or not fresh(t, raw.get('grid_reported'), 180) or w is None or abs(w) > 1e7:
        w = None
    tariff = raw.get('tariff')
    schedule=schedule_intervals(raw.get('schedule'),raw.get('schedule_expiry'),t)
    expected=scheduled(schedule,t)
    # A stable HDO entity may not report a new state each minute. A valid
    # time-stamped schedule independently confirms its tariff. If a stale
    # binary sensor contradicts the schedule, do not invent a tariff.
    conflict=tariff in ('on','off') and expected is not None and tariff!=expected
    if tariff not in ('on','off'):
        tariff=expected
    elif expected is not None and expected!=tariff:
        tariff=None
    elif not fresh(t,raw.get('tariff_reported'),180):
        tariff=expected if expected==tariff else None
    nt, vt = num(raw.get('nt')), num(raw.get('vt'))
    rate = nt if tariff == 'on' else vt if tariff == 'off' else None
    if rate is not None and rate < 0:
        rate = None  # -1 = not configured
    sell = num(raw.get('sell'))
    r = num(raw.get('sell_reported'))
    # Only use a price actually reported during its own quarter. Missing data
    # at a quarter boundary are not silently replaced by the preceding price.
    if raw.get('sell_unit') != 'Kč/MWh' or sell is None or not fresh(t, r, 1000) or int(r//900) != int(t//900):
        sell = None
    else:
        sell /= 1000
    exact=price_points(raw.get('sell_attrs'),t) if fresh(t,raw.get('sell_reported'),86400) else {}
    if sell is not None:exact.setdefault(str(int(t//900)),sell)
    sell=exact.get(str(int(t//900)))
    return dict(t=t,w=w,report=num(raw.get('grid_reported')),tariff=tariff,tariff_changed=num(raw.get('tariff_changed')),rate=rate,sell=sell,prices=exact,nt=nt,vt=vt,schedule=schedule,tariff_conflict=conflict,evidence=raw.get('energy_evidence'))


def blank():
    return dict(seconds=0.0, gap_seconds=0.0, import_kwh=0.0, export_kwh=0.0,
                unpriced_import_kwh=0.0, unpriced_export_kwh=0.0,
                cost=0.0, revenue=0.0,import_nt_kwh=0.,import_vt_kwh=0.,import_unknown_tariff_kwh=0.)


def integrate_signed(w0, w1, duration):
    """Linear interpolation, separate signs even across a zero crossing."""
    if w0*w1 < 0:
        a = duration*abs(w0)/(abs(w0)+abs(w1))
        if w0 > 0:
            return w0*a/7200000, -w1*(duration-a)/7200000
        return w1*(duration-a)/7200000, -w0*a/7200000
    e = (w0+w1)*duration/7200000
    return max(0, e), max(0, -e)


def update(ledger, raw):
    x = sample(raw)
    old = ledger.get('sample')
    t = x['t']
    if old and t <= old['t']:
        return  # duplicate/out-of-order sample
    # If new evidence identifies a different measurement boundary, do not
    # interpolate between the old and new meter (including the first upgrade).
    def scope(v):return ((v.get('evidence') or {}).get('meters',{}).get('grid') or {}).get('scope')
    if old and scope(old)!=scope(x):
        ledger['sample']=x;record_gap(ledger,old['t'],t);ledger.pop('household_fifo',None);return
    # A poll is not a new physical meter report.
    if old and old['w'] is not None and x['w'] is not None and old.get('report') is not None and x.get('report') is not None and x['report']<=old['report'] and t-old['t']<=MAX_GAP:
        return
    ledger['sample'] = x
    days = ledger.setdefault('days', {})
    # Retain ALL closed days; the rolling 7/30/60 view is a filter, not deletion.
    if not old:return
    if t-old['t'] > MAX_GAP or old['w'] is None or x['w'] is None or old.get('report') is None or x.get('report') is None or not 0<x['report']-old['report']<=MAX_GAP:
        record_gap(ledger,old['t'],t)
        ledger.pop('household_fifo',None)
        return
    a, b = old['t'], t
    changed = x['tariff_changed']
    known_switch = (old['tariff'] is not None and x['tariff'] is not None and
                    old['tariff'] != x['tariff'] and changed is not None and a <= changed <= b)
    points = {a, b}
    q = (int(a//900)+1)*900
    if a < q < b:
        points.add(q)
    m = midnight(local_day(a)+dt.timedelta(days=1))
    if a < m < b:
        points.add(m)
    if known_switch and a < changed < b:
        points.add(changed)
    for left,right,_ in x.get('schedule',[]):
        if a<left<b:points.add(left)
        if a<right<b:points.add(right)
    def power(ts):
        return old['w']+(x['w']-old['w'])*(ts-a)/(b-a)
    points = sorted(points)
    for start, end in zip(points, points[1:]):
        middle = (start+end)/2
        imp, exp = integrate_signed(power(start), power(end), end-start)
        row = upgrade_row(days.setdefault(local_day(start).isoformat(), blank()))
        if known_switch:
            source=old if middle<changed else x;tariff=source['tariff'];rate=source['rate']
        elif old['tariff']==x['tariff']:
            tariff=old['tariff'];rate=old['rate'] if old['rate']==x['rate'] else None
        else:
            tariff=None;rate=None
        expected=scheduled(x.get('schedule',[]),middle)
        # For a sample spanning a transition without a confirmed change use
        # only a valid schedule consistent with the available endpoints.
        if tariff is None and expected is not None and not (old.get('tariff_conflict') or x.get('tariff_conflict')) and all(v.get('tariff') in (None,scheduled(x.get('schedule',[]),v['t'])) for v in (old,x)):
            tariff=expected
            k='nt' if tariff=='on' else 'vt'
            rate=x.get(k) if old.get(k)==x.get(k) else None
            if rate is not None and rate<0:rate=None
        if old.get('evidence') is not None or x.get('evidence') is not None:
            from ..actual_energy import account_segment
            account_segment(row,old,x,start,end,imp,tariff,rate)
            from ..household_stats import segment as household_segment
            household_segment(ledger,row,old,x,start,end,tariff,rate)
        row['seconds'] += end-start
        row['import_kwh'] += imp
        row['export_kwh'] += exp
        tariff_add(row,tariff,imp)
        if rate is None:
            row['unpriced_import_kwh'] += imp
        else:
            row['cost'] += imp*rate
        quarter = int(middle//900)
        price=x.get('prices',{}).get(str(quarter),old.get('prices',{}).get(str(quarter)))
        if price is None:price = x['sell'] if quarter == int(b//900) and x['sell'] is not None else old['sell'] if quarter == int(a//900) else None
        if price is None:
            row['unpriced_export_kwh'] += exp
        else:
            row['revenue'] += exp*price


def summary(ledger, t):
    today = local_day(t)
    out = {}
    for n in PERIODS:
        lo = today-dt.timedelta(days=n)
        rows = [r for key, r in ledger.get('days', {}).items() if lo.isoformat() <= key < today.isoformat() and r['seconds'] > 0]
        if not rows:
            out[str(n)] = dict(days=0)
            continue
        s = {k: sum(upgrade_row(r)[k] for r in rows) for k in blank()}
        span = midnight(today)-midnight(lo)
        out[str(n)] = dict(days=len(rows), hours=round(s['seconds']/3600, 2),
                           coverage=round(min(100, 100*s['seconds']/span), 2),
                           gap_hours=round(sum(r.get('gap_seconds',0) for key,r in ledger.get('days',{}).items() if lo.isoformat()<=key<today.isoformat())/3600,2),
                           import_kwh=round(s['import_kwh'], 3), export_kwh=round(s['export_kwh'], 3),
                           import_nt_kwh=round(s['import_nt_kwh'],3),import_vt_kwh=round(s['import_vt_kwh'],3),import_unknown_tariff_kwh=round(s['import_unknown_tariff_kwh'],3),
                           unpriced_import_kwh=round(s['unpriced_import_kwh'], 4),
                           unpriced_export_kwh=round(s['unpriced_export_kwh'], 4),
                           cost=round(s['cost'], 2), revenue=round(s['revenue'], 2),
                           balance=round(s['revenue']-s['cost'], 2),
                           incomplete_price=s['unpriced_import_kwh']>1e-8 or s['unpriced_export_kwh']>1e-8,
                           incomplete_time=s['seconds'] < span-1)
    return dict(updated=t,measurement_basis='sampled_AC_power_estimate', through=(today-dt.timedelta(days=1)).isoformat(), periods=out, history=ledger.get('history','Vlastní měření od instalace; bez zpětného účtování Recorderu'))

