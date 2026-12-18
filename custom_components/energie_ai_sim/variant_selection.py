"""Explicit, audited adoption of a server-side candidate; never calculates a new plan."""
import asyncio
import copy
import datetime as dt
import time
from .compare import digest,inputs,n,state,measured,POWER,car
from .live import own_states,trusted_prices,valid_plan,CONTROLS,ZAPPI,PLUG
from .mode_coordinator import inject
from .monitoring import validity
from .native_runtime import errors
from .adaptive_runtime import input_snapshot
from .variant_generation import job_checked,admissible,controller_state
from .planning_history import read_runs,write_run,finish_run

MAX_AGE=300

def ready(j,storage):
    if storage is None or j.storage is not storage or j.storage_fault or j.restore_fault or (j.folder/'restore_pending.json').exists():
        raise ValueError('Auditní úložiště není dostupné')

def model_constraints(model,record):
    """Only material physical/readiness evidence, not learning counters/forecasts.
    Keep the immutable forecast used to evaluate the explicitly selected plan.
    Current measured inputs and all actuator guards are separately rechecked."""
    from .engine import ai_engine,weekly_charge,energy_charge
    t=record['now'];opts=record['options'];cfg=record['mode_config']
    s=inject(own_states(copy.deepcopy(record['inputs']),t,opts,record['settings'],cfg),t,cfg)
    now=time.time()
    return (ai_engine.usable_capacity(s,model),
            ai_engine.num(model.get('efficiency_cycle',energy_charge.cfg(s,'ucinnost_cyklu',85))),
            weekly_charge.status(s,model,now,inputs(s,t)[1])['due'])

def check_revision(j,db,record):
    current=db.execute('SELECT revision_id FROM config_current WHERE singleton=1').fetchone()
    if not current or current[0]!=record['revision_id']:
        raise ValueError('Změnila se revize konfigurace')
    from .preference_runtime import load as load_preferences
    if record.get('preference_revision',0)!=load_preferences(db)['revision']:
        raise ValueError('Změnil se model uživatelských preferencí; přegeneruj varianty')
    from .charge_preference import snapshot as interval_snapshot
    if record.get('interval_preference',dict(revision=0,preference=None))!=interval_snapshot(db,record['options'],record['mode_config'],time.time()):
        raise ValueError('Změnila se nebo vypršela preference nabíjení; přegeneruj varianty')
    model,source=j.model(db)
    if 'bez přepsání' in source or not isinstance(model,dict) or not isinstance(record.get('model'),dict):
        raise ValueError('Naučený model není dostupný; ověř diagnostiku')
    if model_constraints(model,record)!=model_constraints(record['model'],record):
        raise ValueError('Změnila se kapacita, účinnost nebo potřeba vysokého SOC; přegeneruj varianty')

def read_selection(j,storage,ids,mode,ident):
    ready(j,storage)
    with storage.transaction() as db:
        previous=next(read_runs(db,ident),None)
        if previous is not None:
            result=previous.get('stored_result') or {}
            if previous['status']=='accepted' and previous['mode']==mode and all(result.get(k)==v for k,v in ids.items()):
                return None,dict(result,already_saved=True,applied_now=False)
            raise ValueError('Tato sada už byla vybrána nebo její uložení selhalo')
        r=next(read_runs(db,ids['run_id']),None)
        if not r or r.get('trigger')!='variant_generation' or r['status']!='completed' or r['mode']!=mode:
            raise ValueError('Sada variant není dostupná v tomto režimu')
        if r.get('snapshot_id')!=ids['snapshot_id'] or (r.get('stored_result') or {}).get('snapshot_id')!=ids['snapshot_id']:
            raise ValueError('Neshodný snapshot')
        rows=[x for x in r['stored_variants'] if x.get('status')=='candidate' and x.get('id')==ids['candidate_id']]
        if len(rows)!=1 or digest([ids['snapshot_id'],rows[0]['plan']])!=ids['candidate_id']:
            raise ValueError('Varianta neexistuje nebo nesouhlasí její obsah')
        check_revision(j,db,r)
        return (r,copy.deepcopy(rows[0]['plan'])),None

def validate(co,record,plan,mode,token,now):
    live=co.live
    if (getattr(co,'variant_batch',None)!=token or live.generation!=token['generation']
            or live.data['mode']!=mode or co.closed or live.closing or getattr(live,'stop_requested',False) or live.backup_busy
            or live.corrupt or live.error or live.pending or live.data.get('snapshot') or live.data.get('tuv_owned')
            or getattr(co,'configuration_pending',False) or live.health_errors()):
        raise ValueError('Změnil se stav řadiče nebo není bezpečné uložení')
    opts=co.journal.options;cfg=live.mode_config();settings=live.settings()
    if not live.native_profile() or not cfg['enabled']['battery_ai']:
        raise ValueError('Aktivní uložení vyžaduje samostatný režim Baterie AI')
    if mode=='LIVE' and (not live.data.get('native') or not live.owns_device(live.raw())):
        raise ValueError('LIVE nemá schválené vlastnictví zařízení')
    controller=live.simulator if mode=='SIM' else live
    if controller is not None:
        d=controller.data
        if d['mode']!='LIVE' or d.get('phase')!='idle' or d.get('snapshot') or d.get('action') or controller.pending or controller.error or d.get('adaptive_runtime',{}).get('manual_request') is not None:
            raise ValueError('Probíhá transakce nebo přepočet; plán se nemění')
    if controller_state(controller)!=record.get('controller'):
        raise ValueError('Změnil se schválený plán nebo transakce')
    if (settings!=record['settings'] or cfg!=record['mode_config'] or digest(opts)!=digest(record['options'])
            or co.journal.config_revision!=record['revision_id']):
        raise ValueError('Změnilo se nastavení nebo mapování')
    t=record['now']
    if not 0<=now-t<=MAX_AGE or int(t//900)!=int(now//900):
        raise ValueError('Snapshot je starý nebo se změnila čtvrthodina')
    own=record.get('variant_method')=='own'
    from .own_plan import retained_approval
    protected=retained_approval(record.get('previous_plan') or {},t,record.get('variant_days',[0,1]))
    if protected:
        if own or plan.get('own_plan')!=protected:raise ValueError('Změněná ochrana vlastního plánu')
    elif own or plan.get('own_plan'):
        from .own_plan import validate_selection
        validate_selection(plan,record)
    if 'variant_days' in record:
        from .variant_scope import validate_retained
        validate_retained(plan,t,record.get('previous_plan') or {},record['variant_days'])
    failure=admissible(plan,record)
    if own and failure=='Nesplněna přísná ekonomická podmínka':failure=None
    if failure or not valid_plan(plan,now):
        raise ValueError('Vybraný plán již není přípustný')
    raw=live.raw()
    blockers=errors(raw,now,opts,cfg,controller is None)
    if blockers:raise ValueError(' · '.join(blockers))
    before=inject(own_states(copy.deepcopy(record['inputs']),t,opts,settings,cfg),t,cfg)
    after=inject(own_states(copy.deepcopy(raw),now,opts,settings,cfg),now,cfg)
    old_b,old_h,_,_,old_errors=inputs(before,t)
    b,h,_,_,input_errors=inputs(after,now)
    prices=trusted_prices(after,now)
    if old_errors or input_errors or validity(after,now,h,prices) or dt.datetime.fromtimestamp(int(now//900)*900,n.TZ).isoformat() not in prices:
        raise ValueError('Neplatné aktuální vstupy')
    from .solar_forecast import signature as solar_signature
    if solar_signature(before,t)!=solar_signature(after,now):raise ValueError('Změnila se předpověď FVE; vyhodnoť znovu')
    if (trusted_prices(before,t)!=prices or old_h.get('calendar_intervals')!=h.get('calendar_intervals')
            or state(before,n.NT)!=state(after,n.NT) or old_b['soc'] is None or b['soc'] is None
            or abs(old_b['soc']-b['soc'])>1 or old_b['bms_kw']!=b['bms_kw']
            or old_b['temperature_c']!=b['temperature_c']
            or car.planning_priority({},before,t)!=car.planning_priority({},after,now)):
        raise ValueError('Změnily se ceny, HDO, SOC, BMS, teplota nebo priorita auta')
    if own and any(before.get(n.SOC,{}).get('attributes',{}).get(k)!=after.get(n.SOC,{}).get('attributes',{}).get(k) for k in ('BMS Discharging Current','BMS Max Discharging Current')):
        raise ValueError('Změnil se limit vybíjení BMS; vyhodnoť znovu')
    if any(state(before,k)!=state(after,k) for k in (ZAPPI,PLUG)):
        raise ValueError('Změnil se stav auta')
    for k in ('house','pv'):
        x,y=measured(before,POWER[k],t),measured(after,POWER[k],now)
        if (x is None)!=(y is None) or x is not None and abs(x-y)>500:
            raise ValueError('Změnila se spotřeba domu nebo FVE')
    for k in CONTROLS:
        if state(record['inputs'],k)!=state(raw,k) or record['inputs'].get(k,{}).get('attributes',{})!=raw.get(k,{}).get('attributes',{}):
            raise ValueError('Změnily se ovládací registry')
    return controller,input_snapshot(after,now,h,prices,b,plan['horizon_end'])

def propose(j,storage,r,ident,ids,plan,at,plan_id):
    ready(j,storage)
    with storage.transaction(write=True) as db:
        check_revision(j,db,r)
        write_run(db,dict(calculation_id=ident,request_id=ids['run_id'],trigger='variant_selection',
                   now=at,mode=r['mode'],config_revision=r['revision_id'],model=r['model'],
                   previous_plan=r['previous_plan'],status='proposed',
                   result=dict(ids,plan=plan,plan_id=plan_id),reason='Výslovný výběr uživatele'))

def finish(j,storage,r,ident,status,result=None,user_reason='',daily=None):
    ready(j,storage)
    with storage.transaction(write=True) as db:
        if status=='accepted':
            check_revision(j,db,r)
            if daily:
                from .daily_plan import write_record
                write_record(db,*daily)
            from .preference_runtime import feedback
            result=dict(result,preference_feedback=feedback(db,r,result,user_reason,time.time()))
        finish_run(db,ident,status,time.time(),'Výslovný výběr uložen' if status=='accepted' else 'Výběr nebyl potvrzen',result)

async def _save(co,body):
    ids={k:job_checked(body.get(k)) for k in ('run_id','snapshot_id','candidate_id')}
    from .preference_runtime import clean_reason
    user_reason=clean_reason(body.get('preference_reason'))
    mode=body.get('mode')
    if mode not in ('SIM','LIVE'):raise ValueError('Uložení je pouze v SIM nebo LIVE')
    ident=digest(['variant_selection',ids['run_id']])
    live=co.live;j=co.journal
    run=co.hass.async_add_executor_job
    async with live.gate:
        storage=j.storage
        selected,repeated=await run(read_selection,j,storage,ids,mode,ident)
        if repeated is not None:return repeated
        r,plan=selected
        own=r.get('variant_method')=='own'
        if own and body.get('confirm_own') is not True:raise ValueError('Vlastní plán vyžaduje výslovné potvrzení')
        token=getattr(co,'variant_batch',None)
        if not token or any(token[k]!=ids[k] for k in ('run_id','snapshot_id')) or token['mode']!=mode:
            raise ValueError('Sada již není aktuální; přegeneruj varianty')
        controller,signature=validate(co,r,plan,mode,token,time.time())
        approved=copy.deepcopy(plan)
        if own:approved['own_plan']['approved']=True
        plan_id=digest([approved,live.settings(),live.mode_config()])
        await run(propose,j,storage,r,ident,ids,approved,time.time(),plan_id)
        original=None;created=False
        try:
            controller,signature=validate(co,r,plan,mode,token,time.time())
            if controller is None:
                from .simulation_runtime import SimulatedLive
                controller=SimulatedLive(live,approved,time.time());created=True
            original=copy.deepcopy(controller.data)
            ctx=copy.deepcopy(controller.data.get('adaptive_runtime',{}))
            ctx['input_baseline']=signature
            ctx.pop('ai_cache',None)
            controller.data.update(plan=copy.deepcopy(approved),plan_id=plan_id,adaptive_runtime=ctx,
                                   adaptive_status='Vlastní plán schválen' if own else 'Výslovný výběr varianty',done=[k for k in controller.data.get('done',[]) if isinstance(k,str)])
            await controller.persist()
            # Gate remains held: no controller tick can use a tentative plan.
            # Recheck external inputs against the original controller identity.
            changed=controller.data
            controller.data=original
            try:validate(co,r,plan,mode,token,time.time())
            finally:controller.data=changed
            result=dict(ids,accepted=True,applied_now=True,already_saved=False,mode=mode,
                        hypothetical=mode=='SIM',plan_id=plan_id)
            from .daily_plan import checkpoint, committed
            staged=await checkpoint(controller)
            await run(finish,j,storage,r,ident,'accepted',dict(result,plan=approved),user_reason,staged)
            await committed(controller,staged)
        except Exception:
            if original is not None:
                controller.data=original
                if mode=='LIVE':
                    controller.data.update(mode='STOP',phase='idle')
                    controller.status='STOP – výběr varianty nepotvrzen'
                    try:await controller.persist()
                    except Exception:pass
                elif not created:
                    await controller.persist()
            try:await run(finish,j,storage,r,ident,'failed')
            except Exception:pass
            raise
        if mode=='SIM':
            live.simulator=controller
            j.simulation_context=controller.report()
        co.variant_batch=None
        return dict(result,live=live.public())

async def save(co,body):
    # HTTP disconnect cannot interrupt a checkpoint half way through.
    task=asyncio.create_task(_save(co,body))
    try:return await asyncio.shield(task)
    except asyncio.CancelledError:
        task.add_done_callback(lambda f:None if f.cancelled() else f.exception())
        raise
