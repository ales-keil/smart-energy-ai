"""Plan a Deye daily window against one immutable pre-action timetable."""
import datetime as dt

from .compare import n, state
from .engine import energy_charge as charge


def ordered(clocks):
    """The inverter uses local whole minutes, in program number order."""
    if len(clocks) != 6:
        return False
    try:
        times = [dt.time.fromisoformat(x) for x in clocks]
    except (ValueError, TypeError):
        return False
    return (all(x.tzinfo is None and not x.second and not x.microsecond for x in times)
            and times == sorted(set(times)))


def fit(clocks, start, end):
    """Retain as many boundaries as possible without extending the window.

    Never sort user registers in place. If no pair fits, use the validated
    six-slot layout already produced by the charging planner.
    """
    if not ordered(clocks):
        return None
    clocks = [dt.time.fromisoformat(x).isoformat() for x in clocks]
    options = []
    for i in range(5):
        for j in range(i + 1, 6):
            candidate = clocks.copy()
            candidate[i], candidate[j] = start, end
            if not ordered(candidate):
                continue
            # Avoid a collision when firmware truncates to five minutes.
            rounded = [f'{x[:3]}{int(x[3:5]) // 5 * 5:02d}:00' for x in candidate]
            edits = sum(a != b for a, b in zip(candidate, clocks))
            options.append((not ordered(rounded), edits, j - i, i, candidate))
    return min(options)[-1] if options else None


def prepare(action, raw, existing, t):
    """Derive active SOCs only after HDO, household and manual deadlines agree."""
    from .live import CHARGING, TIMES, SOCS, LOW
    values = action['values']
    base = (existing or {}).get('tou_base') or {k: state(raw, k) for k in TIMES + SOCS}
    action['tou_base'] = base.copy()
    clocks = [values[k] for k in TIMES]
    enabled = [i for i, k in enumerate(CHARGING) if values[k] == 'Grid']
    if not ordered(clocks) or not enabled or enabled[-1] == 5:
        return False
    start, end = clocks[enabled[0]], clocks[enabled[-1] + 1]
    chosen = fit([base[k] for k in TIMES], start, end) or clocks
    here = dt.datetime.fromtimestamp(t, n.TZ)
    if not start <= here.strftime('%H:%M:%S') < end:
        return False
    # Carry the physical day cutoff as well as the approved software cutoff.
    action['end'] = min(action['end'], dt.datetime.combine(
        here.date(), dt.time.fromisoformat(end), n.TZ).timestamp())
    for clock, key, mode, soc in zip(chosen, TIMES, CHARGING, SOCS):
        active = start <= clock < end
        values[key] = clock
        values[mode] = 'Grid' if active else 'Disabled'
        values[soc] = action['target'] if active else base[soc]
    action['values'] = {LOW: 99, **values}
    return True


def valid_window(action, t):
    """Validate the exact program about to be enabled, including its endpoint."""
    from .live import CHARGING, TIMES, SOCS, TOU, GRID, equal
    vals = action['values']
    clocks = [vals[k] for k in TIMES]
    if not ordered(clocks) or vals[TOU] != 'Week' or vals[GRID] != 'on':
        return False
    enabled = [i for i, k in enumerate(CHARGING) if vals[k] == 'Grid']
    if not enabled or enabled[-1] >= 5 or enabled != list(range(enabled[0], enabled[-1] + 1)):
        return False
    here = dt.datetime.fromtimestamp(t, n.TZ)
    ends = dt.datetime.combine(here.date(), dt.time.fromisoformat(clocks[enabled[-1] + 1]), n.TZ)
    return (clocks[enabled[0]] <= here.strftime('%H:%M:%S') and t < ends.timestamp() <= action['end']
            and all(equal(vals[SOCS[i]], action['target']) for i in enabled))


def hardware_limit(action, raw, t, opts, memory):
    """Max Charging Current is a ceiling, never permission to increase it."""
    from .live import MAX_AMPS, POWERS, control_ok
    if MAX_AMPS in raw or MAX_AMPS in opts.get('device_registers', {}):
        memory['max_current_seen'] = True
    if not memory.get('max_current_seen'):
        return True
    current = state(raw, MAX_AMPS)
    if not control_ok(raw, MAX_AMPS, current, t):
        return False
    volts = charge.read(raw, t)['voltage_v']
    if volts is None or not 30 <= volts <= 70:
        return False
    ceiling = min(action['kw'], n.number(current) * volts / 1000)
    registers = charge.register_power(raw, POWERS, ceiling, t)
    if not registers:
        return False
    action['values'].update(registers[0])
    action['kw'] = registers[1]
    return True
