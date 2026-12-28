"""One manual Zappi request. Only the season survives a controller restart."""
import time

from .automation_modes import car
from .automation_modes.common import LOW, PLUG, ZAPPI
from .compare import state, n, measured

OWNER = 'auto_preheat'


def season(live):
    return 'summer' if live.data.get('preheat_season') == 'summer' else 'winter'


def config(live):
    # Never put this short-lived request into the saved mode configuration or planner.
    cfg = live.mode_config()
    active = getattr(live, 'preheat_enabled', False) and live.data['mode'] == 'LIVE'
    if active or OWNER in (live.data.get('action') or {}).get('owners', []):
        cfg['enabled'][OWNER] = active
        cfg['preheat_season'] = season(live)
        cfg['preheat_low'] = 99 if season(live) == 'winter' else max(20, live.settings()['min_soc'])
    return cfg


def status(live):
    t = time.time()
    raw = live.raw()
    return dict(enabled=live.preheat_enabled and live.data['mode'] == 'LIVE',
                season=season(live), mode=car.fresh_state(raw, ZAPPI, t),
                plug=car.fresh_state(raw, PLUG, t),
                fault=live.data.get('native_memory', {}).get('faulted_modes', {}).get(OWNER))


async def change(live, body, reason='preheat_changed'):
    enabled = body.get('enabled', live.preheat_enabled)
    selected = body.get('season', season(live))
    if (type(enabled) is not bool or selected not in ('winter', 'summer')
            or not {'enabled', 'season'}.intersection(body)):
        raise ValueError('Neplatná volba předehřevu')
    opts = live.co.journal.options
    if enabled:
        if (live.data['mode'] != 'LIVE' or not live.data.get('native') or live.restart_pending
                or live.data['phase'] == 'restore' or live.pending or live.error or live.health_errors()
                or getattr(live.co, 'configuration_pending', False)):
            raise ValueError('Předehřev vyžaduje zapnuté řízení bez probíhající obnovy a chyb')
        if not ((opts.get('wallbox') or opts.get('vehicle'))
                and all(opts.get('entities', {}).get(k) for k in ('car', 'plug'))):
            raise ValueError('Nejprve nastav Zappi, výkon a připojení auta')
    if body.get('enabled') is True and not live.preheat_enabled:
        live.data.get('native_memory', {}).get('faulted_modes', {}).pop(OWNER, None)
    previous = season(live)
    live.data['preheat_season'] = selected
    if not enabled:
        live.preheat_enabled = False
    try:
        await live.persist()
    except Exception:
        live.data['preheat_season'] = previous
        raise
    if not await live.event('preheat_changed', enabled=enabled, season=selected, reason_code=reason):
        live.preheat_enabled = False
        raise ValueError('Chybí záznam předehřevu')
    live.preheat_enabled = enabled and not live.stop_requested
    live._wake.set()


def protected(raw, t, action, nt):
    """Use the reserve actually commissioned, including during a handoff."""
    if OWNER not in action['owners']:
        return nt
    low = float(action['values'][LOW])
    soc = measured(raw, n.SOC, t)
    return low >= 99 or soc is None or soc <= low


async def handoff(live, raw, t, old, new):
    """Keep an owned FAST. Only the standalone car reserve can change here."""
    from . import native_runtime as rt
    from .live import equal
    d = live.data
    if not new or old['kind'] != new['kind'] or old['kind'] not in ('car', 'charge_car'):
        return False
    if old.get('release_ev') or old.get('adjusting') or d.get('native_cancelled_writes'):
        return False
    if OWNER not in old['owners'] + new['owners'] and not old.get('reserve_pending') and not old.get('reserve_handoff'):
        return False
    if old['kind'] == 'charge_car' and old.get('battery_key') != new.get('battery_key'):
        return False
    pending_fast = live.pending and live.pending['entity'] == ZAPPI and live.pending['value'] == 'Fast'
    if d['phase'] != 'run' and not pending_fast:
        return False
    if live.pending and not pending_fast and not old.get('reserve_pending') and not old.get('reserve_handoff'):
        return False
    if not pending_fast and car.fresh_state(raw, ZAPPI, t) != 'Fast':
        return False
    before = old['values'].get(LOW, state(raw, LOW))
    target = new['values'].get(LOW, d['snapshot'].get(LOW, before))
    if not old.get('reserve_pending') and not equal(state(raw, LOW), before):
        return False
    # A manual request has no calendar deadline. Renew only its EV horizon.
    if OWNER in old['owners'] and OWNER in new['owners']:
        field = 'end' if old['kind'] == 'car' else 'ev_end'
        old[field] = new[field]
    if old['key'] != new['key']:
        previous = old['owners']
        old.update(key=new['key'], owners=new['owners'])
        field = 'end' if old['kind'] == 'car' else 'ev_end'
        old[field] = new[field]
        mem = d['native_memory']
        mem['car_safe_mode'] = rt.car_owners(new)[0]
        if pending_fast and old['kind'] == 'car' and not equal(before, target):
            old['reserve_handoff'] = True
        if not pending_fast:
            mem['car_active_key'] = new['key']
        await live.persist()
        if not await live.event('native_owners_changed', previous=previous, owners=new['owners'],
                                season=season(live), reason_code='preheat_changed'):
            await rt.stop_fault(live, 'Chybí audit předání předehřevu')
            return True
    if old['kind'] != 'car' or pending_fast:
        return False
    old.pop('reserve_handoff', None)
    if old.get('reserve_pending') or not equal(before, target) or LOW not in old['values'] and LOW in new['values']:
        if not old.get('reserve_pending'):
            d['snapshot'].setdefault(LOW, state(raw, LOW))
            old['low_before'] = d['snapshot'][LOW]
            old['values'][LOW] = target
            old['reserve_pending'] = True
            await live.persist()
        if await live.send(raw, LOW, old['values'][LOW]):
            old.pop('reserve_pending', None)
            await live.persist()
        return True
    return False
