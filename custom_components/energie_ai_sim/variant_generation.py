"""Bounded manual plan comparison; never adopts a plan or writes an actuator.

Only soft charge/sale objectives are varied. A common frozen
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
MAX_ATTEMPTS = 36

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
    q=copy.deepcopy(plan.get('scope_projection') or plan.get('economic_projection') or {})
    ws=plan.get('windows',[])
    scope=plan.get('variant_scope')
    if scope:ws=[w for w in ws if w['start']>=scope['start'] and w['end']<=scope['end']]
    from .engine.economic_projection import expected_charge
    charge=[expected_charge(w,w['start'],w['end']) for w in ws if w['mode']=='charge' and not w.get('manual')]
    q['charge_kwh']=round(sum(charge),6) if all(v is not None for v in charge) else None
    soc=[w['end_soc'] for w in ws if type(w.get('end_soc')) in (int,float)]
    cap=plan.get('capacity_kwh');through=q.get('battery_throughput_dc_kwh')
    q.update(soc_min=min(soc) if soc else None,soc_max=max(soc) if soc else None,
             soc_end=ws[-1].get('end_soc') if ws else None,model_only=True,
             efc=round(through/(2*cap),5) if finite(through) and finite(cap) and cap>0 else None)
    if rank(q) is None:
        q['complete']=False
        # A partial projection must never appear to be a common valuation.
        q['total_value_kc']=None
    labels={'all_purchase_cost_kc':'celkový oceněný nákup',
            'revenue_kc':'oceněný prodej','house_avoided_kc':'ocenění spotřeby domu / HDO',
            'inventory_delta_kc':'změna hodnoty zásoby','battery_throughput_dc_kwh':'průtok DC',
            'total_value_kc':'společná ekonomická hodnota'}
    q['missing']=[label for key,label in labels.items() if not finite(q.get(key))]
    slots=[s for day in plan.get('calendar_days',[]) for s in day.get('slots',[])
           if ws and s['end']>ws[0]['start'] and s['start']<plan.get('horizon_end',0)]
    q['missing_inputs']=[]
    if any(s.get('tariff') is None for s in slots):q['missing_inputs'].append('Pokrytí kalendáře HDO')
    if any(s.get('price') is None for s in slots):q['missing_inputs'].append('Pokrytí spotových cen')
    if any(w.get('manual') or w.get('conditional') for w in ws):q['missing_inputs'].append('Skutečné SOC po podmíněném / ručním okně')
    return q

def finite(x):
    return type(x) in (float,int) and math.isfinite(x)

def readiness(base,p):
    """Missing money is not a physical blocker. Preserve known readiness.
    For complete valuations keep the existing stricter comparison unchanged.
    """
    if rank(base) is not None and rank(p) is not None:
        return preserves_readiness(base,p)
    old=base.get('night_readiness') or {};new=p.get('night_readiness') or {}
    checkpoints={r['end']:r.get('soc') for r in new.get('checkpoints',[])}
    for row in old.get('checkpoints',[]):
        a,b=row.get('soc'),checkpoints.get(row['end'])
        if finite(a) and (not finite(b) or b+1e-6<a):return False
    if base.get('weekly95',{}).get('planned') and not p.get('weekly95',{}).get('planned'):return False
    # Compare stock and physical house energy when available; do not infer
    # money or zero from a missing tariff valuation.
    for field in ('closing_usable_dc_kwh','house_ac_kwh','house_avoided_kc'):
        a=(base.get('economic_projection') or {}).get(field)
        b=(p.get('economic_projection') or {}).get(field)
        if finite(a) and ((field!='house_avoided_kc' and not finite(b)) or (finite(b) and b+1e-6<a)):return False
    return True

def scoped_readiness(plan):
    if not plan.get('scope_projection'):return plan
    return dict(plan,economic_projection=plan['scope_projection'],night_readiness=plan.get('scope_readiness') or {},weekly95=plan.get('scope_weekly95') or {})

def settings_evidence(snapshot,trial,plan):
    from .mode_coordinator import battery_settings
    baseline=battery_settings(snapshot['settings'],snapshot['mode_config'])
    keys=('strategie_nabijeni','strategie_prodeje','rezerva_rezim','spotreba_rezim',
          'ekonomika','battery_saving','battery_saving_budget','sale_duration')
    configured={k:baseline.get(k) for k in keys}
    effective=dict(configured)
    if trial.get('charge_strategy') is not None:effective['strategie_nabijeni']=trial['charge_strategy']
    if trial.get('sale_preference') is not None:effective['strategie_prodeje']=trial['sale_preference']
    actual=plan.get('preferences') or {}
    for key,name in (('charge','strategie_nabijeni'),('sale','strategie_prodeje'),('reserve','rezerva_rezim'),('load','spotreba_rezim')):
        if actual.get(key) is not None:effective[name]=actual[key]
    if plan.get('ai_sale_preference'):effective['strategie_prodeje']=plan['ai_sale_preference']
    return dict(configured=configured,effective=effective,
                differences={k:dict(before=configured[k],after=v) for k,v in effective.items() if configured[k]!=v},
                search=dict(trial),effective_sale_duration='30 min',
                limits={k:snapshot['settings'].get(k) for k in ('nabijeni_kw','prodej_kw','min_soc','min_cena','pred_koncem_nt')},
                changes_global_settings=False)

def searches(method='legacy'):
    yield ('Doporučení AI',pref.AI if method=='ai' else None,None,0.,True)
    if method=='ai':
        # AI still uses its learned preference for sale, but also searches
        # charge objectives: a sale-only penalty is ineffective without sales.
        for charge in (pref.SMART,pref.MAX_NT,pref.NEEDED,pref.MAX_SALE):
            yield ('AI – '+charge,None,charge,0.,True)
        yield ('AI – bez obchodního prodeje',None,None,0.,False)
        for bias in (.30,1.,3.,6.):
            yield ('AI – menší obchodní průtok',None,None,bias,True)
        return
    if method=='combinations':
        for charge in (pref.MAX_NT,pref.NEEDED,pref.SMART,pref.MAX_SALE):
            yield (charge,None,charge,0.,True)
        for sale in (pref.PEAK,pref.CONT,pref.MIX,pref.LEGACY):
            yield (sale,sale,None,0.,True)
        for sale in (pref.PEAK,pref.CONT,pref.MIX,pref.LEGACY):
            for charge in (pref.MAX_NT,pref.NEEDED,pref.SMART,pref.MAX_SALE):
                yield (charge+' / '+sale,sale,charge,0.,True)
        for bias in (.3,1.,3.,6.):
            yield ('Menší obchodní průtok',None,None,bias,True)
        yield ('Bez obchodního prodeje',None,None,0.,False)
        return
    # Do not change economic mode, hard reserve, power ceilings or consents.
    for name in (pref.MAX_NT,pref.NEEDED,pref.SMART,pref.MAX_SALE):
        yield (name,None,name,0.,True)
    for name in (pref.PEAK,pref.CONT,pref.MIX,pref.LEGACY):
        yield (name,name,None,0.,True)
    yield ('Bez obchodního prodeje',None,None,0.,False)
    # Search weights only; not a new battery setting, wear price or budget.
    for bias in (.10,.30,.75,1.50,3.,6.):
        yield ('Menší obchodní průtok',None,None,bias,True)
    for sale,charge in ((pref.PEAK,pref.MAX_NT),(pref.CONT,pref.NEEDED),(pref.MIX,pref.SMART)):
        yield (charge+' / '+sale,sale,charge,0.,True)

def timing_search(plan,days):
    """Explore a few real time exclusions via the existing solver. They are
    local search constraints, never changes to HDO, device limits or config."""
    scope=plan.get('variant_scope') or {}
    start=scope.get('start',plan.get('created',0))
    end=scope.get('end',plan.get('horizon_end',0))
    if days==[0] or days==[1]:
        from .variant_scope import bounds
        start,end,_=bounds(plan['created'],days)
    seen=set()
    # Try the end, start and middle of the actionable blocks; the rest of the
    # horizon is fully reoptimized, not edited or copied after calculation.
    for w in plan.get('windows',[]):
        if w['mode'] not in ('charge','sell') or w.get('manual') or w.get('weekly_charge'):continue
        a=max(start,w['start']);b=min(end,w['end'])
        if b-a<900:continue
        first=math.floor(a/900)*900;last=math.ceil(b/900)*900-900
        for q in (last,first,math.floor((a+b)/1800)*900):
            span=(q,q+900)
            if span in seen or q<math.floor(start/900)*900 or q+900>end:continue
            seen.add(span)
            yield span
            if len(seen)>=8:return

def coverage_notice(plan,days,now):
    scope=plan.get('variant_scope') or {}
    if scope.get('complete') is not False:return ''
    from .variant_scope import bounds
    _,end,mid=bounds(now,days)
    horizon=plan.get('horizon_end',0)
    if 1 in days and horizon<=mid:
        return 'Zítřejší ceny nejsou souvisle dostupné; plán pokrývá jen dnešek. Zkontroluj zdroj spotových cen a přegeneruj po jejich načtení.'
    if horizon<end:
        return 'Zvolený horizont není celý cenově pokrytý; chybějící úseky nejsou naplánovány. Zkontroluj spotové ceny.'
    return 'Zvolený horizont není plně doložen.'

def generate(snapshot,count,*,cancel=None,excluded=(),seconds=BUDGET_SECONDS):
    """Return exact server candidates plus compact audit of failed attempts.

    Incomplete common economics is disclosed, not a reason to stop the
    search. No alternative is invented or ranked by an unknown metric.
    """
    count=count_checked(count)
    frozen=copy.deepcopy(snapshot)
    from .variant_scope import checked
    days,method=checked(frozen.get('variant_days',[0,1]),frozen.get('variant_method','combinations'))
    explicit='variant_days' in frozen
    own=method=='own'
    if own:
        from .own_plan import blocks_checked
        frozen['own_blocks']=blocks_checked(frozen.get('own_blocks'),frozen['now'],days)
        count=1
    trials=[('Vlastní plán',None,None,0.,True)] if own else list(searches(method if explicit else 'legacy'))[:MAX_ATTEMPTS]
    timing_spans={}
    timing_added=False
    snapshot_id=digest(frozen)
    deadline=time.monotonic()+min(seconds,BUDGET_SECONDS)
    rows=[];offered=[];seen=set();base=None;reason='Vyčerpány přípustné alternativy'
    excluded=set(excluded)
    from .preference_runtime import attach
    from .charge_preference import attach as attach_interval
    cancelled=lambda: cancel is not None and cancel.is_set()
    for i,(label,sale,charge,bias,allow_sale) in enumerate(trials):
        if i>=MAX_ATTEMPTS:break
        if cancelled():reason='Generování zrušeno';break
        if time.monotonic()>=deadline:reason='Vyčerpán časový rozpočet';break
        if len(offered)>=count:reason='Požadovaný počet dosažen';break
        if explicit and method=='ai' and i>0 and sale is None:
            sale=(base or {}).get('ai_sale_preference') or pref.AI
        # Skip pointless changes of sale-only objectives when the base has no
        # sale and charge alternatives have already been tried. Keep one
        # no-sale trial: it may change decisions with profitable prices.
        if explicit and method=='ai' and base is not None and bias and not any(w['mode']=='sell' for w in base['windows']):
            rows.append(dict(variant=label,status='skipped',reason='Doporučený plán neobsahuje prodej; penalizace prodeje bez účinku'))
            continue
        trial=dict(sale_preference=sale,charge_strategy=charge,variant_bias=bias,allow_sale=allow_sale)
        if i in timing_spans:trial['variant_blocked_trade']=[list(timing_spans[i])]
        entry=dict(variant=label,search=trial,status='rejected')
        try:
            p,_=candidate(copy.deepcopy(frozen['inputs']),frozen['now'],
                          copy.deepcopy(frozen['options']),copy.deepcopy(frozen['mode_config']),
                          copy.deepcopy(frozen['settings']),attach_interval(attach(frozen['model'],frozen.get('preference_evidence') if i==0 or method=='ai' and explicit else None),frozen.get('interval_preference')),
                          deadline=deadline,cancel=cancelled,**trial,**(dict(variant_days=days,variant_reference=frozen.get('reference')) if explicit else {}),**(dict(own_blocks=frozen['own_blocks']) if own else {}))
        except TimeoutError:
            rows.append(dict(entry,status='incomplete',reason='Časový rozpočet nebo zrušení'))
            reason='Generování zrušeno' if cancelled() else 'Vyčerpán časový rozpočet'
            break
        except ValueError as exc:
            rows.append(dict(entry,reason=str(exc)))
            if i==0 and not explicit:reason=str(exc);break
            if base is None:reason=str(exc)
            continue
        if cancelled() or time.monotonic()>deadline:
            rows.append(dict(entry,status='incomplete',reason='Výpočet dokončen po zrušení nebo limitu'))
            reason='Generování zrušeno' if cancelled() else 'Vyčerpán časový rozpočet'
            break
        failure=admissible(p,frozen)
        if own and p.get('own_plan') and failure=='Nesplněna přísná ekonomická podmínka':failure=None
        if failure is None and base is not None:
            if p.get('horizon_end')!=base.get('horizon_end') or p['windows'][0]['start']!=base['windows'][0]['start']:
                failure='Nesrovnatelný horizont'
            elif not readiness(scoped_readiness(base),scoped_readiness(p)):
                failure='Nižší připravenost, koncová zásoba nebo úspora domu'
        if failure:
            rows.append(dict(entry,reason=failure))
            if i==0 and not explicit:reason=failure;break
            if base is None:reason=failure
            continue
        key=fingerprint(p)
        if key in seen or (base is not None and key in excluded):
            rows.append(dict(entry,status='duplicate',fingerprint=key,reason='Stejná vykonatelná okna'))
            continue
        seen.add(key)
        recommended=base is None
        if recommended:base=p
        if explicit and not own and not timing_added and recommended and count>1:
            # Append bounded actual timing alternatives immediately after
            # charge strategies, before spending budget on repeated biases.
            timing_added=True
            at=min(len(trials),i+5)
            spans=list(timing_search(p,days))[:max(0,MAX_ATTEMPTS-len(trials))]
            for k,span in enumerate(spans):
                timing_spans[at+k]=span
            trials[at:at]=[('Jiné časové okno',None,None,0.,True) for _ in spans]
        ident=digest([snapshot_id,p])
        item=dict(entry,id=ident,fingerprint=key,status='candidate',recommended=recommended and not own,
                  plan=p,metrics=metrics(p),settings_evidence=settings_evidence(frozen,trial,p),
                  reason=p.get('reason',''))
        rows.append(item);offered.append(item)
    if cancelled():
        reason='Generování zrušeno'
        offered=[]
    elif len(offered)==count:
        reason='Vlastní plán vyhodnocen; potvrzením se použije přesně zvolený plán' if own else 'Požadovaný počet dosažen'
    incomplete=any(not x['metrics']['complete'] for x in offered)
    if incomplete:reason+='; Neúplná společná ekonomika – bez pořadí podle neznámých hodnot'
    search_summary=dict(attempted=len(rows),available=len(trials),
                        unsearched=max(0,len(trials)-len(rows)),
                        duplicates=sum(x['status']=='duplicate' for x in rows),
                        rejected=sum(x['status']=='rejected' for x in rows),
                        skipped=sum(x['status']=='skipped' for x in rows),
                        reasons=list(dict.fromkeys(x.get('reason','') for x in rows if x['status']!='candidate'))[:12])
    if len(offered)<count and not cancelled():
        reason+=f'; {search_summary["duplicates"]} shodných, {search_summary["rejected"]} odmítnutých, {search_summary["unsearched"]} neprohledaných pokusů'
        if search_summary['reasons']:reason+='; '+ ' · '.join(search_summary['reasons'][:3])
    notice=coverage_notice(base or {},days,frozen['now']) if explicit else ''
    if notice:reason+='; '+notice
    if len(offered)<count and base is not None and not cancelled() and not any(w['mode']=='sell' for w in base['windows']):
        reason+='; Doporučený plán nemá prodejní okno. Další možnosti závisí na dostupných cenách, NT a zachování rezerv/SOC; bezpečnostní omezení nebyla uvolněna.'
    return dict(snapshot_id=snapshot_id,requested=count,count=len(offered),variant_days=days,variant_method=method,
                economics_incomplete=incomplete,search_summary=search_summary,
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
        from .charge_preference import snapshot as interval_snapshot
        interval=interval_snapshot(db,snapshot['options'],snapshot['mode_config'],snapshot['now'])
        snapshot=copy.deepcopy(dict(snapshot,model=model,preference_revision=evidence['revision'],preference_evidence=evidence,interval_preference=interval))
        prior=next(read_runs(db,previous_run),None) if previous_run else None
        if previous_run and (not prior or prior.get('trigger')!='variant_generation' or prior.get('mode')!=snapshot['mode']):
            raise ValueError('Předchozí sada neexistuje v tomto režimu')
        if prior and (prior.get('variant_days',[0,1])!=snapshot.get('variant_days',[0,1]) or prior.get('variant_method','combinations')!=snapshot.get('variant_method','combinations')):raise ValueError('Předchozí sada má jiný horizont nebo metodu')
        excluded=[v['fingerprint'] for v in (prior or {}).get('stored_variants',[])
                  if v.get('status')=='candidate' and not v.get('recommended') and v.get('fingerprint')]
    request_id=new_id();run_id=new_id()
    evidence=dict(version=VERSION,request_id=job_id,now=snapshot['now'],mode=snapshot['mode'],
                  config_revision=snapshot['config_revision'],inputs=snapshot['inputs'],
                  settings=snapshot['settings'],mode_config=snapshot['mode_config'],
                  options=snapshot['options'],model=snapshot['model'],
                  previous_plan=snapshot.get('reference'),controller=snapshot.get('controller'),
                  requested=count,previous_run_id=previous_run,snapshot_id=digest(snapshot),
                  **({k:snapshot[k] for k in ('variant_days','variant_method','own_blocks') if k in snapshot}),
                  preference_revision=snapshot['preference_revision'],preference_evidence=snapshot['preference_evidence'],interval_preference=snapshot['interval_preference'])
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
    from .variant_scope import checked
    days,method=checked(body.get('days',[0,1]),body.get('method','combinations'))
    prior=body.get('previous_run_id')
    if prior is not None:job_checked(prior)
    async with co.live.gate:
        live=co.live
        mode=live.data['mode']
        if mode not in ('SIM','LIVE') or mode!=body.get('mode'):
            raise ValueError('Režim se změnil; generování je pouze v SIM nebo LIVE')
        if co.closed or live.closing or getattr(live,'stop_requested',False) or live.backup_busy or live.corrupt or live.error:
            raise ValueError('Řadič nebo úložiště není připraveno')
        if getattr(co,'variant_job',None) is not None:
            raise ValueError('Jiná sada se ještě počítá')
        controller=live.simulator if mode=='SIM' else live
        data=controller.data if controller is not None else {}
        snapshot=copy.deepcopy(dict(now=time.time(),mode=mode,inputs=co.collect(extra=True),
                   options=co.journal.options,settings=live.settings(),mode_config=live.mode_config(),
                   config_revision=co.journal.config_revision,reference=data.get('plan') or {},
                   controller=controller_state(controller),variant_days=days,variant_method=method))
        if method=='own':
            from .own_plan import blocks_checked
            snapshot['own_blocks']=blocks_checked(body.get('blocks'),snapshot['now'],days)
            count=1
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
                    and live.generation==generation and live.data['mode']==mode and not co.closed and not getattr(live,'stop_requested',False)
                    and result['status']=='completed'):
                co.variant_batch=dict(run_id=result['run_id'],snapshot_id=result['snapshot_id'],mode=mode,generation=generation)
        return result
    except asyncio.CancelledError:
        job['cancel'].set()
        raise
