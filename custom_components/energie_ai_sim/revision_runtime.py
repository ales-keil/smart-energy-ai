"""Configuration history API. No device I/O; historical configuration is not a recovery journal."""
import copy, hashlib, time
from .storage import canonical
from .storage_runtime import decode_config
from .runtime_audit import redact
from .revisions import GROUPS, RevisionConflict

def ready(j):
    if j.revisions is None or j.storage is None or j.storage_fault:raise ValueError('Úložiště revizí není dostupné')

def revision_id(value):
    if type(value) is not int or value<=0:raise ValueError('Neplatné ID revize')
    return value

def groups_checked(groups):
    if not isinstance(groups,list) or not groups or any(not isinstance(x,str) or x not in GROUPS for x in groups):
        raise ValueError('Neplatné skupiny obnovy')
    return sorted(set(groups))

def history(j,before=None,run_before=None,mode='',status=''):
    ready(j)
    if before is not None:revision_id(before)
    if mode not in ('','STOP','SIM','LIVE') or not isinstance(status,str) or len(status)>40:raise ValueError('Neplatný filtr přepočtů')
    args=[];clauses=[]
    if run_before is not None:
        if not isinstance(run_before,list) or len(run_before)!=2 or type(run_before[0]) not in (int,float) or not isinstance(run_before[1],str):raise ValueError('Neplatný kurzor')
        clauses.append('(created<? OR (created=? AND id<?))');args.extend([run_before[0],run_before[0],run_before[1]])
    if mode:clauses.append('mode=?');args.append(mode)
    if status:clauses.append('status=?');args.append(status)
    with j.lock:
        current=j.revisions.current()
        revisions=j.revisions.list(51,before)
        with j.storage.transaction() as db:
            cols=('id','request_id','created','mode','trigger','revision_id','model_id','status','completed','reason')
            sql='SELECT '+','.join(cols)+' FROM plan_runs'+(' WHERE '+' AND '.join(clauses) if clauses else '')+' ORDER BY created DESC,id DESC LIMIT 51'
            runs=[dict(zip(cols,row)) for row in db.execute(sql,args)]
        return redact(dict(current=current['id'],groups=sorted(GROUPS),revisions=revisions[:50],runs=runs[:50],
          before=revisions[49]['id'] if len(revisions)>50 else None,
          run_before=[runs[49]['created'],runs[49]['id']] if len(runs)>50 else None))

def detail(j,ident):
    ready(j)
    if not isinstance(ident,str) or not ident or len(ident)>200:raise ValueError('Neplatné ID přepočtu')
    from .planning_history import read_runs
    with j.lock,j.storage.transaction() as db:
        record=next(read_runs(db,ident),None)
    if record is None:raise ValueError('Přepočet neexistuje')
    import json
    text=json.dumps(redact(record),ensure_ascii=False,indent=2,allow_nan=False)
    return dict(id=ident,detail=text[:250000],truncated=len(text)>250000)

def revision_detail(j,ident):
    ready(j);revision_id(ident)
    with j.lock:
        row=j.revisions.get(ident)
        parent=j.revisions.get(row['parent_id']) if row['parent_id'] is not None else None
        return redact(dict(id=ident,parent_id=row['parent_id'],changes=j.revisions.changes(parent['config'] if parent else None,row['config'])))

def label(j,ident,name):
    ready(j);revision_id(ident)
    with j.lock:j.revisions.label(ident,name)
    return dict(id=ident,label=name.strip())

def candidate(j,ident,groups,expected):
    ready(j);revision_id(ident);revision_id(expected);groups=groups_checked(groups)
    preview=j.revisions.preview_restore(ident,groups,expected=expected)
    current=j.revisions.get(expected)['config']
    mapping_changed=canonical(preview['config']['mapping'])!=canonical(current['mapping'])
    if mapping_changed and groups!=['mapping']:
        raise ValueError('Změnu mapování obnov samostatně přes HA; ostatní skupiny v druhém kroku.')
    settings,modes,opts,layout=decode_config(preview['config'])
    if mapping_changed:
        from .migration import standalone_options
        from .setup_sources import duplicate_measurements
        from .device_profile import aliases
        if standalone_options({},opts)!=opts or duplicate_measurements(opts.get('entities',{})):
            raise ValueError('Historické mapování není platný samostatný profil')
        aliases(opts)
    preview.update(mapping_changed=mapping_changed,token=hashlib.sha256(canonical(dict(from_revision=ident,expected=expected,groups=groups,config=preview['config']))).hexdigest())
    return preview

def preview(j,ident,groups,expected):
    with j.lock:
        p=candidate(j,ident,groups,expected)
        # The digest is a CAS preview binding, not a credential. Redact all other fields.
        return dict(redact({k:v for k,v in p.items() if k not in ('config','token')}),token=p['token'])

def confirmed(j,body):
    p=candidate(j,body.get('revision'),body.get('groups'),body.get('expected'))
    if body.get('confirm')!='revision_restore' or body.get('token')!=p['token']:raise RevisionConflict('Náhled obnovy není potvrzený nebo se změnil')
    return p

def guard(live):
    j=live.co.journal
    ready(j)
    if (live.data.get('mode')!='STOP' or live.data.get('snapshot') or live.data.get('tuv_owned') or live.pending or live.error or live.corrupt or live.closing
        or live.backup_busy or live.maintenance_fault or getattr(live.co,'configuration_pending',False) or getattr(j,'candidate_requests',[])):
        raise ValueError('Obnova revize vyžaduje STOP, dokončenou obnovu a žádnou probíhající operaci')

def restore_local(j,body,data,path):
    """Atomic DB revision plus non-executable STOP checkpoint, under journal lock."""
    from .live import atomic
    with j.lock:
        p=confirmed(j,body)
        if p['mapping_changed']:raise ValueError('Mapování je vlastnictví HA config entry')
        if data.get('mode')!='STOP' or data.get('snapshot') or data.get('tuv_owned') or data.get('pending'):raise ValueError('Neplatný bezpečný checkpoint')
        settings,modes,opts,layout=decode_config(p['config'])
        if canonical(opts)!=canonical(j.options):raise RevisionConflict('Aktuální mapování se změnilo')
        new=copy.deepcopy(data)
        new.update(settings=settings,mode_config=modes,mode='STOP',phase='idle',plan={},plan_id=None,run_id=None,done=[],adaptive_runtime={},native_memory={},action=None)
        with j.storage.transaction(write=True) as db:
            _,config=j.revisions._candidate(db,p['from_revision'],p['groups'],p['expected'])
            if canonical(config)!=canonical(p['config']):raise RevisionConflict('Náhled již neplatí')
            ident=j.revisions._commit(db,config,p['expected'],'restore:'+str(p['from_revision']))
            new['config_revision']=ident
            atomic(path,new)
        j.config_revision=ident;j.config_cache=config
        j.local_settings=settings;j.mode_config=modes;j.force=True;j.plan={};j.key=None;j.live_plan=None;j.simulation_context={}
        return dict(revision=ident,changed=ident!=p['expected'],data=new)

def mapping_candidate(j,body):
    with j.lock:
        p=confirmed(j,body)
        if not p['mapping_changed']:raise ValueError('Není změna mapování')
        return copy.deepcopy(p['config']['mapping']['options'])

async def apply(live,body):
    """Explicit STOP-only restore; mapping-only via HA's native reload boundary."""
    j=live.co.journal
    if type(body.get('recalculate',False)) is not bool:raise ValueError('Neplatná volba přepočtu')
    async with live.gate:
        guard(live)
        p=await live.hass.async_add_executor_job(lambda:preview(j,body.get('revision'),body.get('groups'),body.get('expected')))
        if body.get('token')!=p['token'] or body.get('confirm')!='revision_restore':raise ValueError('Potvrď platný náhled')
        if p['mapping_changed']:
            if body.get('recalculate'):raise ValueError('Přepočet až po úspěšném znovunačtení mapování')
            opts=await live.hass.async_add_executor_job(mapping_candidate,j,body)
            entry=live.hass.config_entries.async_get_entry(live.co.entry_id)
            if entry is None or dict(entry.options)!=j.options:raise RevisionConflict('HA konfigurace se mezitím změnila')
            from .config_check import missing_settings
            if missing_settings(opts,live.hass.states.get):raise ValueError('Historické mapování má chybějící povinné zdroje')
            from .migration import config_backup
            await live.hass.async_add_executor_job(config_backup,j.folder,dict(entry.data),dict(entry.options),entry.version,getattr(entry,'minor_version',1))
            if not await live.event('revision_mapping_restore_requested',from_revision=body['revision'],expected=body['expected']):raise OSError('Audit obnovy není dostupný')
            live.preview=None;live.generation+=1;live.co.configuration_pending=True
            try:
                changed=live.hass.config_entries.async_update_entry(entry,options=opts)
                if not changed:raise ValueError('HA změnu mapování nepotvrdil')
            except Exception:
                live.co.configuration_pending=False
                raise
            return dict(reload_pending=True,revision=None,message='HA mapování uloženo; ověř dokončení reloadu a novou revizi. STOP zachován.')
        try:
            result=await live.hass.async_add_executor_job(restore_local,j,body,copy.deepcopy(live.data),live.path)
        except (OSError,ValueError) as exc:
            if isinstance(exc,ValueError):raise
            j.storage_fault='Obnova revize: '+str(exc);live.error=j.storage_fault
            raise
        except Exception as exc:
            j.storage_fault='Obnova revize: '+str(exc);live.error=j.storage_fault
            raise
        live.data=result.pop('data');live.preview=None;live.generation+=1;live.simulator=None
        from .tuv_control import memory as tuv_memory
        tuv_memory(live).clear();live._tuv_status={};j.tuv_cache=None;j.tuv_stability=None;j.tuv_control_context={};j.tuv_learning_cache={}
        # Native entity listeners must also see a restored configuration when no measurement is available.
        live.status='STOP – konfigurace obnovena, vyžaduje nové schválení'
        audit=getattr(live.co,'audit',None)
        if audit is not None:audit.level=live.settings().get('logovani','DEBUG')
        await live.event('revision_restored',from_revision=body['revision'],revision=result['revision'],groups=p['groups'],changed=result['changed'])
        await live.publish_transition()
        notify=getattr(live.co,'async_update_listeners',None)
        if callable(notify):notify()
        if body.get('recalculate'):
            try:
                candidate_plan=await live.hass.async_add_executor_job(j.audited_preview_plan,live.raw(),time.time(),live.settings(),live.mode_config())
                result['recalculation']=dict(status='candidate',windows=len(candidate_plan['plan'].get('windows',[])))
            except Exception as exc:result['recalculation']=dict(status='failed',reason=str(exc))
        return result
