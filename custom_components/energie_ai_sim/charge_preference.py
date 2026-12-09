"""One explicitly selected, time-limited soft charge preference.

Stored independently of physical learning and executable approval. Only a
small DP objective preference; never changes HDO, BMS, limits or a command.
"""
import copy
import datetime as dt
import math
from .compare import digest
from .monitoring import get,put
from .planning_history import TZ,new_id,write_run

KEY='charge_interval_preference_v1'
MODEL_KEY='__charge_interval_preference__'

def finite(v):return type(v) in (int,float) and math.isfinite(v)

def load(db):
    value=get(db,KEY,dict(version=1,revision=0,preference=None))
    if not isinstance(value,dict) or value.get('version')!=1 or type(value.get('revision')) is not int or value['revision']<0:
        raise ValueError('Neplatná evidence preference nabíjení')
    p=value.get('preference')
    if p is not None and (not isinstance(p,dict) or p.get('kind')!='prefer_battery_charge' or p.get('status') not in ('saved','cancelled') or
        not isinstance(p.get('id'),str) or not isinstance(p.get('scope'),str) or
        not all(finite(p.get(k)) for k in ('created_at','start_ts','end_ts')) or not p['created_at']<=p['start_ts']<p['end_ts']):
        raise ValueError('Neplatný interval preference nabíjení')
    return value

def scope(options):
    return digest([options.get('entities',{}),options.get('device_registers',{}),
                   options.get('paired'),options.get('hdo_source'),options.get('invert_grid'),options.get('invert_battery')])

def describe(value,options,cfg,now):
    p=copy.deepcopy(value['preference'])
    if p is None:return dict(revision=value['revision'],preference=None,status='none',reason='Preference není nastavena')
    status,reason='active','Čeká na další povolený výpočet plánu'
    if p['status']=='cancelled':status,reason='cancelled','Uživatel zrušil preferenci'
    elif now>=p['end_ts']:status,reason='expired','Konec preferovaného úseku'
    elif p['scope']!=scope(options):status,reason='blocked','Změněné mapování; vyber interval znovu'
    elif not cfg.get('enabled',{}).get('battery_ai'):status,reason='blocked','Baterie AI je vypnutá'
    return dict(revision=value['revision'],preference=p,status=status,reason=reason)

def snapshot(db,options,cfg,now):
    s=describe(load(db),options,cfg,now)
    return dict(revision=s['revision'],preference=s['preference'] if s['status']=='active' else None)

def attach(model,snap):
    out=copy.deepcopy(model)
    if snap and snap.get('preference') is not None:out[MODEL_KEY]=copy.deepcopy(snap['preference'])
    return out

def status(j,cfg,now):
    ready(j)
    with j.storage.transaction() as db:return describe(load(db),j.options,cfg,now)

def ready(j):
    if j.storage is None or j.storage_fault or j.restore_fault or (j.folder/'restore_pending.json').exists():
        raise ValueError('Úložiště preference není dostupné')

def configure(j,cfg,body,now,mode):
    """CAS update and audit in one transaction. One active preference; set replaces it."""
    ready(j)
    action=body.get('action')
    if action not in ('set','cancel') or type(body.get('expected')) is not int:raise ValueError('Neplatná změna preference')
    if action=='set':
        if mode not in ('SIM','LIVE'):raise ValueError('Preferenci vyber v SIM nebo LIVE')
        a,b=body.get('start_ts'),body.get('end_ts')
        horizon=dt.datetime.combine(dt.datetime.fromtimestamp(now,TZ).date()+dt.timedelta(days=2),dt.time(),TZ).timestamp()
        if not finite(a) or not finite(b) or not now<=a<b<=horizon:raise ValueError('Vyber budoucí úsek dnes nebo zítra')
    with j.storage.transaction(write=True) as db:
        value=load(db)
        if value['revision']!=body['expected']:raise ValueError('Preference se změnila; načti ji znovu')
        previous=copy.deepcopy(value['preference'])
        if action=='cancel':
            if previous is None or previous['status']=='cancelled' or body.get('id')!=previous['id']:raise ValueError('Preference není aktuální')
            p=dict(previous,status='cancelled',cancelled_at=now)
        else:
            p=dict(id=new_id(),created_at=now,start_ts=a,end_ts=b,kind='prefer_battery_charge',
                   source='user',status='saved',config_revision=j.config_revision,scope=scope(j.options))
        value=dict(version=1,revision=value['revision']+1,preference=p)
        put(db,KEY,value)
        write_run(db,dict(calculation_id=new_id(),now=now,mode=mode,trigger='charge_interval_preference',
                          config_revision=j.config_revision,status='completed',result=dict(action=action,previous=previous,current=p,revision=value['revision']),
                          reason='Měkká preference, bez fyzického povelu'))
        return describe(value,j.options,cfg,now)

def overlap(p,a,b):
    if not p:return 0.
    return max(0.,min(p['end_ts'],b)-max(p['start_ts'],a))

def report(plan,model,now,hdo=None):
    p=model.get(MODEL_KEY)
    if not p or now>=p['end_ts']:return None
    hours=sum(overlap(p,w['start'],w['end'])/3600 for w in plan.get('windows',[])
              if w['mode']=='charge' and not w.get('conditional') and not w.get('manual'))
    conditional=sum(overlap(p,w['start'],w['end'])/3600 for w in plan.get('windows',[])
                    if w['mode']=='charge' and w.get('conditional') and not w.get('manual'))
    nt=list((hdo or {}).get('windows',[]))
    if (hdo or {}).get('nt') and (hdo or {}).get('current_end'):
        nt.append(dict(start=now,end=hdo['current_end']))
    no_nt=bool(hdo and hdo.get('valid') and not any(overlap(p,w['start'],w['end'])>0 for w in nt))
    kw=(plan.get('charge_availability') or {}).get('available_kw')
    reason=('Plán obsahuje nabíjení v preferovaném úseku' if hours else
            'Pouze podmíněné budoucí nabíjení; čeká na skutečné vstupy' if conditional else
            'Úsek mimo dostupný cenový horizont' if p['start_ts']>=plan.get('horizon_end',0) else
            'Ve vybraném úseku není povolené okno NT' if no_nt else
            'BMS nebo dostupný nabíjecí výkon nepovoluje nabíjení' if finite(kw) and kw<.1 else
            'Nabíjení nevybráno: SOC, ochranný čas NT, priority nebo ekonomika plánu')
    return dict(id=p['id'],start_ts=p['start_ts'],end_ts=p['end_ts'],
                status='applied' if hours else 'conditional' if conditional else 'blocked',
                planned_hours=round(hours,4),conditional_hours=round(conditional,4),reason=reason,model_only=True)
