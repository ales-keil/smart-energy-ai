"""Ownership changes inside a single journaled Deye/Zappi transaction.

No service calls here. The normal Live gateway still serializes all writes,
persists pending values and checks the current plan at delivery.
"""
import copy
import time

from . import native_runtime as rt, preheat
from .automation_modes import car
from .automation_modes.common import CAR, LOW, ZAPPI, PLUG, make, value, within
from .compare import state, n, measured


def battery_owners(action):
    return [k for k in action['owners'] if k in ('battery_ai', 'manual_charge')]


def discharging_into_ev(raw, t):
    """Count only EV demand that PV and imported power cannot cover together."""
    from .live import WALL
    from .compare import POWER
    from .engine.learning_quality import physical, coherent
    if car.fresh_state(raw, ZAPPI, t) != 'Fast':
        return False
    battery, wall, grid, pv = (
        physical(raw, key, t, ('W',), -100000, 100000, age=90)
        for key in (n.BP, WALL, POWER['grid'], POWER['pv'])
    )
    return (coherent(battery, wall, grid, pv) and battery[0] > 100
            and wall[0] > max(0, grid[0]) + max(0, pv[0]) + 100)


def battery_requested(live, raw, t, old, cfg):
    """Do not let a cloud timeout extend a plan or ignore a new target."""
    from .live import own_states
    if t >= old['end']:
        return False
    settings = live.settings()
    s = rt.inject(own_states(raw, t, live.co.journal.options, settings, cfg), t, cfg)
    a, _ = rt.charge_proposal(raw, s, t, cfg, settings, live.data.get('plan', {}), old)
    return bool(a and a['kind'] == 'charge' and battery_owners(a) == battery_owners(old)
                and a['kw'] >= old['kw'] and a['target'] >= old['target'])


def ev_ready(raw, t, action):
    """Only an already owned FAST may stay on while enabling a capped Grid."""
    from .live import WALL
    owner = next(iter(rt.car_owners(action)), None)
    low = action['values'].get(LOW, 99) if owner == preheat.OWNER else 99
    return (action.get('fast_issued') is True
            and car.fresh_state(raw, ZAPPI, t) == 'Fast'
            and rt.car_data_ok(raw, t, owner)
            and (owner == preheat.OWNER or (state(raw, PLUG) not in car.FULL
                 and raw[CAR].get('attributes', {}).get('unit_of_measurement') == '%'))
            and within(value(raw, WALL, t), 0, 100000)
            and raw[WALL].get('attributes', {}).get('unit_of_measurement') == 'W'
            and rt.control_ok(raw, LOW, low, t) and rt._equal(state(raw, LOW), low))


def car_successor(live, raw, t):
    """Re-evaluate independent EV intent on every cycle of Deye-only recovery."""
    from .live import own_states
    d = live.data
    old = d['action']
    if (not old.get('keep_ev') or d['mode'] != 'LIVE' or live.stop_requested
            or live.error or live.health_errors() or not live.owns_device(raw)
            or old.get('release_ev') or d['snapshot'].get(ZAPPI) != 'Stopped'
            or not ev_ready(raw, t, old)):
        return None
    opts = live.co.journal.options
    cfg = preheat.config(live)
    mem = copy.deepcopy(d['native_memory'])
    owner = next(iter(rt.car_owners(old)), None)
    if not owner or owner in mem.get('faulted_modes', {}):
        return None
    if rt.errors(raw, t, opts, cfg, plan=d.get('plan'), existing=old, ev_recovery=True):
        return None
    h = rt.live_hdo(raw, t)
    if preheat.protected(raw, t, old, h.get('nt')) and discharging_into_ev(raw, t):
        return None
    if opts.get('hdo_source') == 'manual':
        h = dict(h, nt=False, live_fresh=False)
    s = rt.inject(own_states(raw, t, opts, live.settings(), cfg), t, cfg)
    mem['previous_car'] = owner
    intents = rt.intents(s, t, h, cfg, mem)
    if not intents[owner].requested or intents['manual_sale'].requested:
        return None
    deadline = old.get('ev_end', d['started'] + 86400)
    if owner == 'auto_nt':
        end = car.nt_deadline(h, t, cfg['parameters']['auto_nt_stop'])
        if end is None:
            return None
        deadline = min(deadline, end)
    if deadline <= t:
        return None
    owners = [owner]
    if owner != preheat.OWNER and intents['house_nt'].requested:
        owners.append('house_nt')
    key = 'car:' + owner + (':house_nt' if owner == 'auto_fve' and len(owners) > 1 else '')
    out = make('car', owners, {ZAPPI: 'Fast', LOW: 99}, deadline, key)
    out.update(low_before=d['snapshot'][LOW], fast_issued=True)
    if old.get('flow_timeout_logged'):
        out['flow_timeout_logged'] = True
    return out


def same_program(a, b):
    """Changing W/A never authorizes an altered time, SOC or Grid program."""
    from .live import CHARGING, TIMES, SOCS, TOU, GRID
    return (battery_owners(a) == battery_owners(b)
            and a['target'] == b['target'] and a['end'] == b['end']
            and all(rt._equal(a['values'][k], b['values'][k])
                    for k in CHARGING + TIMES + SOCS + [TOU, GRID, LOW]))


async def checkpoint(live, new, snapshot, phase, t, reason):
    d = live.data
    old = d['action']
    before = copy.deepcopy(d)
    d.update(action=new, snapshot=snapshot, phase=phase, started=t)
    mem = d['native_memory']
    for k in ('overlap_since', 'overlap_report', 'overlap_last_check', 'overlap_attempt',
              'overlap_prepared_at', 'overlap_enabled_at', 'overlap_limits_logged'):
        mem.pop(k, None)
    if ZAPPI not in snapshot:
        for k in ('car_flow_since', 'car_flow_deadline', 'car_flow_confirmed'):
            d.pop(k, None)
        for k in ('car_active_key', 'car_conflict_since', 'car_data_bad_since'):
            mem.pop(k, None)
    try:
        await live.persist()
    except Exception:
        live.data = before
        live.data.update(mode='STOP', phase='restore')
        raise
    if not await live.event('native_owners_changed', reason_code=reason, previous=old['owners'],
                            ev_reason_code=old.get('zappi_stop',{}).get('reason_code') if reason=='release_ev' else None,
                            battery_reason_code='battery_continues' if reason=='release_ev' else None,
                            owners=new['owners'], snapshot=snapshot, values=new['values'],
                            battery_w=measured(live.raw(), n.BP, t), target=new.get('target'),
                            requested_kw=new.get('kw'), **rt.zappi_inputs(live, live.raw(), t)):
        await rt.stop_fault(live, 'Chybí audit předání řízení')


async def join(live, raw, t, old, new):
    """Extend the original snapshot before touching any additional register."""
    from .live import baseline, GRID_AMPS
    d = live.data
    if live.pending or d.get('native_cancelled_writes') or d['phase'] != 'run':
        return False
    if rt.differences(raw, old['values'], t):
        return False
    if old['kind'] == 'car':
        if (not ev_ready(raw, t, old) or not rt.car_battery_ready(raw, t)
                or baseline(raw, t, charging=True) or rt.car_owners(old) != rt.car_owners(new)):
            return False
        new.update(fast_issued=True, retained_fast=True, ev_end=min(new['ev_end'], old['end']))
        if old.get('flow_timeout_logged'):
            new['flow_timeout_logged'] = True
        phase = 'prepare'
    else:
        if not same_program(old, new) or not rt.stopped(raw, t) or ZAPPI not in raw:
            return False
        new.update(fast_issued=False, adjusting='join', previous_amps=state(raw, GRID_AMPS))
        phase = 'enable'
    snap = dict(d['snapshot'])
    for k, v in new['values'].items():
        if k not in snap:
            if not rt.control_ok(raw, k, v, t) or not rt.control_ok(raw, k, state(raw, k), t):
                return False
            snap[k] = state(raw, k)
    if set(snap) != set(new['values']) or snap[ZAPPI] != 'Stopped':
        return False
    await checkpoint(live, new, snap, phase, t, 'join_' + old['kind'])
    return True


async def release_ev(live, raw, t, old, new, reason):
    """Stop only Zappi. Until physical stop, retain all existing Deye limits."""
    from .live import GRID_AMPS
    d = live.data
    if old.get('adjusting') == 'join':
        return await cancel_join(live, raw, t, old, new)
    if (d['phase'] not in ('run', 'enable') or old.get('adjusting')
            or (live.pending and live.pending['entity'] != ZAPPI)
            or not same_program(old, new) or not rt.overlap_safe(raw, t, old)
            or rt.differences(raw, old['values'], t)
            or set(d['snapshot']) != set(old['values']) or d['snapshot'].get(ZAPPI) != 'Stopped'
            or GRID_AMPS not in d['snapshot'] or t >= old['end']):
        return False
    # A slow STOP may outlast the battery's independent flow deadline.
    watts = measured(raw, n.BP, t)
    if watts is not None and watts < -100 and raw[n.BP]['reported'] > d.get('battery_flow_since', d['started']):
        d['flow_deadline'] = raw[n.BP]['reported'] + 300
    elif t >= d.setdefault('flow_deadline', t + 300):
        await rt.action_fault(live, 'Skutečný tok baterie nepotvrzen', battery_owners(old))
        return True
    if not old.get('release_ev'):
        rt.stop_cause(live, raw, t, 'request_ended', reason)
        old['release_ev'] = True
        await live.persist()
    if not await live.restore(raw, ev_only=True):
        return True
    raw = live.raw()
    t = time.time()
    if (live.stop_requested or d['mode'] != 'LIVE' or not live.owns_device(raw)
            or rt.stop_feedback(raw, t) or rt.differences(raw, old['values'], t)
            or t >= old['end'] or d.get('native_cancelled_writes')):
        return True
    snap = dict(d['snapshot'])
    snap.pop(ZAPPI)
    if old.get('grid_original'):
        # Keep the settled limits until the next metered battery-only decision.
        # Never restore full current solely because the car has left.
        from .live import POWERS
        for k in [*POWERS,*old['grid_original']]:
            new['values'][k]=old['values'][k]
        for k in ('grid_original','grid_limited','standard_kw','kw'):
            new[k]=old[k]
        d.update(battery_flow_since=t,flow_deadline=t+300)
        d.pop('battery_flow_confirmed',None)
        await checkpoint(live,new,snap,'run',t,'release_ev')
        return True
    if not rt.differences(raw, new['values'], t) and rt._equal(state(raw, GRID_AMPS), snap[GRID_AMPS]):
        snap.pop(GRID_AMPS)
        if rt.timed_ai_charge(new):
            new['timer_prepared_at'] = old.get('timer_prepared_at', t)
        d.update(battery_flow_since=t, flow_deadline=t + 300)
        d.pop('battery_flow_confirmed', None)
        await checkpoint(live, new, snap, 'run', t, 'release_ev')
        return True
    new.update(adjusting='leave', previous_amps=old['values'][GRID_AMPS])
    new['values'][GRID_AMPS] = snap[GRID_AMPS]
    await checkpoint(live, new, snap, 'enable', t, 'release_ev')
    return True


async def cancel_join(live, raw, t, old, new):
    """EV disappeared before FAST. Finish a pending limit write, then undo only limits."""
    from .live import GRID_AMPS, OVERLAP_LIMITS
    d = live.data
    if (old.get('fast_issued') or not same_program(old, new)
            or not tuning_safe(raw, t, old, d['snapshot']) or t >= old['end']):
        return False
    if live.pending:
        p = live.pending
        if p['entity'] not in OVERLAP_LIMITS or p.get('restore'):
            return False
        if not await live.send(raw, p['entity'], old['values'][p['entity']]):
            return True
    snap = dict(d['snapshot'])
    snap.pop(ZAPPI)
    new.update(adjusting='leave', previous_amps=old['values'][GRID_AMPS])
    new['values'][GRID_AMPS] = snap[GRID_AMPS]
    await checkpoint(live, new, snap, 'enable', t, 'cancel_join')
    return True


def tuning_safe(raw, t, action, snapshot):
    """No new ownership, external current override or program drift during transfer."""
    from .live import GRID_AMPS, OVERLAP_LIMITS
    current = state(raw, GRID_AMPS)
    expected = action['values'][GRID_AMPS]
    return (rt.stop_feedback(raw, t) is None
            and (rt._equal(current, action['previous_amps']) or rt._equal(current, expected))
            and (action['adjusting'] != 'leave' or rt._equal(expected, snapshot[GRID_AMPS]))
            and not rt.differences(raw, {k: v for k, v in action['values'].items()
                                         if k not in OVERLAP_LIMITS}, t))


async def tune(live, raw, t, old):
    """Change only limits of an otherwise identical already enabled Grid program."""
    from .live import GRID_AMPS, POWERS
    d = live.data
    if not tuning_safe(raw, t, old, d['snapshot']):
        await rt.action_fault(live, 'Změna registrů během předání', battery_owners(old))
        return
    leaving = old['adjusting'] == 'leave'
    keys = POWERS + [GRID_AMPS] if leaving else [GRID_AMPS] + POWERS
    if any(not rt._equal(state(raw, k), old['values'][k]) for k in keys):
        old.pop('limits_written', None)
    if not await live.batch(raw, {k: old['values'][k] for k in keys}):
        return
    if 'limits_written' not in old:
        old['limits_written'] = t
        await live.persist()
        return
    if not rt.overlap_readback(raw, t, keys, old['limits_written']):
        return
    if leaving:
        if rt.timed_ai_charge(old):
            old['timer_prepared_at'] = old['limits_written']
        await rt.register_report(live, raw, 'grid_current_restored', restore=True)
        d['snapshot'].pop(GRID_AMPS)
        old['values'].pop(GRID_AMPS)
        d.update(phase='run', battery_flow_since=t, flow_deadline=t + 300)
        d.pop('battery_flow_confirmed', None)
    else:
        d['native_memory']['overlap_prepared_at'] = old['limits_written']
        if rt.timed_ai_charge(old):
            old['timer_prepared_at'] = t
    for key in ('adjusting', 'previous_amps', 'limits_written'):
        old.pop(key, None)
    await live.persist()
    await live.event('native_running' if leaving else 'charge_registers', action=old)
