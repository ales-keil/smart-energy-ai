"""Native runtime for Deye/Zappi.
One owner, one durable gateway.
Compatible charging and car modes share a durable snapshot with measured import control.
"""
import copy, datetime as dt, math, time
from .runtime_audit import persistent
from .automation_modes import sale, battery, car
from .automation_modes.common import CAR, LOW, EXPORT, ZAPPI, PLUG, Decision, nt_ok, value, within, make
from .engine import energy_charge as charge, nt_baterie as ref, energy_plan_policy as policy
from .mode_coordinator import inject, intents
from . import decision_evidence as evidence
from . import preheat, grid_control, deye_program, priority_matrix, coexistence as shared
from .compare import POWER, state, measured, inputs, n, digest

ZAPPI_MODE_S=180
ZAPPI_ATTEMPTS=3
ZAPPI_TOTAL_S=ZAPPI_MODE_S*ZAPPI_ATTEMPTS
ZAPPI_FLOW_S=180

OVERLAP_STABLE_S=30
OVERLAP_RETRY_S=900
TIMER_RETRIES=2
# The incident showed a rollback about 68 s after a successful HA readback.
TIMER_SETTLE_S=75


def ownership(raw,opts):
    """Only our standalone profile, independent of unrelated HA helpers.
    Actual conflicts are detected by the register baseline, mapping and
    confirmation of each physical write, not by guessing from entity names.
    """
    return not opts.get('paired', False)


def current_tariff(raw,t):
    """Return full schedule availability and the independently confirmed live NT interval.

    The reference drops all windows when one future row is invalid. Inspect
    current rows even then, so a live conflict cannot be hidden by that row.
    Never manufacture a forecast from a live countdown.
    """
    h=ref.live_hdo_info(raw,t)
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


def errors(raw,t,opts,cfg,arming=False,*,plan=None,existing=None,ev_recovery=False):
    from .live import ALARMS, CONTROLS, fresh, control_ok, baseline, export_ready, WALL
    from .device_profile import validate_mapped_units
    e=validate_mapped_units(raw,opts);selected=opts.get('entities',{})
    if not ownership(raw,opts):e.append('Historická konfigurace vyžaduje dokončení obnovy')
    expected={'soc':n.SOC,'battery':n.BP,'grid':POWER['grid'],'house':POWER['house']}
    if any(not selected.get(k) for k in expected) or opts.get('invert_grid') or opts.get('invert_battery'):e.append('LIVE vyžaduje úplné mapování Deye, výkony ve W a ověřenou polaritu')
    # A missing import meter suspends charging the battery. It must not
    # cancel an independently owned FAST. Alarms and BMS remain mandatory.
    retained=(not arming and existing and existing.get('fast_issued')
              and existing.get('kind') in ('car','charge_car') and state(raw,ZAPPI)=='Fast')
    meters=(n.BP,) if retained else (n.BP,POWER['grid'],POWER['house'])
    if any(measured(raw,k,t) is None for k in (n.SOC,*meters)) or not within(measured(raw,n.SOC,t),0,100) or raw.get(n.SOC,{}).get('attributes',{}).get('unit_of_measurement')!='%':e.append('Chybí živé měření Deye')
    if any(raw.get(k,{}).get('attributes',{}).get('unit_of_measurement')!='W' for k in meters):e.append('LIVE vyžaduje výkony ve W')
    if any(not fresh(raw,k,t,300) or state(raw,k)!='off' for k in ALARMS):e.append('Alarm nebo nedostupná ochrana Deye')
    owner=standalone_charge(raw,t,cfg,plan,existing)
    charging=(bool(owner) or (arming and (cfg['enabled']['battery_ai'] or cfg['enabled']['manual_charge']))) and (existing or {}).get('kind')!='sell'
    controls=CONTROLS
    if ev_recovery and not arming:
        from .live import TIMES, POWERS, SOCS
        controls=[k for k in CONTROLS if k not in TIMES+POWERS+SOCS]
    invalid=[k for k in controls if not control_ok(raw,k,state(raw,k),t)]
    if invalid:
        from .device_profile import aliases
        ids=aliases(opts)
        e.append('Neplatné ovládací registry Deye – '+', '.join(f'{ids[k]} = {state(raw,k)}' for k in invalid))
    if arming:e+=baseline(raw,t,charging=charging)
    if arming and not any(cfg['enabled'].values()):e.append('Není povolen žádný režim')
    return list(dict.fromkeys(e))

def control_ok(raw,e,v,t):
    from .live import control_ok as battery_ok, fresh
    if e==ZAPPI:return v in ('Stopped','Fast') and fresh(raw,e,t,180) and v in raw.get(e,{}).get('attributes',{}).get('options',[])
    return battery_ok(raw,e,v,t)

def stop_acknowledged(raw,t,after):
    """The command is acknowledged independently of physical release of the Deye reserve."""
    from .live import WALL,fresh
    return (state(raw,ZAPPI)=='Stopped' and all(fresh(raw,k,t,180) and raw[k]['reported']>after for k in (ZAPPI,WALL))
            and raw[WALL].get('attributes',{}).get('unit_of_measurement')=='W' and within(value(raw,WALL,t),0,5000))


def stop_feedback(raw,t,after=None):
    """Reason a mapped wallbox is not yet physically stopped. No command side effects."""
    from .live import WALL, fresh
    if not fresh(raw,ZAPPI,t,180) or state(raw,ZAPPI)!='Stopped':
        return 'Čekám na režim Stopped ze Zappi'
    if after is not None and raw[ZAPPI]['reported']<=after:
        return 'Čekám na nové hlášení režimu Zappi po STOP'
    if (not fresh(raw,WALL,t,180) or after is not None and raw[WALL]['reported']<=after
            or raw[WALL].get('attributes',{}).get('unit_of_measurement')!='W'):
        return 'Zappi Stopped – čekám na čerstvé měření výkonu ve W'
    if not within(value(raw,WALL,t),0,100):
        watts=value(raw,WALL,t)
        if within(watts,100,5000):
            return f'Zappi vypnuto · měření {watts:g} W, obnova Deye čeká na pokles na 100 W'
        return f'Zappi Stopped – rozporný odběr {watts} W, ověř měření wallboxu'
    if not fresh(raw,PLUG,t,180) or state(raw,PLUG) not in car.STOPPED_PLUG:
        return 'Zappi Stopped – čekám na potvrzení, že zásuvka nenabíjí'
    return None


def stopped(raw,t):
    # A site without a wallbox can still use the battery. An owned car
    # transaction always uses stop_feedback directly and requires the device.
    return ZAPPI not in raw or stop_feedback(raw,t) is None


def car_flow(raw,t,after,preheating=False):
    from .live import WALL,fresh
    return (state(raw,ZAPPI)=='Fast' and fresh(raw,ZAPPI,t,180) and fresh(raw,PLUG,t,180)
            and state(raw,PLUG) in (car.CONNECTED if preheating else car.CONNECTED-car.FULL) and within(value(raw,WALL,t),101,100000)
            and raw[WALL]['reported']>after and raw[WALL].get('attributes',{}).get('unit_of_measurement')=='W')


def reset_car_guard(mem):
    for key in ('car_safe_since','car_safe_report','last_safe_check','car_safe_mode'):mem.pop(key,None)


def invalidate_observation(mem):
    reset_car_guard(mem)
    for k in ('overlap_limits_logged','overlap_since','overlap_report','overlap_last_check'):
        mem.pop(k,None)


async def stop_fault(live,reason):
    """Stop authorizing new work; retain every physical recovery resource."""
    d=live.data
    d['mode']='STOP';d['phase']='restore' if d.get('snapshot') else 'idle'
    invalidate_observation(d.setdefault('native_memory',{}))
    live.status='STOP – '+reason
    await live.persist()
    await live.event('safety_stop',reason_code='safety_stop',reason=reason)


async def notify_once(live,key,message):
    notices=live.data.setdefault('native_memory',{}).setdefault('notices',{})
    if message is None:
        notices.pop(key,None)
        return
    if notices.get(key)==message:return
    notices[key]=message
    await live.persist()
    await live.event('native_notice',scope=key,reason=message,reason_code='action_fault' if key.startswith('fault:') else key)
    delivered=await live.notify_phone('Upozornění',message)
    if not delivered:
        try:
            from homeassistant.components import persistent_notification
            await persistent(live.hass,('action_fault' if key.startswith('fault:') else key),message,title='Smart Energy AI',notification_id='smart_energy_ai_'+digest(key)[:12],live=live)
        except (ImportError,AttributeError):pass


async def action_fault(live,reason,owners=None,*,latch=True,notify=True,code="action_fault"):
    """Stop only the affected operation; keep central LIVE and the recovery snapshot."""
    d=live.data;old=d.get('action') or {};owners=list(owners or old.get('owners',[]))
    release_ev=False
    if old.get('kind')=='charge_car' and d.get('snapshot'):
        from .live import GRID_AMPS
        # A local fault must never latch the other owner. Alarms and common
        # protection failures still require complete recovery.
        if code!='safety_check' and d['mode']=='LIVE' and d['phase']!='restore':
            release_ev=bool(owners) and set(owners)<=set(car_owners(old)) and code in (
                'ev_disconnected','fast_mode_conflict','fast_mode_timeout','ev_data','nt_discharge','preheat_discharge')
            if release_ev:
                old['release_ev']=True
            elif not old.get('release_ev'):
                owners=shared.battery_owners(old)
                old['keep_ev']=True

        # A failed overlap prerequisite must not latch both independent modes.
        if (d.get('phase') in ('prepare','enable') and not old.get('fast_issued')
                and ((live.pending or {}).get('entity')==GRID_AMPS or
                     (d['phase']=='enable' and not overlap_registers(live.raw(),time.time(),old)))):
            d.setdefault('native_memory',{})['pause_combined_until']=time.time()+OVERLAP_RETRY_S
            latch=False
        await register_report(live,live.raw(),'charge_register_fault')
    if latch:
        faults=d.setdefault('native_memory',{}).setdefault('faulted_modes',{})
        for k in owners:faults[k]=reason
    if ZAPPI in d.get('snapshot',{}):old['zappi_stop']=dict(reason_code=code,reason=reason)
    if d.get('snapshot') and not release_ev:d['phase']='restore'
    invalidate_observation(d.setdefault('native_memory',{}))
    live.status=reason
    await live.persist()
    await live.event('native_action_fault',owners=owners,reason=reason,reason_code=evidence.code(reason,code) if code=='action_fault' else code,
                     ev_reason_code=code if car_owners(old) and not old.get('keep_ev') else 'ev_continues' if old.get('keep_ev') else None,
                     battery_reason_code='battery_continues' if release_ev else code if shared.battery_owners(old) else None,
                     measurements=evidence.readings(live,live.raw(),time.time()))
    if notify:await notify_once(live,'fault:'+','.join(owners),reason)


async def register_report(live,raw,event,*,restore=False,house=False):
    """One correlated register image, including settings that needed no write."""
    d=live.data
    original=d['snapshot']
    requested=dict(original if restore else d['action']['values'])
    if house:requested[LOW]=99
    if restore and d['action'].get('keep_ev') and ZAPPI in requested and d.get('mode')=='LIVE':
        requested[ZAPPI]='Fast'
    from .live import MAX_AMPS, GRID_AMPS
    actual={k:state(raw,k) for k in requested}
    actual.update({k:state(raw,k) for k in (MAX_AMPS,GRID_AMPS) if k in raw})
    await live.event(event,snapshot=original,values=requested,restore=restore,
                     register_actual=actual,owners=d['action']['owners'],
                     battery_w=measured(raw,n.BP,time.time()))


def differences(raw,values,t):
    from .live import equal,CONTROLS,GRID_AMPS,MAX_AMPS
    return {k:v for k,v in values.items() if (k in CONTROLS or k in (GRID_AMPS,MAX_AMPS)) and
            (not control_ok(raw,k,v,t) or not equal(state(raw,k),v))}


def timed_ai_charge(action):
    return action['kind'] in ('charge','charge_car') and 'battery_ai' in action['owners']


def timer_retry_count(mem,t):
    retry=mem.get('timer_retry',{})
    return retry['attempt'] if t<retry.get('until',0) else 0


def reverted_timers(live,raw,t,diff):
    """Only previously confirmed clocks returning to this transaction's baseline."""
    from .live import CHARGING,TIMES
    d=live.data
    action=d['action']
    if (not timed_ai_charge(action) or 'timer_prepared_at' not in action or d['phase'] not in ('enable','run')
            or live.pending or not diff or not diff.keys()<=set(TIMES)
            or not live.owns_device(raw) or live.stop_requested):return False
    if d['phase']=='enable' and any(state(raw,k)!='Disabled' for k in CHARGING):return False
    return all(control_ok(raw,k,v,t) and state(raw,k)==d['snapshot'][k]
               and raw[k]['reported']>action['timer_prepared_at'] for k,v in diff.items())


async def retry_program(live,raw,t,diff):
    """Retry one proven rollback, never an arbitrary new setting or current."""
    from .live import CHARGING, SOCS, GRID, TOU, POWERS, equal
    d=live.data
    action=d['action']
    if (action['kind'] not in ('charge','charge_car') or live.pending or live.stop_requested
            or not live.owns_device(raw) or action.get('adjusting') or t>=action['end']
            or not deye_program.valid_window(action,t)):
        return False
    mem=d['native_memory']
    retry=mem.get('program_retry',{})
    key=action.get('battery_key',action['key'])
    if retry.get('key')==key and t<retry['until']:return False
    # Match both the desired image and the durable original. A different
    # third value may be an operator override. Do not retry it.
    if not diff.keys()<=set(CHARGING+SOCS+POWERS+[TOU,GRID,LOW]):return False
    for k,v in diff.items():
        current=state(raw,k)
        if (not control_ok(raw,k,v,t) or not equal(current,d['snapshot'][k])
                or equal(current,v) or raw[k]['reported']<=action.get('timer_prepared_at',d['started'])
                or (k in POWERS and float(current)<float(v))):
            return False
    mem['program_retry']=dict(key=key,until=action['end'])
    # Re-prepare only with all Grid programs off, using the same snapshot.
    # Otherwise disable and obtain a new decision through normal recovery.
    disabled=all(state(raw,k)=='Disabled' for k in CHARGING)
    if disabled and not action.get('fast_issued'):
        d['phase']='prepare'
        for field in ('timer_checked','timer_verified','timer_prepared_at'):
            action.pop(field,None)
        for field in ('battery_flow_confirmed','battery_flow_since','flow_deadline'):
            d.pop(field,None)
        for field in ('overlap_prepared_at','overlap_enabled_at','overlap_limits_logged',
                      'overlap_attempt','overlap_since','overlap_report','overlap_last_check'):
            mem.pop(field,None)
        d['started']=t
        live.status='Návrat registrů Deye na původní hodnoty, ověřuji přípravu'
        await live.persist()
    else:
        await action_fault(live,'Návrat registrů Deye, obnovuji před novým vyhodnocením',
                           shared.battery_owners(action),latch=False,notify=False)
    await live.event('native_register_repair',reason_code='program_rollback',attempt=1,
                     owners=action['owners'],snapshot=d['snapshot'],values=diff,
                     register_actual={k:state(raw,k) for k in diff})
    return True


async def mismatch(live,raw,values,t,reason):
    from .github_diagnostics import register_roles
    raw=live.raw();t=time.time()
    diff=differences(raw,values,t)
    if not diff:
        await live.event('native_register_repair',reason_code='readback_recovered',
                         values=values,owners=live.data['action']['owners'])
        return
    if await retry_program(live,raw,t,diff):return
    roles=register_roles()
    actual={k:state(raw,k) for k in diff}
    reason+=' – '+', '.join(f'{roles[k]} = {actual[k]} → {v}'+(' (ověř dostupnost a rozsah)' if not control_ok(raw,k,v,t) else '') for k,v in diff.items())
    d=live.data
    owners=shared.battery_owners(d['action']) if d['action']['kind']=='charge_car' else d['action']['owners']
    retry=False
    if reverted_timers(live,raw,t,diff):
        _,interval=current_tariff(raw,t)
        if interval:
            # One budget for this NT period, even after a replan or HA restart.
            # Do not replay old commands. The normal restore path disables Grid
            # and confirms the snapshot before a new decision can acquire it.
            mem=d['native_memory']
            attempt=timer_retry_count(mem,t)
            retry=attempt<TIMER_RETRIES
            owners=['battery_ai']
            if retry:
                mem['timer_retry']=dict(attempt=attempt+1,until=interval[1])
                reason=f'Návrat původních časů Deye, opakování {attempt+1}/{TIMER_RETRIES} – '+reason
            else:
                reason='Baterie AI zastavena po dvou opakováních – '+reason
    d['last_register_mismatch']=dict(at=t,values=diff,actual=actual,owners=owners,
                                     reason=reason,run=d.get('run_id'))
    await action_fault(live,reason,owners,latch=not retry,notify=not retry)
    if retry:await live.event('deye_timer_retry',attempt=attempt+1,snapshot=actual,values=diff,until=interval[1])
    await live.event('native_register_mismatch',snapshot=d['snapshot'],register_actual=actual,values=diff,owners=owners)


def register_issues(live):
    """Render only known controls. A UI token never authorizes a client-supplied value."""
    from .live import CHARGING,CONTROLS,TOU,GRID_AMPS,MAX_AMPS
    from .device_profile import aliases
    d=live.data
    if live.corrupt or not live.native_profile():return []
    try:
        raw=live.raw();mapped=aliases(live.co.journal.options)
    except (ValueError,TypeError,KeyError,AttributeError):return []
    t=time.time();rows=[];history=d.get('last_register_mismatch') or {}
    busy=bool(live.pending or live.backup_busy or live.restart_pending or live.maintenance_fault or live.closing or
              getattr(live.co,'configuration_pending',False) or live.stop_requested)
    def row(k,v,source,op=None,at=None,was=None):
        value=state(raw,k)
        item=dict(entity=mapped[k],actual=value,expected=v,source=source,at=at,was=was)
        if op and not busy:
            item.update(operation=op,token=digest([item,k,d.get('run_id'),d.get('started'),op]))
        rows.append(item)
    faults=d.get('native_memory',{}).get('faulted_modes',{})
    can_retry=(d.get('mode')=='LIVE' and d.get('phase')=='idle' and not d.get('snapshot') and not live.error and
               history.get('run')==d.get('run_id') and any(faults.get(k)==history.get('reason') for k in history.get('owners',[])))
    for k,v in history.get('values',{}).items():
        if k in CONTROLS or k in (GRID_AMPS,MAX_AMPS):
            row(k,v,'Při přerušení','retry' if can_retry else None,history['at'],history['actual'].get(k))
            rows[-1]['resolved']=not any(faults.get(owner)==history.get('reason') for owner in history.get('owners',[]))
    if d.get('phase')=='restore' and d.get('native'):
        for k,v in differences(raw,d.get('snapshot',{}),t).items():
            if k==EXPORT and 'manual_sale' in (d.get('action') or {}).get('owners',[]):continue
            allowed=control_ok(raw,k,v,t) and restore_dependencies(raw,t,d,k) and k not in d.get('native_cancelled_writes',{})
            row(k,v,'Obnova zálohy','restore' if allowed else None)
    elif not d.get('snapshot') and d.get('phase')=='idle':
        for k in CONTROLS:
            if k not in raw and not d.get('native'):continue
            if not control_ok(raw,k,state(raw,k),t):
                row(k,'aktuální platné čtení','Ověř napojení')
            elif k in CHARGING and state(raw,k)!='Disabled':
                row(k,'Disabled','Před převzetím','disable' if d['mode']=='LIVE' and d.get('native') and not live.error and not d.get('tuv_owned') and control_ok(raw,k,'Disabled',t) else None)
            elif k==TOU and state(raw,k) not in ('Week','Disabled'):
                row(k,'Week','Ověř časové programy')
    return rows


async def repair_register(live,token):
    from .device_profile import aliases
    from .live import CHARGING
    issue=next((x for x in register_issues(live) if token and x.get('token')==token),None)
    if not issue:raise ValueError('Stav se změnil. Zkontroluj aktuální hodnoty Deye.')
    d=live.data;op=issue['operation'];raw=live.raw();t=time.time()
    k=next(k for k,v in aliases(live.co.journal.options).items() if v==issue['entity'])
    if not live.owns_device(raw) or state(raw,k)!=issue['actual']:raise ValueError('Změnil se registr nebo vlastnictví Deye.')
    if op=='retry':
        # Re-evaluate the *current* plan under the ordinary gate. Never replay old timers or Grid.
        history=d['last_register_mismatch']
        faults=d['native_memory']['faulted_modes']
        if live.health_errors() or errors(raw,t,live.co.journal.options,live.mode_config()):raise ValueError('Ověř měření a ochrany Deye.')
        old=copy.deepcopy(faults)
        for owner in history['owners']:
            if faults.get(owner)==history['reason']:faults.pop(owner)
        try:await live.persist()
        except Exception:d['native_memory']['faulted_modes']=old;raise
        live.status='Znovu ověřuji aktuální plán'
        live._wake.set()
    elif op=='disable':
        if k not in CHARGING or not control_ok(raw,k,'Disabled',t) or live.health_errors():raise ValueError('Vypnutí programu nyní nelze potvrdit.')
        # Explicit administrative disable, recoverable through the normal STOP-only gateway.
        before=copy.deepcopy(d)
        d.update(phase='restore',started=t,snapshot={k:'Disabled'},
                 action=dict(mode='native',kind='disable_program',values={k:'Disabled'},owners=[]))
        try:await live.persist()
        except Exception:live.data=before;raise
        await live.restore(live.raw())
    else:
        # Validate the full snapshot and all interlocks in restore_values, then prioritize this row.
        live._restore_retry.pop(k,None)
        live._priority_restore=k
        try:await live.restore(raw)
        finally:live._priority_restore=None
    await live.event('native_register_repair',entity=k,value=issue['expected'])


def car_owners(action):
    return [k for k in action.get('owners',[]) if k.startswith('auto_')]


def car_data_ok(raw,t,owner=None):
    if owner==preheat.OWNER:
        from .live import WALL
        return (car.fresh_state(raw,PLUG,t) in car.CONNECTED and within(value(raw,WALL,t),0,100000)
                and raw[WALL].get('attributes',{}).get('unit_of_measurement')=='W')
    return within(value(raw,CAR,t),0,100) and car.fresh_state(raw,PLUG,t) in car.CONNECTED


def car_cloud_ok(raw,t):
    from .live import WALL,fresh
    return (fresh(raw,ZAPPI,t,180) and state(raw,ZAPPI) in ('Fast','Stopped')
            and car.fresh_state(raw,PLUG,t) in car.CONNECTED|car.STOPPED_PLUG
            and within(value(raw,WALL,t),0,100000))


def zappi_inputs(live,raw,t):
    """Private decision evidence. Distinguish missing readings from zero watts."""
    from .live import WALL
    action=live.data.get('action') or {}
    owner=next(iter(car_owners(action)),None)
    cfg=preheat.config(live)
    plug=car.fresh_state(raw,PLUG,t)
    return dict(owner=owner,season=cfg.get('preheat_season'),actual_mode=state(raw,ZAPPI),plug=plug,
                connected=plug in car.CONNECTED if plug in car.CONNECTED|car.STOPPED_PLUG else None,
                ev_soc=value(raw,CAR,t),target_soc=cfg['parameters'].get(f'{owner}_target'),
                enabled=cfg['enabled'].get(owner),nt=state(raw,n.NT),end=action.get('end'),
                power_w=value(raw,WALL,t) if raw.get(WALL,{}).get('attributes',{}).get('unit_of_measurement')=='W' else None)


def stop_cause(live,raw,t,code,detail):
    """Keep the original reason through multi-step Deye restoration and retries."""
    old=live.data.get('action') or {}
    owner=next(iter(car_owners(old)),None)
    cfg=preheat.config(live)
    if code=='window_ended':detail='Skončilo časové okno akce'
    if owner and code in ('no_action','window_changed','request_ended'):
        decision=car.evaluate(owner,raw,t,live_hdo(raw,t),cfg,copy.deepcopy(live.data.get('native_memory',{})))
        if not cfg['enabled'][owner]:code,detail='mode_disabled',decision.reason
        elif not decision.requested:
            detail=decision.reason
            if owner==preheat.OWNER:code='ev_disconnected'
            elif within(value(raw,CAR,t),cfg['parameters'][owner+'_target'],100):code='target_reached'
            elif car.fresh_state(raw,PLUG,t) in car.FULL:code='vehicle_full'
            else:code='request_ended'
    old['zappi_stop']=dict(reason_code=code,reason=detail)


def fast_acknowledged(raw,t,p):
    first=p.get('first',p['at'])
    return car.fresh_state(raw,ZAPPI,t,ZAPPI_MODE_S)=='Fast' and raw[ZAPPI]['reported']>first


async def fast_confirmed(live,raw,t,old,p=None):
    """One transition for both car owners, including an already satisfied request."""
    d=live.data
    mem=d['native_memory']
    live.pending=None
    d.update(phase='run',car_flow_since=t,car_flow_deadline=t+ZAPPI_FLOW_S)
    mem['car_active_key']=old['key']
    mem['fast_command_id']=p.get('id') if p else None
    mem.pop('car_conflict_since',None)
    if old['kind']=='charge_car':
        d.update(battery_flow_since=mem['overlap_enabled_at'],flow_deadline=t+300)
    live.status='FAST potvrzen – čekám na odběr auta'
    await live.persist()
    await live.event('confirmed',entity=ZAPPI,value='Fast',reason_code='fast_confirmed' if p else 'already_fast',
                     command_id=p.get('id') if p else None,latency_s=t-p.get('first',p['at']) if p else 0,
                     **zappi_inputs(live,raw,t))
    await live.event('native_running',action=old)


async def observe_fast(live,raw,t,old):
    """A missing load is informational. Only a sustained mode conflict is a fault."""
    d=live.data
    mem=d['native_memory']
    since=d.setdefault('car_flow_since',t)
    if car.fresh_state(raw,ZAPPI,t,ZAPPI_MODE_S)!='Fast':
        if t-mem.setdefault('car_conflict_since',t)>=ZAPPI_MODE_S:
            await action_fault(live,f'Zappi: rozpor režimu FAST {ZAPPI_MODE_S} s',car_owners(old),code='fast_mode_conflict')
            return False
        live.status='Zappi – čekám na potvrzení režimu FAST'
        return True
    mem.pop('car_conflict_since',None)
    if car_flow(raw,t,since,preheat.OWNER in old['owners']):
        if not d.get('car_flow_confirmed'):
            d['car_flow_confirmed']=True
            await live.persist()
            await live.event('car_flow_confirmed',reason_code='ev_drawing',elapsed_s=t-since,
                             **zappi_inputs(live,raw,t))
    else:
        live.status='FAST potvrzen – čekám na odběr auta'
        if not d.get('car_flow_confirmed') and t>=d.get('car_flow_deadline',since+ZAPPI_FLOW_S):
            live.status='FAST potvrzen – odběr auta zatím nepotvrzen'
            if not old.get('flow_timeout_logged'):
                old['flow_timeout_logged']=True
                await live.persist()
                await live.event('zappi_flow_timeout',reason_code='ev_draw_unconfirmed',requested_mode='Fast',
                                 elapsed_s=t-since,timeout_s=ZAPPI_FLOW_S,reason=live.status,
                                 **zappi_inputs(live,raw,t))
    return True


def retry_fast_ready(raw,t,old,mem,owner):
    """Retry the already approved goal using live physical observations, not the cloud acknowledgement."""
    from .live import WALL
    quiet=within(value(raw,WALL,t),0,100) and raw.get(WALL,{}).get('attributes',{}).get('unit_of_measurement')=='W'
    mode=state(raw,ZAPPI)
    if not quiet or not car.can_wait_for_fast(raw,t,owner) or mode not in ('Stopped','unknown','unavailable',None):
        return False
    if old['kind']=='charge_car':return overlap_safe(raw,t,old)
    since=mem.get('car_safe_since',t);report=mem.get('car_safe_report',t)
    return (car_battery_ready(raw,t) and mem.get('car_safe_mode')==owner and t-since>=30
            and 0<=t-mem.get('last_safe_check',-1e20)<=30 and raw[n.BP]['reported']>max(since,report))


async def wait_fast(live,raw,t,cfg,old):
    """An accepted cloud request is not a new start. Preserve its intent until readback."""
    d=live.data;p=live.pending;mem=d.setdefault('native_memory',{});owners=car_owners(old)
    if t-p['at']>=ZAPPI_MODE_S or t-p.get('first',p['at'])>=ZAPPI_TOTAL_S:
        raw=live.raw();t=time.time()
        problems=errors(raw,t,live.co.journal.options,cfg,plan=d.get('plan'),existing=old)
        if problems:
            await action_fault(live,'; '.join(problems),owners,latch=False,code='safety_check');return
    if not owners or any(not cfg['enabled'][k] for k in owners) or t>=old['end']:
        stop_cause(live,raw,t,'window_ended' if t>=old['end'] else 'mode_disabled','Konec okna nebo vypnutý režim auta')
        d['phase']='restore';await live.persist();return
    owner=owners[0]
    h=live_hdo(raw,t)
    if owner=='auto_nt' and (live.co.journal.options.get('hdo_source')=='manual' or not nt_ok(h,cfg['parameters']['auto_nt_stop'])):
        await action_fault(live,'Auto NT: chybí potvrzený NT nebo skončilo NT',owners,latch=False,notify=False);return
    if car.fresh_state(raw,PLUG,t)=='EV Disconnected':
        await action_fault(live,'Auto je odpojené',owners,latch=False,notify=False,code='ev_disconnected');return
    if car_data_ok(raw,t,owner):
        mem.pop('car_data_bad_since',None)
        decision=car.evaluate(owner,raw,t,h,cfg,mem)
        if not decision.requested:
            stop_cause(live,raw,t,'request_ended',decision.reason)
            d['phase']='restore';await live.persist();return
    else:
        since=mem.setdefault('car_data_bad_since',t)
        if t-since>=90:
            await action_fault(live,'Auto: data vozidla nedostupná 90 s',owners,latch=False,code='ev_data');return
    if old['kind']=='charge_car' and not overlap_safe(raw,t,old):
        await action_fault(live,'Souběh: nepotvrzený výkon baterie',owners,latch=False);return
    if any(not control_ok(raw,k,v,t) or not _equal(state(raw,k),v) for k,v in old['values'].items() if k!=ZAPPI):
        await action_fault(live,'Příprava auta: změněné registry Deye',owners,latch=False);return
    if old['kind']=='car' and not car_battery_ready(raw,t):
        await action_fault(live,'Auto: není potvrzen bezpečný stav baterie',owners,latch=False);return
    # Keep fresh observations for retry revalidation; a stale/gapped observation
    # cannot authorize a new FAST write.
    from .live import WALL
    if old['kind']=='car' and car_battery_ready(raw,t) and within(value(raw,WALL,t),0,100) and car.can_wait_for_fast(raw,t,owner):
        if mem.get('car_safe_mode')!=owner or not 0<=t-mem.get('last_safe_check',-1e20)<=30:
            mem.update(car_safe_mode=owner,car_safe_since=t,car_safe_report=raw[n.BP]['reported'])
        mem['last_safe_check']=t
    if fast_acknowledged(raw,t,p):
        await fast_confirmed(live,raw,t,old,p);return
    elapsed=t-p.get('first',p['at'])
    if elapsed>=ZAPPI_TOTAL_S:
        reason=f"Zappi nepotvrdilo Fast do {ZAPPI_TOTAL_S} s (pokusy: {p.get('attempts',1)})"
        await live.event('zappi_mode_timeout',reason_code='fast_mode_timeout',reason=reason,requested_mode='Fast',
                         command_id=p.get('id'),elapsed_s=elapsed,timeout_s=ZAPPI_TOTAL_S,**zappi_inputs(live,raw,t))
        await action_fault(live,reason,owners,code='fast_mode_timeout');return
    if (p.get('attempts',1)<ZAPPI_ATTEMPTS and t-p['at']>=ZAPPI_MODE_S and car_data_ok(raw,t,owner)
            and retry_fast_ready(raw,t,old,mem,owner) and not live.stop_requested and not live.health_errors()):
        p.update(at=t,attempts=p.get('attempts',1)+1)
        await live.persist()
        await live.event('command',entity=ZAPPI,value='Fast',command_id=p.get('id'),attempt=p['attempts'],
                         reason_code='fast_retry',elapsed_s=elapsed,timeout_s=ZAPPI_MODE_S,**zappi_inputs(live,raw,t))
        plan=await live.weekly_plan(raw,t)
        check=live.raw();now=time.time()
        if live.stop_requested or d['mode']!='LIVE':return
        # A late acknowledgement during the audit is success, never a failed start.
        frame=decision_frame(check,now,live.co.journal.options,preheat.config(live),live.settings(),plan,mem,old,completed=d.get('done',()))
        a=frame['action']
        if fast_acknowledged(check,now,p):
            # Leave confirmation to the normal guarded path if other inputs
            # changed while we awaited storage. Do not retry or cancel here.
            if (live.owns_device(check) and not live.health_errors() and not frame['blockers']
                    and a and a['key']==old['key'] and now<old['end'] and not restrictive_change(old,a)):
                await fast_confirmed(live,check,now,old,p)
            return
        if not car_data_ok(check,now,owner):return
        if (not live.owns_device(check) or live.health_errors() or now>=old['end'] or frame['blockers']
                or not a or a['key']!=old['key'] or restrictive_change(old,a)
                or any(not _equal(state(check,k),v) for k,v in old['values'].items() if k!=ZAPPI)):
            stop_cause(live,check,now,'retry_blocked',frame['reason'])
            d['phase']='restore';await live.persist();return
        # A plug or meter in transition cannot authorize another write.
        if not retry_fast_ready(check,now,old,mem,owner):return
        try:await live.deliver(ZAPPI,'Fast')
        except Exception as exc:await live.event('native_notice',scope='zappi',reason=str(exc))
    live.status=f"Zappi: čekám na Fast, pokus {p.get('attempts',1)}/{ZAPPI_ATTEMPTS}"
    await live.event('zappi_wait',requested_mode='Fast',reason_code='wait_fast',attempt=p.get('attempts',1),
                     elapsed_s=elapsed,timeout_s=ZAPPI_TOTAL_S,**zappi_inputs(live,raw,t))


def _equal(a,b):
    from .live import equal
    return equal(a,b)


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
    limit=1000*ref.number(action.get('kw'),0)
    return (limit>0 and fresh(raw,n.BP,t,90) and within(measured(raw,n.BP,t),-limit,100000)
            and overlap_registers(raw,t,action)
            and all(fresh(raw,k,t,300) and equal(state(raw,k),action['values'][k]) for k in CHARGING))


def grid_current(raw,t,watts):
    """Floor the DC current to an advertised HA step. Never raise an existing limit."""
    from .live import GRID_AMPS,MAX_AMPS
    from decimal import Decimal
    initial=state(raw,GRID_AMPS)
    if not control_ok(raw,GRID_AMPS,initial,t):return None
    bms=charge.read(raw,t)
    if bms['bms_kw'] is None or bms['bms_kw']<=0 or watts<=0:return None
    attrs=raw[GRID_AMPS]['attributes']
    lo,step,volts,amps,power=(Decimal(str(float(x))) for x in
                            (attrs['min'],attrs['step'],bms['voltage_v'],initial,watts))
    top=min(amps,power/volts,Decimal(str(bms['bms_current_a'])))
    if bms['bms_max_a'] is not None:top=min(top,Decimal(str(bms['bms_max_a'])))
    if MAX_AMPS in raw:
        maximum=state(raw,MAX_AMPS)
        if not control_ok(raw,MAX_AMPS,maximum,t):return None
        top=min(top,Decimal(str(ref.number(maximum))))
    if top<lo:return None
    target=lo+((top-lo)//step)*step
    if target*volts<100 or target*volts>power:return None
    return float(target) if control_ok(raw,GRID_AMPS,float(target),t) else None


def overlap_registers(raw,t,action):
    from .live import POWERS,GRID_AMPS,fresh,equal
    limit=1000*ref.number(action.get('kw'),0)
    amps=ref.number(action['values'].get(GRID_AMPS))
    if (amps is None or not control_ok(raw,GRID_AMPS,amps,t)
            or ref.number(state(raw,GRID_AMPS))!=amps):return False
    if action.get('grid_limited'):
        ceiling=grid_current(raw,t,limit)
        if ceiling is None or amps>ceiling:return False
    return limit>0 and all(fresh(raw,k,t,300) and within(value(raw,k,t,300),1,limit)
        and equal(state(raw,k),action['values'][k]) for k in POWERS)


def overlap_readback(raw,t,keys,after):
    """Require a new device report, not a cached matching state."""
    from .live import fresh
    return (ref.number(after) is not None and 0<=t-after
            and all(fresh(raw,k,t,300) and
                    ref.number(raw[k].get('reported'),-1)>after for k in keys))


def overlap_start_safe(raw,t,action,mem):
    from .live import OVERLAP_LIMITS, CHARGING
    prepared=mem.get('overlap_prepared_at')
    enabled=mem.get('overlap_enabled_at')
    if not overlap_readback(raw,t,OVERLAP_LIMITS,prepared) or not overlap_readback(raw,t,CHARGING,enabled):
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
    h=ref.live_hdo_info(raw,t)
    _,interval=current_tariff(raw,t)
    if not interval:h.update(nt=False,live_fresh=False,live_nt_end=None)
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
    from .live import OVERLAP_LIMITS
    if old.get('kind') != new.get('kind'):return True
    ov,nv=old['values'],new['values']
    if set(ov)!=set(nv):return True
    for k in OVERLAP_LIMITS:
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
    from .live import POWERS,GRID_AMPS
    if cd.mode not in (preheat.OWNER,'auto_nt','auto_grid','auto_fve') or mem.get('pause_combined_until',0)>t:return None
    kind=(existing or {}).get('kind')
    if existing and kind not in ('charge_car','car','house','charge'):return None
    # An existing car can request a transition, but no battery enable is sent until the
    # old transaction has been restored and a new durable snapshot is committed.
    if kind=='charge' and (not stopped(raw,t) or existing.get('adjusting')
                           or not control_ok(raw,ZAPPI,'Fast',t)):return None
    if kind not in ('charge_car','car','charge') and not charge_start_ready(raw,t,'charge_car'):return None
    if kind=='car' and (not car_battery_ready(raw,t) or not shared.ev_ready(raw,t,existing)):return None
    # The discharge reserve for the car is independent of the approved charge target.
    # Use the saved original register for validation after our own Low SOC write.
    base=original_low(raw,existing)
    p=cfg['parameters']
    a,_=charge_proposal(raw,s,t,cfg,settings,plan,existing)
    if not a or a.get('kind')!='charge':return None
    # Merely starting a wallbox never authorizes lowering either current.
    amps=state(raw,GRID_AMPS)
    if not control_ok(raw,GRID_AMPS,amps,t):return None
    vals={GRID_AMPS:amps,**a['values']}
    power=a['kw']
    vals.update(cd.commands);owners=[*a['owners'],cd.mode]
    # Device timers belong to the battery plan, never to the EV deadline.
    h=live_hdo(raw,t)
    ev_end=car.nt_deadline(h,t,p['auto_nt_stop']) if cd.mode=='auto_nt' else t+86400
    if ev_end is None:return None
    if kind=='charge_car' and cd.mode in existing['owners'] and cd.mode!=preheat.OWNER:
        ev_end=min(ev_end,existing.get('ev_end',ev_end))
        if t>=ev_end:return None
    if hd.requested:
        vals.update(hd.commands);owners.append(hd.mode)
        deadline=car.nt_deadline(h,t,5)
        if deadline is None or not limit_charge_window(a,deadline,t):return None
    vals.update({k:v for k,v in a['values'].items() if k not in POWERS})
    # A running TOU charge owns the reserve until the battery releases it.
    if cd.mode==preheat.OWNER:vals[LOW]=99
    end=a['end']
    if end<=t or (kind!='charge_car' and min(end,ev_end)-t<90):return None
    key='combined:'+a['key']+':'+cd.mode+(':'+hd.mode if hd.requested and cd.mode=='auto_fve' else '')
    out=make('charge_car',owners,vals,end,key,a['target'],power)
    out.update(ev_end=ev_end,battery_key=a['key'])
    out['low_before']=state(base,LOW) if LOW in vals else None
    return out

def desired(raw,t,opts,cfg,settings,plan,mem,existing=None,completed=(),choices=None):
    from .live import own_states
    s=inject(own_states(raw,t,opts,settings,cfg),t,cfg);h=live_hdo(raw,t)
    # Hysteresis follows an existing owned action, not an unexecuted proposal.
    mem['previous_car']=next((k for k in (existing or {}).get('owners',[]) if k.startswith('auto_')),None) if state(raw,ZAPPI)=='Fast' or mem.get('car_active_key')==(existing or {}).get('key') and existing else None
    dec=intents(s,t,h,cfg,mem);sd=dec['manual_sale'];hd=dec['house_nt']
    p=cfg['parameters']
    manual=cfg['enabled']['manual_charge'] and p['charge_from']<=t<p['charge_to']
    priority=priority_matrix.resolve({
        **{k:dec[k].requested for k in ('manual_sale','auto_grid','auto_fve','auto_nt','house_nt')},
        'manual_charge':manual,
        'battery_ai':bool(cfg['enabled']['battery_ai'] and plan.get('windows')),
    })
    if choices is not None:
        for mode,item in dec.items():
            choices[mode]=dict(requested=item.requested,reason=item.reason,
                               reason_code=evidence.code(item.reason,mode if item.requested else 'wait_condition'))
        choices['manual_charge']=dict(requested=manual,reason_code='manual_charge' if manual else 'wait_condition')
        choices['battery_ai']=dict(enabled=cfg['enabled']['battery_ai'],available=bool(plan.get('windows')))
    cd=dec[priority['car']] if priority['car'] else None
    if dec.get(preheat.OWNER) and dec[preheat.OWNER].requested:
        cd=dec[preheat.OWNER]
    heating=cd and cd.mode==preheat.OWNER
    from .live import WALL
    quiet=stopped(raw,t) or (existing and existing.get('kind') not in ('car','charge_car')
        and state(raw,ZAPPI) in (None,'unknown','unavailable')
        and within(value(raw,WALL,t),0,100) and raw.get(WALL,{}).get('attributes',{}).get('unit_of_measurement')=='W')
    # A new owner never takes an actuator while another owner has an open snapshot.
    if priority['primary']=='manual_sale':
        reset_car_guard(mem)
        if not quiet:return None,'Prodej čeká na fyzický STOP Zappi'
        if not no_grid(raw,t):return None,'Prodej čeká na ukončení nabíjení baterie'
        return sale.manual_sale(s,raw,t,cfg,mem,sd,existing)
    # This permits a proposal only. The gateway must still confirm physical
    # STOP before increasing power or starting a new battery program.
    if existing and existing['kind']=='charge_car':
        quiet=True
        if existing.get('release_ev') or (not heating and t>=existing.get('ev_end',float('inf'))):cd=None
    if existing and existing.get('adjusting')=='leave':cd=None
    # The wallbox keeps priority. Import control only targets the battery.
    def wait_car(reason):
        # Preserve an existing reserve or safely establish it while the car
        # waits. Never take over a foreign/running charger or another snapshot.
        if hd.requested and (existing or {}).get('kind')=='house':
            return house_action(h,t),reason
        if hd.requested and existing is None and charge_start_ready(raw,t,'charge'):
            return house_action(h,t),reason+'; mezitím ochrana domácnosti NT'
        return None,reason
    if heating:
        if (not (opts.get('vehicle') or opts.get('wallbox')) or not car_data_ok(raw,t,cd.mode)
                or not all(opts.get('entities',{}).get(k) for k in ('car','plug'))):
            cd=None
    elif cd and (not opts.get('vehicle') or not all(opts.get('entities',{}).get(k) for k in ('carsoc','car','plug'))):
        cd=None
    if cd and not heating and raw.get(CAR,{}).get('attributes',{}).get('unit_of_measurement')!='%':
        reset_car_guard(mem)
        if not existing or existing['kind'] not in ('charge','charge_car'):
            return wait_car('SOC vozidla nemá ověřenou jednotku %')
        cd=None
    if cd:
        co=combined(raw,s,t,cd,hd,cfg,settings,plan,mem,existing)
        if co and co['key'] not in completed and co['battery_key'] not in completed:return co,'Souběh auta a baterie'
        if existing and existing.get('kind')=='charge_car':return None,'Ukončuji nabíjení baterie, ověřuji požadavek auta'
        if existing and existing['kind']=='charge' and quiet:
            # Missing overlap capability must not interrupt a valid Grid program.
            a,reason=charge_proposal(raw,s,t,cfg,settings,plan,existing)
            if a and a['kind']=='charge':
                if hd.requested:
                    house=house_action(h,t)
                    if not house or not limit_charge_window(a,house['end'],t):return None,reason
                    a['owners'].append('house_nt');a['key']+=':house_nt'
                return a,reason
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
        if existing and existing.get('kind')=='car' and stopped(raw,t) and mem.get('car_active_key')!=existing.get('key'):
            if mem.get('car_safe_mode')!=cd.mode or t-mem.get('last_safe_check',-1e20)>30 or t<mem.get('car_safe_since',t):
                reset_car_guard(mem);return None,'Příprava auta ztratila platné potvrzení bezpečného startu'
            mem['last_safe_check']=t
        owners=[cd.mode];vals=dict(cd.commands)
        if heating:
            # Preserve a higher original reserve. Never use our own winter/NT write as the floor.
            vals[LOW]=max(vals[LOW],float(state(original_low(raw,existing),LOW)))
        else:
            if h.get('nt'):vals[LOW]=99
            if hd.requested:owners.append(hd.mode);vals.update(hd.commands)
            if (LOW not in vals and LOW in (existing or {}).get('values',{})
                    and existing.get('low_before') is not None and existing.get('kind')=='car'):
                vals[LOW]=existing['low_before']
        end=car.nt_deadline(h,t,p['auto_nt_stop']) if cd.mode=='auto_nt' else t+86400
        if end is None:return None,'Konec platného NT okna'
        if existing and existing.get('kind')=='car' and cd.mode in existing['owners'] and not heating:end=min(end,existing['end'])
        if hd.requested and cd.mode=='auto_fve':
            deadline=car.nt_deadline(h,t,5)
            if deadline is None:return None,'Konec ochrany domácnosti'
            end=min(end,deadline)
        out=make('car',owners,vals,end,'car:'+cd.mode+(':'+hd.mode if hd.requested and cd.mode=='auto_fve' else ''))
        out['low_before']=(existing or {}).get('low_before',state(raw,LOW))
        return out,'Předehřev auta' if heating else 'Auto '+cd.mode
    reset_car_guard(mem);mem.pop('previous_car',None)
    if priority['primary']=='house_nt':
        if not quiet:return None,'Domácnost čeká na STOP Zappi mimo vlastnictví'
        house=house_action(h,t)
        a,_=charge_proposal(raw,s,t,cfg,settings,plan,existing)
        if (house and a and a['kind']=='charge'
                and ((existing or {}).get('kind') in ('charge','charge_car') or charge_start_ready(raw,t,'charge'))
                and limit_charge_window(a,house['end'],t)):
            a['values'].update(house['values']);a['owners'].append('house_nt')
            a['key']+=':house_nt'
            a['low_before']=state(original_low(raw,existing),LOW)
            if a['key'] not in completed:return a,'Nabíjení baterie a ochrana domácnosti NT'
        return house,'Domácnost NT'
    if priority['primary']=='manual_charge':
        if not quiet:return None,'Ruční nabití čeká na STOP Zappi'
        return charge_proposal(raw,s,t,cfg,settings,plan,existing)
    if priority['primary']=='battery_ai':
        if not quiet:return None,'Baterie AI čeká na STOP Zappi'
        return charge_proposal(raw,s,t,cfg,settings,plan,existing)
    car_mode=next((k for k in ('auto_nt','auto_fve','auto_grid') if cfg['enabled'][k]),None)
    return None,sd.reason if cfg['enabled']['manual_sale'] else dec[car_mode].reason if car_mode else 'Čekám podle nastavení'

def five_minute_timer(action,t):
    """Project only a running window into the inverter's exact 5-minute slots."""
    from .live import TIMES, CHARGING
    clocks=[]
    for key in TIMES:
        tm=dt.time.fromisoformat(action['values'][key])
        clocks.append(tm.replace(minute=tm.minute//5*5,second=0,microsecond=0).isoformat())
    if clocks!=sorted(set(clocks)):return None
    now=dt.datetime.fromtimestamp(t,n.TZ)
    active=[i for i,k in enumerate(CHARGING) if action['values'][k]=='Grid']
    if not active or active[-1]>=5 or active!=list(range(active[0],active[-1]+1)):return None
    if not clocks[active[0]]<=now.strftime('%H:%M:%S')<clocks[active[-1]+1]:return None
    end=dt.datetime.combine(now.date(),dt.time.fromisoformat(clocks[active[-1]+1]),n.TZ).timestamp()
    if not t<end<=action['end']:return None
    return dict(zip(TIMES,clocks)),end


async def timer_readback(live,raw,t,old):
    """Recognize exact truncation, never arbitrary time, power or SOC drift."""
    from .live import TIMES
    d=live.data
    if old['kind'] not in ('charge','charge_car') or d['phase'] not in ('prepare','enable','run'):return
    projected=five_minute_timer(old,t)
    if not projected:return
    clocks,end=projected
    pending=live.pending or {}
    changed={}
    for key,clock in clocks.items():
        before=old['values'][key]
        if before==clock or state(raw,key)!=clock or not control_ok(raw,key,clock,t):continue
        writing=pending.get('entity')==key and pending.get('value')==before and not pending.get('restore')
        if d['phase']=='prepare' and not writing:continue
        if raw[key]['reported']<=(pending['at'] if writing else d.get('started',t)):continue
        changed[key]=clock
    if not changed:return
    # A clock update must not reorder or merge slots, even for one cycle.
    proposed=[changed.get(k,old['values'][k]) for k in TIMES]
    if proposed!=sorted(set(proposed)):return
    old['values'].update(changed)
    if pending.get('entity') in changed:pending['value']=changed[pending['entity']]
    old['end']=end
    d.setdefault('native_memory',{})['deye_five_minutes']=True
    await live.persist()
    await live.event('deye_timer_readback',values=changed,end=end)


def decision_frame(raw,t,opts,cfg,settings,plan,memory,existing=None,*,completed=(),choices=None):
    """Deterministic decision on explicit inputs, no transport or caller mutation.

    The same frame is used by both execution adapters, including a last-moment
    revalidation. It deliberately does not pretend measurements or ownership.
    """
    mem=copy.deepcopy(memory)
    cfg=copy.deepcopy(cfg)
    for k in mem.get('faulted_modes',{}):cfg['enabled'][k]=False
    if mem.get('ai_model_blocked'):cfg['enabled']['battery_ai']=False
    if not any(cfg['enabled'].values()):
        return dict(action=None,reason='; '.join(mem.get('faulted_modes',{}).values()) or 'Žádný povolený režim',blockers=[],memory=mem)
    if (opts.get('wallbox') or opts.get('vehicle')) and ZAPPI not in raw:
        raw=dict(raw,**{ZAPPI:{}})
    if opts.get('hdo_source')=='manual':
        raw=dict(raw,**{n.NT:{'state':'unknown'}})
    errs=errors(raw,t,opts,cfg,plan=plan,existing=existing)
    if errs:
        invalidate_observation(mem)
        return dict(action=None,reason='; '.join(errs),blockers=errs,memory=mem)
    action,reason=desired(raw,t,opts,cfg,settings,plan,mem,copy.deepcopy(existing),completed,choices)
    kind=(action or {}).get('kind')
    charging=kind in ('charge','charge_car')
    control=grid_control.observe(raw,t,settings,opts,mem,kind in ('car','charge_car'),
                                 action['kw']*1000 if charging else None,
                                 settling=bool((existing or {}).get('grid_change')))
    if action and action['kind'] in ('charge','charge_car'):
        if not deye_program.prepare(action,raw,existing,t):
            return dict(action=None,reason='Deye – neplatný rozvrh programů',blockers=[],memory=mem)
        if not deye_program.hardware_limit(action,grid_control.original_view(raw,existing),t,opts,mem):
            return dict(action=None,reason='Deye – neověřený maximální nabíjecí proud',blockers=[],memory=mem)
        if not grid_control.apply(action,raw,t,control,existing):
            # Zero is enforced by disabling Grid programs, even when the
            # inverter does not accept a zero-watt or zero-ampere setpoint.
            cfg['enabled'].update(manual_charge=False,battery_ai=False)
            action,_=desired(raw,t,opts,cfg,settings,plan,mem,copy.deepcopy(existing),completed)
            reason=('Grid – čekám na čerstvá měření' if not control['valid'] else
                    'Grid – nabíjení baterie pozastaveno, auto má vlastní řízení')
            return dict(action=action,reason=reason,blockers=[],memory=mem)
        if control['active']:
            reason=f"Grid – výkon baterie omezen na {action['kw']*1000:.0f} W"
        if existing and existing.get('adjusting')=='leave' and action['kind']=='charge':
            from .live import GRID_AMPS
            action['values'][GRID_AMPS]=existing['values'][GRID_AMPS]
    if action and action['kind'] in ('charge','charge_car') and mem.get('deye_five_minutes'):
        projected=five_minute_timer(action,t)
        if not projected or (not existing and projected[1]-t<180):
            return dict(action=None,reason='Deye – do konce pětiminutového okna nezbývá dost času',blockers=[],memory=mem)
        clocks,action['end']=projected
        action['values'].update(clocks)
    return dict(action=action,reason=reason,blockers=[],memory=mem)


async def tick(live):
    """Only Live.send is allowed to perform a service call."""
    from .live import CHARGING, EXPORT, WALL, equal, baseline, fresh
    d=live.data;raw=live.raw();t=time.time();cfg=preheat.config(live);opts=live.co.journal.options
    if d.get('snapshot') and (d['mode']!='LIVE' or d['phase']=='restore'):
        await live.restore(raw);return
    if not live.owns_device(raw):
        await stop_fault(live,'KRITICKÉ: ztraceno výhradní vlastnictví');return
    e=errors(raw,t,opts,cfg,plan=d.get('plan'),existing=d.get('action') if d.get('snapshot') else None)
    if e:
        invalidate_observation(d.setdefault('native_memory',{}))
        live.status='; '.join(e)
        if d.get('snapshot'):
            old=d['action']
            local=(old['kind']=='charge_car' and not errors(raw,t,opts,cfg,existing=old,plan=d.get('plan'),ev_recovery=True))
            await action_fault(live,live.status,latch=False,code='deye_register' if local else 'safety_check')
        else:
            await live.event('native_decision',**evidence.decision(live,raw,t,None,live.status,e,{}))
            await notify_once(live,'deye',live.status)
        return
    await notify_once(live,'deye',None)
    ai_errors=live.ai_health_errors() if cfg['enabled']['battery_ai'] else []
    mem=d.setdefault('native_memory',{})
    mem['ai_model_blocked']=bool(ai_errors)
    await notify_once(live,'ai_model','Baterie AI čeká: AI model nedostupný' if ai_errors else None)
    if ai_errors and 'battery_ai' in (d.get('action') or {}).get('owners',[]):
        await action_fault(live,'Baterie AI: model nedostupný',['battery_ai'],latch=False);return
    calendar,nt=current_tariff(raw,t)
    p=cfg['parameters'];manual=cfg['enabled']['manual_charge'] and p['charge_from']<=t<p['charge_to']
    warning='Ruční nabíjení: vysoký tarif, pokračuji podle ručního plánu.' if manual and calendar and state(raw,n.NT)=='off' else None
    await notify_once(live,'manual_tariff',warning)
    old=d.get('action') if d.get('snapshot') else None
    if (cfg['enabled'].get(preheat.OWNER) or any(cfg['enabled'][k] for k in ('auto_nt','auto_grid','auto_fve'))) and not car_cloud_ok(raw,t):
        await notify_once(live,'zappi_data','Zappi: nedostupná data, čekám na potvrzení komunikace.')
    else:await notify_once(live,'zappi_data',None)
    if old:await timer_readback(live,raw,t,old)
    if (old and old.get('fast_issued') and not old.get('release_ev')
            and preheat.protected(raw,t,old,nt) and shared.discharging_into_ev(raw,t)):
        heat=preheat.OWNER in old['owners']
        await action_fault(live,'Předehřev porušuje rezervu domácí baterie' if heat else 'V NT při odběru auta dochází k vybíjení domácí baterie',
                           car_owners(old),code='preheat_discharge' if heat else 'nt_discharge')
        return
    if (old and preheat.OWNER in old['owners'] and not cfg['enabled'].get(preheat.OWNER)
            and live.pending and live.pending['entity']==ZAPPI and live.pending.get('value')=='Fast'):
        # The gateway has already issued FAST. Re-evaluate only its successor,
        # without requiring a second stopped-to-FAST preparation.
        review=dict(mem,car_active_key=old['key'])
        candidate=decision_frame(raw,t,opts,cfg,live.settings(),d.get('plan',{}),review,old,completed=d.get('done',()))['action']
        if await preheat.handoff(live,raw,t,old,candidate):return
    if old and old['kind']=='charge_car' and live.pending and live.pending['entity']==ZAPPI and not old.get('release_ev'):
        owners=car_owners(old)
        if owners:
            request=car.evaluate(owners[0],raw,t,live_hdo(raw,t),cfg,mem)
            if not cfg['enabled'][owners[0]] or (car_data_ok(raw,t,owners[0]) and not request.requested):
                stop_cause(live,raw,t,'request_ended',request.reason)
                old['release_ev']=True
        if not old.get('release_ev') and not shared.battery_requested(live,raw,t,old,cfg):
            old['keep_ev']=True
            d['phase']='restore'
            live.status='Skončil požadavek baterie během čekání na FAST'
            await live.persist()
            await live.event('native_end_requested',reason_code='release_battery',ev_reason_code='ev_continues',
                             battery_reason_code='request_ended',measurements=evidence.readings(live,raw,t))
            return
    if old and not old.get('release_ev') and live.pending and live.pending.get('entity')==ZAPPI and live.pending.get('value')=='Fast' and not live.pending.get('restore'):
        await wait_fast(live,raw,t,cfg,old);return
    if old and old['kind'] in ('car','charge_car') and not old.get('release_ev') and d['phase']=='run':
        mem=d.setdefault('native_memory',{});mem['car_active_key']=old['key']
        owner=car_owners(old)
        if (owner and cfg['enabled'].get(owner[0]) and t<old['end']
                and (owner[0]==preheat.OWNER or not cfg['enabled'].get(preheat.OWNER))
                and (owner[0]!='auto_nt' or nt_ok(live_hdo(raw,t),p['auto_nt_stop']))):
            if car.fresh_state(raw,PLUG,t)=='EV Disconnected':
                await action_fault(live,'Auto je odpojené',owner,latch=False,notify=False,code='ev_disconnected');return
            if not car_data_ok(raw,t,owner[0]):
                if (any(not control_ok(raw,k,v,t) or not _equal(state(raw,k),v) for k,v in old['values'].items() if k!=ZAPPI)
                        or old['kind']=='charge_car' and not overlap_safe(raw,t,old)
                        or old['kind']=='car' and not car_battery_ready(raw,t)):
                    await action_fault(live,'Auto: změna fyzických podmínek Deye',owner,latch=False);return
                if old['kind']=='charge_car' and not shared.battery_requested(live,raw,t,old,cfg):
                    await action_fault(live,'Skončil požadavek baterie, chybí data auta',latch=False);return
                if t-mem.setdefault('car_data_bad_since',t)>=90:await action_fault(live,'Auto: data nedostupná 90 s',owner,latch=False,code='ev_data')
                else:live.status='Auto: čekám na data vozidla (90 s)'
                return
            mem.pop('car_data_bad_since',None)
    from .adaptive_runtime import update
    if not ai_errors:await update(live,raw,t)
    # A rejected adaptive transaction or failed storage write can set STOP.
    # Do not create a new native snapshot after the shared mode has changed.
    if d['mode']!='LIVE' or d['phase']=='restore' or getattr(live,'stop_requested',False):return
    if live.health_errors():
        await stop_fault(live,'Self-check po přepočtu: '+'; '.join(live.health_errors()));return
    raw=live.raw();t=time.time()
    mem=d.setdefault('native_memory',{});old=d.get('action') if d.get('snapshot') else None
    if old and LOW in d['snapshot']:old.setdefault('low_before',d['snapshot'][LOW])
    plan=await live.weekly_plan(raw,t)
    if old and old['kind'] in ('car','charge_car') and d['phase']=='run':
        # Re-evaluate the request, SOC, connection and safety on the latest sample.
        raw=live.raw();t=time.time()
    choices={}
    frame=decision_frame(raw,t,opts,cfg,live.settings(),plan,mem,old,completed=d.get('done',()),choices=choices)
    if getattr(live,'stop_requested',False):return
    mem.clear();mem.update(frame['memory']);action=frame['action'];why=frame['reason'];live.status=why
    await grid_control.report(live,mem)
    audit={'owners':(action or {}).get('owners',[]),'kind':(action or {}).get('kind'),'reason':why,'key':(action or {}).get('key')}
    detail=evidence.decision(live,raw,t,action,why,frame['blockers'],choices)
    changed=audit!=getattr(live,'_native_decision',None)
    if not await live.event('native_decision',decision=audit,parameters=cfg['parameters'] if changed else None,**detail) and changed and not frame['blockers']:
        await stop_fault(live,'audit rozhodnutí nedostupný');return
    live._native_decision=audit
    if frame['blockers']:
        if old:await action_fault(live,why,latch=False,code='safety_check')
        return
    if why=='Prodej: chybí platná cena':await notify_once(live,'sale_price',why)
    elif not mem.get('sale_done'):await notify_once(live,'sale_price',None)
    if getattr(live,'stop_requested',False):return
    if old:
        if await preheat.handoff(live,raw,t,old,action):return
        if action and action['kind']=='charge_car' and old['kind'] in ('car','charge'):
            if await shared.join(live,raw,t,old,action):return
        if old['kind']=='charge_car' and action and action['kind']=='charge' and action['key'] not in d.get('done',()):
            if await shared.release_ev(live,raw,t,old,action,why):return
        if ('auto_nt' in old['owners'] or 'house_nt' in old['owners'] or 'battery_ai' in old['owners']) and not nt and not calendar:
            await action_fault(live,'HDO: aktuální NT nelze potvrdit; ukončuji závislý úkon, čekám na data',latch=False,notify=False);return
        # Atomic handoff: the household keeps its ORIGINAL Low SOC backup, not 99 %.
        if old['kind']=='house' and action and action['kind'] in ('car','charge','charge_car') and action['values'].get(LOW)==99 and d['phase']=='run' and not live.pending and equal(state(raw,LOW),99):
            await start_action(live,raw,t,opts,cfg,mem,action,retain={LOW:d['snapshot'][LOW]});return
        if await grid_control.adjust(live,raw,t,old,action):return
        stop_reason=None
        if t>=old['end']:stop_reason='window_ended'
        elif not action:stop_reason='no_action'
        elif action['key']!=old['key']:stop_reason='window_changed'
        elif action['end']+5<old['end']:stop_reason='deadline_reduced'
        elif old.get('kw') is not None and (action.get('kw') or 0)+.1<old['kw']:stop_reason='power_reduced'
        elif restrictive_change(old,action):stop_reason='limit_reduced'
        elif own_power_increase(d.get('plan',{}),t,old,action,d['phase']):stop_reason='power_increased'
        if stop_reason:
            if old['kind']=='charge_car' and not old.get('release_ev'):
                old['keep_ev']=True
            if ZAPPI in old['values']:stop_cause(live,raw,t,stop_reason,why)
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
                    if old.get('battery_key') and 'battery_ai' in old['owners']:
                        d['done'].append(old['battery_key'])
            battery_reason=stop_reason
            if old['kind'] in ('charge','charge_car') and soc is not None and soc>=old.get('target',101):
                battery_reason='battery_target'
            elif why.startswith('Grid –'):
                battery_reason=evidence.code(why,stop_reason)
            reset_car_guard(mem);d['phase']='restore';await live.persist()
            await live.event('native_end_requested',reason=stop_reason,reason_code=stop_reason,condition=live.status,
                             ev_reason_code='ev_continues' if old.get('keep_ev') else old.get('zappi_stop',{}).get('reason_code'),
                             battery_reason_code=battery_reason if old['kind'] in ('charge','charge_car','sell') else None,
                             measurements=evidence.readings(live,raw,t),detail=live.status,action=old,
                             proposed_end=(action or {}).get('end'),proposed_kw=(action or {}).get('kw'))
            return
        # NT/Grid already own Low SOC 99%. House membership can change
        # without touching the charger or extending its committed deadline.
        if old.get('owners')!=action.get('owners') and old['values']==action['values']:
            old['owners']=action['owners'];await live.persist();await live.event('native_owners_changed',owners=old['owners'])
        if d['phase'] in ('prepare','enable') and t-d.get('started',t)>240:
            detail=live.charge_stage() if live.preparing_charge() else live.status
            await action_fault(live,'Příprava nepotvrzena – '+detail);return
        if old.get('adjusting'):
            await shared.tune(live,raw,t,old);return
        enable={k:v for k,v in old['values'].items() if k in CHARGING or k in (EXPORT,ZAPPI)};prepare={k:v for k,v in old['values'].items() if k not in enable}
        if d['phase']=='prepare':
            if await live.batch(raw,prepare):
                if old['kind'] in ('charge','charge_car'):old['timer_prepared_at']=time.time()
                if old['kind']=='charge_car':mem['overlap_prepared_at']=t
                d['phase']='enable';await live.persist()
        elif d['phase']=='enable':
            if differences(raw,prepare,t):await mismatch(live,raw,prepare,t,'Nesoulad přípravy ovládání');return
            if old['kind'] in ('charge','charge_car') and not old.get('timer_checked'):
                from .live import MAX_AMPS
                # A command echo cannot prove the timer persisted. On a retry
                # keep Grid off past the observed delayed rollback as well.
                after=old.setdefault('timer_prepared_at',t)+(TIMER_SETTLE_S if timer_retry_count(mem,t) else 0)
                from .github_diagnostics import register_roles
                keys=list(prepare)+CHARGING+([MAX_AMPS] if mem.get("max_current_seen") else [])
                if not overlap_readback(raw,t,keys,after):
                    if t-after>=60:
                        missing=', '.join(register_roles()[k] for k in keys if not overlap_readback(raw,t,[k],after))
                        await action_fault(live,'Deye nepotvrdil nastavení – '+missing,shared.battery_owners(old))
                    return
                if not deye_program.valid_window(old,t):
                    await action_fault(live,'Neplatný program Grid',shared.battery_owners(old));return
                old['timer_checked']=True
            if old['kind']=='charge_car':
                # Enable only the capped battery first. FAST remains impossible until
                # all limits and 30 seconds of fresh physical power are confirmed.
                from .live import OVERLAP_LIMITS
                if not overlap_readback(raw,t,OVERLAP_LIMITS,mem.get('overlap_prepared_at')):
                    if t-mem.get('overlap_prepared_at',t)>=90:
                        mem['pause_combined_until']=t+OVERLAP_RETRY_S
                        await action_fault(live,'Souběh čeká na nový odečet A a W déle než 90 s',latch=False)
                    return
                if not overlap_registers(raw,t,old):return
                if 'overlap_limits_logged' not in mem:
                    await register_report(live,raw,'charge_registers')
                    mem['overlap_limits_logged']=True
                if not await live.batch(raw,{k:v for k,v in enable.items() if k!=ZAPPI}):return
                raw=live.raw();t=time.time();mem.setdefault('overlap_attempt',t)
                mem.setdefault('overlap_enabled_at',t)
                if (not overlap_safe(raw,t,old) or
                    not overlap_readback(raw,t,CHARGING,mem['overlap_enabled_at']) or
                    raw[n.BP]['reported']<=mem['overlap_enabled_at']):
                    for key in ('overlap_since','overlap_report','overlap_last_check'):mem.pop(key,None)
                    if t-mem['overlap_attempt']>=90:
                        mem['pause_combined_until']=t+OVERLAP_RETRY_S
                        d['phase']='restore'
                        old['keep_ev']=True
                        watts=measured(raw,n.BP,t)
                        limit=1000*old['kw']
                        detail=f'Baterie odebírá {-watts:.0f} W při limitu {limit:.0f} W' if watts is not None and watts < -limit else 'Chybí nové potvrzení výkonu baterie nebo šesti programů'
                        live.status=detail+' · po 90 s má přednost auto, vypínám nabíjení baterie'
                        d['last_overlap']=dict(at=t,reason=live.status)
                        await live.persist()
                        await live.event('overlap_prepare_timeout',action=old,battery_w=watts,limit_w=limit)
                    return
                report=raw[n.BP]['reported']
                if 'overlap_since' not in mem or not 0<=t-mem.get('overlap_last_check',-1e20)<=30 or t<mem['overlap_since']:
                    mem['overlap_since']=t;mem['overlap_report']=report;mem['overlap_last_check']=t;await live.persist();return
                mem['overlap_last_check']=t
                if t-mem['overlap_since']<OVERLAP_STABLE_S or report<=max(mem['overlap_report'],mem['overlap_since']):return
                if old.get('retained_fast'):
                    if not shared.ev_ready(raw,t,old):
                        await action_fault(live,'Chybí potvrzení FAST během připojení baterie',car_owners(old),code='ev_data');return
                    d.update(phase='run',battery_flow_since=mem['overlap_enabled_at'],flow_deadline=t+300)
                    mem['car_active_key']=old['key']
                    await live.persist();await live.event('native_running',action=old);return
                if not await live.batch(raw,{ZAPPI:'Fast'}):return
                await fast_confirmed(live,raw,t,old);return
            if await live.batch(raw,enable):
                if old['kind']=='car':
                    await fast_confirmed(live,raw,t,old);return
                d['phase']='run';d['flow_deadline']=t+300
                if old['kind']=='charge':
                    d['battery_flow_since']=t
                    live.status='Čekám na měřený příkon baterie'
                    await register_report(live,raw,'charge_registers')
                await live.persist();await live.event('native_running',action=old)
        elif d['phase']=='run':
            if any(not control_ok(raw,k,v,t) or not equal(state(raw,k),v) for k,v in old['values'].items() if k!=ZAPPI):
                await mismatch(live,raw,old['values'],t,'Nesoulad ovládání Deye');return
            if timed_ai_charge(old) and not old.get('timer_verified'):
                from .live import TIMES
                after=d.get('battery_flow_since',d['started'])+TIMER_SETTLE_S
                if overlap_readback(raw,t,TIMES,after):
                    old['timer_verified']=True
                    await live.event('deye_timer_verified',values={k:old['values'][k] for k in TIMES},
                                     snapshot={k:state(raw,k) for k in TIMES},attempt=timer_retry_count(mem,t))
            if old['kind']=='charge_car' and not overlap_safe(raw,t,old):
                mem['pause_combined_until']=t+OVERLAP_RETRY_S;d['phase']='restore'
                watts=measured(raw,n.BP,t);limit=1000*old['kw']
                live.status=f'Souběh přerušen · výkon baterie {watts} W, limit nabíjení {limit:.0f} W' if watts is not None else 'Souběh přerušen · chybí měření výkonu baterie'
                d['last_overlap']=dict(at=t,reason=live.status)
                old['keep_ev']=True
                stop_cause(live,raw,t,'overlap_limit',live.status)
                await live.persist();await live.event('overlap_limit',ev_reason_code='ev_continues',battery_reason_code='overlap_limit',action=old,battery_w=watts,limit_w=limit);return
            if old['kind'] in ('car','charge_car'):
                if not await observe_fast(live,raw,t,old):return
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
                    if old['kind'] in ('charge','charge_car') and not d.get('battery_flow_confirmed'):
                        d['battery_flow_confirmed']=True
                        await live.persist()
                        await register_report(live,raw,'battery_flow_confirmed')
                    if old['kind']=='charge':live.status=f'Baterie se nabíjí, měřený příkon {abs(bp):.0f} W'
                elif t>=d.get('flow_deadline',t) and 'manual_sale' not in old['owners']:
                    if old['kind'] in ('charge','charge_car'):await register_report(live,raw,'charge_register_fault')
                    await action_fault(live,'Skutečný tok baterie nepotvrzen',[k for k in old['owners'] if k in ('battery_ai','manual_charge','manual_sale')])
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
    # The native decision frame is authoritative. Revalidate it immediately
    # before persisting intent; do not ask a second, retired decision engine.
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
    for k in ('overlap_limits_logged','overlap_since','overlap_report','overlap_attempt','overlap_last_check','overlap_prepared_at','overlap_enabled_at'):mem.pop(k,None)
    if 'manual_sale' in action.get('owners',[]):mem.setdefault('sale_started',sale_start)
    for key in ('car_flow_since','car_flow_deadline','car_flow_confirmed','battery_flow_since','battery_flow_confirmed'):d.pop(key,None)
    for key in ('car_data_bad_since','car_conflict_since','car_active_key'):mem.pop(key,None)
    previous=copy.deepcopy(d)
    snap={k:state(raw,k) for k in action['values']};snap.update(retain or {})
    if LOW in snap:action['low_before']=snap[LOW]
    if ZAPPI in snap:action['fast_issued']=False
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


def confirmed_car_stop(live,raw,t):
    # An outstanding STOP was already checked against post-command reports
    # in Live.restore. Do not start a second timer during Deye restoration.
    reason=stop_feedback(raw,t)
    if reason:
        live.status=reason
        return False
    return True


def restore_dependencies(raw,t,d,entity):
    """Last-moment guard for dependent restoration, never for safe STOP/disable.
    New reads must still confirm safe hardware state immediately before writes.
    """
    from .live import CHARGING, WALL, fresh
    kind=(d.get('action') or {}).get('kind')
    if entity in CHARGING or entity==ZAPPI:return True
    if kind in ('charge','charge_car'):
        from .live import GRID_AMPS, MAX_AMPS
        if entity in (GRID_AMPS,MAX_AMPS):
            # Do not silently override an independently changed, lower current.
            current=ref.number(state(raw,entity))
            desired=ref.number(d['action'].get('previous_amps') if d['action'].get('adjusting')=='leave' else d['action']['values'].get(entity))
            original=ref.number(d['snapshot'].get(entity))
            previous=ref.number(d['action'].get('grid_change',{}).get('previous',{}).get(entity))
            if None in (current,desired,original) or (current<original and current not in (desired,previous)):return False
    if kind in ('charge','charge_car'):
        if (not overlap_readback(raw,t,CHARGING,d.get('native_disable_since'))
            or any(state(raw,k)!='Disabled' for k in CHARGING)):return False
    if kind in ('car','charge_car'):
        if kind=='charge_car' and d['mode']=='LIVE' and d['action'].get('keep_ev'):
            return entity!=LOW and shared.ev_ready(raw,t,d['action']) and car_battery_ready(raw,t)
        if stop_feedback(raw,t) is not None:return False
    if kind=='sell' and entity==LOW:
        from .export_guard import LIMIT_W
        if not fresh(raw,EXPORT,t,300) or not within(value(raw,EXPORT,t,300),0,LIMIT_W):return False
    return True


def restored_reports(raw,t,d,values):
    # All owned Deye registers must have a new sample after disabling Grid.
    keys=[k for k in values if k!=ZAPPI]
    return overlap_readback(raw,t,keys,d.get('native_disable_since'))


def restored_values_match(raw,t,d,values):
    from .live import equal
    # LOW is a representative dependent resource even when not owned.
    if not restore_dependencies(raw,t,d,LOW):return False
    if d['action']['kind'] in ('charge','charge_car') and not restored_reports(raw,t,d,values):return False
    return all(control_ok(raw,k,v,t) and equal(state(raw,k),v) for k,v in values.items())


async def restore_values(live,raw,snap):
    """Restore only the owned resources, STOP/disable before restoring dependent values."""
    from .live import CHARGING, TIMES, POWERS, SOCS, TOU, GRID, GRID_AMPS, WALL, equal, fresh
    d=live.data;action=d.get('action') or {};kind=action.get('kind');t=time.time();safe={}
    if kind=='disable_program':
        if len(snap)!=1 or not set(snap)<=set(CHARGING) or list(snap.values())!=['Disabled'] or action.get('values')!=snap:
            raise ValueError('Neplatný požadavek vypnutí programu')
        return await live.restore_batch(raw,snap)
    expected={'charge':set(CHARGING+TIMES+POWERS+SOCS+[TOU,GRID])|({LOW} if LOW in action.get('values',{}) else set()),'sell':{LOW,EXPORT},'house':{LOW}}.get(kind)
    if kind=='charge_car':expected=set(CHARGING+TIMES+POWERS+SOCS+[TOU,GRID,ZAPPI])|({LOW} if LOW in action.get('values',{}) else set())
    # A previous release may have a pending snapshot without the A register.
    if kind=='charge_car' and GRID_AMPS in action.get('values',{}):expected.add(GRID_AMPS)
    if kind=='charge' and action.get('adjusting')=='leave':expected.add(GRID_AMPS)
    if kind in ('charge','charge_car') and action.get('grid_original'):
        from .live import MAX_AMPS
        for key,v in action['grid_original'].items():
            if key not in (GRID_AMPS,MAX_AMPS) or not equal(snap.get(key),v):
                raise ValueError('Nesouhlasí záloha proudů Grid')
            expected.add(key)
    if kind=='car':expected={ZAPPI,LOW} if LOW in action.get('values',{}) else {ZAPPI}
    if not expected or set(snap)!=expected or set(action.get('values',{}))!=expected:raise ValueError('Neplatná záloha samostatného režimu')
    if kind in ('charge','charge_car'):
        if kind=='charge_car' and snap.get(ZAPPI)!='Stopped':raise ValueError('Neplatná záloha Zappi')
        if any(snap[k]!='Disabled' for k in CHARGING):raise ValueError('Neplatná záloha Grid programů')
        # In a combined fault, stop Deye grid charging before waiting for a slow cloud STOP.
        safe={k:'Disabled' for k in CHARGING}
        keep=kind=='charge_car' and action.get('keep_ev') and d['mode']=='LIVE'
        if kind=='charge_car' and not keep:safe[ZAPPI]='Stopped'
        if not await live.restore_batch(raw,safe):
            d.pop('native_disable_since',None);return False
        # All six actual programs must have been reported again after disable.
        if 'native_disable_since' not in d:
            d['native_disable_since']=t;await live.persist();return False
        if any(raw.get(k,{}).get('reported',0)<=d['native_disable_since'] for k in CHARGING):return False
        if keep:
            vals={k:v for k,v in snap.items() if k not in safe and k not in (ZAPPI,LOW)}
            if not car_battery_ready(raw,t) or not await live.restore_batch(raw,vals):return False
            check=live.raw();now=time.time()
            if (differences(check,{**safe,**vals},now) or not restored_reports(check,now,d,vals)
                    or not restore_dependencies(check,now,d,GRID)):return False
            return shared.car_successor(live,check,now) or False
        if kind=='charge_car' and not confirmed_car_stop(live,raw,t):return False
        vals={k:v for k,v in snap.items() if k not in safe}
    elif kind=='sell':
        from .export_guard import LIMIT_W,cap_w
        if not 0<=ref.number(snap[EXPORT],-1)<=LIMIT_W:raise ValueError('Neplatný původní export')
        export=snap[EXPORT]
        if action.get('owners')==['manual_sale'] and d['mode']=='LIVE' and not live.error:
            try:requested=live.mode_config()['parameters']['sale_after']
            except (ValueError,TypeError,KeyError):requested=None
            if requested is not None:
                export=cap_w(requested)
                if requested>LIMIT_W:await notify_once(live,'sale_after_cap','Výkon po prodeji: požadavek přesahuje 4600 W, povel omezen smluvním limitem.')
        if not 0<=ref.number(export,-1)<=LIMIT_W:raise ValueError('Neplatný export po prodeji')
        safe={EXPORT:export}
        if not await live.restore_batch(raw,safe):return False
        vals={LOW:snap[LOW]}
    elif kind=='car':
        if snap[ZAPPI]!='Stopped':raise ValueError('Neplatný původní stav Zappi')
        safe={ZAPPI:'Stopped'}
        if not await live.restore_batch(raw,safe):return False
        if not confirmed_car_stop(live,raw,t):return False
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
