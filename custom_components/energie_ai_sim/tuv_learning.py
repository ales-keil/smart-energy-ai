"""Separate bounded TUV evidence; never updates battery physics or learns from unexecuted forecasts."""
import copy
import math
import statistics
import datetime as dt
from .compare import digest,n
from .fields import MAPPED
from .monitoring import get,put
from .tuv_config import validate,circulation_thresholds
from .tuv_forecast import observe,HEAT_CAPACITY

KEY='tuv_learning_v1'
MAX_EVIDENCE=180
MAX_HISTORY=1440

def blank():
    return dict(version=1,enabled=True,revision=0,evidence=[],history=[],previous=None,reset_at=None)

def finite(v):return type(v) in (float,int) and math.isfinite(v)

def load(db):
    s=get(db,KEY,blank())
    if not isinstance(s,dict) or s.get('version')!=1 or type(s.get('enabled')) is not bool or type(s.get('revision')) is not int or any(not isinstance(s.get(k),list) or len(s[k])>limit for k,limit in [('evidence',MAX_EVIDENCE),('history',MAX_HISTORY)]):
        raise ValueError('Neplatná evidence TUV')
    return s

def context(o,q):
    # Modes/manual actions must share the same thermal evidence; remapping or
    # a different physical tank is a different context.
    keys=('water','water2','heater_switch','pump_switch','heater','pump_power')
    return digest((['element'] if q.get('tuv_b2_type')=='element' else [])+[q['tuv_b1_l'],q['tuv_b2_l'],q['heater_kw'],q['tuv_pump_w'],
                   q['tuv_loss_b1_kw'],q['tuv_loss_b2_kw'],q['tuv_draw_kw'],q['tuv_efficiency'],
                   {k:o.get('entities',{}).get(k) for k in keys}])

def summary(s,o,q,t,history=False):
    ctx=context(o,q)
    rows=[x for x in s['evidence'] if x.get('context')==ctx and 0<=t-x['at']<=90*86400]
    def estimate(kind,key):
        group=[x for x in rows if x['kind']==kind and finite(x.get(key))]
        count=len(group);sessions=len({x['session'] for x in group})
        return dict(samples=count,sessions=sessions,value=round(statistics.median(x[key] for x in group),6) if count>=5 and sessions>=2 else None)
    transfer=estimate('transfer','transfer_kw')
    cooling=estimate('transfer','b1_cooling_c_min')
    heating=estimate('heat','net_heat_kw')
    loss=estimate('idle','combined_loss_b1_kw')
    out=dict(available=True,enabled=s['enabled'],revision=s['revision'],context=ctx,transfer=transfer,
             cooling=cooling,heating=heating,loss=loss,qualified=len(rows),
             manual=sum(x.get('manual') is True for x in rows),reset_at=s.get('reset_at'),
             measured_samples=sum(x.get('watts_known') is True for x in rows))
    if history:
        hist=[x for x in s['history'] if x.get('context')==ctx and 0<=t-x['at']<=86400]
        out['history']=hist[::max(1,len(hist)//288)] if hist else []
        if hist and out['history'][-1]!=hist[-1]:out['history'].append(hist[-1])
        out['energy_24h']={k:round(sum(x.get(k,0) for x in hist),5) for k in ('b1_measured_kwh','pump_measured_kwh','b1_estimated_kwh','pump_estimated_kwh')}
    return out

def sample(db,raw,t,o,cfg,mode,control):
    q=validate(o);s=load(db);ob=observe(raw,t,o,cfg)
    old=s.get('previous');ctx=context(o,q)
    if not ob.get('available'):
        s['previous']=None;put(db,KEY,s);return summary(s,o,q,t,True)
    stamp1=raw[MAPPED['water']].get('reported');stamp2=raw[MAPPED['water2']].get('reported')
    own=control.get('confirmed',{}) if isinstance(control,dict) else {}
    confirmed=bool(mode=='LIVE' and control.get('mode')=='LIVE' and finite(control.get('at')) and 0<=t-control['at']<=20 and control.get('source') in ('FVE','NT'))
    live_b1=confirmed and isinstance(own.get('b1'),str) and ob['heater_on']
    live_pump=live_b1 and isinstance(own.get('pump'),str) and ob['pump_on']
    # A directly observed relay is not a thermal proof; confirmation status
    # comes from the physical controller and must match the measured states.
    row=dict(at=t,context=ctx,t1=ob['t1'],t2=ob['t2'],temp1_at=stamp1,temp2_at=stamp2,
             b1=ob['heater_on'],pump=ob['pump_on'],b1_kw=ob.get('heater_kw'),pump_kw=ob.get('pump_kw'),
             source=control.get('source') if confirmed else None,mode=mode,
             session=own.get('b1') if live_b1 else None,pump_session=own.get('pump') if live_pump else None,
             manual=bool(confirmed and control.get('manual')),physical_confirmed=live_b1,
             b1_measured_kwh=0.,pump_measured_kwh=0.,b1_estimated_kwh=0.,pump_estimated_kwh=0.)
    # Journal normally runs every 30 s. No interpolation across missing reports,
    # clock changes, state transitions or a changed configuration context.
    if old and old.get('context')==ctx and 0<t-old['at']<20:return summary(s,o,q,t,True)
    if old and old.get('context')==ctx and 20<=t-old['at']<=90 and old.get('b1')==row['b1'] and old.get('pump')==row['pump']:
        secs=t-old['at'];h=secs/3600
        for role,flag,nominal in [('b1','b1',q['heater_kw']),('pump','pump',q['tuv_pump_w']/1000)]:
            if row[flag]:
                key=role+'_kw'
                if finite(row.get(key)) and finite(old.get(key)):
                    row[role+'_measured_kwh']=(row[key]+old[key])*.5*h
                elif row.get(key) is None and old.get(key) is None:
                    row[role+'_estimated_kwh']=nominal*h
        fresh=all(finite(row.get(k)) and finite(old.get(k)) and row[k]>old[k] for k in ('temp1_at','temp2_at'))
        dt1=row['t1']-old['t1'];dt2=row['t2']-old['t2']
        if s['enabled'] and mode=='LIVE' and old.get('mode')=='LIVE' and fresh and abs(dt1)<=3 and abs(dt2)<=3:
            ev=None
            same=live_b1 and old.get('session')==row['session'] and old.get('source')==row['source']
            base=dict(at=t,context=ctx,manual=row['manual'] or old.get('manual') is True,
                      watts_known=finite(row['b1_kw']) and finite(old['b1_kw']) and (not row['pump'] or finite(row['pump_kw']) and finite(old['pump_kw'])))
            # Apparent transfer from observed B2 warming, not a calorimeter.
            if q.get('tuv_b2_type')!='element' and same and live_pump and old.get('pump_session')==row['pump_session']:
                heat=dt2*q['tuv_b2_l']*HEAT_CAPACITY/h+q['tuv_loss_b2_kw']
                if .01<=heat<=min(30,2*q['tuv_transfer_kw']) and dt2>0:
                    ev=dict(base,kind='transfer',session=row['pump_session'],transfer_kw=heat,b1_cooling_c_min=max(0.,-dt1/(secs/60)))
            elif same and not row['pump'] and dt1>0:
                heat=dt1*q['tuv_b1_l']*HEAT_CAPACITY/h
                if 0<heat<=q['heater_kw']*1.1:ev=dict(base,kind='heat',session=row['session'],net_heat_kw=heat)
            elif not row['b1'] and not row['pump'] and dt1<=0 and dt2<=0:
                loss=-dt1*q['tuv_b1_l']*HEAT_CAPACITY/h
                if 0<=loss<=5+q['tuv_draw_kw']:
                    ev=dict(base,kind='idle',session=dt.datetime.fromtimestamp(t,n.TZ).date().isoformat(),combined_loss_b1_kw=loss)
            if ev:s['evidence']=(s['evidence']+[ev])[-MAX_EVIDENCE:]
    s['history']=(s['history']+[row])[-MAX_HISTORY:];s['previous']=row
    put(db,KEY,s)
    return summary(s,o,q,t,True)

def effective(q,learned,mode):
    """AI can become more conservative, never lower the configured protection."""
    if mode!='AI' or not isinstance(learned,dict) or not learned.get('enabled'):return q
    out=dict(q)
    transfer=(learned.get('transfer') or {}).get('value')
    if finite(transfer) and .01<=transfer<=min(30,2*q['tuv_transfer_kw']):
        out['tuv_transfer_kw']=transfer
    cooling=(learned.get('cooling') or {}).get('value')
    if finite(cooling) and cooling>=0:
        start,stop=circulation_thresholds(q)
        safe_stop=max(stop,stop+cooling*2)
        # If not enough safe thermal room, suppress circulation instead of
        # reducing the hard floor or raising the configured maximum.
        safe_start=max(start,safe_stop+q['tuv_temp_hysteresis'])
        if safe_start>=q['tuv_b1_max']:
            out['tuv_b2_enabled']=False;out['tuv_ai_pump_blocked']=True
        else:
            out['tuv_pump_start_below_max']=q['tuv_b1_max']-safe_start
            out['tuv_pump_stop_below_max']=q['tuv_b1_max']-safe_stop
    return out

def configure(j,body,t,mode):
    if j.storage is None or j.storage_fault or j.restore_fault:raise ValueError('Úložiště TUV nedostupné')
    with j.storage.transaction(write=True) as db:
        s=load(db);q=validate(j.options)
        if type(body.get('expected')) is not int or body['expected']!=s['revision']:raise ValueError('Obnov přehled TUV')
        action=body.get('action')
        if action=='learning_enabled' and type(body.get('value')) is bool:s['enabled']=body['value']
        elif action=='learning_reset' and body.get('confirm')=='reset_tuv_learning':
            s['evidence']=[];s['reset_at']=t
        else:raise ValueError('Neplatný požadavek učení TUV')
        s['previous']=None;s['revision']+=1;put(db,KEY,s)
        from .planning_history import write_run,new_id
        write_run(db,dict(calculation_id=new_id(),now=t,mode=mode,trigger='tuv_learning_config',
                  config_revision=j.config_revision,status='completed',result=dict(action=action,revision=s['revision'],enabled=s['enabled']),reason='Výslovná změna učení TUV'))
        return summary(s,j.options,q,t,True)
