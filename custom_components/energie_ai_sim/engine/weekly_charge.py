"""Configurable high-SOC readiness, not a claim of cell balancing."""
import math, datetime as dt
from zoneinfo import ZoneInfo
from .learning_quality import physical
TZ=ZoneInfo('Europe/Prague')
LEGACY='Dosavadní 95 %'
ANY='Noční NT – libovolné skutečné dosažení'
NIGHT='Noční NT – dosažení v nočním NT'
MODES=(LEGACY,ANY,NIGHT)
KEY='weekly_high_soc_evidence'
SOC='sensor.deye_stridac_battery'
PREFIX='input_number.nt_baterie_'
MODE='input_select.nt_baterie_weekly_policy'
ENABLE='input_boolean.nt_baterie_tyden95'

def number(v,default=None):
    try:
        x=float(v)
        return x if math.isfinite(x) else default
    except (ValueError,TypeError):return default

def config(s):
    mode=s.get(MODE,{}).get('state',LEGACY)
    if mode not in MODES:raise ValueError('Neplatný režim vysokého SOC')
    enabled=s.get(ENABLE,{}).get('state')=='on'
    if mode==LEGACY:return dict(enabled=enabled,mode=mode,target=95,days=7,start=1320,end=360)
    target=number(s.get(PREFIX+'weekly_target_soc',{}).get('state',99))
    days=number(s.get(PREFIX+'weekly_interval_days',{}).get('state',7))
    start=number(s.get(PREFIX+'weekly_start_minute',{}).get('state',1320))
    end=number(s.get(PREFIX+'weekly_end_minute',{}).get('state',360))
    if None in (target,days,start,end) or not 95<=target<=99 or not 1<=days<=30 or not 0<=start<1440 or not 0<=end<1440 or int(start)==int(end):
        raise ValueError('Neplatná konfigurace vysokého SOC')
    return dict(enabled=enabled,mode=mode,target=math.ceil(target),days=days,start=int(start),end=int(end))

def window_key(c):return str(c['start'])+':'+str(c['end'])

def in_night(t,c):
    clock=dt.datetime.fromtimestamp(t,TZ);minute=clock.hour*60+clock.minute+clock.second/60
    a,b=c['start'],c['end']
    return a<=minute<b if a<b else minute>=a or minute<b

def eligible(a,b,c):
    if b<=a:return False
    if c['mode']==LEGACY:return True
    if b-a>900.001:return False
    return all(in_night(t,c) for t in (a,max(a,b-0.001),*range(int(a//60)*60+60,int(math.ceil(b)),60)) if t<b)

def verified(s,now):
    row=s.get(SOC,{})
    if row.get('hypothetical_register') or row.get('hypothetical') or row.get('simulated'):return None
    return physical(s,SOC,now,('%',),0,100)

def night_report(s,now,hdo,stamp,c):
    if s.get('__hdo_inferred__'):return False
    if not hdo or not hdo.get('valid') or hdo.get('conflict') or not hdo.get('nt') or not in_night(stamp,c):return False
    from . import nt_baterie as n
    tariff=s.get(n.NT,{});duration=s.get(n.DUR,{})
    if tariff.get('state')!='on' or tariff.get('hypothetical_register') or duration.get('hypothetical_register'):return False
    ts=number(tariff.get('reported'));ds=number(duration.get('reported'))
    if ts is None or ds is None or not 0<=now-ts<=180 or not 0<=now-ds<=180:return False
    if hdo.get('remaining') is None or hdo['remaining']<=0:return False
    return any(r.get('tariff')=='NT' and r['start']<=stamp<=now<r['end'] for r in hdo.get('calendar_intervals',[]))

def observe(model,s,now,hdo=None):
    row=verified(s,now)
    if row is None:return
    soc,stamp=row
    if soc<95:return
    c=config(s);history=model.get(KEY)
    if not isinstance(history,dict):history={}
    any_rows=history.get('any')
    if not isinstance(any_rows,dict):any_rows={}
    night=history.get('night')
    if not isinstance(night,dict) or history.get('night_window')!=window_key(c):night={}
    is_night=night_report(s,now,hdo,stamp,c)
    for target in range(95,min(99,math.floor(soc))+1):
        k=str(target)
        for dest,ok in ((any_rows,True),(night,is_night)):
            if not ok:continue
            old=number(dest.get(k),0)
            if old>now or stamp>old:dest[k]=stamp
    model[KEY]=dict(any=any_rows,night=night,night_window=window_key(c))

def status(s,model,now,hdo=None):
    c=config(s);evidence=model.get(KEY,{})
    if not isinstance(evidence,dict):evidence={}
    target=c['target'];stamp=None;group='night' if c['mode']==NIGHT else 'any'
    values=evidence.get(group,{})
    if isinstance(values,dict) and (group!='night' or evidence.get('night_window')==window_key(c)):stamp=number(values.get(str(target)))
    if stamp is not None and not 0<stamp<=now:stamp=None
    if group=='any' and target==95:
        old=number(model.get('last_soc95'))
        if old is not None and 0<old<=now:stamp=max(stamp or 0,old)
    row=verified(s,now)
    if c['mode']!=LEGACY and row is not None and row[0]>=target and (group=='any' or night_report(s,now,hdo,row[1],c)):stamp=max(stamp or 0,row[1])
    return dict(c,last_reached=stamp,due=c['enabled'] and (stamp is None or now-stamp>=c['days']*86400),
                evidence='skutečný report SOC v nočním NT' if group=='night' else 'skutečný report SOC bez rozlišení zdroje energie',
                next_due=stamp+c['days']*86400 if stamp else None,balancing_confirmed=False)

def weekly_only(window,s):
    return window.get('mode')=='charge' and window.get('weekly_charge') and window.get('reserve_charge') and s.get('input_boolean.nt_baterie_nt_do99',{}).get('state')!='on'

def guard(window,s,model,now,hdo):
    c=config(s)
    if not weekly_only(window,s):return ''
    if not c['enabled']:return 'Týdenní nabíjení vypnuto'
    if c['mode']==LEGACY:
        return 'Změnilo se nastavení týdenního cíle; přepočítejte plán' if window.get('weekly_policy') else ''
    if window.get('weekly_policy')!=c['mode'] or window.get('weekly_target')!=c['target'] or window.get('weekly_window')!=window_key(c):return 'Změnilo se nastavení týdenního cíle; přepočítejte plán'
    end=window['end']
    if end<=now or end-now>86400 or not all(in_night(t,c) for t in (now,end-.001,*range(int(now//60)*60+60,int(math.ceil(end)),60)) if t<end):return 'Mimo povolené noční okno'
    if not status(s,model,now,hdo)['due']:return 'Týdenní cíl již skutečně dosažen'
    return ''
