"""Opt-in LIVE plan maintenance. Existing physical timer and snapshot are immutable.
Reference 2.6.4 adaptive and extension policies are reused, with additional validation.
No device transport in this module.
"""
import copy, datetime as dt, time
from .engine import energy_adaptive as adapt, energy_plan_policy as policy, energy_preferences as pref, controller264 as ref
from .compare import inputs, n, digest, state, measured
from .monitoring import validity
from .mode_coordinator import inject


def propose(raw,t,opts,cfg,settings,old,ctx,model,active_action,phase):
    from .live import own_states,trusted_prices,valid_plan
    s=inject(own_states(raw,t,opts,settings),t,cfg)
    h=ref.hdo_info(s,t);prices=trusted_prices(s,t)
    _,_,_,_,errors=inputs(s,t)
    if errors or validity(s,t,h,prices) or adapt.hdo_block(s,h):return None,'Neplatné vstupy adaptivního plánu'
    if not old.get('windows'):return None,'Bez schváleného plánu'
    ctx.setdefault('ai_cache',{})['plan']=old
    is_charge=active_action and active_action.get('kind') in ('charge','charge_car') and 'battery_ai' in active_action.get('owners',[])
    ctx['phase']='charge' if is_charge and phase=='run' else 'idle' if not active_action else 'busy'
    ctx['charge_owner']='ai' if is_charge else None
    if is_charge:ctx['timer_window']=[t,active_action['end']]
    else:ctx.pop('timer_window',None)
    reason=adapt.observe(ctx,s,t,'tick',h)
    # Detect actual SOC deviation once at a completed, measured boundary.
    a=ctx.setdefault('adaptive',{});notice=ctx.setdefault('soc_notice',{});soc=measured(s,n.SOC,t)
    if not active_action and soc is not None:
        ended=[w for w in old['windows'] if 0<=t-w['end']<=90 and w.get('mode') in ('charge','sell') and w.get('end_soc') is not None and not w.get('manual')]
        if ended:
            w=max(ended,key=lambda q:q['end']);key=str(w['end'])+':'+w['mode']
            if key!=notice.get('deviation_seen'):
                notice['deviation_seen']=key;error=soc-w['end_soc']
                if abs(error)>=settings['odchylka_soc']:
                    notice['deviation_active']=True
                    notice['last_deviation']={'at':t,'error':error,'actual':soc,'planned':w['end_soc'],'mode':w['mode']}
                    if settings['odchylka_rezim'] in (pref.REPLAN,pref.MAJOR) and (w['mode']=='sell' or adapt.soc_replan_ready(ctx,{'mode':'charge','at':t},t)):
                        reason=reason or 'soc_deviation'
                elif notice.pop('deviation_active',False):notice['return_at']=t
    cache=ctx.get('cache',{'version':25,'plan':old});cache=dict(cache,plan=old)
    if not active_action and settings['auto_doplnit'] and t-ctx.get('last_extend_attempt',-1e20)>=300:
        ctx['last_extend_attempt']=t
        def extend(p):
            planning=dict(s,__compute_deadline__=time.monotonic()+8)
            return policy.extend_plan(p,planning,h,prices,model,t)
        try:cache,selection=policy.choose(cache,s,t,'native','tick',False,False,lambda:old,extend)
        except (ValueError,TypeError,KeyError,TimeoutError):selection='locked'
        ctx['cache']=cache
        if selection=='extended' and valid_plan(cache['plan'],t):return cache['plan'],'Doplněn další den'
    current=policy.active(old,t)
    if not active_action and settings['auto_doplnit'] and current.get('conditional') and t-ctx.get('last_conditional_attempt',-1e20)>=300:
        ctx['last_conditional_attempt']=t
        planning=dict(s,__compute_deadline__=time.monotonic()+8)
        q=policy.commercial_plan(planning,h,prices,model,t)
        if valid_plan(q,t) and q.get('horizon_end')==old.get('horizon_end') and not policy.active(q,t).get('conditional') and adapt.strict_carry(q,old,s,t):
            q['elapsed_plan']=adapt.past_windows(old,t)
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
    return q,a.get('status','Přepočteno')

async def update(live,raw,t):
    d=live.data;cfg=live.mode_config();settings=live.settings()
    if not cfg['enabled']['battery_ai'] or d['mode']!='LIVE':return
    old=d.get('plan',{});prior_context=copy.deepcopy(d.get('adaptive_runtime',{}));ctx=copy.deepcopy(prior_context)
    # Keep regular 5s device checks cheap. Track charge start/end each cycle;
    # expensive calculation only when policy determines a replan is due.
    enabled=settings['prepocet_behem'] or settings['prepocet_po'] or settings['auto_doplnit'] or settings['odchylka_rezim']!=pref.NOTIFY or settings['notify_odchylka'] or settings['notify_navrat']
    if not enabled:return
    if t-ctx.get('last_check',-1e20)<30:return
    ctx['last_check']=t
    try:
        model=await live.hass.async_add_executor_job(live.co.journal.model)
        q,why=await live.hass.async_add_executor_job(propose,raw,t,live.co.journal.options,cfg,settings,old,ctx,model[0],d.get('action') if d.get('snapshot') else None,d['phase'])
    except (ValueError,KeyError,TypeError,TimeoutError,OverflowError) as exc:
        q=None;why='Přepočet odmítnut: '+str(exc)
    ctx.pop('ai_cache',None)
    if isinstance(ctx.get('cache'),dict):ctx['cache'].pop('plan',None)
    d['adaptive_runtime']=ctx;d['adaptive_status']=why
    if q:
        # Revalidate measured decision inputs after the executor, including price changes.
        from .native_runtime import errors
        from .live import own_states,trusted_prices,valid_plan
        current=live.raw();now=time.time();opts=live.co.journal.options
        before=inject(own_states(raw,t,opts,settings),t,cfg);after=inject(own_states(current,now,opts,settings),now,cfg)
        b_after,h_after,_,_,input_errors=inputs(after,now)
        b_before=inputs(before,t)[0]
        old_soc=measured(before,n.SOC,t);new_soc=measured(after,n.SOC,now)
        if (errors(current,now,opts,cfg) or input_errors or validity(after,now,h_after,trusted_prices(after,now)) or b_before['bms_kw']!=b_after['bms_kw'] or not valid_plan(q,now) or trusted_prices(before,t)!=trusted_prices(after,now) or state(before,n.NT)!=state(after,n.NT) or old_soc is None or new_soc is None or abs(old_soc-new_soc)>1 or int(t//900)!=int(now//900)):
            q=None;d['adaptive_status']='Podmínky se změnily; zachován původní plán'
            # Keep the after-charge trigger retryable when adoption was rejected.
            prior=prior_context.get('adaptive',{})
            a=ctx.setdefault('adaptive',{})
            if 'pending_after' in prior:a['pending_after']=prior['pending_after']
            elif a.get('completed_at') and 'po nabíjení' in why:a['pending_after']=a['completed_at']
            if 'last_success' in prior:a['last_success']=prior['last_success']
            else:a.pop('last_success',None)
    if q:
        previous=d['plan_id'];d['plan']=q;d['plan_id']=digest([q,settings,cfg]);d['done']=[k for k in d.get('done',[]) if isinstance(k,str)]
        await live.persist();await live.event('adaptive_plan',previous_plan_id=previous,plan=q,reason=why)
        if settings['notify_plan']:
            # Match reference: notify during charge only for changed sale windows, at most every 15 min.
            during=q.get('adaptive_reason')=='during'
            if not during or (adapt.sale_fingerprint(old,t)!=adapt.sale_fingerprint(q,t) and t-ctx.get('last_plan_notice',0)>=900):
                ctx['last_plan_notice']=t;await live.persist()
                await live.notify_phone('Změna plánu',policy.plan_message(q,old,t,why))
    else:await live.persist()
    deviation=ctx.get('soc_notice',{}).get('last_deviation')
    if deviation and deviation.get('at')!=d.get('last_notified_soc'):
        d['last_notified_soc']=deviation['at'];await live.persist();await live.event('soc_deviation',deviation=deviation)
        if settings['notify_odchylka']:await live.notify_phone('Odchylka SOC',f"Plán {deviation['planned']} %, skutečnost {deviation['actual']} %, rozdíl {deviation['error']:+.1f} p. b.")

    returned=ctx.get('soc_notice',{}).get('return_at')
    if returned and returned!=d.get('last_notified_return'):
        d['last_notified_return']=returned;await live.persist();await live.event('soc_return',at=returned)
        if settings['notify_navrat']:await live.notify_phone('Návrat k plánu','SOC při dokončeném okně je opět v nastavené toleranci.')
