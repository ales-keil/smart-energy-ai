"""Opt-in public, read-only 24h diagnostic report, separate from private ZIP."""
import hashlib
import json
import math
import re
import sqlite3
import tempfile
import uuid
import zlib
from contextlib import closing
from functools import lru_cache
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, build_opener, HTTPRedirectHandler

from .const import VERSION
from .fields import MAPPED,HISTORICAL_INPUTS
from .storage import Storage

REPOSITORY = 'ales-keil/smart-energy-ai'
BRANCH = 'diagnostics'
API = 'https://api.github.com/repos/' + REPOSITORY
DAY = 86400
PART_BYTES = 240_000
TREE_BYTES = 3_000_000  # Bound each Git API request, not the report.
TOKEN_PATTERN = re.compile(r'(?:github_pat_|ghp_)[A-Za-z0-9_]{20,250}\Z')
SHA = re.compile(r'[a-f0-9]{40}\Z')
IDENT = re.compile(r'[a-f0-9]{32,64}\Z')
CLOCK = re.compile(r'(?:[01][0-9]|2[0-3]):[0-5][0-9](?::[0-5][0-9])?\Z')

# Only named engineering metrics, not general-purpose JSON redaction.
from .decision_evidence import CODES, code

KEYS = frozenset('''
auto_preheat season
condition_code mode_confirmed flow_confirmed reason_code ev_reason_code battery_reason_code stop_reason_code channel delivered exception_type
outcome measurements choices mismatches requested_mode actual_mode plug connected ev_soc owner
power_w timeout_s confirmed compensating original requested_kw battery_flow_since
overlap_w margin_w efficiency delta_w load_w charging_w stamp below_since
plan_change previous_window proposed_window previous_count proposed_count impact

grid_control grid_limit_w grid_overlap_w reason_code standard_w available_w cap_w limit_w ev_w ups_w battery_w phases_w pv_w over ev_requested grid_limited
daily_status plan_mode protected_interval success_day daily_due updating
ts time now at created completed start end until horizon_end available_until first attempt attempts latency_s
extended_at last_attempt last_extend_attempt last_inputs_attempt last_conditional_attempt
last_manual_attempt last_success last_sale_end extension_pending_day next_at
start_soc end_soc min_soc target target_soc soc soc_reported soc_expected expected_soc
actual_soc predicted_soc observed actual battery battery_kw grid grid_kw grid_w pv pv_kw
house house_kw load_kw car car_kw water water2 heater_kw surplus_kw candidate_action candidate_kw sim sim_kw
power kw power_kw bms_kw bms_a voltage temperature capacity capacity_kwh
energy energy_kwh kwh charge_kwh sell_kwh buy_kwh net gross cost revenue avg price
buy_price sell_price min_price max_price nakup_cena cena_vt min_cena nabijeni_kw
prodej_kw kapacita ucinnost ucinnost_cyklu spotreba_kw dum_rezerva_soc
auto_doplnit auto_doplnit_minuta auto_extend extend_time new_prices expired
prepocet_vstupy prepocet_behem prepocet_po prepocet_interval odchylka_soc
odchylka_auto bms_plan nt_do99 nocni_cil_soc min_vysledek_kc
mode phase action kind active_action controller_phase status reason adaptive_reason
adaptive_status trigger accepted adopted pending recovery_pending valid conflict
proposed_end proposed_kw live_fresh remaining tariff nt duration guard match elapsed_s latency_s
plan_id previous_plan_id live_plan_id run_id calculation_id request_id revision_id
model_id config_revision count records measured available enabled blocked
settings effective_policy autonomy_policy used_threshold configured_threshold
learned_threshold evidence_count inputs_valid decision
plan windows previous_plan result stored_result proposed_result
adaptive adaptive_runtime replay_context deviation simulation
prices approved_prices price_signature hdo schedule state reported changed
inputs post_inputs states input_quality debug_inputs attributes mode_config
automation_sim plan_cache cache ai_cache input_baseline last_check timer_window charge_owner
charge_test_replan seen_charge_test attempted price_reported hdo_reported
allow_during allow_after allow_inputs conditional own manual
live_phase live_status live_target live_kw live_action live_recovery_pending live_measured_kw live_delta_kw
candidate_created sim_created soc_age bms vehicle_soc live_run_id
last_soc_review manual_request manual_result pending_after
economics gross net cycles charge sell avg buy sell_floor sale_floor
version selected_mode restart_pending restart_resume native owners live_owners
command_id entity previous value restore requested limit_w battery_w kind_action
physical values snapshot register_actual low_before retained_house pending started parameters error
auto_nt auto_fve auto_grid house_nt manual_charge manual_sale battery_ai battery_ai_policy
auto_nt_target auto_nt_hysteresis auto_nt_stop auto_nt_restart auto_fve_target
auto_fve_min auto_fve_hysteresis auto_grid_target sale_low_soc sale_power sale_after
sale_min_soc sale_min_price sale_minutes sale_from sale_to charge_from charge_to
charge_target charge_kw sale_soc_limit sale_price_limit sale_duration_limit sale_window
measured_ages grid_reported tariff_reported tariff_changed schedule_expiry
price_reported live_error live_fresh car_priority logovani export_obdobi
rezerva_dum nocni_dve_faze tyden95 test_nabijeni native_ready
'''.split())
ENUMS = frozenset('''
phone persistent retained independent no_active_action reevaluate window_removed blocked

daily wait_hdo wait_prices wait_action protected_plan missing_plan changed_inputs audit_error
no_action window_changed window_ended deadline_reduced power_reduced limit_reduced power_increased enable
STOP SIM LIVE DEBUG INFO WARNING ERROR CRITICAL HIGH MED LOW
on off true false unknown unavailable ok idle run restore prepare charge sell busy charge_car ai
charging discharging NT VT extended locked waiting saved stop sale_active
adaptive manual_request variant_selection preview manual startup periodic candidate_tick manual_candidate manual_candidate_request
ui_preview activation_preview saved_variant
accepted rejected requested proposed deferred completed cancelled failed evaluated
during after inputs extend extension manual conditional auto input
Nabíjení Prodej Vybíjení
Disabled Grid Gen Week Fast Stopped Eco Eco+ Charging Connected Disconnected
INITIALIZED DEGRADED native car manual_sale battery_ai battery_grid battery_fve
auto_preheat summer winter preheat_discharge domacnost_nt auto_nt auto_fve auto_grid house_nt ai_battery ai_charge ai_sale
house battery ev arm enable_charge manual_charge
'''.split()) | {'EV Connected','Waiting for EV','Waiting for surplus','Charge complete','EV Full','EV Disconnected','Bez akce', 'Čekám na podmínky', 'Čekám na nabíjení', '24 hodin'}
REASON_PREFIXES = (
    'Chybí platný rozvrh HDO',
    'Zappi nepotvrdilo Fast','Zappi nepotvrdilo STOP','Zappi: nedostupná data','Zappi: nepotvrzený Fast',
    'HDO není známé','HDO: aktuální NT nelze potvrdit','Ruční nabíjení: vysoký tarif','Ruční nabíjení: HDO není známé',
    'Auto: data vozidla nedostupná','Auto: data nedostupná','Nesoulad ovládání Deye','Skutečný tok baterie nepotvrzen',
    'Příprava nepotvrzena','Úkon ukončen',
    'HDO: neaktuální živá data', 'HDO: rozpor rozvrhu a živého stavu',
    'HDO: neplatný rozvrh', 'HDO: neznámý aktuální tarif',
    'HDO: neznámý zbývající čas NT', 'Neúplné ceny',
    'Neplatné vstupy', 'Přepočet odmítnut', 'Přepočet překročil časový rozpočet',
    'Přepočet po nabíjení odmítnut', 'Přepočet odložen', 'Přepočet po změně', 'Přepočet přijat', 'Podmínky se změnily',
    'Nový plán nelze uložit', 'Doplněn další den', 'Doplnění dalšího dne',
    'Čekám na', 'Ruční přepočet čeká', 'Přísná ekonomika',
    'Chybí', 'STOP', 'Bezpeč', 'Výkupní cena', 'Změnila se',
    'Bez schváleného plánu', 'Vlastní plán', 'Schválený horizont skončil', 'Požadavek vypršel',
    'Příprava nabíjení', 'Povolení nabíjení', 'Skončilo časové okno nabíjení',
    'Zkrátil se čas pro nabíjení', 'Obnova potvrzena', 'Domácnost NT',
    'Nedostupný', 'Vstupy se změnily', 'Nabíjení', 'Prodej', 'BMS',
)
UNIT = {'W', 'kW', 'kWh', '%', 'A', 'V', '°C', 'Kč/MWh', 'Kč/kWh', 'CZK/MWh', 'CZK/kWh', 'EUR/MWh', 'EUR/kWh', 'min', 's'}
BMS = {'BMS Charging Current', 'BMS Max Charging Current', 'BMS Voltage',
       'BMS Discharging Current', 'BMS Max Discharging Current'}
# Fixed application event names; no arbitrary event text from stored records.
EVENTS = frozenset('''
zappi_wait plan_error tuv_manual_request zappi_write_skipped mapping_changed safety_stop
zappi_mode_timeout zappi_stop_requested notification zappi_flow_timeout

integration_start startup_error startup_complete entry_start unload_requested unload_complete
ha_shutdown ha_started_refresh controller_cycle transition error measurement_cycle
measurement_inputs measurement_error source_checks self_check_start self_check_complete
self_check_error plan_calculation adaptive_plan manual_recalculate_request
live_recalculate_requested live_recalculate_deferred manual_recalculate_finalize_error
simulation_recalculate_complete simulation_preview_complete soc_boundary_review
native_end_requested prepare_timeout battery_flow_timeout start power_deviation power_return arm stop running snapshot confirmed command restore_retry
restored clock_guard_stop self_check_stop contract_export_command_blocked
variant_selection settings mode_settings diagnostic_settings api_command api_command_complete
api_command_error api_command_rejected database_migration_complete database_migration_error
github_diagnostics_sent github_diagnostics_failed
preheat_changed native_decision native_snapshot native_running native_house_handoff native_owners_changed native_notice native_action_fault
car_flow_timeout restart_resumed shutdown_restart_intent contract_export_limit
legacy_unparsed backup_error car_flow_confirmed config_migration_complete
config_migration_error config_migration_start control_read_error data_restore_committing
diagnostics_clear_error diagnostics_cleared emergency_export_requested export_complete
export_error logs_export_complete measurement_readiness measurement_recovered overlap_limit
grid_control grid_limits_requested grid_limits_confirmed missing_meter grid_excess stabilizing ramping restored within_limit
grid_current_restored charge_registers_restored deye_write_error battery_flow_confirmed charge_registers charge_register_fault overlap_prepare_timeout native_register_mismatch native_register_repair deye_timer_retry deye_timer_verified deye_timer_readback phone_notification phone_notification_error plan_preview_complete
preview reference_decision reload_requested revision_label revision_mapping_restore_requested
revision_restored safety_sale_after_upgrade soc_deviation soc_return standalone_config_normalized
startup_stage status_read_error tuv_command_intent tuv_command_sent tuv_nt_offer
tuv_off_confirmed tuv_off_retry tuv_on_confirmed tuv_parameters_requested tuv_pump_off_unconfirmed tuv_request
'''.split())


PUBLIC_CODES = frozenset(CODES | EVENTS | ENUMS)


def iso_time(value):
    if not isinstance(value, str) or not re.fullmatch(r'20[0-9]{2}-[0-9]{2}-[0-9]{2}(?:[T ][0-9]{2}:[0-9]{2}(?::[0-9]{2}(?:\.[0-9]{1,6})?)?(?:Z|[+-][0-9]{2}:[0-9]{2})?)?', value):
        return None
    try:
        datetime.fromisoformat(value.replace('Z', '+00:00'))
        return value
    except ValueError:
        return None


def number(value):
    if type(value) is bool:
        return value
    if isinstance(value, str) and re.fullmatch(r'-?[0-9]{1,12}(?:\.[0-9]{1,10})?', value):
        value = float(value)
    return value if type(value) in (int, float) and abs(value) <= 1e15 and math.isfinite(value) else None


def date_key(key):
    return iso_time(key) or (key if isinstance(key, str) and re.fullmatch(r'1[0-9]{9}(?:\.0)?', key) else None)


@lru_cache(maxsize=1)
def register_roles():
    """Only predefined internal register aliases, never user's HA mapping."""
    from .live import CHARGING, TIMES, POWERS, SOCS, TOU, GRID, GRID_AMPS, MAX_AMPS, LOW, EXPORT, SOLAR, ZAPPI
    roles = {MAX_AMPS:'max_charging_current_a', GRID_AMPS:'grid_charging_current_a', TOU:'time_of_use', GRID:'grid_charging', LOW:'low_soc',
             EXPORT:'export_power', SOLAR:'export_surplus', ZAPPI:'wallbox_mode'}
    for keys, label in ((CHARGING,'charging'), (TIMES,'time'), (POWERS,'power'), (SOCS,'soc')):
        roles.update({entity:f'program_{i}_{label}' for i, entity in enumerate(keys, 1)})
    return roles


def register_values(raw):
    if not isinstance(raw, dict):
        return {}
    out = {}
    for entity, role in register_roles().items():
        if entity in raw:
            value = project(raw[entity], 'value')
            if value is not None:
                out[role] = value
    return out


def public_inputs(raw):
    """Publish canonical role names, never the configured HA entity IDs."""
    out = {}
    if not isinstance(raw, dict):
        return out
    for role, entity in (*MAPPED.items(), *((role, entity) for entity, role in register_roles().items())):
        if role in ('ref', 'owner', 'controller', 'auto', 'home'):
            continue
        item = raw.get(entity,raw.get(HISTORICAL_INPUTS.get(role)))
        if not isinstance(item, dict):
            continue
        entry = project({k: item[k] for k in ('state', 'reported', 'changed') if k in item})
        attrs = item.get('attributes')
        a = {}
        if isinstance(attrs, dict):
            unit = attrs.get('unit_of_measurement')
            if isinstance(unit, str) and unit in UNIT:
                a['unit_of_measurement'] = unit
            if role in ('price', 'tomorrow'):
                for k, v in attrs.items():
                    key = date_key(k)
                    if key is not None:
                        if isinstance(v, (list, tuple)) and len(v) == 2:
                            vals = [number(x) for x in v]
                            if all(x is not None for x in vals):
                                a[key] = vals
                        elif number(v) is not None:
                            a[key] = number(v)
            if role == 'schedule' and isinstance(attrs.get('schedule'), list):
                a['schedule'] = project(attrs['schedule'])
            if role == 'soc':
                a.update({k: number(attrs[k]) for k in BMS if k in attrs and number(attrs[k]) is not None})
        if isinstance(item.get('unit'), str) and item['unit'] in UNIT:
            a['unit_of_measurement'] = item['unit']
        if a:
            entry['attributes'] = a
        out[role] = entry
    return out


def project(value, key='', depth=0):
    """Fail closed: only typed allowlisted fields, no raw strings/paths/options."""
    if depth > 12:
        return None
    if key in ('reason_code','condition_code','ev_reason_code','battery_reason_code','stop_reason_code','outcome'):
        return value if isinstance(value,str) and value in PUBLIC_CODES else None
    if key=='exception_type':
        if not isinstance(value,str):return None
        return value if value in {'ValueError','KeyError','TypeError','RuntimeError','TimeoutError',
            'ConnectionError','OSError','PermissionError','FileNotFoundError','AttributeError',
            'ZeroDivisionError','IndexError','AssertionError','OperationalError','IntegrityError',
            'OverflowError','HomeAssistantError','ServiceNotFound','InvalidStateError','ImportError'} else 'Exception'
    if key in ('inputs', 'post_inputs', 'states', 'input_quality', 'debug_inputs', 'physical'):
        return public_inputs(value)
    if key == 'error':
        return bool(value)
    if key == 'pending' and isinstance(value, dict):
        value = {**value, 'command_id':value.get('id')}
    if key == 'entity':
        return register_roles().get(value) if isinstance(value, str) else None
    if key in ('snapshot', 'values', 'register_actual','mismatches') and isinstance(value, dict):
        return register_values(value)
    if key == 'version':
        return value if isinstance(value, str) and re.fullmatch(r'[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}', value) else None
    if isinstance(value, dict):
        out = {}
        for k, v in value.items():
            if k in KEYS or (key in ('prices', 'approved_prices') and date_key(k)):
                z = project(v, k, depth + 1)
                if z is not None:
                    out[k] = z
        return out
    if isinstance(value, (list, tuple)):
        return [v for x in value if (v := project(x, key, depth+1)) is not None]
    if value is None:
        return None
    if isinstance(value, str):
        if key in ('reason', 'adaptive_status', 'manual_result', 'decision', 'status', 'live_status', 'guard', 'live_error'):
            if not value or value in ENUMS:
                return value
            if value.startswith('Denní přepočet potvrzených cen'):
                return 'daily_confirmed'
            if value.startswith('Denní přepočet'):
                from .daily_plan import reason_code
                return reason_code(value)
            safe=next((p for p in REASON_PREFIXES if value.startswith(p)),None)
            return safe or code(value,None)
        if key.endswith('_id'):
            return value if IDENT.fullmatch(value) else None
        if key in ('extend_time','state','value','previous','actual','original') and CLOCK.fullmatch(value):
            return value
        if key in ('state', 'start', 'end', 'until', 'extension_pending_day', 'success_day', 'daily_due') and iso_time(value):
            return value
        if value in ENUMS:
            return value
    return number(value)


def json_line(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(',', ':')) + '\n'


class DiskFiles:
    """Temporary private spool; publish only sanitized output, one part at a time."""
    def __init__(self, folder):
        self.folder = Path(folder)

    def __setitem__(self, name, data):
        (self.folder / name).write_text(data, encoding='utf-8')

    def __getitem__(self, name):
        return (self.folder / name).read_text(encoding='utf-8')

    def __iter__(self):
        return (p.name for p in self.folder.iterdir())


class Parts:
    def __init__(self, name, files):
        self.name, self.files = name, files
        self.lines, self.size, self.total, self.count = [], 0, 0, 0
        self.parts, self.issues = [], {}
        self.seen = 0
        self.first = self.last = None

    def issue(self, code, count=1):
        self.issues[code] = self.issues.get(code, 0) + count

    def flush(self):
        if self.lines:
            name = f'{self.name}-{len(self.parts)+1:03d}.jsonl'
            data = ''.join(self.lines)
            self.files[name] = data
            self.parts.append(dict(name=name, records=len(self.lines), bytes=self.size,
                                   sha256=hashlib.sha256(data.encode('utf-8')).hexdigest()))
            self.lines, self.size = [], 0

    def add(self, value, ts):
        line = json_line(value)
        size = len(line.encode('utf-8'))
        if self.size + size > PART_BYTES:
            self.flush()
        self.lines.append(line)
        self.size += size
        self.total += size
        self.count += 1
        self.first = ts if self.first is None else min(self.first, ts)
        self.last = ts if self.last is None else max(self.last, ts)
        # Keep a large individual record intact in its own part.
        if self.size >= PART_BYTES:
            self.flush()

    def summary(self):
        self.flush()
        return dict(records=self.count, source_records=self.seen, bytes=self.total,
                    parts=len(self.parts), files=self.parts, first_ts=self.first,
                    last_ts=self.last, partial=bool(self.issues), issues=self.issues)


def report(folder, now, current=None, *, files=None):
    """Export all retained records in the exact rolling UTC window.
    The public typed projection is independent of verbosity and of private ZIP.
    A short history is not fabricated; manifest exposes actual coverage.
    """
    from .runtime_audit import EXPORT_LOCK
    # Serialize with clear/restore/migration, not with runtime measurement writes.
    # Release the lock before any network request.
    with EXPORT_LOCK:
        return _report(folder, now, current, files)


def _report(folder, now, current, files):
    from .journal import unpack
    from .diagnostic_logs import rows
    lo = now - DAY
    folder = Path(folder)
    files = {} if files is None else files
    summary = {}
    streams = {n: Parts(n, files) for n in ('plan-runs', 'samples', 'logs')}
    path = folder / 'comparison.sqlite'
    if path.is_file() and not path.is_symlink():
        try:
            with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro', uri=True, timeout=5)) as db:
                db.execute('BEGIN')
                for name, sink in ((n, streams[n]) for n in ('plan-runs', 'samples')):
                    try:
                        if name == 'plan-runs':
                            query = """SELECT created,id,request_id,mode,trigger,revision_id,model_id,status,completed,reason,inputs_hash,old_hash,result_hash
                                FROM plan_runs WHERE created BETWEEN ? AND ? ORDER BY created DESC,id"""
                            for row in db.execute(query, (lo, now)):
                                sink.seen += 1
                                cleaned = project(dict(zip(('created','run_id','request_id','mode','trigger','revision_id','model_id','status','completed','reason'),row[:10])))
                                for key, digest in zip(('audit','previous_plan','stored_result'), row[10:]):
                                    if digest is not None:
                                        try:
                                            cleaned[key] = project(Storage.get(db, digest))
                                        except (ValueError, KeyError, TypeError, sqlite3.Error):
                                            sink.issue('unreadable_payload')
                                # Variant rows live separately; retain comparison evidence
                                # without arbitrary variant names or private descriptions.
                                variants = []
                                for ordinal, status, reason, digest in db.execute(
                                        'SELECT ordinal,status,reason,payload_hash FROM plan_variants WHERE run_id=? ORDER BY ordinal', (row[1],)):
                                    variant = dict(ordinal=ordinal, **project(dict(status=status, reason=reason)))
                                    if digest is not None:
                                        try:
                                            variant['result'] = project(Storage.get(db, digest))
                                        except (ValueError, KeyError, TypeError, sqlite3.Error):
                                            sink.issue('unreadable_variant')
                                    variants.append(variant)
                                if variants:
                                    cleaned['stored_variants'] = variants
                                sink.add(cleaned, row[0])
                        else:
                            for ts, packed in db.execute('SELECT ts,data FROM samples WHERE ts BETWEEN ? AND ? ORDER BY ts DESC', (lo, now)):
                                sink.seen += 1
                                try:
                                    raw = unpack(packed)
                                    if not isinstance(raw, dict):
                                        raise ValueError('Invalid sample')
                                    sink.add({'ts':ts, 'sample':project(raw)}, ts)
                                except (ValueError, TypeError, KeyError, zlib.error, AttributeError):
                                    sink.issue('unreadable_record')
                    except (sqlite3.Error, ValueError, TypeError, KeyError, OSError):
                        sink.issue('read_failed')
        except (sqlite3.Error, OSError):
            for name in ('plan-runs', 'samples'):
                streams[name].issue('database_unavailable')
    else:
        for name in ('plan-runs', 'samples'):
            streams[name].issue('database_unavailable')
    sink = streams['logs']
    issues = []
    try:
        # No interactive search scan limit or time/byte/row budget for exports.
        with closing(rows(folder, lo, now, issues)) as iterator:
            for row in iterator:
                ts = row.get('ts')
                if ts is None:
                    sink.issue('unknown_time')
                    continue
                if not lo <= ts <= now:
                    continue
                sink.seen += 1
                event = row.get('event')
                # Source names can contain legacy file suffixes; publish fixed roles only.
                source = row.get('source', '')
                stream = 'live' if 'live_events.jsonl' in source else 'runtime'
                try:
                    public=project(row.get('record', {}))
                    # The event, numeric evidence and audited codes survive even
                    # when the original description contains personal text.
                    if isinstance(public,dict) and 'reason_code' not in public:
                        public['reason_code']=code(row['record'].get('reason'),event if event in EVENTS else 'unclassified_event')
                    sink.add({'ts':ts,'event':event if event in EVENTS else 'unclassified_event',
                              'stream':stream,
                              'level':row['level'] if row['level'] in ENUMS else 'unknown',
                              'record':public}, ts)
                except (ValueError, TypeError, KeyError, AttributeError):
                    sink.issue('unreadable_record')
    except (OSError, ValueError, TypeError, KeyError, sqlite3.Error):
        sink.issue('read_failed')
    if issues:
        sink.issue('source_read_issues', len(issues))
    for name, sink in streams.items():
        summary[name] = sink.summary()
    if current is not None:
        raw = json_line(project(current))
        files['current.json'] = raw
        size = len(raw.encode('utf-8'))
        summary['current'] = dict(records=1, source_records=1, parts=1, bytes=size, partial=False,
                                  files=[dict(name='current.json', records=1, bytes=size,
                                              sha256=hashlib.sha256(raw.encode('utf-8')).hexdigest())])
    partial = any(x['partial'] for x in summary.values())
    files['report.json'] = json_line(dict(schema=2, integration_version=VERSION,
        from_utc=datetime.fromtimestamp(lo,timezone.utc).isoformat(),
        to_utc=datetime.fromtimestamp(now,timezone.utc).isoformat(),
        seconds=DAY, public=True, partial=partial, streams=summary,
        current_available=current is not None,
        note='All retained records in the UTC window; actual first/last timestamps, not inferred coverage. Allowlisted technical metrics. Private ZIP, entity mapping, free text and credentials excluded. JSONL in source order.'))
    return files, partial, summary


class UploadError(Exception):
    """Only static messages, never remote response content or token."""


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def token_path(folder):
    return Path(folder).parent / '.storage' / 'energie_ai_sim_github_diagnostics.json'


def load_token(folder):
    path = token_path(folder)
    if path.is_symlink() or not path.is_file():
        return ''
    try:
        with path.open(encoding='utf-8') as f:
            value = json.loads(f.read(4096)).get('token','')
        return value if isinstance(value,str) and TOKEN_PATTERN.fullmatch(value) else ''
    except (OSError, ValueError, TypeError, AttributeError):
        return ''


def request(token, method, path, body=None, missing=False):
    data = None if body is None else json.dumps(body,ensure_ascii=False).encode('utf-8')
    req = Request(API+path, data=data, method=method, headers={
        'Authorization':'Bearer '+token, 'Accept':'application/vnd.github+json',
        'Content-Type':'application/json', 'X-GitHub-Api-Version':'2022-11-28',
        'User-Agent':'Smart-Energy-AI-Diagnostics'})
    try:
        with build_opener(NoRedirect()).open(req, timeout=20) as res:
            return json.loads(res.read(2_000_000))
    except HTTPError as exc:
        if exc.code == 404 and missing:
            return None
        raise UploadError('GitHub odmítl požadavek (HTTP '+str(exc.code)+'). Ověř token, oprávnění a zkus znovu.') from None
    except (URLError, TimeoutError, OSError, ValueError):
        raise UploadError('GitHub není dostupný nebo nevrátil platnou odpověď.') from None


def checked_sha(value):
    if not isinstance(value,str) or not SHA.fullmatch(value):
        raise UploadError('GitHub nevrátil platný identifikátor objektu.')
    return value


def upload(folder, supplied_token, now, current=None, transport=request):
    """Create one atomic commit on diagnostics, never push to a source branch."""
    if not isinstance(supplied_token,str) or (supplied_token and not TOKEN_PATTERN.fullmatch(supplied_token)):
        raise UploadError('Zadej platný GitHub personal access token.')
    token = supplied_token or load_token(folder)
    if not token:
        raise UploadError('Nejprve zadej GitHub token s oprávněním Contents: read and write.')
    with tempfile.TemporaryDirectory(prefix='.public-report-', dir=folder) as tmp:
        files, partial, summary = report(folder, now, current, files=DiskFiles(tmp))
        return publish(files, partial, summary, folder, token, supplied_token, now, transport)


def publish(files, partial, summary, folder, token, supplied_token, now, transport):
    ident = datetime.fromtimestamp(now,timezone.utc).strftime('%Y-%m-%d_%H%M%SZ')+'_'+uuid.uuid4().hex[:12]
    ref_path = '/git/ref/heads/'+BRANCH
    old = transport(token,'GET',ref_path,missing=True)
    parent = checked_sha(old['object']['sha']) if old is not None else None
    tree = None
    if parent:
        commit = transport(token,'GET','/git/commits/'+parent)
        tree = checked_sha(commit['tree']['sha'])
    entries, size, total = [], 0, 0

    def flush(base, entries):
        body = {'tree':entries}
        if base:
            body['base_tree'] = base
        return checked_sha(transport(token,'POST','/git/trees',body)['sha'])

    for name in sorted(files):
        data = files[name]
        total += len(data.encode('utf-8'))
        entry = dict(path=ident+'/'+name, mode='100644', type='blob', content=data)
        length = len(json.dumps(entry, ensure_ascii=False).encode('utf-8')) + 2
        if entries and size+length > TREE_BYTES:
            tree = flush(tree, entries)
            entries, size = [], 0
        entries.append(entry)
        size += length
    if entries:
        tree = flush(tree, entries)
    sha = checked_sha(transport(token,'POST','/git/commits',dict(message='Smart Energy AI diagnostic '+ident,tree=tree,parents=[parent] if parent else []))['sha'])
    if parent:
        ref = transport(token,'PATCH','/git/refs/heads/'+BRANCH,dict(sha=sha,force=False))
    else:
        ref = transport(token,'POST','/git/refs',dict(ref='refs/heads/'+BRANCH,sha=sha))
    if checked_sha(ref['object']['sha']) != sha:
        raise UploadError('GitHub nepotvrdil uložení reportu.')
    saved = True
    if supplied_token:
        from .live import atomic
        try:
            atomic(token_path(folder), {'token':token})
        except (OSError, ValueError):
            saved = False
    return dict(ok=True, partial=partial, report=ident, commit=sha, token_saved=saved,
                url=f'https://github.com/{REPOSITORY}/tree/{BRANCH}/{ident}',
                streams=summary, bytes=total)
