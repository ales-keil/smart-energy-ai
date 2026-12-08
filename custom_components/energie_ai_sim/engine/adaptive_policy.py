"""Explicit autonomy ceiling and opt-in SOC tolerance; no physical writes."""
import hashlib
import json
import math
import statistics
from . import energy_preferences as pref

PROFILES = ('Vlastní', 'LOW', 'MED', 'HIGH', 'EXTRA HIGH')
NEW_DEFAULTS = {'ai_autonomy': 'Vlastní', 'odchylka_auto': False}
EVIDENCE_SOURCE = 'live_soc_boundary'
EVIDENCE_LIMIT = 32
EVIDENCE_MIN = 12
EVIDENCE_AGE = 30 * 86400


def finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def evidence_context(options, settings):
    if not isinstance(options, dict) or not isinstance(settings, dict):
        return None
    entities = options.get('entities')
    if not isinstance(entities, dict):
        return None
    entity = entities.get('soc')
    capacity = settings.get('kapacita', 50)
    if not isinstance(entity, str) or not entity or not finite(capacity):
        return None
    return hashlib.sha256(json.dumps([entity, float(capacity)], separators=(',', ':')).encode()).hexdigest()


def learned_tolerance(model, now, context):
    row = model.get('soc_error', {}) if isinstance(model, dict) else {}
    recent = row.get('qualified_recent', []) if isinstance(row, dict) else []
    unique = {}
    reports = set()
    if isinstance(recent, list) and context and finite(now):
        for sample in recent[-EVIDENCE_LIMIT:]:
            if not isinstance(sample, dict) or sample.get('source') != EVIDENCE_SOURCE or sample.get('context') != context:
                continue
            at, report, error, key = (sample.get(k) for k in ('at', 'reported', 'error', 'boundary'))
            if not all(finite(v) for v in (at, report, error)) or not isinstance(key, str):
                continue
            if not (0 <= now-at <= EVIDENCE_AGE and 0 <= at-report <= 90 and abs(error) <= 100):
                continue
            if key in unique or report in reports:
                continue
            reports.add(report)
            unique[key] = (at, abs(error))
    n = len(unique)
    last = max((x[0] for x in unique.values()), default=None)
    if n < EVIDENCE_MIN:
        return dict(value=None, samples=n, last_at=last, reason='Nedostatek doložených LIVE hranic')
    suggested = round(max(1., min(50., 2 * statistics.median(x[1] for x in unique.values()))), 1)
    return dict(value=suggested, samples=n, last_at=last, reason='2× medián absolutní chyby LIVE hranic')


def resolve(settings, model, now, context=None):
    """Effective copy only. A profile restricts, never grants existing consent."""
    effective = dict(settings)
    profile = settings.get('ai_autonomy', 'Vlastní')
    if profile not in PROFILES:
        raise ValueError('Neplatná samostatnost AI')
    during = profile in ('Vlastní', 'EXTRA HIGH')
    inputs_after = during or profile == 'HIGH'
    soc_replan = profile != 'LOW'
    effective['prepocet_vstupy'] = settings.get('prepocet_vstupy', True) and inputs_after
    effective['prepocet_po'] = settings.get('prepocet_po', False) and inputs_after
    effective['prepocet_behem'] = settings.get('prepocet_behem', False) and during
    if not soc_replan:
        effective['odchylka_rezim'] = pref.NOTIFY
    configured = settings.get('odchylka_soc', 5)
    if not finite(configured) or not 1 <= configured <= 50:
        raise ValueError('Neplatná tolerance SOC')
    learned = learned_tolerance(model, now, context)
    auto = settings.get('odchylka_auto', False) is True
    used = configured
    if not auto:
        reason = 'Ruční tolerance'
    elif not during:
        reason = 'Profil nepovoluje adaptivní toleranci; ruční hodnota'
    elif learned['value'] is None:
        reason = learned['reason'] + '; ruční hodnota'
    else:
        used = min(configured, learned['value'])
        reason = learned['reason'] + '; nejvýše ruční práh'
    effective['odchylka_soc'] = used
    return effective, dict(profile=profile, allow_during=during, allow_inputs=inputs_after,
        allow_after=inputs_after, allow_soc_replan=soc_replan, during=effective['prepocet_behem'],
        after=effective['prepocet_po'], inputs=effective['prepocet_vstupy'],
        configured_reaction=settings.get('odchylka_rezim', pref.NOTIFY),
        used_reaction=effective.get('odchylka_rezim', pref.NOTIFY),
        configured_threshold=configured, learned_threshold=learned['value'], used_threshold=used,
        auto_requested=auto, evidence_count=learned['samples'], evidence_last_at=learned['last_at'],
        reason=reason, at=now)
