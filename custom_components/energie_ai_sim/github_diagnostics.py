"""Opt-in public, read-only 24h diagnostic report, separate from private ZIP."""
import json
import math
import re
import sqlite3
import time
import uuid
import zlib
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, build_opener, HTTPRedirectHandler

from .const import VERSION
from .fields import MAPPED
from .storage import Storage

REPOSITORY = 'ales-keil/smart-energy-ai'
BRANCH = 'diagnostics'
API = 'https://api.github.com/repos/' + REPOSITORY
DAY = 86400
PART_BYTES = 240_000
STREAM_BYTES = 2_000_000
MAX_ROWS = 12000
TOKEN_PATTERN = re.compile(r'(?:github_pat_|ghp_)[A-Za-z0-9_]{20,250}\Z')
SHA = re.compile(r'[a-f0-9]{40}\Z')
IDENT = re.compile(r'[a-f0-9]{32,64}\Z')
CLOCK = re.compile(r'(?:[01][0-9]|2[0-3]):[0-5][0-9](?::[0-5][0-9])?\Z')

# Only named engineering metrics, not general-purpose JSON redaction.
KEYS = frozenset('''
daily_status plan_mode protected_interval success_day daily_due updating
ts time now at created completed start end until horizon_end available_until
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
'''.split())
ENUMS = frozenset('''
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
'''.split()) | {'Bez akce', 'Čekám na podmínky', 'Čekám na nabíjení'}
REASON_PREFIXES = (
    'HDO: neaktuální živá data', 'HDO: rozpor rozvrhu a živého stavu',
    'HDO: neplatný rozvrh', 'HDO: neznámý aktuální tarif',
    'HDO: neznámý zbývající čas NT', 'Neúplné ceny',
    'Neplatné vstupy', 'Přepočet odmítnut', 'Přepočet překročil časový rozpočet',
    'Přepočet po nabíjení odmítnut', 'Přepočet odložen', 'Přepočet po změně', 'Přepočet přijat', 'Podmínky se změnily',
    'Nový plán nelze uložit', 'Doplněn další den', 'Doplnění dalšího dne',
    'Čekám na', 'Ruční přepočet čeká', 'Přísná ekonomika',
    'Chybí', 'STOP', 'Bezpeč', 'Výkupní cena', 'Změnila se',
    'Bez schváleného plánu', 'Vlastní plán', 'Schválený horizont skončil', 'Požadavek vypršel',
)
UNIT = {'W', 'kW', 'kWh', '%', 'A', 'V', '°C', 'Kč/MWh', 'Kč/kWh', 'CZK/MWh', 'CZK/kWh', 'EUR/MWh', 'EUR/kWh', 'min', 's'}
BMS = {'BMS Charging Current', 'BMS Max Charging Current', 'BMS Voltage',
       'BMS Discharging Current', 'BMS Max Discharging Current'}
# Fixed application event names; no arbitrary event text from stored records.
EVENTS = frozenset('''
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
'''.split())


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


def public_inputs(raw):
    """Publish canonical role names, never the configured HA entity IDs."""
    out = {}
    if not isinstance(raw, dict):
        return out
    for role, entity in MAPPED.items():
        if role in ('ref', 'owner', 'controller', 'auto', 'home', 'plug', 'wallstatus'):
            continue
        item = raw.get(entity)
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
    if key in ('inputs', 'post_inputs', 'states', 'input_quality', 'debug_inputs'):
        return public_inputs(value)
    if isinstance(value, dict):
        out = {}
        for k, v in value.items():
            if k in KEYS or (key in ('prices', 'approved_prices') and date_key(k)):
                z = project(v, k, depth + 1)
                if z is not None:
                    out[k] = z
        return out
    if isinstance(value, (list, tuple)):
        return [v for x in value[:2000] if (v := project(x, key, depth+1)) is not None]
    if value is None:
        return None
    if isinstance(value, str):
        if key in ('reason', 'adaptive_status', 'manual_result', 'decision', 'status', 'live_status', 'guard'):
            if value in ENUMS:
                return value
            if value.startswith('Denní přepočet potvrzených cen'):
                return 'daily_confirmed'
            if value.startswith('Denní přepočet'):
                from .daily_plan import reason_code
                return reason_code(value)
            return next((p for p in REASON_PREFIXES if value.startswith(p)), 'other')
        if key.endswith('_id'):
            return value if IDENT.fullmatch(value) else None
        if key == 'extend_time' and CLOCK.fullmatch(value):
            return value
        if key in ('state', 'start', 'end', 'until', 'extension_pending_day', 'success_day', 'daily_due') and iso_time(value):
            return value
        if value in ENUMS:
            return value
    return number(value)


def json_line(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(',', ':')) + '\n'


class Parts:
    def __init__(self, name, files):
        self.name, self.files = name, files
        self.lines, self.size, self.total, self.count, self.part = [], 0, 0, 0, 0
        self.partial = False

    def flush(self):
        if self.lines:
            self.part += 1
            self.files[f'{self.name}-{self.part:03d}.jsonl'] = ''.join(self.lines)
            self.lines, self.size = [], 0

    def add(self, value):
        line = json_line(value)
        size = len(line.encode('utf-8'))
        if size > PART_BYTES or self.total + size > STREAM_BYTES or self.count >= MAX_ROWS:
            self.partial = True
            return False
        if self.size + size > PART_BYTES:
            self.flush()
        self.lines.append(line)
        self.size += size
        self.total += size
        self.count += 1
        return True

    def summary(self):
        self.flush()
        return dict(records=self.count, bytes=self.total, parts=self.part, partial=self.partial)


def report(folder, now, current=None):
    """Read only the rolling UTC window. Separate budgets prevent sample/log floods
    from consuming the planning evidence. No private ZIP, backups or raw DB."""
    from .journal import unpack
    from .diagnostic_logs import rows
    lo = now - DAY
    folder = Path(folder)
    files, summary = {}, {}
    streams = {n: Parts(n, files) for n in ('plan-runs', 'samples', 'logs')}
    path = folder / 'comparison.sqlite'
    if path.is_file() and not path.is_symlink():
        try:
            with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro', uri=True, timeout=5)) as db:
                db.execute('BEGIN')
                for name in ('plan-runs', 'samples'):
                    sink = streams[name]
                    try:
                        if name == 'plan-runs':
                            query = '''SELECT created,id,request_id,mode,trigger,revision_id,model_id,status,completed,reason,inputs_hash,old_hash,result_hash
                                FROM plan_runs WHERE created BETWEEN ? AND ? ORDER BY created DESC,id'''
                            deadline=time.monotonic()+25
                            for index,row in enumerate(db.execute(query, (lo, now))):
                                if index >= MAX_ROWS or time.monotonic()>deadline:
                                    sink.partial=True
                                    break
                                data = dict(zip(('created','run_id','request_id','mode','trigger','revision_id','model_id','status','completed','reason'),row[:10]))
                                for key, digest in zip(('audit','previous_plan','stored_result'), row[10:]):
                                    if digest is not None:
                                        try:
                                            data[key] = project(Storage.get(db, digest))
                                        except (ValueError, KeyError, TypeError, sqlite3.Error):
                                            sink.partial = True
                                cleaned = project(dict(zip(('created','run_id','request_id','mode','trigger','revision_id','model_id','status','completed','reason'),row[:10])))
                                cleaned.update({k:data[k] for k in ('audit','previous_plan','stored_result') if k in data})
                                if not sink.add(cleaned) and sink.total >= STREAM_BYTES - PART_BYTES:
                                    break
                        else:
                            deadline=time.monotonic()+25
                            for index,(ts, packed) in enumerate(db.execute('SELECT ts,data FROM samples WHERE ts BETWEEN ? AND ? ORDER BY ts DESC', (lo, now))):
                                if index >= MAX_ROWS or time.monotonic()>deadline:
                                    sink.partial=True
                                    break
                                try:
                                    raw=unpack(packed)
                                    # Debug inputs duplicate complete price arrays in every sample.
                                    raw.pop('debug_inputs',None)
                                    row = project(raw)
                                    if not sink.add({'ts':ts, 'sample':row}):
                                        break
                                except (ValueError, TypeError, KeyError, OSError, zlib.error, AttributeError):
                                    sink.partial = True
                    except (sqlite3.Error, ValueError, TypeError, KeyError, OSError):
                        sink.partial = True
        except (sqlite3.Error, OSError):
            streams['plan-runs'].partial = streams['samples'].partial = True
    else:
        streams['plan-runs'].partial = streams['samples'].partial = True
    sink = streams['logs']
    issues = []
    budget = {'scanned':0, 'deadline':time.monotonic()+25, 'limited':False}
    try:
        iterator = rows(folder,lo,now,issues,budget=budget)
        with closing(iterator):
            for row in iterator:
                ts = row.get('ts')
                if not isinstance(ts,(int,float)) or not lo <= ts <= now:
                    continue
                event = row.get('event')
                # Keep the timestamp and severity even for unrecognized events.
                data = {'ts':ts,'event':event if event in EVENTS else 'other',
                        'level':row['level'] if row['level'] in ENUMS else 'unknown',
                        'record':project({k:v for k,v in row.get('record',{}).items() if k not in ('inputs','post_inputs','states','debug_inputs','previous_plan','result','proposed_result','plan')})}
                if not sink.add(data):
                    break
    except (OSError, ValueError, TypeError, KeyError, sqlite3.Error):
        sink.partial = True
    sink.partial |= bool(issues or budget['limited'])
    for name, sink in streams.items():
        summary[name] = sink.summary()
    if current is not None:
        safe = project(current)
        raw = json_line(safe)
        if len(raw.encode('utf-8')) <= PART_BYTES:
            files['current.json'] = raw
        else:
            summary['current'] = {'partial':True}
    partial = any(x['partial'] for x in summary.values())
    files['report.json'] = json_line(dict(schema=1, integration_version=VERSION,
        from_utc=datetime.fromtimestamp(lo,timezone.utc).isoformat(),
        to_utc=datetime.fromtimestamp(now,timezone.utc).isoformat(),
        seconds=DAY, public=True, partial=partial, streams=summary,
        note='Allowlisted technical metrics. Private ZIP, entity mapping, free text and credentials excluded. JSONL newest first per database stream.'))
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
    files, partial, summary = report(folder,now,current)
    ident = datetime.fromtimestamp(now,timezone.utc).strftime('%Y-%m-%d_%H%M%SZ')+'_'+uuid.uuid4().hex[:12]
    ref_path = '/git/ref/heads/'+BRANCH
    old = transport(token,'GET',ref_path,missing=True)
    parent = checked_sha(old['object']['sha']) if old is not None else None
    body = {'tree':[dict(path=ident+'/'+name,mode='100644',type='blob',content=data) for name,data in sorted(files.items())]}
    if parent:
        commit = transport(token,'GET','/git/commits/'+parent)
        body['base_tree'] = checked_sha(commit['tree']['sha'])
    tree = checked_sha(transport(token,'POST','/git/trees',body)['sha'])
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
                streams=summary, bytes=sum(len(x.encode('utf-8')) for x in files.values()))
