"""N14-05: configured AC export ceiling and independent physical grid monitoring.

Stored requests are not rewritten. This is a command ceiling, not a guarantee
that the site export (including PV) never exceeds the contractual limit.
"""
import math

LIMIT_W = 4600
LIMIT_KW = LIMIT_W / 1000
GRID_KEY = 'sensor.deye_stridac_external_power'
MAX_AGE = 180


def number(value):
    if isinstance(value, bool):
        return None
    try:
        result = float(value)
        return result if math.isfinite(result) else None
    except (ValueError, TypeError, OverflowError):
        return None


def cap_w(value):
    v = number(value)
    return max(0., min(LIMIT_W, v)) if v is not None else 0.


def cap_kw(value):
    v = number(value)
    return max(0., min(LIMIT_KW, v)) if v is not None else 0.


def configuration(settings, modes):
    automatic = number(settings.get('prodej_kw'))
    manual = number(modes.get('parameters', {}).get('sale_power'))
    return dict(limit_w=LIMIT_W, requested_auto_kw=automatic,
                effective_auto_kw=cap_kw(automatic),
                requested_manual_w=manual, effective_manual_w=cap_w(manual),
                above_auto=automatic is not None and automatic > LIMIT_KW,
                above_manual=manual is not None and manual > LIMIT_W)


def observe(raw, now, options, previous=None):
    """Pure physical grid observation. Unknown never proves a return to limit.

    The canonical raw key has not yet been inverted or converted by prepare().
    Only the explicitly mapped grid sensor is accepted. No inferred PV/battery
    sum, no forecast overlay, no future or stale report.
    """
    prior = previous if isinstance(previous, dict) else {}
    row = raw.get(GRID_KEY) or {}
    mapped = (options.get('entities') or {}).get('grid')
    unit = (row.get('attributes') or {}).get('unit_of_measurement')
    value, stamp = number(row.get('state')), number(row.get('reported'))
    result = dict(limit_w=LIMIT_W, quality='unknown', active=prior.get('active'),
                  measured_w=None, reported=None, last_export_w=prior.get('last_export_w'),
                  last_reported=prior.get('last_reported'), since=prior.get('since'),
                  source=mapped, transition=None)
    if not mapped or unit not in ('W', 'kW') or value is None or stamp is None or not 0 <= now-stamp <= MAX_AGE:
        return result
    signed = value * (1000 if unit == 'kW' else 1)
    if abs(signed) > 100000:
        return result
    if options.get('invert_grid'):
        signed = -signed
    export = max(0., -signed)
    active = export > LIMIT_W
    result.update(quality='fresh', active=active, measured_w=export, reported=stamp,
                  last_export_w=export, last_reported=stamp,
                  since=(prior.get('since') if prior.get('active') is True else stamp) if active else None)
    if active and prior.get('active') is not True:
        result['transition']='exceeded'
    elif not active and prior.get('active') is True:
        result['transition']='returned'
    return result
