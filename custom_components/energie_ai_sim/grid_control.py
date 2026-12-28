"""Measured import control. The wallbox is a load, never an actuator here."""
from decimal import Decimal
import math
import time

from .compare import POWER, n, state
from .engine.energy_charge import read, register_power
from .engine.learning_quality import coherent, physical
from .setting_limits import NUM

MARGIN_W = 300
STABLE_S = 30
RAMP_W = 500
AGE = 90


def watts(raw, key, t):
    row = physical(raw, key, t, ('W', 'kW'), -100000, 100000, age=AGE)
    if row and raw[key]['attributes']['unit_of_measurement'] == 'kW':
        return row[0]*1000, row[1]
    return row


def sample(raw, t, settings, opts):
    """Grid already includes the wallbox. Load UPS is a second bound, not an addend."""
    from .fields import MAPPED
    limit = settings.get('grid_limit_w', NUM['grid_limit_w'][0])
    grid, battery, ups, pv, wall = (watts(raw, POWER[k], t)
                                    for k in ('grid','battery','house','pv','car'))
    phases = [MAPPED[f'grid_l{i}'] for i in range(1,4)]
    required = any(k in raw or opts.get('entities',{}).get(f'grid_l{i}')
                   for i,k in enumerate(phases,1))
    readings = [watts(raw,k,t) for k in phases] if required else []
    report = dict(limit_w=limit, grid_w=grid[0] if grid else None,
                  over=bool(grid and grid[0] > limit), valid=False, available_w=0,
                  ev_w=wall[0] if wall else None, phases_w=[x[0] if x else None for x in readings])
    if not coherent(grid,battery,ups,*readings) or ups[0]<0:
        return report
    efficiency = settings.get('ucinnost', NUM['ucinnost'][0])/100
    charging = max(0,-battery[0])
    solar = max(0,pv[0]) if coherent(grid,pv) else 0
    load = max(ups[0],wall[0] if coherent(grid,wall) else 0)
    # DC already being charged plus the change affordable on the AC side.
    # Reduce at least the excess. Never credit unmeasured PV or EV demand.
    delta = limit - grid[0] - MARGIN_W
    if readings:
        delta = min(delta,limit - 3*max(r[0] for r in readings) - MARGIN_W)
    headroom = min(charging + min(delta,delta*efficiency),
                   (limit - load - MARGIN_W)*efficiency + solar)
    report.update(valid=True, stamp=grid[1], battery_w=battery[0], ups_w=ups[0],
                  pv_w=solar, available_w=max(0,math.floor(headroom)),margin_w=MARGIN_W,
                  efficiency=efficiency,delta_w=delta,load_w=load,charging_w=charging,
                  overlap_w=settings.get('grid_overlap_w',NUM['grid_overlap_w'][0]))
    return report


def forecast(raw, t, kw):
    """Forecast only. The approved command ceiling remains independent."""
    def parameter(k):
        return n.number(state(raw,'input_number.nt_baterie_'+k),NUM[k][0])
    if 'input_number.nt_baterie_grid_limit_w' not in raw:
        return kw
    settings={k:parameter(k) for k in ('grid_limit_w','grid_overlap_w','ucinnost')}
    m=sample(raw,t,settings,{})
    if not m['over']:
        return kw
    cap=m['available_w']
    if (m['ev_w'] or 0)>0:
        cap=min(cap,settings['grid_overlap_w'])
    return min(kw,cap/1000)


def observe(raw, t, settings, opts, mem, ev, standard, settling=False):
    """Only an actual excess starts regulation. Never ramp on cached samples."""
    m=sample(raw,t,settings,opts)
    last=mem.get('grid_control',{})
    active=last.get('active',False)
    cap=last.get('cap_w')
    since=last.get('below_since')
    new=m['valid'] and m['stamp']>last.get('stamp',-1)
    if not m['valid']:
        reason='missing_meter'
        since=None
        if active:
            cap=0
    elif m['over']:
        reason='grid_excess'
        active=True
        since=None
        cap=min(m['available_w'],settings['grid_overlap_w'] if ev else math.inf,
                cap if cap is not None else math.inf)
    elif active:
        reason='stabilizing'
        # Removing our own load is not proof that the unrestricted plan fits.
        hold_ev=ev and standard and cap>=settings['grid_overlap_w'] and m['available_w']<standard
        if settling or hold_ev or m['grid_w']>m['limit_w']-MARGIN_W or m['available_w']<=cap:
            since=None
        elif new:
            if since is None or t-last.get('stamp',0)>AGE or t<since:
                since=t
            elif t-since>=STABLE_S:
                cap=min(m['available_w'],cap+RAMP_W)
                if ev and standard and m['available_w']<standard:
                    cap=min(cap,settings['grid_overlap_w'])
                since=t
                reason='ramping'
        if not settling and standard and cap>=standard and m['available_w']>=standard:
            active=False
            cap=since=None
            reason='restored'
    else:
        reason='within_limit'
    m.update(active=active,cap_w=cap,below_since=since,reason_code=reason,
             ev_requested=ev,standard_w=standard)
    mem['grid_control']=m
    return m


def original_view(raw, existing):
    """Do not treat our own temporary Max Charging Current as the device ceiling."""
    view=dict(raw)
    for k,v in (existing or {}).get('grid_original',{}).items():
        if k in raw:
            view[k]=dict(raw[k],state=v)
    return view


def current(raw, key, t, limit, bms):
    from .live import control_ok
    if not control_ok(raw,key,state(raw,key),t):
        return None
    attrs=raw[key]['attributes']
    floor,step,volts,original,watts_dc=(Decimal(str(float(x))) for x in
        (attrs['min'],attrs['step'],bms['voltage_v'],state(raw,key),limit))
    ceiling=min(original, watts_dc/volts, Decimal(str(bms['bms_current_a'])))
    if bms['bms_max_a'] is not None:
        ceiling=min(ceiling,Decimal(str(bms['bms_max_a'])))
    if ceiling<floor:
        return None
    result=floor+((ceiling-floor)//step)*step
    if result*volts<100 or not control_ok(raw,key,float(result),t):
        return None
    return float(result)


def apply(action, raw, t, control, existing):
    """Derive a complete desired image. False requests battery-only suspension."""
    from .live import POWERS, GRID_AMPS, MAX_AMPS, control_ok
    if not control['valid']:
        return False
    original=dict((existing or {}).get('grid_original',{}))
    if not control['active'] and not original:
        return True
    if control['active']:
        for key in (GRID_AMPS,MAX_AMPS):
            if key==MAX_AMPS and key not in raw:
                continue
            if not control_ok(raw,key,state(raw,key),t):
                return False
            original.setdefault(key,state(raw,key))
    action['grid_original']=original
    action['grid_limited']=control['active']
    action['standard_kw']=action['kw']
    if not control['active']:
        action['values'].update(original)
        return True
    cap=min(control['cap_w'],action['kw']*1000)
    limits=register_power(raw,POWERS,cap/1000,t)
    if not limits:
        return False
    powers,kw=limits
    base=original_view(raw,action)
    bms=read(raw,t)
    if not bms['bms_kw']:
        return False
    for key in original:
        amps=current(base,key,t,min(powers.values()),bms)
        if amps is None:
            return False
        action['values'][key]=amps
    action['kw']=kw
    action['values'].update(powers)
    return True


async def report(live, mem):
    from .native_runtime import notify_once
    m=mem.get('grid_control')
    if not m:
        return
    signature=(m['active'],m['cap_w'],m['reason_code'],m['ev_requested'])
    if signature!=getattr(live,'_grid_signature',None):
        await live.event('grid_control',**m)
        live._grid_signature=signature
    if m['over'] and m['cap_w']==0 and (m.get('battery_w') or 0)>=-100:
        if 'grid_alarm' not in mem.get('notices',{}):
            await notify_once(live,'grid_alarm',f"Odběr Grid {m['grid_w']:.0f} W přesahuje limit {m['limit_w']:.0f} W i bez řízeného nabíjení baterie. Zkontrolujte další spotřebiče.")
    elif m['valid'] and not m['over']:
        await notify_once(live,'grid_alarm',None)


def safe_change(raw,t,old):
    """Only our previous and desired values are allowed during delivery."""
    from .live import equal, control_ok, ZAPPI
    previous=old['grid_change']['previous']
    for k,v in old['values'].items():
        if k==ZAPPI:
            continue
        if not control_ok(raw,k,v,t) or not (equal(state(raw,k),v) or
                (k in previous and equal(state(raw,k),previous[k]))):
            return False
    return True


async def adjust(live,raw,t,old,new):
    """Retune limits without interrupting Grid or touching the car."""
    from . import native_runtime as rt
    from .live import GRID_AMPS, MAX_AMPS, POWERS, equal
    d=live.data
    if (d['phase']!='run' or not new or old['kind'] not in ('charge','charge_car')
            or new['key']!=old['key'] or new['kind']!=old['kind'] or t>=old['end']
            or not rt.shared.same_program(old,new) or old.get('release_ev')
            or not (new.get('grid_original') or old.get('grid_original'))):
        return False
    if live.pending:
        p=live.pending
        if p['entity'] not in (GRID_AMPS,MAX_AMPS,*POWERS) or p.get('restore'):
            return False
        if not await live.send(raw,p['entity'],p['value']):
            return True
    change=old.get('grid_change')
    expired=change and t-change['at']>180
    if change and (expired or not safe_change(raw,t,old)):
        reason=('Deye nepotvrdil změnu limitů Grid do 180 s' if expired else
                'Nesoulad registrů Deye během změny limitů Grid')
        await rt.action_fault(live,reason,rt.shared.battery_owners(old),
                              code='register_timeout' if expired else 'register_conflict')
        return True
    currents=[k for k in (GRID_AMPS,MAX_AMPS) if k in new['values']]
    keys=currents+POWERS
    update=any(not equal(old['values'].get(k),new['values'][k]) for k in keys)
    if update:
        if not change and rt.differences(raw,old['values'],t):
            return False
        # The snapshot is committed together with the target before any write.
        for k in currents:
            if k not in d['snapshot']:
                if not equal(state(raw,k),new['grid_original'][k]):
                    return False
                d['snapshot'][k]=state(raw,k)
        previous={k:state(raw,k) for k in keys}
        old['grid_change']=change=dict(at=t,previous=previous)
        old['values'].update({k:new['values'][k] for k in keys})
        for k in ('kw','standard_kw','grid_limited','grid_original'):
            old[k]=new[k]
        await live.persist()
        await rt.register_report(live,raw,'grid_limits_requested')
    if not change:
        old['grid_limited']=new['grid_limited']
        return False
    # Lower currents first. Release them only after the plan's W limits.
    lower=[k for k in currents if float(old['values'][k])<float(change['previous'][k])]
    order=lower+POWERS+[k for k in currents if k not in lower]
    if not await live.batch(raw,{k:old['values'][k] for k in order}):
        return True
    if 'written' not in change:
        change['written']=time.time()
        await live.persist()
        return True
    if not rt.overlap_readback(raw,t,keys,change['written']):
        return True
    old.pop('grid_change')
    d.update(battery_flow_since=t,flow_deadline=t+300)
    d.pop('battery_flow_confirmed',None)
    await live.persist()
    await rt.register_report(live,raw,'grid_limits_confirmed')
    return True
