"""Bounded private startup/runtime audit, independent of SQLite and device writes."""
from collections.abc import Mapping
from contextlib import closing
from pathlib import Path
import json, logging, os, shutil, sqlite3, sys, threading, time, uuid, zipfile, tempfile
from datetime import datetime, timezone
from .const import VERSION, CONTROL_MAX_AGE, DB_SCHEMA
from .config_check import missing_settings, LABELS
from .setup_sources import selectable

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
        self.self_check = {'status':'ČEKÁ','checked_at':None,'trigger':'startup','blockers':['Čekám na úplný Self-check'],'counts':{}}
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
                    stages=self.stages.copy(), checks=list(self.checks), self_check=dict(self.self_check), last_error=self.last_error,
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
                schema=c.execute('PRAGMA user_version').fetchone()[0]
                if schema!=DB_SCHEMA:raise ValueError(f'Nepodporované schéma SQLite {schema}; očekáváno {DB_SCHEMA}')
                add('SQLite','OK',f'quick_check OK; user_version={schema}')
        except sqlite3.OperationalError as exc:
            add('SQLite','WARNING' if any(x in str(exc).lower() for x in ('locked','busy')) else 'ERROR',str(exc))
        except (OSError,ValueError,sqlite3.Error) as exc:add('SQLite','ERROR',str(exc))
    else:add('SQLite','ČEKÁ','Databáze vznikne při prvním měření')
    model=folder/'learned_model.json'
    if model.exists():
        try:
            from .model_store import read_model
            read_model(model);add('AI model','OK',f'{model.stat().st_size} B, platný JSON objekt')
        except (OSError,ValueError,TypeError) as exc:add('AI model','ERROR',str(exc))
    else:add('AI model','ČEKÁ','Dosud neuložený model; počáteční odhad')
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
        failed=live.corrupt or bool(live.error) or not active
        add('Řadič a obnovovací žurnál','ERROR' if failed else 'OK',live.error or ('Úloha řadiče neběží' if not active else 'Úloha běží; režim '+str(live.data.get('mode'))),'Při chybě zkontroluj log a dokonči případnou bezpečnou obnovu.',True)
        pending=bool(live.data.get('snapshot') or live.pending)
        add('Nedokončená transakce','ČEKÁ' if pending and live.data.get('mode')!='LIVE' else 'OK','Obnova nebo potvrzení povelu čeká' if pending else 'Bez nedokončené transakce','Nevynucuj start před obnovou.')
        for name in ('API a statické soubory','Frontend','Platformy entit'):
            stage=co.audit.stages.get(name,{})
            status=stage.get('status','ČEKÁ')
            add('Registrace: '+name,status,stage.get('detail') or 'Registrace není potvrzena','Zkontroluj HA a restart/reload integrace.',True)
        json.dumps(plain(live.public()),default=str,allow_nan=False)
        add('API serializace','OK','Stav řadiče lze serializovat; bez síťového testu')
    guarded('Lifecycle a API',lifecycle,True)
    def modules():
        handlers={'auto_nt':car.evaluate,'auto_fve':car.evaluate,'auto_grid':car.evaluate,'house_nt':house.evaluate,'manual_sale':sale.evaluate,'manual_charge':battery.evaluate,'battery_ai':battery.evaluate}
        cfg=live.mode_config()
        for key in MODES:
            ok=callable(handlers.get(key))
            add('Modul: '+LABELS[key],'ERROR' if not ok else 'OK' if cfg['enabled'][key] else 'NEPOUŽITO','Implementace dostupná; '+('povoleno' if cfg['enabled'][key] else 'vypnuto') if ok else 'Chybí obsluha modulu','Ověř konfiguraci modulu.',not ok)
        if not callable(getattr(co.journal.mode_coordinator,'evaluate',None)):raise ValueError('Chybí společný koordinátor')
        add('Koordinátor automatizací','OK','Společný vyhodnocovací modul dostupný')
    guarded('Moduly automatizací',modules,True)
    def planner():
        cfg=live.mode_config()
        plan=live.data.get('plan') if live.data.get('mode')=='LIVE' else co.journal.plan
        if not cfg['enabled']['battery_ai']:
            add('Plánovač AI','NEPOUŽITO','Baterie AI vypnuta');return
        ready=bool(plan and valid_plan(plan,now))
        add('Plánovač AI','OK' if ready else 'ČEKÁ','Platný plán' if ready else 'Čeká na platné časové okno a vstupy','Ověř SOC, ceny a HDO; podle potřeby přepočítej SIM.')
    guarded('Plánovač AI',planner)
    def production():
        raw=live.raw()
        owned=native.ownership(raw,opts)
        add('Výhradní řízení','OK' if owned else 'WARNING','Známý původní řadič nezjištěn; nejde o důkaz výhradního vlastnictví' if owned else 'Zjištěn starý profil nebo známé konfliktní entity','Před LIVE ověř, že Deye a Zappi neřídí jiná automatizace.')
        cfg=live.mode_config()
        if live.native_profile() and any(cfg['enabled'].values()):
            errors=native.errors(raw,now,opts,cfg,False)
            add('Podmínky produkce','ČEKÁ' if errors else 'OK','; '.join(errors) if errors else 'Kontroly čtení prošly; schválení LIVE stále povinné','Doplň zdroje a ověř fyzické registry; nikdy automaticky nespouštěj LIVE.')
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
        max_age=24*3600 if key=='price' else 36*3600 if key=='tomorrow' else 180 if key in ('nt','duration') else CONTROL_MAX_AGE if key in ('soc','battery','grid','house','pv','car','amps','volts','maxamps','carsoc') else None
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
