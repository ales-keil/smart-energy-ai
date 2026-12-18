"""One durable civil-day request per execution mode. Never restore actuator state."""
import copy
import datetime as dt
import json
import sqlite3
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
        await save(live, dict(record, schedule=state))
    return state


async def attempt(live, state, now):
    record = await load(live)
    state = dict(state, attempt=now)
    await save(live, dict(record, schedule=state))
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
        record['schedule'] = dict(done=day)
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
