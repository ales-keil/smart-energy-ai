"""Experimental standalone native runtime for the known Deye/Zappi installation.
One owner, one durable gateway. Existing 2.6.3 bridge is not changed by this module.
Compatible charging and car modes share a durable snapshot with a measured 3 kW gate.
"""
import copy, datetime as dt, math, time
from .automation_modes import sale, battery, car
from .automation_modes.common import CAR, LOW, EXPORT, ZAPPI, PLUG, Decision, nt_ok, value, within, make
from .engine import energy_charge as charge, controller264 as ref, energy_plan_policy as policy
from .mode_coordinator import inject, intents
from . import priority_matrix
from .compare import POWER, state, measured, inputs, n, digest

OVERLAP_W=3000
OVERLAP_STABLE_S=30
OVERLAP_RETRY_S=900


def ownership(raw,opts):
    """Absence of the known legacy controller is mandatory, not a universal lock."""
    from .live import STOP, OWNER, SCRIPT_KEYS, FLAGS
    legacy={STOP,OWNER,'sensor.nt_baterie_plan','input_text.auto_rizeni_zurnal','input_text.fve_prodej_zurnal','input_text.nt_baterie_prodej'}
    legacy.update('script.'+k for k in SCRIPT_KEYS);legacy.update('input_boolean.'+k for k in FLAGS)
    # A dormant standalone toggle cannot issue a device command.
    key='input_boolean.nabijeni_auta_nizky_tarif'
    if state(raw,key)=='off':legacy.discard(key)
    return not opts.get('paired',True) and not any(k in raw for k in legacy)

def current_tariff(raw,t):
    """Return full schedule availability and the independently confirmed live NT interval.

    The reference drops all windows when one future row is invalid. Inspect
    current rows even then, so a live conflict cannot be hidden by that row.
    Never manufacture a forecast from a live countdown.
    """
    h=ref.hdo_info(raw,t)
    if h['conflict'] or not h['live_fresh'] or state(raw,n.NT) not in ('on','off'):
        return False,None
    rows=raw.get(n.HDO_SCHEDULE,{}).get('attributes',{}).get('schedule')
    current=[]
    for row in rows if isinstance(rows,list) else ():
        if not isinstance(row,dict):continue
        start,end=ref.timestamp(row.get('start')),ref.timestamp(row.get('end'))
        if start is not None and end is not None and start<=t<end:
            current.append((start,end,row.get('tariff')))
    calendar=(h['valid'] and len(current)==1 and
              state(raw,n.HDO_SCHEDULE) not in (None,'unknown','unavailable'))
    end=h['current_end']
    if not h['nt'] or end is None or not math.isfinite(end) or end<=t:return calendar,None
    start=None
    if current:
        start,published,tariff=current[0]
        if len(current)!=1 or tariff!='NT' or abs(end-published)>120:return False,None
    # A whole-minute live countdown may be truncated by up to 59 seconds.
    # Use the corroborating clock/schedule boundary in that case, not a
    # fictitious one-minute reduction at each minute transition.
    known=[current[0][1]] if current else []
    if h['clock_end'] is not None:known.append(h['clock_end'])
    if known:
        boundary=min(known)
        if h['remaining']>=1 and abs(h['remaining']-round(h['remaining']))<1e-8 and 0<=boundary-end<60:
            end=boundary
        else:end=min(end,boundary)
    return calendar,(start,end) if end>t else None


def standalone_charge(raw,t,cfg,plan,existing):
    """Resolve the scope of charge-only checks without admitting another owner."""
    from .own_plan import runtime_view
    enabled=cfg['enabled'];p=cfg['parameters']
    if plan is None:return None
    if enabled['manual_charge'] and (p['charge_from']<=t<p['charge_to'] or
                                     (existing and existing.get('owners')==['manual_charge'])):
        return 'manual_charge'
    if enabled['battery_ai'] and (policy.active(runtime_view(plan,t),t).get('mode')=='charge' or
                                  (existing and 'battery_ai' in existing.get('owners',[]) and existing.get('kind') in ('charge','charge_car'))):
        return 'battery_ai'
    return None


def errors(raw,t,opts,cfg,arming=False,*,plan=None,existing=None):
    from .live import ALARMS, CONTROLS, fresh, control_ok, baseline, export_ready, WALL
    from .device_profile import validate_mapped_units
    e=validate_mapped_units(raw,opts);selected=opts.get('entities',{})
    if not ownership(raw,opts):e.append('Konflikt řízení – ověř výhradní správu Deye a Zappi')
    if opts.get('paused') or opts.get('hdo_source')=='manual':e.append('Pozastaveno nebo neověřený ruční HDO pro LIVE')
    expected={'soc':n.SOC,'nt':n.NT,'duration':n.DUR,'schedule':n.HDO_SCHEDULE,'expiry':n.HDO_VALID,'battery':n.BP,'grid':POWER['grid'],'house':POWER['house']}
    if any(not selected.get(k) for k in expected) or opts.get('invert_grid') or opts.get('invert_battery'):e.append('LIVE vyžaduje úplné mapování Deye/HDO, výkony ve W a ověřenou polaritu')
    if any(measured(raw,k,t) is None for k in (n.SOC,n.BP,POWER['grid'],POWER['house'])) or not within(measured(raw,n.SOC,t),0,100) or raw.get(n.SOC,{}).get('attributes',{}).get('unit_of_measurement')!='%':e.append('Chybí živé měření Deye')
    if any(raw.get(k,{}).get('attributes',{}).get('unit_of_measurement')!='W' for k in (n.BP,POWER['grid'],POWER['house'])):e.append('LIVE vyžaduje výkony ve W')
    if any(not fresh(raw,k,t,300) or state(raw,k)!='off' for k in ALARMS):e.append('Alarm nebo nedostupná ochrana Deye')
    calendar,nt=current_tariff(raw,t)
    owner=standalone_charge(raw,t,cfg,plan,existing)
    nt_execution=plan is not None and (owner=='battery_ai' or cfg['enabled']['house_nt'] or cfg['enabled']['auto_nt'])
    if not calendar and (arming or not nt or not nt_execution):
        e.append('HDO není platné nebo aktuální')
    charging=(bool(owner) or (arming and (cfg['enabled']['battery_ai'] or cfg['enabled']['manual_charge']))) and (existing or {}).get('kind')!='sell'
    if any(not control_ok(raw,k,state(raw,k),t) for k in CONTROLS):e.append('Neplatné ovládací registry Deye')
    if not export_ready(raw,t,charging=charging):e.append('Export Surplus není potvrzen')
    wants_car=any(cfg['enabled'][k] for k in ('auto_nt','auto_fve','auto_grid'))
    wallbox=opts.get('wallbox') or ZAPPI in raw or wants_car
    if wallbox:
        if not fresh(raw,ZAPPI,t,180) or state(raw,ZAPPI) not in ('Stopped','Fast') or not fresh(raw,PLUG,t,180) or state(raw,PLUG) not in car.CONNECTED|car.STOPPED_PLUG or not within(value(raw,WALL,t),0,100000) or raw.get(WALL,{}).get('attributes',{}).get('unit_of_measurement')!='W':e.append('Nedostupný nebo neznámý stav Zappi')
        if wants_car and (not opts.get('vehicle') or not selected.get('carsoc') or not selected.get('car') or not selected.get('plug')):e.append('Auto vyžaduje známý profil Zappi a SOC vozidla')
        if wants_car and not {'Stopped','Fast'}<=set(raw.get(ZAPPI,{}).get('attributes',{}).get('options',[])):e.append('Zappi nepodporuje Stopped/Fast')
        if arming and not stopped(raw,t):e.append('Před převzetím musí být Zappi zastavené')
    if arming:e+=baseline(raw,t,charging=charging)
    if not any(cfg['enabled'].values()):e.append('Není povolen žádný režim')
    return list(dict.fromkeys(e))

def control_ok(raw,e,v,t):
    from .live import control_ok as battery_ok, fresh
    if e==ZAPPI:return v in ('Stopped','Fast') and fresh(raw,e,t,180) and v in raw.get(e,{}).get('attributes',{}).get('options',[])
    return battery_ok(raw,e,v,t)

def stopped(raw,t):
    from .live import WALL, fresh
    return ZAPPI not in raw or (fresh(raw,ZAPPI,t,180) and state(raw,ZAPPI)=='Stopped' and within(value(raw,WALL,t),0,100) and fresh(raw,PLUG,t,180) and state(raw,PLUG) in car.STOPPED_PLUG and raw.get(WALL,{}).get('attributes',{}).get('unit_of_measurement')=='W')


def car_flow(raw,t,after):
    from .live import WALL,fresh
    return (state(raw,ZAPPI)=='Fast' and fresh(raw,ZAPPI,t,180) and fresh(raw,PLUG,t,180)
            and state(raw,PLUG) in car.CONNECTED-car.FULL and within(value(raw,WALL,t),101,100000)
            and raw[WALL]['reported']>after and raw[WALL].get('attributes',{}).get('unit_of_measurement')=='W')


def reset_car_guard(mem):
    for key in ('car_safe_since','car_safe_report','last_safe_check','car_safe_mode'):mem.pop(key,None)


def invalidate_observation(mem):
    reset_car_guard(mem)
    for k in ('overlap_since','overlap_report','overlap_last_check'):
        mem.pop(k,None)


async def stop_fault(live,reason):
    """Stop authorizing new work; retain every physical recovery resource."""
    d=live.data
    d['mode']='STOP';d['phase']='restore' if d.get('snapshot') else 'idle'
    invalidate_observation(d.setdefault('native_memory',{}))
    live.status='STOP – '+reason
    await live.persist()


def car_start_safe(raw,t,mem,mode):
    """Independent last-moment gate for a new non-overlap FAST write."""
    since=mem.get('car_safe_since');report=mem.get('car_safe_report')
    return (mem.get('car_safe_mode')==mode and since is not None and report is not None
            and 30<=t-since and 0<=t-mem.get('last_safe_check',-1e20)<=30
            and stopped(raw,t) and car_battery_ready(raw,t) and 0<=t-raw[n.BP]['reported']<=90 and raw[n.BP]['reported']>max(report,since))

def no_grid(raw,t):
    from .live import CHARGING, fresh
    return (all(fresh(raw,k,t,300) and state(raw,k)=='Disabled' for k in CHARGING)
            and fresh(raw,n.BP,t,90) and within(measured(raw,n.BP,t),-100,100000))


def pv_charge_ready(raw,t,*,car_limit=False):
    """Disabled Grid and coherent PV surplus distinguish solar charge from a pending grid command."""
    from .live import CHARGING, fresh
    if any(not fresh(raw,k,t,300) or state(raw,k)!='Disabled' for k in CHARGING):return False
    from .engine.learning_quality import physical, coherent
    readings=[physical(raw,k,t,('W',),-100000,100000,age=90)
              for k in (n.BP,POWER['pv'],POWER['house'],POWER['grid'])]
    if not coherent(*readings):return False
    bp,pv,house,grid=(row[0] for row in readings)
    if not (bp < -100 and house>=0 and pv>=house-bp):return False
    if car_limit:
        if bp < -OVERLAP_W:return False
        # While an owned car is charging it may itself account for grid import.
        wall=physical(raw,POWER['car'],t,('W',),0,100000,age=90)
        if grid>0 and (state(raw,ZAPPI)!='Fast' or not coherent(*readings,wall) or grid>wall[0]):return False
        return True
    return grid<=0


def car_battery_ready(raw,t):
    return no_grid(raw,t) or pv_charge_ready(raw,t,car_limit=True)


def charge_start_ready(raw,t,kind):
    return stopped(raw,t) and (no_grid(raw,t) or pv_charge_ready(raw,t,car_limit=kind in ('car','charge_car')))

def overlap_safe(raw,t,action):
    """All six limits and a fresh measured battery flow, never a register-only approval."""
    from .live import CHARGING,POWERS,fresh,equal
    limit=min(OVERLAP_W,1000*ref.number(action.get('kw'),0))
    return (limit>0 and fresh(raw,n.BP,t,90) and within(measured(raw,n.BP,t),-limit,100000)
            and overlap_registers(raw,t,action)
            and all(fresh(raw,k,t,300) and equal(state(raw,k),action['values'][k]) for k in CHARGING))


def overlap_registers(raw,t,action):
    from .live import POWERS,fresh,equal
    limit=min(OVERLAP_W,1000*ref.number(action.get('kw'),0))
    return limit>0 and all(fresh(raw,k,t,300) and within(value(raw,k,t,300),1,limit)
        and equal(state(raw,k),action['values'][k]) for k in POWERS)


def overlap_readback(raw,t,keys,after):
    """Require a new device report, not a cached matching state."""
    from .live import fresh
    return (ref.number(after) is not None and 0<=t-after
            and all(fresh(raw,k,t,300) and
                    ref.number(raw[k].get('reported'),-1)>after for k in keys))


def overlap_start_safe(raw,t,action,mem):
    from .live import POWERS, CHARGING
    prepared=mem.get('overlap_prepared_at')
    enabled=mem.get('overlap_enabled_at')
    if not overlap_readback(raw,t,POWERS,prepared) or not overlap_readback(raw,t,CHARGING,enabled):
        return False
    since=mem.get('overlap_since');report=mem.get('overlap_report')
    return (since is not None and report is not None and t-since>=OVERLAP_STABLE_S
        and 0<=t-mem.get('overlap_last_check',-1e20)<=30 and stopped(raw,t)
        and overlap_safe(raw,t,action) and raw[n.BP]['reported']>max(report,since))


def house_action(h,t):
    deadline=car.nt_deadline(h,t,5)
    if deadline is None:return None
    # Stable identity from the published schedule, not rounded live countdown.
    end=next((w['end'] for w in h.get('windows',[]) if w['start']<=t<w['end']),deadline+300)
    if h.get('live_nt_end') is not None and not h.get('valid'):end=deadline+300
    return make('house',['house_nt'],{LOW:99},deadline,'house:'+str(int(end//300)))


def live_hdo(raw,t):
    """Add the independently confirmed current interval for execution only."""
    h=ref.hdo_info(raw,t)
    _,interval=current_tariff(raw,t)
    if interval:
        _,end=interval
        h.update(live_nt_end=end,remaining=(end-t)/60,nt=True,live_fresh=True)
    return h


def original_low(raw,existing):
    if existing and LOW in existing.get('values',{}) and existing.get('low_before') is not None:
        result=dict(raw)
        result[LOW]=dict(raw[LOW],state=existing['low_before'])
        return result
    return raw


def charge_proposal(raw,s,t,cfg,settings,plan,existing):
    """Validate charging using the original reserve and keep the approved target."""
    from .live import action_for
    base=original_low(raw,existing)
    kind=(existing or {}).get('kind')
    p=cfg['parameters']
    if cfg['enabled']['manual_charge'] and p['charge_from']<=t<p['charge_to']:
        if not current_tariff(raw,t)[0]:return None,'Ruční nabíjení čeká na platný rozvrh'
        return battery.manual_charge(s,base,t,cfg,continuing=kind in ('charge','charge_car'))
    if cfg['enabled']['battery_ai'] and plan.get('windows'):
        from .own_plan import runtime_view
        inputs=base if policy.active(runtime_view(plan,t),t).get('mode')=='charge' else raw
        a,why=action_for(plan,s,inputs,t,settings,continuing=kind in ('charge','charge_car'),standalone=True)
        if a:return make(a['mode'],['battery_ai'],a['values'],a['end'],'ai:'+a['key'],a['target'],a['kw']),why
        return None,why
    return None,'Čekám podle nastavení'

def limit_charge_window(action,end,t):
    """Keep the physical Deye timer inside the shared transaction deadline."""
    from .live import CHARGING, TIMES, SOCS
    end=math.floor(min(action['end'],end)/60)*60
    if end==action['end']:return True
    here=dt.datetime.fromtimestamp(t,n.TZ)
    starts=[action['values'][k] for k,c in zip(TIMES,CHARGING) if action['values'][c]=='Grid']
    if not starts:return False
    start=dt.datetime.combine(here.date(),dt.time.fromisoformat(min(starts)),n.TZ).timestamp()
    layout=charge.time_layout(start,end,t)
    if not layout:return False
    for i,(clock,ch) in enumerate(layout):
        action['values'][TIMES[i]]=clock
        action['values'][CHARGING[i]]=ch
        if ch=='Grid':action['values'][SOCS[i]]=action['target']
    action['end']=end
    return True


def restrictive_change(old,new):
    """Never continue old setpoints after a tighter target/power has been requested."""
    from .live import POWERS
    if old.get('kind') != new.get('kind'):return True
    ov,nv=old['values'],new['values']
    if set(ov)!=set(nv):return True
    for k in POWERS:
        if k in ov and ref.number(nv[k],-1)<ref.number(ov[k],0):return True
    if old.get('kind') in ('charge','charge_car') and new.get('target',100)<old.get('target',0):return True
    if old.get('kind')=='sell':
        if ref.number(nv.get(LOW),100)>ref.number(ov.get(LOW),0) or ref.number(nv.get(EXPORT),-1)<ref.number(ov.get(EXPORT),0):return True
    return False


def own_action_now(plan,t,action):
    from .own_plan import approved_window,runtime_view
    return bool(action and 'battery_ai' in action.get('owners',[]) and approved_window(plan,policy.active(runtime_view(plan,t),t),t))

def own_power_increase(plan,t,old,new,phase):
    # No in-place increase of an owned physical transaction. Use the same
    # disable/readback/restore/re-arm path as a decrease. Avoid sub-100W churn.
    return (phase=='run' and new is not None and old['key']==new['key']
            and own_action_now(plan,t,new) and old.get('kw') is not None
            and (new.get('kw') or 0)>=old['kw']+.1
            and min(old['end'],new['end'])-t>=300)

def combined(raw,s,t,cd,hd,cfg,settings,plan,mem,existing):
    from .live import POWERS
    if cd.mode not in ('auto_nt','auto_grid','auto_fve') or mem.get('pause_combined_until',0)>t:return None
    kind=(existing or {}).get('kind')
    if existing and kind not in ('charge_car','car','house'):return None
    # An existing car can request a transition, but no battery enable is sent until the
    # old transaction has been restored and a new durable snapshot is committed.
    if kind not in ('charge_car','car') and not charge_start_ready(raw,t,'charge_car'):return None
    if kind=='car' and not car_battery_ready(raw,t):return None
    # The discharge reserve for the car is independent of the approved charge target.
    # Use the saved original register for validation after our own Low SOC write.
    base=original_low(raw,existing)
    p=cfg['parameters']
    a,_=charge_proposal(raw,s,t,cfg,settings,plan,existing)
    if not a or a.get('kind')!='charge':return None
    from .engine.energy_charge import register_power
    vals=dict(a['values']);power=min(OVERLAP_W/1000,a['kw'])
    registers=register_power(raw,POWERS,power,t)
    if registers is None:return None
    power_values,power=registers;vals.update(power_values)
    vals.update(cd.commands);owners=[*a['owners'],cd.mode]
    h=live_hdo(raw,t);end=a['end']
    if cd.mode=='auto_nt':
        deadline=car.nt_deadline(h,t,p['auto_nt_stop'])
        if deadline is None:return None
        end=min(end,deadline)
    if hd.requested:
        vals.update(hd.commands);owners.append(hd.mode)
        # NT/GRID car already owns the same reserve; FVE needs a house deadline.
        if cd.mode=='auto_fve':
            deadline=car.nt_deadline(h,t,5)
            if deadline is None:return None
            end=min(end,deadline)
    if not limit_charge_window(a,end,t):return None
    vals.update({k:v for k,v in a['values'].items() if k not in POWERS})
    end=a['end']
    if end<=t or (kind!='charge_car' and end-t<90):return None
    key='combined:'+a['key']+':'+cd.mode+(':'+hd.mode if hd.requested and cd.mode=='auto_fve' else '')
    out=make('charge_car',owners,vals,end,key,a['target'],power)
    out['low_before']=state(base,LOW) if LOW in vals else None
    return out

def desired(raw,t,opts,cfg,settings,plan,mem,existing=None,completed=()):
    from .live import own_states
    s=inject(own_states(raw,t,opts,settings,cfg),t,cfg);h=live_hdo(raw,t)
    # Hysteresis follows an existing owned action, not an unexecuted proposal.
    mem['previous_car']=next((k for k in (existing or {}).get('owners',[]) if k.startswith('auto_')),None) if state(raw,ZAPPI)=='Fast' else None
    dec=intents(s,t,h,cfg,mem);sd=dec['manual_sale'];hd=dec['house_nt']
    p=cfg['parameters']
    manual=cfg['enabled']['manual_charge'] and p['charge_from']<=t<p['charge_to']
    priority=priority_matrix.resolve({
        **{k:dec[k].requested for k in ('manual_sale','auto_grid','auto_fve','auto_nt','house_nt')},
        'manual_charge':manual,
        'battery_ai':bool(cfg['enabled']['battery_ai'] and plan.get('windows')),
    })
    cd=dec[priority['car']] if priority['car'] else None
    # A new owner never takes an actuator while another owner has an open snapshot.
    if priority['primary']=='manual_sale':
        reset_car_guard(mem)
        if not stopped(raw,t):return None,'Prodej čeká na fyzický STOP Zappi'
        if not no_grid(raw,t):return None,'Prodej čeká na ukončení nabíjení baterie'
        return sale.manual_sale(s,raw,t,cfg,mem,sd,existing)
    # Car gets priority; compatible charge may run at <=3 kW after physical confirmation.
    def wait_car(reason):
        # Preserve an existing reserve or safely establish it while the car
        # waits. Never take over a foreign/running charger or another snapshot.
        if hd.requested and (existing or {}).get('kind')=='house':
            return house_action(h,t),reason
        if hd.requested and existing is None and charge_start_ready(raw,t,'charge'):
            return house_action(h,t),reason+'; mezitím ochrana domácnosti NT'
        return None,reason
    if cd and raw.get(CAR,{}).get('attributes',{}).get('unit_of_measurement')!='%':
        reset_car_guard(mem)
        return wait_car('SOC vozidla nemá ověřenou jednotku %')
    if cd:
        co=combined(raw,s,t,cd,hd,cfg,settings,plan,mem,existing)
        if co and co['key'] not in completed:return co,'Souběh auta a baterie – limit 3 kW'
        if existing and existing.get('kind')=='charge_car':return None,'Ukončuji souběh; nejprve potvrzená obnova'
        if not car_battery_ready(raw,t):
            reset_car_guard(mem)
            return wait_car('Auto čeká na potvrzené vypnutí Grid / skutečný výkon baterie')
        if not existing or existing.get('kind')!='car':
            if not stopped(raw,t):
                reset_car_guard(mem)
                return wait_car('Auto čeká na potvrzený STOP Zappi')
            report=raw[n.BP]['reported']
            if mem.get('car_safe_mode')!=cd.mode or 'car_safe_since' not in mem or t-mem.get('last_safe_check',t)>30 or t<mem['car_safe_since']:
                mem['car_safe_since']=t;mem['car_safe_report']=report;mem['car_safe_mode']=cd.mode
            mem['last_safe_check']=t
            if t-mem['car_safe_since']<30 or report<=max(mem['car_safe_report'],mem['car_safe_since']):return wait_car('Čekám na 30 s nových fyzických měření před FAST')
        # Keep last safe observation current during preparation, never during an unknown FAST transition.
        if existing and existing.get('kind')=='car' and stopped(raw,t):
            if mem.get('car_safe_mode')!=cd.mode or t-mem.get('last_safe_check',-1e20)>30 or t<mem.get('car_safe_since',t):
                reset_car_guard(mem);return None,'Příprava auta ztratila platné potvrzení bezpečného startu'
            mem['last_safe_check']=t
        owners=[cd.mode];vals=dict(cd.commands)
        if hd.requested:owners.append(hd.mode);vals.update(hd.commands)
        end=car.nt_deadline(h,t,p['auto_nt_stop']) if cd.mode=='auto_nt' else t+86400
        if end is None:return None,'Konec platného NT okna'
        if existing and existing.get('kind')=='car':end=min(end,existing['end'])
        if hd.requested and cd.mode=='auto_fve':
            deadline=car.nt_deadline(h,t,5)
            if deadline is None:return None,'Konec ochrany domácnosti'
            end=min(end,deadline)
        out=make('car',owners,vals,end,'car:'+cd.mode+(':'+hd.mode if hd.requested and cd.mode=='auto_fve' else ''))
        out['low_before']=(existing or {}).get('low_before',state(raw,LOW))
        return out,'Auto '+cd.mode
    reset_car_guard(mem);mem.pop('previous_car',None)
    if priority['primary']=='house_nt':
        if not stopped(raw,t):return None,'Domácnost čeká na STOP Zappi mimo vlastnictví'
        house=house_action(h,t)
        a,_=charge_proposal(raw,s,t,cfg,settings,plan,existing)
        if (house and a and a['kind']=='charge'
                and ((existing or {}).get('kind')=='charge' or charge_start_ready(raw,t,'charge'))
                and limit_charge_window(a,house['end'],t)):
            a['values'].update(house['values']);a['owners'].append('house_nt')
            a['key']+=':house_nt'
            a['low_before']=state(original_low(raw,existing),LOW)
            if a['key'] not in completed:return a,'Nabíjení baterie a ochrana domácnosti NT'
        return house,'Domácnost NT'
    if priority['primary']=='manual_charge':
        if not stopped(raw,t):return None,'Ruční nabití čeká na STOP Zappi'
        return charge_proposal(raw,s,t,cfg,settings,plan,existing)
    if priority['primary']=='battery_ai':
        if not stopped(raw,t):return None,'Baterie AI čeká na STOP Zappi'
        return charge_proposal(raw,s,t,cfg,settings,plan,existing)
    car_mode=next((k for k in ('auto_nt','auto_fve','auto_grid') if cfg['enabled'][k]),None)
    return None,dec[car_mode].reason if car_mode else 'Čekám podle nastavení'

def decision_frame(raw,t,opts,cfg,settings,plan,memory,existing=None,*,completed=()):
    """Deterministic decision on explicit inputs, no transport or caller mutation.

    The same frame is used by both execution adapters, including a last-moment
    revalidation. It deliberately does not pretend measurements or ownership.
    """
    mem=copy.deepcopy(memory)
    errs=errors(raw,t,opts,cfg,plan=plan,existing=existing)
    if errs:
        invalidate_observation(mem)
        return dict(action=None,reason='; '.join(errs),blockers=errs,memory=mem)
    action,reason=desired(raw,t,opts,cfg,settings,plan,mem,copy.deepcopy(existing),completed)
    if action and not current_tariff(raw,t)[0]:
        owners=action['owners'];kind=action['kind']
        allowed=(kind in ('charge','charge_car') and 'battery_ai' in owners
                 or kind=='house' or kind=='car' and 'auto_nt' in owners)
        if not allowed:return dict(action=None,reason='HDO: čekám na platný rozvrh',blockers=[],memory=mem)
    return dict(action=action,reason=reason,blockers=[],memory=mem)


async def tick(live):
    """Only Live.send is allowed to perform a service call."""
    from .live import CHARGING, EXPORT, WALL, equal, baseline, fresh
    d=live.data;raw=live.raw();t=time.time();cfg=live.mode_config();opts=live.co.journal.options
    if d.get('snapshot') and (d['mode']!='LIVE' or d['phase']=='restore'):
        await live.restore(raw);return
    if not live.owns_device(raw):
        await stop_fault(live,'KRITICKÉ: ztraceno výhradní vlastnictví');return
    e=errors(raw,t,opts,cfg,plan=d.get('plan'),existing=d.get('action') if d.get('snapshot') else None)
    if e:
        invalidate_observation(d.setdefault('native_memory',{}))
        live.status='; '.join(e)
        if d.get('snapshot'):await stop_fault(live,live.status)
        return
    from .adaptive_runtime import update
    await update(live,raw,t)
    # A rejected adaptive transaction or failed storage write can set STOP.
    # Do not create a new native snapshot after the shared mode has changed.
    if d['mode']!='LIVE' or d['phase']=='restore' or getattr(live,'stop_requested',False):return
    if live.health_errors():
        await stop_fault(live,'Self-check po přepočtu: '+'; '.join(live.health_errors()));return
    raw=live.raw();t=time.time()
    mem=d.setdefault('native_memory',{});old=d.get('action') if d.get('snapshot') else None
    if old and LOW in d['snapshot']:old.setdefault('low_before',d['snapshot'][LOW])
    frame=decision_frame(raw,t,opts,cfg,live.settings(),await live.weekly_plan(raw,t),mem,old,completed=d.get('done',()))
    if getattr(live,'stop_requested',False):return
    mem.clear();mem.update(frame['memory']);action=frame['action'];why=frame['reason'];live.status=why
    if frame['blockers']:
        if old:d['mode']='STOP';d['phase']='restore';await live.persist()
        return
    audit={'owners':(action or {}).get('owners',[]),'kind':(action or {}).get('kind'),'reason':why,'key':(action or {}).get('key')}
    if audit!=getattr(live,'_native_decision',None):
        if not await live.event('native_decision',decision=audit,parameters=cfg['parameters']):
            await stop_fault(live,'audit rozhodnutí nedostupný');return
        live._native_decision=audit
    if getattr(live,'stop_requested',False):return
    if old:
        # Atomic handoff: the household keeps its ORIGINAL Low SOC backup, not 99 %.
        if old['kind']=='house' and action and action['kind'] in ('car','charge','charge_car') and action['values'].get(LOW)==99 and d['phase']=='run' and not live.pending and equal(state(raw,LOW),99):
            await start_action(live,raw,t,opts,cfg,mem,action,retain={LOW:d['snapshot'][LOW]});return
        stop_reason=None
        if t>=old['end']:stop_reason='window_ended'
        elif not action:stop_reason='no_action'
        elif action['key']!=old['key']:stop_reason='window_changed'
        elif action['end']+5<old['end']:stop_reason='deadline_reduced'
        elif old.get('kw') is not None and (action.get('kw') or 0)+.1<old['kw']:stop_reason='power_reduced'
        elif restrictive_change(old,action):stop_reason='limit_reduced'
        elif own_power_increase(d.get('plan',{}),t,old,action,d['phase']):stop_reason='power_increased'
        if stop_reason:
            if old['kind']=='charge':
                if stop_reason=='window_ended':live.status='Skončilo časové okno nabíjení'
                elif stop_reason=='deadline_reduced':live.status='Zkrátil se čas pro nabíjení'
                elif stop_reason in ('power_reduced','limit_reduced'):live.status='Snížil se povolený výkon nebo cíl nabíjení'
            # Always disable first on a tighter limit. If a small power drop
            # interrupted this AI window, leave headroom on its next attempt.
            if (stop_reason=='limit_reduced' and old['kind']=='charge' and action['kind']=='charge'
                    and old.get('owners')==['battery_ai'] and 0<old['kw']-action['kw']<=.1):
                mem['charge_retry']=dict(key=old['key'],until=old['end'],kw=action['kw']-min(.1,action['kw']*.02))
            soc=measured(raw,n.SOC,t)
            if old['kind'] in ('charge','charge_car','sell') and (t>=old['end'] or (soc is not None and old.get('target') is not None and (soc>=old['target'] if old['kind'] in ('charge','charge_car') else soc<=old['target']+1))):
                # A full/empty battery is an observation, not the end of the
                # explicitly selected time. Permit re-evaluation if SOC changes.
                if t>=old['end'] or not own_action_now(d.get('plan',{}),t,old):
                    d.setdefault('done',[]).append(old['key'])
            reset_car_guard(mem);d['phase']='restore';await live.persist();await live.event('native_end_requested',reason=stop_reason,detail=live.status,action=old,proposed_end=(action or {}).get('end'),proposed_kw=(action or {}).get('kw'));return
        # NT/Grid already own Low SOC 99%. House membership can change
        # without touching the charger or extending its committed deadline.
        if old.get('owners')!=action.get('owners') and old['values']==action['values']:
            old['owners']=action['owners'];await live.persist();await live.event('native_owners_changed',owners=old['owners'])
        if d['phase'] in ('prepare','enable') and t-d.get('started',t)>240:
            detail=live.charge_stage() if live.preparing_charge() else live.status
            d['mode']='STOP';d['phase']='restore';live.status='Příprava nepotvrzena do 240 s – '+detail
            await live.persist();await live.event('prepare_timeout',reason=live.status);return
        enable={k:v for k,v in old['values'].items() if k in CHARGING or k in (EXPORT,ZAPPI)};prepare={k:v for k,v in old['values'].items() if k not in enable}
        if d['phase']=='prepare':
            if await live.batch(raw,prepare):
                if old['kind']=='charge_car':mem['overlap_prepared_at']=t
                d['phase']='enable';await live.persist()
        elif d['phase']=='enable':
            if any(not equal(state(raw,k),v) for k,v in prepare.items()):d['mode']='STOP';d['phase']='restore';await live.persist();return
            if old['kind']=='charge_car':
                # Enable only the capped battery first. FAST remains impossible until
                # all limits and 30 seconds of fresh physical power are confirmed.
                from .live import POWERS
                if not overlap_readback(raw,t,POWERS,mem.get('overlap_prepared_at')):return
                if not overlap_registers(raw,t,old):return
                if not await live.batch(raw,{k:v for k,v in enable.items() if k!=ZAPPI}):return
                raw=live.raw();t=time.time();mem.setdefault('overlap_attempt',t)
                mem.setdefault('overlap_enabled_at',t)
                if (not overlap_safe(raw,t,old) or
                    not overlap_readback(raw,t,CHARGING,mem['overlap_enabled_at']) or
                    raw[n.BP]['reported']<=mem['overlap_enabled_at']):
                    for key in ('overlap_since','overlap_report','overlap_last_check'):mem.pop(key,None)
                    if t-mem['overlap_attempt']>=90:
                        mem['pause_combined_until']=t+OVERLAP_RETRY_S;d['phase']='restore';await live.persist();await live.event('overlap_prepare_timeout',action=old)
                    return
                report=raw[n.BP]['reported']
                if 'overlap_since' not in mem or not 0<=t-mem.get('overlap_last_check',-1e20)<=30 or t<mem['overlap_since']:
                    mem['overlap_since']=t;mem['overlap_report']=report;mem['overlap_last_check']=t;await live.persist();return
                mem['overlap_last_check']=t
                if t-mem['overlap_since']<OVERLAP_STABLE_S or report<=max(mem['overlap_report'],mem['overlap_since']):return
                if not await live.batch(raw,{ZAPPI:'Fast'}):return
                d['phase']='run';d['battery_flow_since']=mem['overlap_enabled_at'];d['flow_deadline']=t+300;d['car_flow_since']=t;d['car_flow_deadline']=t+300;await live.persist();await live.event('native_running',action=old);return
            if await live.batch(raw,enable):
                d['phase']='run';d['flow_deadline']=t+300
                if old['kind']=='charge':
                    d['battery_flow_since']=t
                    live.status='Čekám na měřený příkon baterie'
                if old['kind']=='car':d['car_flow_since']=t;d['car_flow_deadline']=t+300
                await live.persist();await live.event('native_running',action=old)
        elif d['phase']=='run':
            if any(not control_ok(raw,k,v,t) or not equal(state(raw,k),v) for k,v in old['values'].items()):
                d['mode']='STOP';d['phase']='restore';live.status='Nesoulad ovládání';await live.persist();return
            if old['kind']=='charge_car' and not overlap_safe(raw,t,old):
                mem['pause_combined_until']=t+OVERLAP_RETRY_S;d['phase']='restore';live.status='Souběh překročil potvrzený limit – obnova';await live.persist();await live.event('overlap_limit',action=old);return
            if old['kind'] in ('car','charge_car'):
                since=d.setdefault('car_flow_since',t)
                if car_flow(raw,t,since):
                    d['car_flow_deadline']=raw[WALL]['reported']+300
                    if not d.get('car_flow_confirmed'):
                        d['car_flow_confirmed']=True;await live.persist();await live.event('car_flow_confirmed',power_w=state(raw,WALL))
                elif t>=d.setdefault('car_flow_deadline',t+300):
                    d['mode']='STOP';d['phase']='restore';live.status='STOP – FAST bez potvrzeného nabíjecího výkonu';await live.persist();await live.event('car_flow_timeout',reason=live.status);return
                else:live.status='FAST potvrzen – čekám na skutečný nabíjecí výkon auta'
            if old['kind'] in ('charge','charge_car','sell'):
                bp=measured(raw,n.BP,t);grid=measured(raw,POWER['grid'],t)
                flow=bp is not None and (bp<-100 if old['kind'] in ('charge','charge_car') else bp>100 and grid is not None and grid<-100)
                report=t
                if old['kind'] in ('charge','charge_car'):
                    # A pre-existing PV sample is not evidence after Grid was enabled.
                    report=ref.number(raw[n.BP].get('reported'),0)
                    flow=flow and d.get('battery_flow_since',d.get('started',t))<report<=t and t-report<300
                if flow:
                    d['flow_deadline']=report+300
                    if old['kind']=='charge':live.status=f'Baterie se nabíjí, měřený příkon {abs(bp):.0f} W'
                elif t>=d.get('flow_deadline',t):
                    d['mode']='STOP';d['phase']='restore';live.status='Skutečný tok nepotvrzen'
                    await live.persist()
                    await live.event('battery_flow_timeout',kind_action=old['kind'],battery_w=bp,grid_w=grid)
                elif old['kind'] in ('charge','charge_car'):
                    live.status='Povel k nabíjení odeslán – baterie zatím nepotvrdila příkon nad 100 W'
        return
    if not action or action['key'] in d.get('done',[]):return
    await start_action(live,raw,t,opts,cfg,mem,action)


async def start_action(live,raw,t,opts,cfg,mem,action,retain=None):
    from .live import baseline
    d=live.data
    if getattr(live,'stop_requested',False) or action['key'] in d.get('done',[]):return
    if retain and (set(retain)!={LOW} or action['values'].get(LOW)!=99):raise ValueError('Neplatné předání ochrany domácnosti')
    if action['kind'] in ('charge','charge_car','car') and not charge_start_ready(raw,t,action['kind']):
        live.status='Čekám na fyzický STOP a ukončení nabíjení před novým převzetím';return
    retry=mem.get('charge_retry')
    if retry and (retry['key']!=action['key'] or t>=retry['until']):
        mem.pop('charge_retry',None)
    elif retry and action['kind']=='charge' and action['owners']==['battery_ai'] and retry['kw']<action['kw']:
        from .live import POWERS
        safe=charge.register_power(raw,POWERS,retry['kw'],t)
        if safe and all(v<=action['values'][k] for k,v in safe[0].items()):
            action['values'].update(safe[0])
            action['kw']=safe[1]
    e=baseline(raw,t,charging=action['kind'] in ('charge','charge_car'))
    if e:live.status='; '.join(e);return
    if any(not control_ok(raw,k,v,t) for k,v in action['values'].items()):live.status='Rozsah / volby zařízení nepodporují plán';return
    if any(not control_ok(raw,k,state(raw,k),t) for k in action['values']):live.status='Chybí platná původní hodnota';return
    # Reference 2.6.4 decides whether an AI battery start is appropriate, then the native gateway applies stricter controls.
    if 'battery_ai' in action.get('owners',[]):
        from .live import own_states
        reference_raw=raw
        if retain:
            reference_raw=dict(raw);reference_raw[LOW]=dict(raw[LOW],state=retain[LOW])
        reference_cfg=copy.deepcopy(cfg)
        # Priority already checked the actual sale request. A future or
        # completed sale is not an active sale owner.
        if action['kind'] in ('charge','charge_car'):reference_cfg['enabled']['manual_sale']=False
        reference_states=inject(own_states(reference_raw,t,opts,live.settings(),reference_cfg),t,reference_cfg)
        model=await live.hass.async_add_executor_job(live.co.journal.model)
        from .live import stop_aware_executor
        from .own_plan import runtime_view
        reference_plan=runtime_view(d.get('plan',{}),t)
        if own_action_now(d.get('plan',{}),t,action):
            # Reference 2.6.4 must see the same live target/power as the
            # native gateway, never the projected SOC/power as an extra cap.
            reference_plan=dict(reference_plan,windows=[dict(w,end_soc=action['target'],power=action['kw']) if w['start']<=t<w['end'] and w['mode']=='charge' else dict(w,power=action['kw']) if w['start']<=t<w['end'] and w['mode']=='sell' else w for w in reference_plan['windows']])
        completed,reference=await stop_aware_executor(live,ref.plan,{'states':copy.deepcopy(reference_states),'now':t,'ai':copy.deepcopy(reference_plan), 'charge_model':copy.deepcopy(model[0])},{})
        if not completed:return
        if action['kind'] in ('charge','charge_car') and reference.get('phase') not in ('prepare','adjust','charge'):
            live.status='Kontrola baterie – '+reference.get('status','Bez požadavku');return
        if action['kind']=='sell' and reference.get('command')!='sale_start':
            live.status='Kontrola baterie – '+reference.get('status','Bez požadavku');return
        if not await live.event('reference_decision',reference=reference):
            await stop_fault(live,'audit referenčního rozhodnutí nedostupný');return
    # Executor/IO may take time. Revalidate without replacing the originally
    # approved intent or taking a snapshot from changed register values.
    weekly_plan=await live.weekly_plan(live.raw(),time.time())
    check=live.raw();now=time.time()
    existing=d.get('action') if d.get('snapshot') else None
    review_mem=copy.deepcopy(mem)
    # Sale action identity uses the first proposal's timestamp. The review
    # must not silently start a second timer, nor commit the timer on failure.
    sale_start=review_mem.get('sale_started',t)
    if 'manual_sale' in action.get('owners',[]):review_mem['sale_started']=sale_start
    frame=decision_frame(check,now,opts,cfg,live.settings(),weekly_plan,review_mem,existing,completed=d.get('done',()))
    candidate=frame['action']
    if (getattr(live,'stop_requested',False) or d['mode']!='LIVE' or live.health_errors() or not live.owns_device(check) or
        frame['blockers'] or not candidate or candidate['key']!=action['key'] or
        restrictive_change(action,candidate) or candidate['end']+5<action['end'] or
        (action['kind'] in ('charge','charge_car','car') and not charge_start_ready(check,now,action['kind'])) or
        baseline(check,now,charging=action['kind'] in ('charge','charge_car')) or any(state(check,k)!=state(raw,k) or not control_ok(check,k,v,now) for k,v in action['values'].items())):
        live.status='Vstupy se změnily před uložením transakce';return
    raw=check;t=now
    for k in ('overlap_since','overlap_report','overlap_attempt','overlap_last_check','overlap_prepared_at','overlap_enabled_at'):mem.pop(k,None)
    if 'manual_sale' in action.get('owners',[]):mem.setdefault('sale_started',sale_start)
    for key in ('car_flow_since','car_flow_deadline','car_flow_confirmed','battery_flow_since'):d.pop(key,None)
    previous=copy.deepcopy(d)
    snap={k:state(raw,k) for k in action['values']};snap.update(retain or {})
    if LOW in snap:action['low_before']=snap[LOW]
    d.update(snapshot=snap,action=action,phase='prepare',started=t)
    try:await live.persist()
    except Exception:
        live.data=previous
        live.data['mode']='STOP';live.data['phase']='restore' if previous.get('snapshot') else 'idle'
        raise
    if not await live.event('native_snapshot',snapshot=d['snapshot'],action=action,retained_house=bool(retain)):
        await stop_fault(live,'audit uložené transakce nedostupný')

def house_handoff(live,raw,snap,t):
    """Keep the same durable Low SOC backup while the house still owns protection.
    No handoff on STOP, error, competing requests, or invalid live inputs.
    """
    from .live import equal, own_states
    d=live.data;cfg=live.mode_config();opts=live.co.journal.options
    if (getattr(live,'stop_requested',False) or d['mode']!='LIVE' or live.error or live.pending or live.health_errors() or LOW not in snap or
        LOW in d.get('native_cancelled_writes',{}) or not equal(state(raw,LOW),99) or
        not cfg['enabled']['house_nt'] or errors(raw,t,opts,cfg,plan=d.get('plan'),existing=d.get('action'))):return None
    s=inject(own_states(raw,t,opts,live.settings(),cfg),t,cfg);h=live_hdo(raw,t)
    dec=intents(s,t,h,cfg,copy.deepcopy(d.get('native_memory',{})))
    if dec['manual_sale'].requested or not dec['house_nt'].requested:return None
    out=house_action(h,t)
    if out:out['low_before']=snap[LOW]
    return out


async def confirmed_car_stop(live,raw,t):
    """Observe STOP continuously; a clock jump, stale data or a gap resets the timer."""
    from .live import WALL
    d=live.data
    if not stopped(raw,t):
        d.pop('native_stop_since',None);d.pop('native_stop_report',None)
        live.status='Čekám na fyzický STOP a pokles výkonu Zappi';return False
    since=d.get('native_stop_since');last=d.get('native_stop_report')
    if since is None or last is None or not 0<=t-last<=30 or t<since:
        d['native_stop_since']=t;d['native_stop_report']=t;await live.persist();return False
    d['native_stop_report']=t
    if t-since<180 or any(raw.get(k,{}).get('reported',0)<=since for k in (ZAPPI,WALL,PLUG)):
        live.status='Čekám na potvrzený STOP Zappi (180 s)';return False
    return True


def restore_dependencies(raw,t,d,entity):
    """Last-moment guard for dependent restoration, never for safe STOP/disable.
    New reads must still confirm safe hardware state immediately before writes.
    """
    from .live import CHARGING, WALL, fresh
    kind=(d.get('action') or {}).get('kind')
    if entity in CHARGING or entity==ZAPPI:return True
    if kind in ('charge','charge_car'):
        if (not overlap_readback(raw,t,CHARGING,d.get('native_disable_since'))
            or any(state(raw,k)!='Disabled' for k in CHARGING)):return False
    if kind in ('car','charge_car'):
        since=d.get('native_stop_since');last=d.get('native_stop_report')
        if since is None or last is None or t-since<180 or not 0<=t-last<=30:return False
        if not stopped(raw,t) or any(raw.get(k,{}).get('reported',0)<=since for k in (ZAPPI,WALL,PLUG)):return False
    if kind=='sell' and entity==LOW:
        if not fresh(raw,EXPORT,t,300) or not within(value(raw,EXPORT,t,300),0,20):return False
    return True


def restored_values_match(raw,t,d,values):
    from .live import equal
    # LOW is a representative dependent resource even when not owned.
    if not restore_dependencies(raw,t,d,LOW):return False
    return all(control_ok(raw,k,v,t) and equal(state(raw,k),v) for k,v in values.items())


async def restore_values(live,raw,snap):
    """Restore only the owned resources, STOP/disable before restoring dependent values."""
    from .live import CHARGING, TIMES, POWERS, SOCS, TOU, GRID, WALL, equal, fresh
    d=live.data;action=d.get('action') or {};kind=action.get('kind');t=time.time();safe={}
    expected={'charge':set(CHARGING+TIMES+POWERS+SOCS+[TOU,GRID])|({LOW} if 'house_nt' in action.get('owners',[]) else set()),'sell':{LOW,EXPORT},'house':{LOW}}.get(kind)
    if kind=='charge_car':expected=set(CHARGING+TIMES+POWERS+SOCS+[TOU,GRID,ZAPPI])|({LOW} if LOW in action.get('values',{}) else set())
    if kind=='car':expected={ZAPPI,LOW} if LOW in action.get('values',{}) else {ZAPPI}
    if not expected or set(snap)!=expected or set(action.get('values',{}))!=expected:raise ValueError('Neplatná záloha samostatného režimu')
    if kind in ('charge','charge_car'):
        if kind=='charge_car' and snap.get(ZAPPI)!='Stopped':raise ValueError('Neplatná záloha Zappi')
        if any(snap[k]!='Disabled' for k in CHARGING):raise ValueError('Neplatná záloha Grid programů')
        # In a combined fault, stop Deye grid charging before waiting for a slow cloud STOP.
        safe={k:'Disabled' for k in CHARGING}
        if kind=='charge_car':safe[ZAPPI]='Stopped'
        if not await live.restore_batch(raw,safe):
            d.pop('native_disable_since',None);d.pop('native_stop_since',None);d.pop('native_stop_report',None);return False
        # All six actual programs must have been reported again after disable.
        if 'native_disable_since' not in d:
            d['native_disable_since']=t;await live.persist();return False
        if any(raw.get(k,{}).get('reported',0)<=d['native_disable_since'] for k in CHARGING):return False
        if kind=='charge_car' and not await confirmed_car_stop(live,raw,t):return False
        vals={k:v for k,v in snap.items() if k not in safe}
    elif kind=='sell':
        if not 0<=ref.number(snap[EXPORT],-1)<=20:raise ValueError('Neplatný původní export')
        export=snap[EXPORT]
        if action.get('owners')==['manual_sale'] and d['mode']=='LIVE' and not live.error:
            try:requested=live.mode_config()['parameters']['sale_after']
            except (ValueError,TypeError,KeyError):requested=None
            if 0<=ref.number(requested,-1)<=20:export=requested
            else:
                d['mode']='STOP'
                await live.event('restore_retry',reason='Neplatný limit po prodeji; obnovuji původní bezpečnou hodnotu')
        if not 0<=ref.number(export,-1)<=20:raise ValueError('Neplatný bezpečný export po prodeji')
        safe={EXPORT:export}
        if not await live.restore_batch(raw,safe):return False
        vals={LOW:snap[LOW]}
    elif kind=='car':
        if snap[ZAPPI]!='Stopped':raise ValueError('Neplatný původní stav Zappi')
        safe={ZAPPI:'Stopped'}
        if not await live.restore_batch(raw,safe):
            d.pop('native_stop_since',None);d.pop('native_stop_report',None);return False
        if not await confirmed_car_stop(live,raw,t):return False
        vals={LOW:snap[LOW]} if LOW in snap else {}
    else:vals=snap
    handoff=house_handoff(live,raw,snap,t) if kind in ('car','charge','charge_car') else None
    if handoff:
        retained={k:v for k,v in vals.items() if k!=LOW}
        if not await live.restore_batch(raw,retained):return False
        check=live.raw();now=time.time()
        if not restored_values_match(check,now,d,{**safe,**retained,LOW:99}):return False
        return house_handoff(live,check,snap,now) or False
    if not await live.restore_batch(raw,vals):return False
    return restored_values_match(live.raw(),time.time(),d,{**safe,**vals})
