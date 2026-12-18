"""Read-only dashboard evidence; no controller or planning mutations."""
from .engine import energy_charge, weekly_charge
from .planning_history import own_timeline
from .engine.site_stats import num
from .fields import MAPPED
from .engine import site_stats as site

def bms(states,t,observation):
    """Use only the actual normalized SOC report and BMS attributes."""
    if observation.get('states',{}).get('soc',{}).get('value') is None:return {}
    soc=states.get(MAPPED['soc'],{})
    if not site.fresh(t,soc.get('reported'),180):return {}
    r=energy_charge.read(states,t);a=soc.get('attributes',{})
    i=num(a.get('BMS Discharging Current'));m=num(a.get('BMS Max Discharging Current'));v=r['voltage_v']
    discharge=min(i,m)*v/1000 if i is not None and m is not None and 0<=i<=2000 and 0<=m<=2000 and v is not None and 30<=v<=70 else None
    return dict(charge_kw=r['bms_kw'],discharge_kw=discharge,charge_a=r['bms_current_a'],
                discharge_a=i,voltage_v=v if v is not None and 30<=v<=70 else None,
                temperature_c=r['temperature_c'],reported=soc.get('reported'))

def active_view(mode,sources,cfg,hdo,t,active,paired=False,weekly=None,observation=None):
    """Only controller-approved plans, never fall back to a solver candidate.
    The separate existing history and candidate API remain unchanged."""
    enabled=cfg.get('enabled',{});entry=sources.get(mode,{}) if mode in ('SIM','LIVE') else {}
    p=entry.get('plan') if entry.get('available') and entry.get('id') and enabled.get('battery_ai') else None
    selected=dict(available=bool(p),mode=mode,id=entry.get('id') if p else None,plan=p or {})
    context=dict(active,approved=bool(p))
    timeline=[] if mode=='STOP' else own_timeline(cfg,hdo,p or {},t,context)
    if paired:timeline=[r for r in timeline if r.get('mode')=='battery_ai']
    roles=(observation or {}).get('roles',{})
    if not roles.get('car'):timeline=[r for r in timeline if not r.get('mode','').startswith('auto_')]
    # SIM rows must not claim physical authorization. Non-battery rows
    # describe permissions and conditional intentions, never measured activity.
    if mode=='SIM':
        for row in timeline:
            if row['status']=='schválený plán':row['status']='SIM – hypotetický plán'
    w=weekly or {};target=num(w.get('target'));high=dict(w)
    high['planned_window']=None
    if p and target is not None:
        for x in p.get('windows',[]):
            if (x.get('mode')=='charge' and x.get('end',0)>t
                and not x.get('manual') and not x.get('conditional')
                and num(x.get('end_soc')) is not None and num(x['end_soc'])>=target):
                high['planned_window']=dict(start=x['start'],end=x['end'],target=target,mode=mode,weekly=bool(x.get('weekly_charge')),projected_soc=x['end_soc'])
                break
    return dict(active_plan=selected,timeline=timeline,high_soc=high)


def archived_plan(history):
    """Only controller revisions, never the independent solver candidate."""
    choices=[]
    for mode in ('LIVE','SIM'):
        revision=history.get('sources',{}).get(mode,{}).get('latest') or {}
        if revision.get('id') and revision.get('windows'):
            choices.append(dict(mode=mode,id=revision['id'],plan=revision))
    return max(choices,key=lambda x:x['plan'].get('adopted_at',0),default=None)


async def saved_view(live):
    """Read-only confirmation for /control, independent of measurement age."""
    from . import daily_plan
    from .live import valid_plan
    mode=live.data['mode']
    sim=live.co.journal.simulation_context or {}
    if mode in ('STOP','SIM') and not sim.get('plan_id'):
        sim=getattr(live,'_daily_records',{}).get('sim')
        if sim is None:
            try:
                sim=await live.hass.async_add_executor_job(daily_plan.read,live.folder/'daily_sim.json',
                                                           getattr(live.co.journal,'storage',None),'sim')
            except daily_plan.STORAGE_ERRORS:
                sim={}
    if live.gate.locked() or live.data['mode']!=mode:return {'updating':True}
    choices=[]
    for source,data in (('LIVE',live.data),('SIM',sim)):
        if mode not in ('STOP',source):continue
        plan=data.get('plan') or {}
        if data.get('plan_id') and valid_plan(plan,0):
            choices.append(dict(mode=source,id=data['plan_id'],plan=plan))
    return max(choices,key=lambda x:x['plan'].get('created') or 0,default=None)
