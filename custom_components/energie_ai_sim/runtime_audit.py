"""Cumulative private startup/runtime audit, independent of SQLite and device writes."""
from collections.abc import Mapping
from contextlib import closing, ExitStack, contextmanager, nullcontext
from pathlib import Path
import json, logging, os, shutil, sqlite3, sys, threading, time, uuid, zipfile, tempfile, re, hashlib, stat
from datetime import datetime, timezone
from .const import VERSION, CONTROL_MAX_AGE, DB_SCHEMA
from .config_check import missing_settings, LABELS
from .setup_sources import selectable

LOG = logging.getLogger(__name__)
FILES = ('runtime.jsonl', 'runtime.jsonl.1', 'runtime.jsonl.2')
MAX_BYTES = 10 * 1024**2
_LOCK = threading.Lock()
EXPORT_LOCK = threading.RLock()
STREAMS = ('runtime.jsonl','live_events.jsonl')
_SECRET = re.compile(r'password|passwd|token|secret|api[_-]?key|authorization|credential|cookie|private[_-]?key',re.I)
_SECRET_TEXT = re.compile(r'(?i)(bearer\s+)[^\s,;]+|((?:password|passwd|token|secret|api[_-]?key|authorization|credential|cookie)\s*[=:]\s*)[^\s,;]+')


_TOKEN_TEXT = re.compile(r"(?i)(?:github_pat_|gh[pousr]_)[a-z0-9_]{8,}|(?:https?://)[^\s/@]+:[^\s/@]+@|(?:\beyJ[\w-]+\.[\w-]+\.[\w-]+)")
_QUOTED_SECRET = re.compile(r"""(?i)(?:['"]?(?:password|passwd|token|access_token|secret|api[_-]?key|authorization|credential|cookie|private[_-]?key)['"]?\s*[=:]\s*)(?:['"][^'"]*['"]|(?:bearer|basic)\s+[^\s,;]+|[^\s,;]+)""")


def redact(value):
    """Best-effort redaction for diagnostic copies, never for controller state."""
    if isinstance(value,Mapping):return {str(k):'[REDACTED]' if _SECRET.search(str(k)) else redact(v) for k,v in value.items()}
    if isinstance(value,(list,tuple)):return [redact(v) for v in value]
    if isinstance(value,str):
        value=_TOKEN_TEXT.sub('[REDACTED]',value)
        value=_QUOTED_SECRET.sub('[REDACTED]',value)
        return _SECRET_TEXT.sub(lambda m:(m.group(1) or m.group(2))+'[REDACTED]',value)
    return value


def is_log_name(name,streams=STREAMS):
    return any(re.fullmatch(re.escape(stream)+r'(?:\.[0-9]+)?',name) or name in ('db_'+stream,'emergency_'+stream) for stream in streams)


def log_paths(folder,streams=STREAMS):
    return sorted((p for p in Path(folder).iterdir() if is_log_name(p.name,streams) and not p.is_symlink() and p.is_file()),key=lambda p:p.name) if Path(folder).is_dir() else []


def append_log(folder,stream,record):
    if stream not in STREAMS:raise ValueError('Neznámý diagnostický stream')
    line=(json.dumps(redact(record),ensure_ascii=False,default=str)+'\n').encode('utf-8')
    with _LOCK:
        folder.mkdir(parents=True,exist_ok=True)
        failure=None
        try:
            from .storage_runtime import active_storage
            storage=active_storage(folder)
            if storage is not None:
                storage.append_event(stream,json.loads(line));return
        except (OSError,ValueError,TypeError,KeyError,sqlite3.Error) as exc:failure=exc
        path=folder/('emergency_'+stream if failure else stream)
        if path.is_symlink():raise OSError('Diagnostický soubor je symbolický odkaz')
        if not failure and path.exists() and path.stat().st_size and path.stat().st_size+len(line)>MAX_BYTES:
            serial=max([int(p.name.rsplit('.',1)[1]) for p in log_paths(folder,(stream,)) if re.fullmatch(re.escape(stream)+r'\.[0-9]+',p.name)],default=0)+1
            target=folder/(stream+'.'+str(serial))
            while os.path.lexists(target):
                serial+=1;target=folder/(stream+'.'+str(serial))
            os.rename(path,target)
        fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_APPEND|getattr(os,'O_NOFOLLOW',0),0o600)
        with os.fdopen(fd,'ab') as out:
            out.write(line)
            if failure:out.flush();os.fsync(out.fileno())
        if failure:raise OSError('SQLite audit unavailable; emergency log saved') from failure


@contextmanager
def log_snapshot(folder,streams=STREAMS):
    # Capture immutable byte lengths and handles under the append lock.
    # ZIP compression runs outside the append lock.
    with ExitStack() as stack:
        sources=[]
        with _LOCK:
            for path in log_paths(folder,streams):
                f=stack.enter_context(path.open('rb'))
                sources.append((path.name,f,os.fstat(f.fileno()).st_size))
        yield sources


def write_log_archive(z,folder,prefix='',streams=STREAMS,include_db=True,storage_snapshot=None,db_connection=None):
    # Active handles survive rotation; numbered segments are immutable under EXPORT_LOCK.
    # Limit open descriptors even after months of accumulated diagnostic segments.
    info={}
    with EXPORT_LOCK,ExitStack() as stack:
        with _LOCK:
            sources=[]
            for path in log_paths(folder,streams):
                active=stack.enter_context(path.open('rb')) if path.name in streams else None
                sources.append((path,active,os.fstat(active.fileno()).st_size if active else path.stat().st_size))
        for path,active,size in sources:
            h=hashlib.sha256();left=size;name=prefix+path.name
            with (closing(path.open('rb')) if active is None else nullcontext(active)) as src:
                with z.open(name,'w',force_zip64=True) as dst:
                    while left:
                        data=src.read(min(left,1024*1024))
                        if not data:raise OSError('Diagnostický stream se neočekávaně zkrátil: '+name)
                        dst.write(data);h.update(data);left-=len(data)
            info[name]={'size':size,'sha256':h.hexdigest()}
        if include_db:
            from .storage_runtime import active_storage
            # A full diagnostic export already owns a pinned read transaction.
            # Reuse it rather than silently exporting a newer SQLite log history.
            storage=storage_snapshot if storage_snapshot is not None else active_storage(folder)
            if db_connection is not None and (storage is None or not db_connection.in_transaction):
                raise ValueError('Chybí otevřená transakce diagnostického snapshotu')
            if storage is not None:
                with (nullcontext(db_connection) if db_connection is not None else storage.transaction()) as db:
                    for stream in streams:
                        name=prefix+'db_'+stream;h=hashlib.sha256();size=0
                        with z.open(name,'w',force_zip64=True) as dst:
                            for digest,import_key in db.execute('SELECT payload_hash,import_key FROM runtime_events WHERE stream=? ORDER BY seq',(stream,)):
                                record=storage.get(db,digest)
                                if import_key is not None:record=record['record']
                                line=(json.dumps(redact(record),ensure_ascii=False,allow_nan=False)+'\n').encode('utf-8')
                                dst.write(line);h.update(line);size+=len(line)
                        info[name]={'size':size,'sha256':h.hexdigest()}
    return info


def export_path(folder,kind='export'):
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    return folder/('energie_ai_sim_'+kind+'_'+stamp+'_'+uuid.uuid4().hex[:8]+'.zip')


def is_diagnostic_export(name):
    return bool(re.fullmatch(r'energie_ai_sim_(?:(?:startup_)?export|logs_export)(?:_\d{8}T\d{12}Z_[0-9a-f]{8})?\.zip',name))


def clear_diagnostics(folder):
    """Explicit deletion of diagnostic streams and generated exports only."""
    removed=[];size=0;failures=[]
    with EXPORT_LOCK,_LOCK:
        try:
            from .storage_runtime import active_storage
            storage=active_storage(folder)
            if storage is not None:
                with storage.transaction(write=True) as db:
                    db.execute('CREATE TEMP TABLE clear_payloads AS SELECT DISTINCT payload_hash AS digest FROM runtime_events')
                    count=db.execute('SELECT count(*) FROM runtime_events').fetchone()[0]
                    db.execute('DELETE FROM runtime_events')
                    db.execute('DELETE FROM payloads WHERE digest IN (SELECT digest FROM clear_payloads) AND digest NOT IN (SELECT payload_hash FROM config_revisions UNION SELECT old_hash FROM config_changes WHERE old_hash IS NOT NULL UNION SELECT new_hash FROM config_changes WHERE new_hash IS NOT NULL UNION SELECT payload_hash FROM model_revisions UNION SELECT inputs_hash FROM plan_runs WHERE inputs_hash IS NOT NULL UNION SELECT old_hash FROM plan_runs WHERE old_hash IS NOT NULL UNION SELECT result_hash FROM plan_runs WHERE result_hash IS NOT NULL UNION SELECT payload_hash FROM plan_variants WHERE payload_hash IS NOT NULL UNION SELECT manifest_hash FROM migration_state WHERE manifest_hash IS NOT NULL)')
                    removed.append('SQLite runtime_events ('+str(count)+')')
        except (OSError,ValueError,TypeError,KeyError,sqlite3.Error) as exc:
            failures.append({'name':'comparison.sqlite','error':str(exc)})
        for path in sorted(folder.iterdir()) if folder.is_dir() else []:
            if not (is_log_name(path.name) or is_diagnostic_export(path.name)) or path.is_symlink():continue
            try:
                st=path.stat()
                if not stat.S_ISREG(st.st_mode):continue
                path.unlink();removed.append(path.name);size+=st.st_size
            except OSError as exc:failures.append({'name':path.name,'error':str(exc)})
    return dict(removed=len(removed),bytes=size,files=removed,failures=failures)


class RuntimeAudit:
    def __init__(self, base):
        self.folder = Path(base) / 'energie_ai_sim_data'
        self.boot_id = uuid.uuid4().hex
        self.started = time.time()
        self.level = 'DEBUG'
        self.stages = {}
        self.checks = []
        self.self_check = {'status':'ČEKÁ','checked_at':None,'trigger':'startup','blockers':['Čekám na úplný Self-check'],'counts':{}}
        self.last_error = ''
        self._file_failed = False
        self.db_active = False
        self.storage_report = {}

    def write(self, event, level='INFO', **detail):
        from .diagnostic_policy import event_detail
        detail=event_detail(self.level,event,level,detail)
        if detail is None:return
        detail=redact(detail)
        record = dict(ts=time.time(), utc=datetime.now(timezone.utc).isoformat(),
                      version=VERSION, boot_id=self.boot_id, event=event, level=level, **detail)
        # HA system logger remains a fallback even if the data directory is not writable.
        LOG.log(getattr(logging, level), 'Smart Energy AI %s [%s] %s: %s', VERSION,
                self.boot_id[:8], event, json.dumps(detail, ensure_ascii=False, default=str))
        try:
            append_log(self.folder,FILES[0],record)
            self._file_failed = False
        except OSError:
            if not self._file_failed:
                LOG.exception('Provozní log nelze uložit; pokračuji v HA loggeru')
            self._file_failed = True

    async def record(self, hass, event, level='INFO', **detail):
        # A logging failure must never interrupt STOP / device recovery.
        try:
            if sys.exc_info()[1] is not None and (level=='ERROR' or 'traceback' in detail):
                from .decision_evidence import exception_fields
                detail.update(exception_fields())
            await hass.async_add_executor_job(lambda: self.write(event, level, **detail))
        except Exception:
            LOG.exception('Zápis provozního auditu selhal')

    async def stage(self, hass, name, status, detail=''):
        self.stages[name] = dict(status=status, detail=detail)
        if status == 'ERROR':
            self.last_error = detail
        await self.record(hass, 'startup_stage', 'ERROR' if status == 'ERROR' else 'WARNING' if status == 'WARNING' else 'INFO',
                          stage=name, status=status, detail=detail, elapsed_s=round(time.time()-self.started, 3))

    def public(self):
        return dict(version=VERSION, boot_id=self.boot_id, started=self.started, storage_report=self.storage_report,
                    stages=self.stages.copy(), checks=list(self.checks), self_check=dict(self.self_check), last_error=self.last_error,
                    log_path=str(self.folder / ('comparison.sqlite' if self.db_active else FILES[0])), log_writable=not self._file_failed, log_verbosity=self.level)


def storage_checks(folder):
    """Read-only validation; missing files are expected on a clean installation."""
    result=[]
    def add(name,status,detail):result.append(dict(name=name,status=status,detail=detail))
    try:
        free=shutil.disk_usage(folder).free // 1024**2
        add('Úložiště','ERROR' if free<512 or not os.access(folder,os.W_OK) else 'WARNING' if free<2048 else 'OK',f'Volno {free} MiB; oprávnění zápisu {os.access(folder,os.W_OK)}; diagnostika se automaticky nemaže')
    except OSError as exc:add('Úložiště','ERROR',str(exc))
    db=folder/'comparison.sqlite'
    if db.exists():
        try:
            with closing(sqlite3.connect(db.resolve().as_uri()+'?mode=ro',uri=True,timeout=2)) as c:
                if c.execute('PRAGMA quick_check').fetchone()!=('ok',):raise ValueError('SQLite quick_check selhal')
                tables={r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                required={'monitor','samples','changes','incidents','snapshots','forecasts','reference_soc'}
                if required-tables:raise ValueError('Chybí tabulky: '+', '.join(sorted(required-tables)))
                schema=c.execute('PRAGMA user_version').fetchone()[0]
                if schema!=DB_SCHEMA:raise ValueError(f'Nepodporované schéma SQLite {schema}; očekáváno {DB_SCHEMA}')
                add('SQLite','OK',f'quick_check OK; user_version={schema}')
        except sqlite3.OperationalError as exc:
            add('SQLite','WARNING' if any(x in str(exc).lower() for x in ('locked','busy')) else 'ERROR',str(exc))
        except (OSError,ValueError,sqlite3.Error) as exc:add('SQLite','ERROR',str(exc))
    else:add('SQLite','ČEKÁ','Databáze vznikne při prvním měření')
    model=folder/'learned_model.json'
    try:
        from .storage_runtime import active_storage,load_model
        storage=active_storage(folder)
        if storage is not None:
            value=load_model(storage)
            add('AI model','OK' if value is not None else 'ČEKÁ','SQLite: kontrolní součet a JSON modelu OK' if value is not None else 'SQLite: dosud bez modelu, počáteční odhad')
        elif model.exists():
            from .model_store import read_model
            read_model(model);add('AI model','OK',f'{model.stat().st_size} B, původní JSON před aktivací SQLite')
        else:add('AI model','ČEKÁ','Dosud neuložený model; počáteční odhad')
    except (OSError,ValueError,TypeError,KeyError,sqlite3.Error) as exc:add('AI model','ERROR',str(exc))
    for row in result:
        row['blocking']=row['name'] in ('Úložiště','SQLite') and row['status'] in ('ERROR','ČEKÁ')
        row['action']={'Úložiště':'Ověř volné místo a oprávnění adresáře.','SQLite':'Ověř databázi, její schéma a bezpečnou zálohu; nemaž ji.','AI model':'Při chybě zkontroluj vlastní zálohu modelu; nový model může vzniknout až z platných měření.'}[row['name']]
    return result


def summarize_checks(checks):
    counts={}
    for row in checks:counts[row['status']]=counts.get(row['status'],0)+1
    status=next((x for x in ('ERROR','WARNING','ČEKÁ','OK') if counts.get(x)),'ČEKÁ')
    blockers=[r['name']+': '+r['detail'] for r in checks if r.get('blocking') and r['status'] in ('ERROR','ČEKÁ')]
    return dict(status=status,counts=counts,blockers=list(dict.fromkeys(blockers)))


def runtime_checks(co,now,plain):
    """Read-only runtime inspection. Never call device services or repair files."""
    from .live import clean_settings,NUM,CONTROLS,ZAPPI,valid_plan
    from .mode_coordinator import MODES,LABELS,clean
    from .device_profile import aliases
    from . import native_runtime as native
    from .automation_modes import car,house,sale,battery
    from .setup_sources import duplicate_measurements
    result=[]
    def add(name,status,detail,action='',blocking=False):
        result.append(dict(name=name,status=status,detail=detail,action=action,blocking=blocking))
    def guarded(name,fn,blocking=False):
        try:fn()
        except Exception as exc:add(name,'ERROR',f'{type(exc).__name__}: {exc}','Zkontroluj konfiguraci a export diagnostiky.',blocking)
    opts=co.journal.options
    live=co.live
    def settings():
        stored=live.data.get('settings')
        clean_settings(stored if stored is not None else {k:v for k,v in opts.items() if k in NUM})
        clean(live.data.get('mode_config',live.mode_config()))
        if duplicate_measurements(opts.get('entities',{})):raise ValueError('Duplicitní zdroje nezávislých měření')
        aliases(opts)
        add('Parametry a mapování','OK','Nastavení AI a automatizací prošla validací')
    guarded('Parametry a mapování',settings,True)
    def lifecycle():
        active=live.task is not None and not live.task.done() and not live.closing
        failed=live.corrupt or live.maintenance_fault or not active
        add('Řadič a obnovovací žurnál','ERROR' if failed else 'WARNING' if live.error else 'OK',live.error or ('Úloha řadiče neběží' if not active else 'Úloha běží; režim '+str(live.data.get('mode'))),'Při chybě zkontroluj log a dokonči případnou bezpečnou obnovu.',failed)
        pending=bool(live.data.get('snapshot') or live.data.get('tuv_owned') or live.pending)
        add('Nedokončená transakce','ČEKÁ' if pending and live.data.get('mode')!='LIVE' else 'OK','Obnova nebo potvrzení povelu čeká' if pending else 'Bez nedokončené transakce','Nevynucuj start před obnovou.')
        for name in ('API a statické soubory','Frontend','Platformy entit'):
            stage=co.audit.stages.get(name,{})
            status=stage.get('status','ČEKÁ')
            add('Registrace: '+name,status,stage.get('detail') or 'Registrace není potvrzena','Zkontroluj HA a restart/reload integrace.',True)
        json.dumps(plain(live.public()),default=str,allow_nan=False)
        add('API serializace','OK','Stav řadiče lze serializovat; bez síťového testu')
    guarded('Lifecycle a API',lifecycle,True)
    def modules():
        from .live import action_for
        handlers={'auto_nt':car.evaluate,'auto_fve':car.evaluate,'auto_grid':car.evaluate,'house_nt':house.evaluate,'manual_sale':sale.evaluate,'manual_charge':battery.manual_charge,'battery_ai':action_for}
        cfg=live.mode_config()
        for key in MODES:
            ok=callable(handlers.get(key))
            add('Modul: '+LABELS[key],'ERROR' if not ok else 'OK' if cfg['enabled'][key] else 'NEPOUŽITO','Implementace dostupná; '+('povoleno' if cfg['enabled'][key] else 'vypnuto') if ok else 'Chybí obsluha modulu','Ověř konfiguraci modulu.',not ok)
        from .native_runtime import decision_frame
        if not callable(decision_frame):raise ValueError('Chybí koordinátor')
        add('Koordinátor automatizací','OK','Společný vyhodnocovací modul dostupný')
    guarded('Moduly automatizací',modules,True)
    def tuv_module():
        from .tuv_config import active
        from .tuv_control import control_config,settings,recovery,ACK
        from .tuv_forecast import observe
        recovery(live.data)
        if not active(opts):
            add('Modul: TUV','NEPOUŽITO','Dvoubojlerový modul není povolen; žádné nové povinné mapování');return
        q=control_config(opts,live.data)
        ctl=settings(opts,live.data)
        add('TUV – konfigurace','OK','B1 '+('povolen' if ctl['b1_enabled'] else 'vypnut')+'; B2 '+ctl['b2_mode'])
        ob=observe(live.raw(),now,opts,live.mode_config())
        add('TUV – skutečné vstupy','OK' if ob.get('available') else 'ČEKÁ',ob.get('reason','Čekám na platné měření'),'Zkontroluj teploty, relé a skutečné výkony.')
        add('TUV – fyzické ochrany','OK' if opts.get(ACK) is True else 'WARNING','Potvrzeno uživatelem; fyzická zkouška nebyla provedena' if opts.get(ACK) is True else 'LIVE TUV nepovolena; ověř nezávislé termostaty, interlock a místní časovou pojistku')
    guarded('Modul: TUV',tuv_module,False)
    def planner():
        cfg=live.mode_config()
        plan=live.data.get('plan') if live.data.get('mode')=='LIVE' else co.journal.plan
        if not cfg['enabled']['battery_ai']:
            add('Plánovač AI','NEPOUŽITO','Baterie AI vypnuta');return
        ready=bool(plan and valid_plan(plan,now))
        add('Plánovač AI','OK' if ready else 'ČEKÁ','Platný plán' if ready else 'Čeká na platné časové okno a vstupy','Ověř SOC, ceny a HDO; podle potřeby přepočítej plán.')
    guarded('Plánovač AI',planner)
    def production():
        raw=live.raw()
        owned=native.ownership(raw,opts)
        add('Výhradní řízení','OK' if owned else 'WARNING','Samostatný řadič; fyzické registry se ověřují při každé transakci.' if owned else 'Čeká dokončení historické obnovy.','Před LIVE ověř, že Deye a Zappi neřídí jiná automatizace.')
        cfg=live.mode_config()
        if live.native_profile() and any(cfg['enabled'].values()):
            running=live.data.get('mode')=='LIVE'
            plan=live.data.get('plan') if running else None
            existing=live.data.get('action') if running and live.data.get('snapshot') else None
            errors=native.errors(raw,now,opts,cfg,arming=not running,plan=plan,existing=existing)
            detail='Kontroly čtení prošly.' if running else 'Kontroly čtení prošly. Řízení spustí tlačítko Zapnout.'
            calendar,nt=native.current_tariff(raw,now)
            if not errors and not calendar:
                detail=('Pro schválené nabíjení platí živý NT a odpočet. ' if nt else 'Automatické úkony závislé na NT čekají. ')+'Pro nový plán chybí platný rozvrh HDO; ruční režimy nejsou blokovány.'
            add('Podmínky produkce','ČEKÁ' if errors else 'OK','; '.join(errors) if errors else detail,'Doplň zdroje a ověř fyzické registry.')
        else:add('Podmínky produkce','NEPOUŽITO','Žádný aktivní samostatný režim')
        services=getattr(co.hass.services,'has_service',None)
        domains={key.split('.')[0] for key in CONTROLS}
        if opts.get('wallbox') or any(cfg['enabled'].get(k) for k in ('auto_nt','auto_fve','auto_grid')):domains.add(ZAPPI.split('.')[0])
        service_names={'number':('set_value',),'select':('select_option',),'switch':('turn_on','turn_off'),'time':('set_value',)}
        pairs=[(d,x) for d in sorted(domains) for x in service_names.get(d,())]
        absent=[d+'.'+x for d,x in pairs if not callable(services) or not services(d,x)]
        add('Ovládací služby HA','ERROR' if absent else 'OK',', '.join(absent) if absent else 'Služby registrovány; žádný testovací zápis','Ověř integrace fyzických zařízení.',True)
        phone=opts.get('notify_service','')
        if not phone:add('Telefonní notifikace','NEPOUŽITO','Telefon není vybrán')
        else:
            ok=isinstance(phone,str) and phone.startswith('notify.mobile_app_') and callable(services) and services('notify',phone.split('.',1)[1])
            add('Telefonní notifikace','OK' if ok else 'WARNING','Služba dostupná' if ok else 'Vybraná služba není dostupná','Oprav výběr mobilní notifikační služby.')
    guarded('Připravenost produkce',production,True)
    return result


def source_checks(opts, get_state, now):
    """Explain configuration versus transient availability; never calls services."""
    missing=missing_settings(opts,get_state)
    selected=opts.get('entities',{})
    if not isinstance(selected,Mapping):selected={}
    result=[]
    def add(name,status,detail):result.append(dict(name=name,status=status,detail=detail))
    add('Konfigurace','ERROR' if missing else 'OK',', '.join(LABELS[k] for k in missing) if missing else 'Základní mapování pro plánování vyplněno')
    for key in missing:add(LABELS[key],'ERROR','Není nastaveno; doplň konfiguraci')
    for key,entity in selected.items():
        if key not in LABELS or not entity:continue
        st=get_state(entity)
        if st is None or st.state in ('unknown','unavailable'):
            add(LABELS[key],'ČEKÁ',f'{entity}: nedostupná entita');continue
        stamp=getattr(st,'last_reported',getattr(st,'last_updated',None))
        age=now-stamp.timestamp() if stamp is not None else None
        max_age=24*3600 if key=='price' else 36*3600 if key=='tomorrow' else 180 if key in ('nt','duration','water','water2','heater','heater_switch','pump_switch','pump_power') else CONTROL_MAX_AGE if key in ('soc','battery','grid','house','pv','car','amps','volts','maxamps','carsoc') else None
        # Unit/semantic filter is advisory for saved configurations; actual planner validates its own input contract.
        ok=selectable(key,entity,st.attributes,st.state)
        status='WARNING' if not ok or max_age is not None and (age is None or not 0<=age<=max_age) else 'OK'
        add(LABELS[key],status,f'{entity}: {st.state}; jednotka {st.attributes.get("unit_of_measurement","—")}; stáří {round(age,1) if age is not None else "—"} s'+('; ověř typ nebo aktuálnost' if status=='WARNING' else ''))
    # Advisory readback validation only. A complete LIVE safety check remains in the controller.
    from .live import CONTROLS, ALARMS, SOLAR, ZAPPI, control_ok, fresh
    from .device_profile import aliases
    try:
        regs={k:k for k in (*CONTROLS,*ALARMS,SOLAR,ZAPPI)} if opts.get('paired',True) else aliases(opts)
        raw={}
        for key,entity in regs.items():
            st=get_state(entity)
            if st is None or st.state in ('unknown','unavailable'):continue
            stamp=getattr(st,'last_reported',getattr(st,'last_updated',None))
            raw[key]={'state':st.state,'attributes':dict(st.attributes),'reported':stamp.timestamp() if stamp else 0}
        bad=[regs[k] for k in CONTROLS if not control_ok(raw,k,raw.get(k,{}).get('state'),now)]
        add('Deye – ovládací registry','ČEKÁ' if bad else 'OK',f'{len(CONTROLS)-len(bad)}/{len(CONTROLS)} platných; '+(', '.join(bad) if bad else 'pouze čtení, nikoli test zápisu'))
        bad=[regs[k] for k in ALARMS if not fresh(raw,k,now,300) or raw[k]['state']!='off']
        add('Deye – alarmy','WARNING' if bad else 'OK',f'{len(ALARMS)-len(bad)}/{len(ALARMS)} aktuálních bez alarmu; '+(', '.join(bad) if bad else 'bez aktivní chyby'))
        if opts.get('wallbox') or ZAPPI in raw:
            ok=fresh(raw,ZAPPI,now,180) and raw[ZAPPI]['state'] in ('Stopped','Fast')
            add('Zappi – režim','OK' if ok else 'ČEKÁ',f'{regs[ZAPPI]}: '+str(raw.get(ZAPPI,{}).get('state','nedostupné')))
        else:add('Zappi – režim','NEPOUŽITO','Wallbox není nastaven')
    except (ValueError,TypeError,KeyError) as exc:add('Ovládací mapování','ERROR',str(exc))
    for row in result:
        if row['status'] not in ('OK','NEPOUŽITO'):
            row['action']='Doplň mapování v konfiguraci nebo ověř dostupnost, typ, jednotku a stáří zdroje.'
    return result


def audit_snapshot(folder):
    """Compatibility helper for small offline snapshots; production exports stream."""
    with log_snapshot(folder,('runtime.jsonl',)) as sources:
        return {name:src.read(size) for name,src,size in sources}


def emergency_export(folder):
    """Unique diagnostic export independent of SQLite and recovery state."""
    folder.mkdir(parents=True,exist_ok=True)
    with EXPORT_LOCK:
        path=export_path(folder,'startup_export')
        with tempfile.NamedTemporaryFile(dir=folder,delete=False) as tmp:
            temporary=Path(tmp.name)
        try:
            with zipfile.ZipFile(temporary,'w',zipfile.ZIP_DEFLATED) as z:
                write_log_archive(z,folder,include_db=False)
                z.writestr('info.txt',f'Smart Energy AI {VERSION}: nouzový export bez SQLite. Přiložte i systémový log HA.')
            os.replace(temporary,path)
        finally:temporary.unlink(missing_ok=True)
        return str(path)

async def persistent(hass, code, message, *, title, notification_id, live=None):
    """Record each integration notice in the same private journal as other events."""
    from homeassistant.components import persistent_notification
    from .decision_evidence import exception_fields
    delivered=False
    try:
        persistent_notification.async_create(hass,message,title=title,notification_id=notification_id)
        delivered=True
    finally:
        try:
            fields=dict(reason_code=code,reason=title,title=title,message=message,
                        channel='persistent',delivered=delivered)
            if not delivered:
                fields.update(exception_fields())
            if live is not None:
                await live.event('notification',**fields)
            else:
                audit=hass.data.get('energie_ai_sim',{}).get('audit')
                if audit is None:
                    audit=RuntimeAudit(hass.config.config_dir)
                await audit.record(hass,'notification','INFO' if delivered else 'ERROR',**fields)
        except Exception:
            LOG.exception('Historii oznámení nelze uložit')
