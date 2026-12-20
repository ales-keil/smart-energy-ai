"""Common initial plan construction for production and read-only previews.

The pure calculation takes a real snapshot, a fixed timestamp, validated
configuration and the learned model. No actuator, session or storage mutation.
Physical approval is deliberately outside this module.
"""
import copy
import datetime as dt
from .compare import inputs,calculate,digest,state,n
from .monitoring import validity

def candidate(raw,t,opts,cfg,settings,model,trace=None,*,deadline=None,cancel=None,sale_preference=None,charge_strategy=None,allow_sale=True,variant_bias=0.,variant_days=None,variant_reference=None,own_blocks=None,variant_blocked_trade=None):
    from .live import own_states,trusted_prices
    from .mode_coordinator import inject
    s=own_states(copy.deepcopy(raw),t,opts,settings,cfg)
    if not opts.get('paired',True):
        s=inject(s,t,cfg)
    b,h,_,_,errors=inputs(s,t)
    prices=trusted_prices(s,t)
    errors+=validity(s,t,h,prices)
    if dt.datetime.fromtimestamp(int(t//900)*900,n.TZ).isoformat() not in prices:
        errors.append('Chybí aktuální ověřená čtvrthodinová cena')
    if errors:raise ValueError(' · '.join(dict.fromkeys(errors)))
    if sale_preference is not None:
        from .engine import energy_preferences as pref
        if sale_preference not in (pref.LEGACY,pref.CONT,pref.PEAK,pref.MIX,pref.AI):raise ValueError('Neplatná vyhledávací preference')
        s[pref.SALE]={'state':sale_preference}
    if charge_strategy is not None:
        from .engine import energy_preferences as pref
        if charge_strategy not in (pref.LEGACY,pref.MAX_NT,pref.NEEDED,pref.SMART,pref.MAX_SALE):raise ValueError('Neplatná vyhledávací strategie nabíjení')
        s[pref.CHARGE]={'state':charge_strategy}
    ctx=None
    if variant_days is not None:
        from .variant_scope import context,merge
        ctx=context(t,variant_days,variant_reference or {})
        if own_blocks is not None:
            from .own_plan import blocks_checked
            ctx['own_blocks']=blocks_checked(own_blocks,t,variant_days)
    if deadline is None and cancel is None and allow_sale and not variant_bias and ctx is None and not variant_blocked_trade:
        plan=calculate(s,t,model,h,prices,trace)
    else:
        plan=calculate(s,t,model,h,prices,trace,deadline=deadline,cancel=cancel,allow_sale=allow_sale,variant_bias=variant_bias,variant_scope=ctx,variant_blocked_trade=variant_blocked_trade)
    if ctx is not None:plan=merge(plan,ctx,variant_reference or {},s,prices)
    return plan,b['soc']

def initial_plan(raw,t,opts,cfg,settings,model,trace=None):
    from .live import valid_plan
    from .native_runtime import errors
    blockers=errors(raw,t,opts,cfg,True)
    if blockers:raise ValueError('; '.join(blockers))
    if not cfg['enabled']['battery_ai']:
        plan={'windows':[],'reason':'Schválené samostatné režimy bez baterie AI','created':t}
        soc=n.number(state(raw,n.SOC))
    else:
        try:
            plan,soc=candidate(raw,t,opts,cfg,settings,model,trace)
            if not plan.get('windows') or not valid_plan(plan,t):raise ValueError(plan.get('reason','Prázdný nebo neplatný plán'))
        except ValueError as exc:
            plan={'windows':[],'reason':'AI čeká na platné vstupy: '+str(exc),'created':t,'awaiting_inputs':True}
            soc=n.number(state(raw,n.SOC))
    return {'id':digest([plan,settings,cfg]),'created':t,'soc':soc,
            'plan':plan,'settings':copy.deepcopy(settings),
            'mode_config':copy.deepcopy(cfg),'native':True}
