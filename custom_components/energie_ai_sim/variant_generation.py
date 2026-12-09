"""Bounded manual plan comparison; never adopts a plan or writes an actuator.

Only the existing solver's soft sale objectives are varied. A common frozen
snapshot and original hard constraints are used for every attempt.
"""
import asyncio
import copy
import math
import re
import threading
import time

from .compare import digest
from .engine import energy_preferences as pref
from .engine import energy_plan_policy as policy
from .engine.battery_saving import preserves_readiness
from .engine.economic_projection import rank
from .planning_runtime import candidate
from .planning_history import new_id, read_runs, write_run, finish_run

MAX_COUNT = 10
DEFAULT_COUNT = 5
BUDGET_SECONDS = 45.
MAX_ATTEMPTS = 12

def controller_state(controller):
    """Include completed transaction history, not only the current phase."""
    d=controller.data if controller is not None else {}
    return dict(plan_id=d.get('plan_id'),run_id=d.get('run_id'),phase=d.get('phase'),
                action=copy.deepcopy(d.get('action')),done=copy.deepcopy(d.get('done',[])),
                snapshot=bool(d.get('snapshot')),pending=bool(controller.pending) if controller is not None else False)

def count_checked(count):
    if type(count) is not int or not 1 <= count <= MAX_COUNT:
        raise ValueError('Počet variant musí být celé číslo 1–10')
    return count

def job_checked(ident):
    if not isinstance(ident,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,80}',ident):
        raise ValueError('Neplatné ID generování')
    return ident

def fingerprint(plan):
    """Deduplicate actionable windows, not names, scores or hold partitions."""
    actions=[]
    for w in plan.get('windows',[]):
        if w['mode']=='hold' and not w.get('manual'):
            continue
        row={k:w.get(k) for k in ('mode','start','end','power','charge_command_ceiling_kw',
              'conditional','manual','reserve_charge','weekly_charge','weekly_policy',
              'weekly_target','weekly_window')}
        if w['mode']=='charge':
            row['target']=math.ceil(w['end_soc'])
        elif w['mode']=='sell':
            row['target']=w.get('end_soc')
        actions.append(row)
    return digest([plan.get('horizon_end'),actions])

def admissible(plan,snapshot):
    from .live import valid_plan
    if not valid_plan(plan,snapshot['now']):
        return 'Prázdný, neplatný nebo experimentální plán'
    if any(w['mode']=='sell' and w['power']>4.6+1e-8 for w in plan['windows']):
        return 'Překročen smluvní strop prodeje'
    if snapshot['settings'].get('ekonomika') in policy.MODES[:2] and plan.get('economics',{}).get('ok') is not True:
        return 'Nesplněna přísná ekonomická podmínka'
    return None

def metrics(plan):
    q=copy.deepcopy(plan.get('economic_projection') or {})
    ws=plan.get('windows',[])
    q['charge_kwh']=round(sum((w['end']-w['start'])*w['power']/3600
                            for w in ws if w['mode']=='charge' and not w.get('manual')),6)
    soc=[w['end_soc'] for w in ws if type(w.get('end_soc')) in (int,float)]
    q.update(soc_min=min(soc) if soc else None,soc_max=max(soc) if soc else None,
             soc_end=ws[-1].get('end_soc') if ws else None,model_only=True)
    return q

def searches():
    yield ('Doporučení AI',None,0.,True)
    for name in (pref.PEAK,pref.CONT,pref.MIX,pref.LEGACY):
        yield (name,name,0.,True)
    # Search weights only; not a new battery setting, wear price or budget.
    for bias in (.10,.30,.75,1.50,3.,6.):
        yield ('Menší obchodní průtok',None,bias,True)
    yield ('Bez obchodního prodeje',None,0.,False)

def generate(snapshot,count,*,cancel=None,excluded=(),seconds=BUDGET_SECONDS):
    """Return exact server candidates plus compact audit of failed attempts.

    Unknown/common-incomplete economics allows the normal AI plan only, not
    a misleading ranking. An incomplete/timeout search never invents N rows.
    """
    count=count_checked(count)
    frozen=copy.deepcopy(snapshot)
    snapshot_id=digest(frozen)
    deadline=time.monotonic()+min(seconds,BUDGET_SECONDS)
    rows=[];offered=[];seen=set();base=None;reason='Vyčerpány přípustné alternativy'
    excluded=set(excluded)
    from .preference_runtime import attach
    cancelled=lambda: cancel is not None and cancel.is_set()
    for i,(label,sale,bias,allow_sale) in enumerate(searches()):
        if i>=MAX_ATTEMPTS:break
        if cancelled():reason='Generování zrušeno';break
        if time.monotonic()>=deadline:reason='Vyčerpán časový rozpočet';break
        if len(offered)>=count:reason='Požadovaný počet dosažen';break
        trial=dict(sale_preference=sale,variant_bias=bias,allow_sale=allow_sale)
        entry=dict(variant=label,search=trial,status='rejected')
        try:
            p,_=candidate(copy.deepcopy(frozen['inputs']),frozen['now'],
                          copy.deepcopy(frozen['options']),copy.deepcopy(frozen['mode_config']),
                          copy.deepcopy(frozen['settings']),attach(frozen['model'],frozen.get('preference_evidence') if i==0 else None),
                          deadline=deadline,cancel=cancelled,**trial)
        except TimeoutError:
            rows.append(dict(entry,status='incomplete',reason='Časový rozpočet nebo zrušení'))
            reason='Generování zrušeno' if cancelled() else 'Vyčerpán časový rozpočet'
            break
        except ValueError as exc:
            rows.append(dict(entry,reason=str(exc)))
            if i==0:reason=str(exc);break
            continue
        if cancelled() or time.monotonic()>deadline:
            rows.append(dict(entry,status='incomplete',reason='Výpočet dokončen po zrušení nebo limitu'))
            reason='Generování zrušeno' if cancelled() else 'Vyčerpán časový rozpočet'
            break
        failure=admissible(p,frozen)
        if failure is None and base is not None:
            if p.get('horizon_end')!=base.get('horizon_end') or p['windows'][0]['start']!=base['windows'][0]['start']:
                failure='Nesrovnatelný horizont'
            elif rank(p) is None or rank(base) is None:
                failure='Neúplná společná ekonomická metrika'
            elif not preserves_readiness(base,p):
                failure='Nižší připravenost, koncová zásoba nebo úspora domu'
        if failure:
            rows.append(dict(entry,reason=failure))
            if i==0:reason=failure;break
            continue
        key=fingerprint(p)
        if key in seen or (i!=0 and key in excluded):
            rows.append(dict(entry,status='duplicate',fingerprint=key,reason='Stejná vykonatelná okna'))
            continue
        seen.add(key)
        if i==0:base=p
        ident=digest([snapshot_id,p])
        item=dict(entry,id=ident,fingerprint=key,status='candidate',recommended=i==0,
                  plan=p,metrics=metrics(p),reason=p.get('reason',''))
        rows.append(item);offered.append(item)
        if i==0 and rank(p) is None:
            reason='Neúplná společná ekonomika; pouze běžné doporučení AI'
            break
    if cancelled():
        reason='Generování zrušeno'
        offered=[]
    elif len(offered)==count:
        reason='Požadovaný počet dosažen'
    return dict(snapshot_id=snapshot_id,requested=count,count=len(offered),
                status='cancelled' if cancelled() else 'completed' if offered else 'rejected',
                complete=len(offered)==count,reason=reason,
                candidates=offered,reference=copy.deepcopy(frozen.get('reference') or {}),
                recommended_id=offered[0]['id'] if offered else None,
                created=frozen['now'],mode=frozen['mode'],model_only=True), rows

def generate_audited(journal,snapshot,count,job_id,cancel,previous_run=None):
    """Persist request + immutable batch in existing SQLite audit tables.

    The long solver call holds neither the journal lock nor controller gate.
    Storage/revision replacement invalidates the batch; no active plan is edited.
    """
    from .runtime_audit import redact
    from .const import VERSION
    storage=journal.storage
    if storage is None or journal.storage_fault or journal.restore_fault or (journal.folder/'restore_pending.json').exists():
        raise ValueError('Auditní úložiště není dostupné')
    with storage.transaction() as db:
        current=db.execute('SELECT revision_id FROM config_current WHERE singleton=1').fetchone()
        if not current or current[0]!=snapshot['config_revision']:
            raise ValueError('Konfigurace se změnila, spusť nové generování')
        model,source=journal.model(db)
        if 'bez přepsání' in source:raise ValueError(source)
        from .preference_runtime import planning_evidence
        evidence=planning_evidence(db,snapshot['settings'],snapshot['options'],snapshot['mode_config'],snapshot['now'])
        snapshot=copy.deepcopy(dict(snapshot,model=model,preference_revision=evidence['revision'],preference_evidence=evidence))
        prior=next(read_runs(db,previous_run),None) if previous_run else None
        if previous_run and (not prior or prior.get('trigger')!='variant_generation' or prior.get('mode')!=snapshot['mode']):
            raise ValueError('Předchozí sada neexistuje v tomto režimu')
        excluded=[v['fingerprint'] for v in (prior or {}).get('stored_variants',[])
                  if v.get('status')=='candidate' and not v.get('recommended') and v.get('fingerprint')]
    request_id=new_id();run_id=new_id()
    evidence=dict(version=VERSION,request_id=job_id,now=snapshot['now'],mode=snapshot['mode'],
                  config_revision=snapshot['config_revision'],inputs=snapshot['inputs'],
                  settings=snapshot['settings'],mode_config=snapshot['mode_config'],
                  options=snapshot['options'],model=snapshot['model'],
                  previous_plan=snapshot.get('reference'),controller=snapshot.get('controller'),
                  requested=count,previous_run_id=previous_run,snapshot_id=digest(snapshot),
                  preference_revision=snapshot['preference_revision'],preference_evidence=snapshot['preference_evidence'])
    def ready():
        if journal.storage is not storage or journal.storage_fault or journal.restore_fault or (journal.folder/'restore_pending.json').exists():
            raise ValueError('Úložiště se změnilo během generování')
    ready()
    with storage.transaction(write=True) as db:
        write_run(db,redact(dict(evidence,calculation_id=request_id,trigger='variant_request',status='requested')))
    try:
        result,rows=generate(snapshot,count,cancel=cancel,excluded=excluded)
    except Exception as exc:
        ready()
        with storage.transaction(write=True) as db:
            finish_run(db,request_id,'failed',time.time(),str(exc))
        raise
    result.update(run_id=run_id,job_id=job_id,model_source=source,previous_run_id=previous_run)
    summary={k:v for k,v in result.items() if k not in ('candidates','reference')}
    ready()
    with storage.transaction(write=True) as db:
        write_run(db,redact(dict(evidence,calculation_id=run_id,trigger='variant_generation',
                                 status=result['status'],result=summary,variants=rows,reason=result['reason'])))
        finish_run(db,request_id,result['status'],time.time(),result['reason'],dict(run_id=run_id))
    return result

def cancel_job(co,ident):
    ident=job_checked(ident)
    job=getattr(co,'variant_job',None)
    if job is not None and job['id']==ident:
        job['cancel'].set()
        return dict(job_id=ident,cancel_requested=True)
    return dict(job_id=ident,cancel_requested=False)

async def start(co,body):
    count=count_checked(body.get('count',DEFAULT_COUNT))
    ident=job_checked(body.get('job_id'))
    prior=body.get('previous_run_id')
    if prior is not None:job_checked(prior)
    async with co.live.gate:
        live=co.live
        mode=live.data['mode']
        if mode not in ('SIM','LIVE') or mode!=body.get('mode'):
            raise ValueError('Režim se změnil; generování je pouze v SIM nebo LIVE')
        if co.closed or live.closing or live.backup_busy or live.corrupt or live.error:
            raise ValueError('Řadič nebo úložiště není připraveno')
        if getattr(co,'variant_job',None) is not None:
            raise ValueError('Jiná sada se ještě počítá')
        controller=live.simulator if mode=='SIM' else live
        data=controller.data if controller is not None else {}
        snapshot=copy.deepcopy(dict(now=time.time(),mode=mode,inputs=co.collect(extra=True),
                   options=co.journal.options,settings=live.settings(),mode_config=live.mode_config(),
                   config_revision=co.journal.config_revision,reference=data.get('plan') or {},
                   controller=controller_state(controller)))
        job=dict(id=ident,cancel=threading.Event())
        co.variant_job=job
        co.variant_latest_job=job
        co.variant_batch=None
        generation=live.generation
    try:
        worker=co.hass.async_add_executor_job(generate_audited,co.journal,snapshot,count,ident,job['cancel'],prior)
    except BaseException:
        co.variant_job=None
        raise
    def finished(future):
        if getattr(co,'variant_job',None) is job:co.variant_job=None
        if not future.cancelled():future.exception()
    worker.add_done_callback(finished)
    try:
        result=await asyncio.shield(worker)
        async with live.gate:
            if (getattr(co,'variant_latest_job',None) is job and not job['cancel'].is_set()
                    and live.generation==generation and live.data['mode']==mode and not co.closed
                    and result['status']=='completed'):
                co.variant_batch=dict(run_id=result['run_id'],snapshot_id=result['snapshot_id'],mode=mode,generation=generation)
        return result
    except asyncio.CancelledError:
        job['cancel'].set()
        raise
