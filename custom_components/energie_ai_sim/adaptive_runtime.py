"""Opt-in LIVE plan maintenance. Existing physical timer and snapshot are immutable.
Adaptive and extension policies with validation.
No device transport in this module.
"""
import copy, datetime as dt, time
from .engine import energy_adaptive as adapt, energy_plan_policy as policy, energy_preferences as pref, nt_baterie as ref
from . import daily_plan
from .compare import inputs, n, digest, state, measured, POWER
from .monitoring import validity
from .mode_coordinator import inject
from .engine.adaptive_policy import resolve as resolve_autonomy, evidence_context, review_boundary


def input_snapshot(s,t,h,prices,b,horizon):
    from .solar_forecast import signature
    return {'at':t,'solar_forecast':signature(s,t,horizon),'prices':{k:v for k,v in prices.items() if int(t//900)*900<=dt.datetime.fromisoformat(k).timestamp()<horizon},
            'soc':measured(s,n.SOC,t),'house':measured(s,POWER['house'],t),'pv':measured(s,POWER['pv'],t),
            'bms':b['bms_kw'],'nt':state(s,n.NT),'ends':[w['end'] for w in h.get('windows',[]) if t<w['end']<=horizon]}


def input_changes(previous,current,t,settings):
    if not previous:return []
    reasons=[]
    previous_prices={k:v for k,v in previous.get('prices',{}).items() if dt.datetime.fromisoformat(k).timestamp()>=int(t//900)*900}
    if previous_prices!=current['prices']:reasons.append('ceny')
    previous_solar={k:v for k,v in previous.get('solar_forecast',{}).items() if int(k)>=int(t//900)*900}
    if previous_solar!=current.get('solar_forecast',{}):reasons.append('předpověď FVE')
    if previous.get('nt')!=current['nt'] or [x for x in previous.get('ends',[]) if x>t]!=current['ends']:reasons.append('HDO')
    for key,threshold,label in [('soc',settings['odchylka_soc'],'SOC'),('house',500,'spotřeba'),('pv',500,'FVE'),('bms',.5,'BMS')]:
        a,b=previous.get(key),current.get(key)
        if a is not None and b is not None and abs(a-b)>=threshold:reasons.append(label)
        elif (a is None)!=(b is None):reasons.append(label)
    return reasons


def propose(raw,t,opts,cfg,settings,old,ctx,model,active_action,phase,trace=None):
    from .live import own_states,trusted_prices,valid_plan
    settings,autonomy=resolve_autonomy(settings,model,t,evidence_context(opts,settings),managed=True)
    autonomy['inputs_valid']=False;ctx['autonomy_policy']=autonomy
    s=inject(own_states(raw,t,opts,settings,cfg),t,cfg)
    if trace is not None:s['__trace__']=trace
    from .own_plan import locked,free_days
    h=ref.live_hdo_info(s,t);prices=trusted_prices(s,t)
    if ctx.get('daily_due'):
        cutoff=daily_plan.target(ctx['daily_due'])
        prices={k:v for k,v in prices.items() if dt.datetime.fromisoformat(k).timestamp()<cutoff}
    b,_,_,_,errors=inputs(s,t)
    issues=errors+validity(s,t,h,prices)
    hdo_error=adapt.hdo_block(s,h)
    if issues or hdo_error or dt.datetime.fromtimestamp(int(t//900)*900,n.TZ).isoformat() not in prices:
        if ctx.get('daily_due'):
            return None,'Denní přepočet čeká: '+(issues[0] if issues else hdo_error or 'Chybí aktuální cena')
        adapt.observe_power(ctx,s,old,t,None,'blocked')
        return None,'Neplatné vstupy adaptivního plánu'
    autonomy['inputs_valid']=True
    protected=locked(old,t)
    available=free_days(old,t) if protected else None
    if protected and (not available or not ctx.get('daily_due') or ctx.get('manual_request') is not None):
        adapt.observe_power(ctx,s,old,t,active_action,phase)
        return None,'Vlastní plán – časy zachovány, výkon podle aktuálních limitů'
    if not old.get('windows'):
        adapt.observe_power(ctx,s,old,t,None,'idle')
        if not old.get('awaiting_inputs') or active_action is not None or phase!='idle':return None,'Bez schváleného plánu'
        from .planning_runtime import candidate
        q,_=candidate(raw,t,opts,cfg,settings,model,trace)
        return (q,'První plán po doplnění vstupů') if valid_plan(q,t) else (None,'AI čeká na platné vstupy')
    horizon=old.get('horizon_end',0)
    day=ctx.get('daily_due')
    if day and ctx.get('manual_request') is None:
        if active_action is not None or phase!='idle':
            return None,'Denní přepočet čeká na dokončení aktivní transakce'
        end=daily_plan.target(day)
        start=int(t//900)*900
        if end<=t or any(dt.datetime.fromtimestamp(slot,n.TZ).isoformat() not in prices for slot in range(start,int(end),900)):
            return None,'Denní přepočet čeká na úplné spotové ceny'
        from .compare import calculate
        from .variant_scope import context,merge,bounds
        scope=None
        if protected:
            if end!=bounds(t,[0,1])[1]:return None,'Vlastní plán pokrývá požadovaný den'
            scope=context(t,available,old)
        q=calculate(s,t,model,h,prices,trace,deadline=time.monotonic()+8,variant_scope=scope)
        carry=old
        if scope:
            q=merge(q,scope,old,s,prices)
            if q.get('own_plan')!=old['own_plan']:return None,'Nelze zachovat vlastní plán'
            # Retained windows are already accounted for in the merged plan.
            if available==[1]:carry=dict(old,windows=[])
        if not valid_plan(q,t) or q.get('horizon_end')!=end or not adapt.strict_carry(q,carry,s,t):
            return None,'Denní přepočet odmítnut: horizont nebo ekonomika'
        q['elapsed_plan']=adapt.past_windows(carry,t)
        q['adaptive_reason']='daily'
        ctx['input_baseline']=input_snapshot(s,t,h,prices,b,end)
        return q,'Denní přepočet potvrzených cen'
    if horizon<=t and not settings['auto_doplnit']:return None,'Schválený horizont skončil; vyžaduje nové schválení'
    signature=input_snapshot(s,t,h,prices,b,horizon)
    if 'input_baseline' not in ctx:
        initial=copy.deepcopy(signature)
        approved=old.get('approved_prices')
        if isinstance(approved,dict) and approved:
            # Approved prices are epoch-string keys; live inputs use ISO keys.
            # Keep the original value even when the live price differs.
            initial['prices']={k:approved.get(str(int(dt.datetime.fromisoformat(k).timestamp())),approved.get(k)) for k in signature['prices'] if str(int(dt.datetime.fromisoformat(k).timestamp())) in approved or k in approved}
        ctx['input_baseline']=initial
    ctx.setdefault('ai_cache',{})['plan']=old
    is_charge=active_action and active_action.get('kind') in ('charge','charge_car') and 'battery_ai' in active_action.get('owners',[])
    ctx['phase']='charge' if is_charge and phase=='run' else 'idle' if not active_action else 'busy'
    ctx['charge_owner']='ai' if is_charge else None
    if is_charge:ctx['timer_window']=[t,active_action['end']]
    else:ctx.pop('timer_window',None)
    adapt.observe_power(ctx,s,old,t,active_action,phase)
    tested=model.get('charge_test_last',{})
    tested_at=policy.num(tested.get('at'),None)
    if autonomy['allow_during'] and is_charge and phase=='run' and settings.get('test_nabijeni') and tested_at is not None and 0<=t-tested_at<=300 and tested_at!=ctx.get('seen_charge_test') and tested.get('samples',0)>=4:
        ctx['seen_charge_test']=tested_at;ctx['charge_test_replan']=True
    reason=adapt.observe(ctx,s,t,'tick',h,allow_during=autonomy['allow_during'])
    manual=ctx.get('manual_request')
    if manual is not None and not 0<=t-manual<=3600:
        ctx.pop('manual_request',None);ctx['manual_result']='Požadavek vypršel';manual=None
    changes=input_changes(ctx.get('input_baseline'),signature,t,settings)
    if not active_action and phase=='idle':
        if manual is not None and t-ctx.get('last_manual_attempt',-1e20)>=300:
            ctx['last_manual_attempt']=t;reason='manual'
        elif settings.get('prepocet_vstupy',True) and changes and t-ctx.get('last_inputs_attempt',-1e20)>=60*settings['prepocet_interval']:
            ctx['last_inputs_attempt']=t;reason=reason or 'inputs'
    elif manual is not None and not reason:return None,'Ruční přepočet čeká na ukončení aktivní transakce'
    # Detect actual SOC deviation once at a completed, measured boundary.
    from .engine.learning_quality import physical
    a=ctx.setdefault('adaptive',{});notice=ctx.setdefault('soc_notice',{});reading=physical(s,n.SOC,t,('%',),0,100)
    if not active_action and phase=='idle' and reading is not None:
        soc,reported=reading
        ended=[w for w in old['windows'] if 0<=t-w['end']<=90 and w['end']<=reported<=t and w.get('mode') in ('charge','sell') and w.get('end_soc') is not None and not w.get('manual')]
        if ended:
            w=max(ended,key=lambda q:q['end']);key=str(w['end'])+':'+w['mode']
            if key!=notice.get('deviation_seen'):
                notice['deviation_seen']=key;error=soc-w['end_soc']
                review=review_boundary(old,t,soc,w['end_soc'],settings['odchylka_soc'])
                notice['last_review']=dict(review,at=t,actual=soc,planned=w['end_soc'],mode=w['mode'],reported=reported,threshold=settings['odchylka_soc'],learning=autonomy['learned_threshold'] is None)
                if review['significant'] or review['needs_replan']:
                    notice['deviation_active']=True
                    notice['last_deviation']={'at':t,'error':error,'actual':soc,'planned':w['end_soc'],'mode':w['mode'],'reported':reported,'threshold':settings['odchylka_soc']}
                    if review['needs_replan'] and settings['odchylka_rezim'] in (pref.REPLAN,pref.MAJOR) and (w['mode']=='sell' or adapt.soc_replan_ready(ctx,{'mode':'charge','at':t},t)):
                        reason=reason or 'soc_deviation'
                elif notice.pop('deviation_active',False):notice['return_at']=t
    current=policy.active(old,t)
    # A previously selected tomorrow is already inside the approved horizon.
    confirm=settings['auto_doplnit'] or current.get('appended') and old.get('variant_scope',{}).get('conditional_future')
    if reason!='manual' and not active_action and phase=='idle' and confirm and current.get('conditional') and t-ctx.get('last_conditional_attempt',-1e20)>=300:
        ctx['last_conditional_attempt']=t
        planning=dict(s,__compute_deadline__=time.monotonic()+8)
        limited={k:v for k,v in prices.items() if dt.datetime.fromisoformat(k).timestamp()<horizon}
        q=policy.commercial_plan(planning,h,limited,model,t)
        if valid_plan(q,t) and q.get('horizon_end')==old.get('horizon_end') and not policy.active(q,t).get('conditional') and adapt.strict_carry(q,old,s,t):
            q['elapsed_plan']=adapt.past_windows(old,t)
            ctx['input_baseline']=signature
            return q,'Podmíněné okno přepočteno ze skutečného SOC'
        return None,'Podmíněné okno nebylo bezpečně potvrzeno'
    if not reason:return None,a.get('status','Čekám na podmínky přepočtu')
    # A running sale or any non-AI owner cannot be replanned.
    if active_action and not is_charge:return None,'Přepočet odložen – aktivní jiný režim'
    last_success=a.get('last_success')
    cache,accepted=adapt.apply({'plan':old},s,h,prices,model,t,ctx,reason,policy.commercial_plan)
    q=cache['plan']
    if not accepted or not valid_plan(q,t):return None,a.get('status','Neplatný nový plán')
    if active_action:
        # Never change an armed physical timer, action key or target during the transaction.
        previous=policy.active(old,t);new=policy.active(q,t)
        if not previous or not new or any(abs(float(previous.get(k,0))-float(new.get(k,0)))>.01 for k in ('end','power','end_soc')):
            if last_success is None:a.pop('last_success',None)
            else:a['last_success']=last_success
            return None,'Aktivní časová pojistka / výkon zachovány; přepočet odložen'
        # Keep the original active window and its identity. Past forecast is truncated
        # at the start of this preserved window, to avoid duplicate elapsed forecasts.
        q['windows']=[copy.deepcopy(previous) if w is new else w for w in q['windows']]
        q['elapsed_plan']=[dict(w,end=min(w['end'],previous['start'])) for w in q.get('elapsed_plan',[]) if w['start']<previous['start']]
        if not valid_plan(q,t):
            if last_success is None:a.pop('last_success',None)
            else:a['last_success']=last_success
            return None,'Změna by porušila souvislost aktivního plánu'
    ctx['input_baseline']=signature
    if reason=='manual':ctx.pop('manual_request',None);ctx['manual_result']='Přepočet přijat'
    if reason=='inputs':return q,'Přepočet po změně: '+', '.join(changes)
    return q,a.get('status','Přepočteno')

async def request_manual(live,t,request_id=None):
    """Same manual request and safe deferral for both effect adapters."""
    from .live import valid_plan
    from .planning_history import new_id
    ctx=live.data.setdefault('adaptive_runtime',{});previous=copy.deepcopy(ctx)
    ident=request_id or digest([live.data.get('plan_id'),t,'manual',ctx.get('manual_request_id')])
    error=None
    if live.data['mode']!='LIVE' or not live.data.get('native') or not live.mode_config()['enabled']['battery_ai'] or live.corrupt or live.error or live.health_errors() or getattr(live.co,'configuration_pending',False):
        error='Ruční přepočet vyžaduje aktivní samostatný řadič s povolenou baterií AI'
    elif not valid_plan(live.data.get('plan',{}),t):error='Neplatný horizont; vyžaduje nový plán'
    else:
        from .own_plan import locked
        if locked(live.data.get('plan',{}),t):error='Vlastní plán je schválen; pro změnu potvrď nový plán'
    model=await live.hass.async_add_executor_job(live.co.journal.model)
    record=dict(calculation_id=new_id(),request_id=ident,trigger='manual_request',now=t,mode=live.data['mode'],inputs=live.raw(),settings=live.settings(),mode_config=live.mode_config(),options=live.co.journal.options,model=model[0],previous_plan=live.data.get('plan',{}),status='rejected' if error else 'coalesced' if ctx.get('manual_request') is not None else 'requested',reason=error,linked_request_id=ctx.get('manual_request_id'))
    if getattr(live.co.journal,'storage',None) is not None:
        await live.hass.async_add_executor_job(live.co.journal.record_calculation,record)
    if not await live.event('manual_recalculate_request',**{k:v for k,v in record.items() if k!='mode'}):
        raise ValueError('Ruční přepočet: audit není dostupný')
    if error:raise ValueError(error)
    if ctx.get('manual_request') is None:
        ctx['manual_request']=t;ctx['manual_result']='Požadavek přijat';ctx['manual_request_id']=ident
        ctx.pop('last_manual_attempt',None);ctx.pop('last_check',None)
        try:await live.persist()
        except Exception:
            live.data['adaptive_runtime']=previous
            try:
                await live.hass.async_add_executor_job(live.co.journal.finish_manual_request,ident,'failed',t,'Požadavek nelze uložit')
            except Exception:pass
            raise
        await live.event('live_recalculate_requested',request_id=ctx['manual_request_id'],deferred=bool(live.data.get('snapshot')))
    live.data['adaptive_status']='Ruční přepočet čeká na bezpečný okamžik'
    return True


async def publish_power_notice(live,ctx,settings):
    """Persist dedupe before notification."""
    d=live.data;notice=ctx.get('power_notice',{});deviation=notice.get('last_deviation')
    if deviation and deviation.get('at')!=d.get('last_notified_power'):
        d['last_notified_power']=deviation['at'];await live.persist()
        audited=await live.event('power_deviation',deviation=deviation)
        if audited and settings['notify_odchylka']:
            await live.notify_phone('Odchylka výkonu',f"Plán {deviation['planned_kw']:.2f} kW AC, měřeno {deviation['actual_kw']:.2f} kW AC.")
    returned=notice.get('return_at')
    if returned and returned!=d.get('last_notified_power_return'):
        d['last_notified_power_return']=returned;await live.persist()
        audited=await live.event('power_return',at=returned)
        if audited and settings['notify_navrat']:await live.notify_phone('Návrat výkonu k plánu','Nové skutečné měření výkonu je opět v toleranci.')

async def update(live,raw,t):
    d=live.data;cfg=live.mode_config();settings=live.settings()
    if not cfg['enabled']['battery_ai'] or d['mode']!='LIVE':return
    try:
        schedule=await daily_plan.register(live,t)
        due=daily_plan.ready(schedule,t) and d.get('adaptive_runtime',{}).get('manual_request') is None
        if due:
            schedule=await daily_plan.attempt(live,schedule,t)
    except daily_plan.STORAGE_ERRORS:
        d['adaptive_status']='Denní přepočet: úložiště není dostupné'
        return
    old=d.get('plan',{});prior_context=copy.deepcopy(d.get('adaptive_runtime',{}));ctx=copy.deepcopy(prior_context)
    request_id=prior_context.get('manual_request_id') if prior_context.get('manual_request') is not None else None
    prior_status=d.get('adaptive_status')
    # Keep regular 5s device checks cheap. Track charge start/end each cycle;
    # expensive calculation only when policy determines a replan is due.
    enabled=ctx.get('manual_request') is not None or settings.get('prepocet_vstupy',True) or settings['prepocet_behem'] or settings['prepocet_po'] or settings['auto_doplnit'] or settings['odchylka_rezim']!=pref.NOTIFY or settings['notify_odchylka'] or settings['notify_navrat'] or bool(old.get('windows')) or old.get('awaiting_inputs')
    if not enabled and not (d.get('action') or ctx.get('power_notice')):return
    if not due and t-ctx.get('last_check',-1e20)<30:return
    if due:
        ctx['daily_due']=schedule['pending']
        ctx['last_extend_attempt']=t
    ctx['last_check']=t
    if ctx.get('manual_request') is not None and not 0<=t-ctx['manual_request']<=3600:
        ctx.pop('manual_request',None);ctx['manual_result']='Požadavek vypršel'
    from .planning_history import new_id
    calculation_id=new_id();model=None;trace=[]
    replay_context=copy.deepcopy(ctx)
    active=copy.deepcopy(d.get('action') if d.get('snapshot') else None)
    phase=d['phase']
    if due and (d.get('snapshot') or live.pending):
        phase='busy'
    try:
        model=await live.hass.async_add_executor_job(live.co.journal.planning_model,settings,cfg,t)
        from .live import stop_aware_executor
        completed,result=await stop_aware_executor(live,propose,copy.deepcopy(raw),t,copy.deepcopy(live.co.journal.options),copy.deepcopy(cfg),copy.deepcopy(settings),copy.deepcopy(old),ctx,copy.deepcopy(model[0]),copy.deepcopy(active),phase,trace)
        if not completed:return
        q,why=result
    except (ValueError,KeyError,TypeError,TimeoutError,OverflowError) as exc:
        from .decision_evidence import exception_fields
        await live.event('plan_error',calculation_id=calculation_id,reason_code='plan_rejected',**exception_fields(exc))
        q=None;why='Přepočet odmítnut: '+str(exc)
    if getattr(live,'stop_requested',False):return
    proposed=copy.deepcopy(q);post_inputs=None
    ctx.pop('daily_due',None)
    ctx.pop('ai_cache',None)
    if isinstance(ctx.get('cache'),dict):ctx['cache'].pop('plan',None)
    d['adaptive_runtime']=ctx;d['adaptive_status']=why
    if q:
        # Revalidate measured decision inputs after the executor, including price changes.
        from .native_runtime import errors
        from .live import own_states,trusted_prices,valid_plan
        current=live.raw();post_inputs=copy.deepcopy(current);now=time.time();opts=live.co.journal.options
        before=inject(own_states(raw,t,opts,settings,cfg),t,cfg);after=inject(own_states(current,now,opts,settings,cfg),now,cfg)
        b_after,h_after,_,_,input_errors=inputs(after,now)
        b_before=inputs(before,t)[0]
        from .solar_forecast import signature as solar_signature
        old_soc=measured(before,n.SOC,t);new_soc=measured(after,n.SOC,now)
        check_prices=trusted_prices(after,now)
        if due:
            check_prices={k:v for k,v in check_prices.items() if dt.datetime.fromisoformat(k).timestamp()<daily_plan.target(schedule['pending'])}
        if (live.health_errors() or (due and (live.pending or d.get('snapshot') or d.get('phase')!='idle' or
                before.get(n.HDO_SCHEDULE,{}).get('attributes',{}).get('schedule')!=after.get(n.HDO_SCHEDULE,{}).get('attributes',{}).get('schedule'))) or getattr(live.co,'configuration_pending',False) or errors(current,now,opts,cfg) or input_errors or validity(after,now,h_after,check_prices) or b_before['bms_kw']!=b_after['bms_kw'] or not valid_plan(q,now) or trusted_prices(before,t)!=trusted_prices(after,now) or solar_signature(before,t)!=solar_signature(after,now) or state(before,n.NT)!=state(after,n.NT) or old_soc is None or new_soc is None or abs(old_soc-new_soc)>1 or int(t//900)!=int(now//900) or any((x is None)!=(y is None) or x is not None and y is not None and abs(x-y)>500 for x,y in [(measured(before,POWER[k],t),measured(after,POWER[k],now)) for k in ('house','pv')])):
            q=None;d['adaptive_status']='Podmínky se změnily; zachován původní plán'
            # Keep the after-charge trigger retryable when adoption was rejected.
            for key in ('input_baseline','manual_request','manual_result'):
                if key in prior_context:ctx[key]=prior_context[key]
                else:ctx.pop(key,None)
            prior=prior_context.get('adaptive',{})
            a=ctx.setdefault('adaptive',{})
            if 'pending_after' in prior:a['pending_after']=prior['pending_after']
            elif a.get('completed_at') and 'po nabíjení' in why:a['pending_after']=a['completed_at']
            if 'last_success' in prior:a['last_success']=prior['last_success']
            else:a.pop('last_success',None)
    policy_fields=('profile','used_threshold','configured_threshold','learned_threshold','used_reaction','reason','evidence_count','inputs_valid')
    policy_changed=any((ctx.get('autonomy_policy') or {}).get(k)!=(prior_context.get('autonomy_policy') or {}).get(k) for k in policy_fields)
    if policy_changed or q or trace or (why!=prior_status and why.startswith(('Přepočet odmítnut','Neplatné vstupy'))) or prior_context.get('manual_request') is not None or any(ctx.get(k)!=prior_context.get(k) for k in ('last_inputs_attempt','last_extend_attempt','last_conditional_attempt','last_manual_attempt','adaptive')):
        record=dict(event='plan_calculation',trigger='adaptive',now=t,at=t,mode='LIVE',calculation_id=calculation_id,request_id=request_id,config_revision=getattr(live.co.journal,'config_revision',None),settings=settings,mode_config=cfg,inputs=raw,options=live.co.journal.options,model=model[0] if model else None,previous_plan=old,replay_context=replay_context,active_action=active,controller_phase=phase,result=q,proposed_result=proposed,post_inputs=post_inputs,variants=trace,effective_policy=ctx.get('autonomy_policy'),reason=d['adaptive_status'],status='proposed' if q else 'deferred' if prior_context.get('manual_request') is not None and ctx.get('manual_request') is not None else 'rejected',accepted=False)
        from .decision_evidence import plan_change,code
        record.update(plan_change=plan_change(old,proposed,active,t,False),
                      reason_code=code(record['reason'],{'deferred':'plan_deferred','rejected':'plan_rejected','proposed':'plan_proposed'}[record['status']]))
        audited=await live.event('plan_calculation',**{k:v for k,v in record.items() if k not in ('event','mode')})
        if audited and getattr(live.co.journal,'storage',None) is not None:
            try:await live.hass.async_add_executor_job(live.co.journal.record_calculation,record)
            except Exception:audited=False
        if q and not audited:
            q=None;d['adaptive_status']='Přepočet odmítnut: audit nedostupný';d['adaptive_runtime']=prior_context
    if getattr(live,'stop_requested',False):
        d['adaptive_runtime']=prior_context
        return
    if q:
        previous=d['plan_id'];previous_done=copy.deepcopy(d.get('done',[]));d['plan']=q;d['plan_id']=digest([q,settings,cfg]);d['done']=[k for k in d.get('done',[]) if isinstance(k,str)]
        try:
            staged=await daily_plan.checkpoint(live,schedule['pending'] if due and q.get('adaptive_reason')=='daily' else None)
            await live.persist()
            if getattr(live.co.journal,'storage',None) is not None:
                await live.hass.async_add_executor_job(live.co.journal.finish_calculation,calculation_id,'accepted',time.time(),why,dict(plan_id=d['plan_id'],plan=q),request_id if ctx.get('manual_request') is None else None,staged)
            await daily_plan.committed(live,staged)
        except Exception:
            d.update(plan=old,plan_id=previous,done=previous_done,adaptive_runtime=prior_context,adaptive_status='Nový plán nelze uložit nebo potvrdit audit; původní plán zachován',mode='STOP',phase='restore' if d.get('snapshot') else 'idle')
            try:await live.persist()
            except Exception:pass
            try:await live.hass.async_add_executor_job(live.co.journal.finish_calculation,calculation_id,'failed',time.time(),'Uložení nebo potvrzení přijetí selhalo')
            except Exception:pass
            if due:
                try:await daily_plan.deferred(live,schedule,d['adaptive_status'])
                except daily_plan.STORAGE_ERRORS:pass
            raise
        await live.event('adaptive_plan',calculation_id=calculation_id,previous_plan_id=previous,plan=q,reason=why,reason_code='plan_adopted',plan_change=plan_change(old,q,active,t,True))
        if settings['notify_plan']:
            # Match reference: notify during charge only for changed sale windows, at most every 15 min.
            during=q.get('adaptive_reason')=='during'
            if not during or (adapt.sale_fingerprint(old,t)!=adapt.sale_fingerprint(q,t) and t-ctx.get('last_plan_notice',0)>=900):
                ctx['last_plan_notice']=t;await live.persist()
                await live.notify_phone('Změna plánu',policy.plan_message(q,old,t,why))
    else:
        if due:
            try:
                await daily_plan.deferred(live,schedule,d['adaptive_status'])
            except daily_plan.STORAGE_ERRORS:
                d['adaptive_status']='Denní přepočet: důvod odkladu nelze uložit'
        await live.persist()
        if request_id and d.get('adaptive_runtime',{}).get('manual_request') is None:
            try:await live.hass.async_add_executor_job(live.co.journal.finish_manual_request,request_id,'cancelled',t,d.get('adaptive_runtime',{}).get('manual_result','Požadavek ukončen'))
            except Exception:await live.event('manual_recalculate_finalize_error',request_id=request_id)
        if ctx.get('manual_request') is not None and ctx.get('last_manual_attempt')==t:
            await live.event('live_recalculate_deferred',reason=why)
    # If audit/adoption rolled context back, do not publish a rejected transition.
    ctx=d.get('adaptive_runtime',{})
    await publish_power_notice(live,ctx,settings)
    review=ctx.get('soc_notice',{}).get('last_review')
    if review and review.get('at')!=d.get('last_soc_review_at'):
        review=dict(review,accepted=bool(q),decision=d.get('adaptive_status'))
        ctx['soc_notice']['last_review']=review
        d['last_soc_review_at']=review['at'];await live.persist()
        audited=await live.event('soc_boundary_review',review=review)
        if audited and review['needs_replan'] and not q and settings['notify_odchylka']:
            await live.notify_phone('Nutnost prověřit / přepočítat plán',review['reason']+'; '+str(d.get('adaptive_status') or 'automatický přepočet neproveden'))
    deviation=ctx.get('soc_notice',{}).get('last_deviation')
    if deviation and deviation.get('at')!=d.get('last_notified_soc'):
        d['last_notified_soc']=deviation['at'];await live.persist();await live.event('soc_deviation',deviation=deviation)

    returned=ctx.get('soc_notice',{}).get('return_at')
    if returned and returned!=d.get('last_notified_return'):
        d['last_notified_return']=returned;await live.persist();await live.event('soc_return',at=returned)
        if settings['notify_navrat']:await live.notify_phone('Návrat k plánu','SOC při dokončeném okně je opět v nastavené toleranci.')
