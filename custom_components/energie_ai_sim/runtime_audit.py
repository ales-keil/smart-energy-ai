"""Bounded private startup/runtime audit, independent of SQLite and device writes."""
from collections.abc import Mapping
from contextlib import closing
from pathlib import Path
import json, logging, os, shutil, sqlite3, sys, threading, time, uuid, zipfile, tempfile
from datetime import datetime, timezone
from .const import VERSION, CONTROL_MAX_AGE
from .config_check import missing_settings, LABELS
from .setup_sources import compatible

LOG = logging.getLogger(__name__)
FILES = ('runtime.jsonl', 'runtime.jsonl.1', 'runtime.jsonl.2')
MAX_BYTES = 10 * 1024**2
_LOCK = threading.Lock()

class RuntimeAudit:
    def __init__(self, base):
        self.folder = Path(base) / 'energie_ai_sim_data'
        self.boot_id = uuid.uuid4().hex
        self.started = time.time()
        self.level = 'DEBUG'
        self.stages = {}
        self.checks = []
        self.last_error = ''
        self._file_failed = False

    def write(self, event, level='INFO', **detail):
        if level == 'DEBUG' and self.level != 'DEBUG':
            return
        record = dict(ts=time.time(), utc=datetime.now(timezone.utc).isoformat(),
                      version=VERSION, boot_id=self.boot_id, event=event, level=level, **detail)
        line = json.dumps(record, ensure_ascii=False, default=str) + '\n'
        # HA system logger remains a fallback even if the data directory is not writable.
        LOG.log(getattr(logging, level), 'Smart Energy AI %s [%s] %s: %s', VERSION,
                self.boot_id[:8], event, json.dumps(detail, ensure_ascii=False, default=str))
        try:
            with _LOCK:
                self.folder.mkdir(parents=True, exist_ok=True)
                path = self.folder / FILES[0]
                if path.exists() and path.stat().st_size + len(line.encode()) > MAX_BYTES:
                    for src, dst in ((FILES[1], FILES[2]), (FILES[0], FILES[1])):
                        if (self.folder / src).exists():
                            os.replace(self.folder / src, self.folder / dst)
                with path.open('a', encoding='utf-8') as stream:
                    stream.write(line)
            self._file_failed = False
        except OSError:
            if not self._file_failed:
                LOG.exception('Provozní log nelze uložit; pokračuji v HA loggeru')
            self._file_failed = True

    async def record(self, hass, event, level='INFO', **detail):
        # A logging failure must never interrupt STOP / device recovery.
        try:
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
        return dict(version=VERSION, boot_id=self.boot_id, started=self.started,
                    stages=self.stages.copy(), checks=list(self.checks), last_error=self.last_error,
                    log_path=str(self.folder / FILES[0]), log_writable=not self._file_failed)


def storage_checks(folder):
    """Read-only validation; missing files are expected on a clean installation."""
    result=[]
    def add(name,status,detail):result.append(dict(name=name,status=status,detail=detail))
    try:
        free=shutil.disk_usage(folder).free // 1024**2
        add('Úložiště','OK' if free>=512 and os.access(folder,os.W_OK) else 'ERROR',f'Volno {free} MiB; oprávnění zápisu {os.access(folder,os.W_OK)}')
    except OSError as exc:add('Úložiště','ERROR',str(exc))
    db=folder/'comparison.sqlite'
    if db.exists():
        try:
            with closing(sqlite3.connect(db.resolve().as_uri()+'?mode=ro',uri=True,timeout=2)) as c:
                if c.execute('PRAGMA quick_check').fetchone()!=('ok',):raise ValueError('SQLite quick_check selhal')
                tables={r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                required={'monitor','samples','changes','incidents','snapshots','forecasts','reference_soc'}
                if required-tables:raise ValueError('Chybí tabulky: '+', '.join(sorted(required-tables)))
                add('SQLite','OK',f'quick_check OK; user_version={c.execute("PRAGMA user_version").fetchone()[0]}')
        except (OSError,ValueError,sqlite3.Error) as exc:add('SQLite','ERROR',str(exc))
    else:add('SQLite','ČEKÁ','Databáze vznikne při prvním měření')
    model=folder/'learned_model.json'
    if model.exists():
        try:
            from .model_store import read_model
            read_model(model);add('AI model','OK',f'{model.stat().st_size} B, platný JSON objekt')
        except (OSError,ValueError,TypeError) as exc:add('AI model','ERROR',str(exc))
    else:add('AI model','ČEKÁ','Dosud neuložený model; počáteční odhad nebo import')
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
        max_age=24*3600 if key=='price' else 36*3600 if key=='tomorrow' else 180 if key in ('nt','duration') else CONTROL_MAX_AGE if key in ('soc','battery','grid','house','pv','car','amps','volts','maxamps','carsoc') else None
        # Unit/semantic filter is advisory for saved configurations; actual planner validates its own input contract.
        ok=compatible(key,entity,st.attributes,st.state)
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
    return result


def audit_snapshot(folder):
    """Consistent bounded copy across rotation; export must survive a missing log."""
    result={}
    with _LOCK:
        for name in FILES:
            path=folder/name
            try:
                if path.is_file():result[name]=path.read_bytes()
            except OSError:LOG.exception('Provozní log nelze zahrnout do exportu: %s',name)
    return result


def emergency_export(folder):
    """Export runtime evidence without opening, repairing or replacing the database."""
    folder.mkdir(parents=True,exist_ok=True)
    files=audit_snapshot(folder)
    path=folder/'energie_ai_sim_startup_export.zip'
    with tempfile.NamedTemporaryFile(dir=folder,delete=False) as tmp:
        temporary=Path(tmp.name)
    try:
        with zipfile.ZipFile(temporary,'w',zipfile.ZIP_DEFLATED) as z:
            for name,data in files.items():z.writestr(name,data)
            z.writestr('info.txt',f'Smart Energy AI {VERSION}: nouzový export bez SQLite. Přiložte i systémový log HA.')
        os.replace(temporary,path)
    finally:temporary.unlink(missing_ok=True)
    return str(path)
