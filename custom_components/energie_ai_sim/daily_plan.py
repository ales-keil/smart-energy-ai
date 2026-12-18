"""One durable civil-day request per execution mode. Never restore actuator state."""
import copy
import datetime as dt
import json
import sqlite3
import time
from .monitoring import get, put
from .compare import digest, n

STORAGE_ERRORS = (OSError, ValueError, TypeError, KeyError, sqlite3.Error)
RETRY = 300


def schedule(previous, settings, now):
    """Use a local date for deduplication and real seconds for retries."""
    state = dict(previous)
    if not settings['auto_doplnit']:
        state.pop('pending', None)
        state.pop('attempt', None)
        return state
    local = dt.datetime.fromtimestamp(now, n.TZ)
    today = local.date()
    day = today.isoformat()
    if local.hour * 60 + local.minute >= int(settings['auto_doplnit_minuta']):
        if state.get('done') != day and state.get('pending') != day:
            state.update(pending=day)
            state.pop('attempt', None)
    return state


def target(day):
    end = dt.date.fromisoformat(day) + dt.timedelta(days=2)
    return dt.datetime.combine(end, dt.time(), n.TZ).timestamp()


def ready(state, now):
    return bool(state.get('pending') and now >= state.get('attempt', 0) + RETRY)


def write_record(db, mode, data):
    put(db, 'daily_plan_' + mode, dict(data=data, checksum=digest(data)))


def read(path, storage, mode):
    if storage is not None:
        with storage.transaction() as db:
            record = get(db, 'daily_plan_' + mode)
        return checked(record) if record is not None else {}
    if not path.exists():
        return {}
    if path.is_symlink():
        raise ValueError('Neplatná cesta denního plánu')
    record = json.loads(path.read_text(encoding='utf-8'))
    return checked(record)


def checked(record):
    data = record['data']
    if not isinstance(data, dict) or record['checksum'] != digest(data):
        raise ValueError('Poškozený záznam denního plánu')
    return data


def owner(live):
    return getattr(live, 'parent', live)


def key(live):
    return 'sim' if getattr(live, 'hypothetical', False) or live.data['mode']=='SIM' else 'live'


async def load(live):
    parent = owner(live)
    mode = key(live)
    path = parent.folder / ('daily_' + mode + '.json')
    if not hasattr(parent, '_daily_records'):
        parent._daily_records = {}
    if mode not in parent._daily_records:
        parent._daily_records[mode] = await parent.hass.async_add_executor_job(read, path, getattr(parent.co.journal, "storage", None), mode)
    return parent._daily_records[mode]


def write(storage, mode, data):
    with storage.transaction(write=True) as db:
        write_record(db, mode, data)


async def save(live, data):
    from .live import atomic
    parent = owner(live)
    mode = key(live)
    path = parent.folder / ('daily_' + mode + '.json')
    storage = getattr(parent.co.journal, 'storage', None)
    if storage is None:
        await parent.hass.async_add_executor_job(atomic, path, dict(data=data, checksum=digest(data)))
    else:
        await parent.hass.async_add_executor_job(write, storage, mode, data)
    parent._daily_records[mode] = data


async def register(live, now):
    if not live.mode_config()['enabled']['battery_ai']:
        return {}
    record = await load(live)
    state = schedule(record.get('schedule', {}), live.settings(), now)
    if state != record.get('schedule', {}):
        await save(live, dict(record, schedule=state, daily_detail=None))
    return state


async def attempt(live, state, now):
    record = await load(live)
    state = dict(state, attempt=now)
    await save(live, dict(record, schedule=state, last_attempt=now, daily_detail=None))
    return state


def profile(parent):
    return digest([parent.settings(), parent.mode_config(), parent.co.journal.options])


async def checkpoint(live, day=None):
    """Stage the record for the same SQLite transaction as audit acceptance."""
    sim = getattr(live, 'hypothetical', False)
    if not sim and not day:
        return
    record = dict(await load(live))
    if day:
        state = record.get('schedule', {})
        if state.get('pending') != day:
            raise ValueError('Nesouhlasí datum denního přepočtu')
        record.update(schedule=dict(done=day), last_success=time.time(), daily_detail=None)
    if sim:
        record.update(profile=profile(live.parent), plan=copy.deepcopy(live.data['plan']),
                      plan_id=live.data['plan_id'])
    return key(live), record


async def committed(live, staged):
    if staged:
        mode, record = staged
        if getattr(live.co.journal, 'storage', None) is None:
            await save(live, record)
        else:
            owner(live)._daily_records[mode] = record


async def confirmed(live):
    _, record = await checkpoint(live)
    await save(live, record)


async def restored(parent, now):
    from .live import valid_plan
    if not parent.mode_config()['enabled']['battery_ai']:
        return None
    record = await load(parent)
    plan = record.get('plan')
    if record.get('profile') != profile(parent) or not plan or not record.get('plan_id'):
        return None
    if not valid_plan(plan, now):
        # An expired plan may supply economic history for a delayed request.
        # It cannot execute a past window.
        if not record.get('schedule', {}).get('pending') or not valid_plan(plan, 0):
            return None
    return copy.deepcopy(plan), record['plan_id']


def reason_code(detail):
    """Fixed public categories. Keep arbitrary controller messages private."""
    text = detail.lower()
    for code, terms in (
        ('wait_hdo', ('hdo', 'živý tarif')),
        ('wait_prices', ('cena', 'ceny', 'cenách')),
        ('wait_action', ('aktivní transakce',)),
        ('protected_plan', ('vlastní plán',)),
        ('missing_plan', ('bez schváleného',)),
        ('changed_inputs', ('podmínky se změnily',)),
        ('audit_error', ('audit', 'úložiště')),
        ('rejected', ('odmítnut',)),
    ):
        if any(term in text for term in terms):
            return code
    return 'deferred'


async def deferred(live, state, detail):
    record = await load(live)
    if record.get('schedule') == state:
        await save(live, dict(record, daily_detail=detail[:360]))


def next_time(state, minute, now):
    local = dt.datetime.fromtimestamp(now, n.TZ)
    day = local.date()
    if state.get('done') == day.isoformat():
        day += dt.timedelta(days=1)
    if state.get('pending'):
        retry = state.get('attempt', 0) + RETRY
        if state['pending'] == day.isoformat():
            return max(now, retry)
    # First actual minute at or after the configured wall time, including DST gaps.
    wall = dt.datetime.combine(day, dt.time(*divmod(int(minute), 60)), n.TZ)
    if day == local.date() and local.hour * 60 + local.minute < minute:
        wall = wall.replace(fold=local.fold if wall.replace(fold=1).timestamp() > wall.timestamp() else 0)
    stamp = wall.timestamp()
    while dt.datetime.fromtimestamp(stamp - 60, n.TZ).replace(tzinfo=None) >= wall.replace(tzinfo=None):
        stamp -= 60
    if state.get('pending'):
        stamp = min(stamp, retry)
    return max(now, stamp)


async def diagnostic(live, saved, now):
    """Read the same confirmed revision as the charts, without registering a run."""
    mode = live.data['mode']
    if (saved or {}).get('updating') or live.gate.locked():
        return dict(updating=True)
    source = (saved or {}).get('mode', mode)
    result = dict(mode=mode)
    if saved:
        plan = saved['plan']
        windows = plan.get('windows') or []
        result.update(plan_id=saved['id'], plan_mode=source,
                      start=min((w['start'] for w in windows), default=plan.get('created')),
                      end=plan.get('horizon_end'))
        info = plan.get('own_plan') or {}
        if info.get('approved') and info.get('end', 0) > now:
            result['protected_interval'] = dict(start=info.get('start'), end=info['end'])
    if source not in ('SIM', 'LIVE'):
        return result
    key_name = source.lower()
    record = getattr(live, '_daily_records', {}).get(key_name)
    if record is None:
        try:
            record = await live.hass.async_add_executor_job(
                read, live.folder / ('daily_' + key_name + '.json'),
                getattr(live.co.journal, 'storage', None), key_name)
        except STORAGE_ERRORS:
            return dict(result, reason='audit_error', detail='Stav přepočtu nelze načíst')
        if live.gate.locked() or live.data['mode'] != mode:
            return dict(updating=True)
        record = getattr(live, '_daily_records', {}).get(key_name, record)
    state = record.get('schedule', {})
    settings = live.settings()
    enabled = settings['auto_doplnit'] and live.mode_config()['enabled']['battery_ai']
    result.update(enabled=enabled, last_success=record.get('last_success'),
                  success_day=state.get('done'), last_attempt=record.get('last_attempt'),
                  pending=bool(state.get('pending')), extension_pending_day=state.get('pending'))
    if enabled and mode != 'STOP':
        result['next_at'] = next_time(state, settings['auto_doplnit_minuta'], now)
        data = (live.co.journal.simulation_context or {}) if mode == 'SIM' else live.data
        detail = record.get('daily_detail') if state.get('pending') else None
        if state.get('pending') and not detail:
            detail = data.get('adaptive_status') or live.data.get('adaptive_status')
        if data.get('blocked'):
            detail = data['blocked'][0]['reason']
        if detail:
            result.update(detail=detail, reason=reason_code(detail))
    return result
