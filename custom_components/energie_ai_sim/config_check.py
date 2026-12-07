"""Check missing *configuration*, not transient device availability. No writes."""
from collections.abc import Mapping
from .setup_sources import weekly_schedule
from .fields import FIELDS

LABELS = {k: label for group in FIELDS.values() for k, _, label, _ in group}
LABELS.update(hdo_workdays='Rozvrh NT – pracovní dny', hdo_weekend='Rozvrh NT – víkend')


def missing_settings(options, get_state):
    """Return missing stored inputs for planning; do not remap offline devices."""
    entities = options.get('entities', {})
    if not isinstance(entities, Mapping):
        entities = {}
    required = ['soc', 'price']
    if options.get('hdo_source') != 'manual':
        required.append('schedule')
    if options.get('paired', True):
        required.append('stop')
    missing = [key for key in required if not entities.get(key)]
    if options.get('hdo_source') == 'manual':
        try:
            weekly_schedule(options.get('hdo_workdays'), options.get('hdo_weekend'))
        except ValueError:
            missing.extend(('hdo_workdays', 'hdo_weekend'))
    soc = get_state(entities['soc']) if entities.get('soc') else None
    if soc is not None and soc.state not in ('unknown', 'unavailable'):
        for key, attr in (('amps', 'BMS Charging Current'), ('volts', 'BMS Voltage')):
            if not entities.get(key) and attr not in soc.attributes:
                missing.append(key)
    return missing
