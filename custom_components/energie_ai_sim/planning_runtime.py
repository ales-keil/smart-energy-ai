"""Common initial plan construction for hypothetical and physical sessions.

The pure calculation takes a real snapshot, a fixed timestamp, validated
configuration and the learned model. No actuator, session or storage mutation.
Physical approval is deliberately outside this module.
"""
import copy
import datetime as dt
from .compare import inputs,calculate,digest,state,n
from .monitoring import validity

def candidate(raw,t,opts,cfg,settings,model):
    from .live import own_states,trusted_prices
    from .mode_coordinator import inject
    s=own_states(copy.deepcopy(raw),t,opts,settings)
    if not opts.get('paired',True):
        s=inject(s,t,cfg)
    b,h,_,_,errors=inputs(s,t)
    prices=trusted_prices(s,t)
    errors+=validity(s,t,h,prices)
    if dt.datetime.fromtimestamp(int(t//900)*900,n.TZ).isoformat() not in prices:
        errors.append('Chybí aktuální ověřená čtvrthodinová cena')
    if errors:raise ValueError(' · '.join(dict.fromkeys(errors)))
    plan=calculate(s,t,model,h,prices)
    from .planning_history import calendar_days
    plan['calendar_days']=calendar_days(t,prices)
    return plan,b['soc']

def initial_plan(raw,t,opts,cfg,settings,model):
    from .live import valid_plan
    from .native_runtime import errors
    standalone=not opts.get('paired',True)
    if standalone:
        blockers=errors(raw,t,opts,cfg,True)
        if blockers:raise ValueError('; '.join(blockers))
    if standalone and not cfg['enabled']['battery_ai']:
        plan={'windows':[],'reason':'Schválené samostatné režimy bez baterie AI','created':t}
        soc=n.number(state(raw,n.SOC))
    else:
        plan,soc=candidate(raw,t,opts,cfg,settings,model)
        if not plan.get('windows') or not valid_plan(plan,t):
            raise ValueError(plan.get('reason','Prázdný nebo neplatný plán'))
    return {'id':digest([plan,settings,cfg]),'created':t,'soc':soc,
            'plan':plan,'settings':copy.deepcopy(settings),
            'mode_config':copy.deepcopy(cfg),'native':standalone}
