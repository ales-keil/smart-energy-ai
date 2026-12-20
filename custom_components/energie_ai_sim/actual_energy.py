"""Measured energy statistics; never used to make or authorize a device command.

Extend the existing site_ledger in place. All energy is estimated by integration
of distinct physical power reports, not a reconstruction from a plan. The
import purpose and tariff are independent partitions of the SAME grid import.
"""
import datetime as dt
import math
from .engine import site_stats as site
from .fields import MAPPED
from .compare import POWER,digest

VERSION=1
PURPOSES=('automation','reserve','other','unknown')
FLOW_KEYS={'battery':('battery_charge_dc_kwh','battery_discharge_dc_kwh'),
           'pv':('pv_kwh',None),'house':('house_kwh',None),'car':('car_kwh',None),
           'heater':('heater_kwh',None),'pump_power':('pump_kwh',None)}
OPTIONAL=('car','heater','pump_power')
# Deye battery power is DC. PV is as reported by its configured meter;
# UPS/house is the configured AC measurement boundary, NOT an additional
# total including EV/TUV. Optional loads may already be included in it.

def number(v):
    if isinstance(v,bool):return None
    return site.num(v)

def reading(states,key,t,entity,signed=False):
    x=states.get(key,{})
    unit=x.get('attributes',{}).get('unit_of_measurement')
    v=number(x.get('state'));report=number(x.get('reported'))
    if unit=='kW' and v is not None:v*=1000
    if unit not in ('W','kW') or v is None or abs(v)>100000 or (not signed and v<0) or not site.fresh(t,report,180):
        v=None
    return dict(w=v,reported=report,scope=entity,configured=bool(entity))

def scalar(states,key,t,entity,kind):
    x=states.get(key,{})
    v=x.get('state');report=number(x.get('reported'))
    if not site.fresh(t,report,180):v=None
    elif kind=='switch':v=v if v in ('on','off') else None
    elif kind=='temperature':
        v=number(v) if x.get('attributes',{}).get('unit_of_measurement') in ('°C','C') else None
        if v is not None and not -40<=v<=125:v=None
    elif kind=='text':v=v if isinstance(v,str) and v not in ('','unknown','unavailable') else None
    elif kind=='soc':
        v=number(v) if x.get('attributes',{}).get('unit_of_measurement')=='%' else None
        if v is not None and not 0<=v<=100:v=None
    else:v=None
    return dict(value=v,reported=report,configured=bool(entity))

def observation(states,t,options,live,approved,runtime_mode):
    """Normalized actual meters only. Store a compact per-sample evidence
    record independently of diagnostic verbosity for later history queries."""
    from .tuv_config import active as tuv_active
    ent=options.get('entities',{})
    wallbox=bool(options.get('wallbox'))
    summer=bool(options.get('summer'))
    tuv=tuv_active(options)
    roles={k:bool(ent.get(k)) for k in ('battery','grid','pv','house')}
    roles.update(car=wallbox,heater=summer,pump_power=tuv)
    meters={}
    for role in (*FLOW_KEYS,'grid'):
        key=POWER.get(role,MAPPED.get(role))
        source=ent.get(role)
        enabled=roles[role]
        scope=digest([source,options.get('invert_'+role,False)]) if source and enabled else None
        meters[role]=reading(states if scope else {},key,t,scope,role in ('battery','grid'))
        # Same physical entity mapped twice remains detectable even when one sign is inverted.
        meters[role]['identity']=digest(source) if scope else None
    status={}
    for role,enabled,kind in (('water',summer,'temperature'),('water2',tuv,'temperature'),
                              ('heater_switch',summer,'switch'),('pump_switch',tuv,'switch'),
                              ('carsoc',bool(options.get('vehicle')),'soc'),('soc',True,'soc'),
                              ('plug',wallbox,'text'),('wallstatus',wallbox,'text')):
        source=ent.get(role) if enabled else None
        status[role]=scalar(states if source else {},MAPPED[role],t,source,kind)
        if role=='soc':status[role]['identity']=digest(source) if source else None
    if options.get('vehicle'):
        for role in ('caractive','carstatus','carpower','carrange','carend','carprogram'):
            if not ent.get(role):continue
            x=states.get(MAPPED[role],{})
            v=x.get('state');unit=x.get('attributes',{}).get('unit_of_measurement')
            if v in ('unknown','unavailable',''):v=None
            if role in ('carpower','carrange'):
                v=number(v)
                if v is not None and (v<0 or unit not in (('km','mi') if role=='carrange' else ('W','kW'))):v=None
            status[role]=dict(value=v,reported=x.get('reported'),unit=unit,configured=True)
    # Sole battery AI ownership and a confirmed run phase; no inferred
    # attribution from an unexecuted candidate, manual charge, PV or ambiguous owners.
    # The normal LIVE run intentionally holds a recovery snapshot throughout
    # the transaction. recovery_pending alone is therefore NOT a restore phase;
    # only a confirmed run phase without an error may provide purpose context.
    purpose=None
    if (runtime_mode=='LIVE' and live.get('mode')=='LIVE' and live.get('phase')=='run'
        and live.get('action')=='charge' and live.get('run_id') and live.get('owners')==['battery_ai']
        and not live.get('error')
        and approved and approved.get('id')==live.get('plan_id')):
        windows=(approved.get('plan') or {}).get('windows',[])
        active=[w for w in windows if w.get('mode')=='charge' and w['start']<=t<w['end'] and not w.get('manual') and not w.get('conditional')]
        if len(active)==1:
            w=active[0];category=None
            if w.get('reserve_charge') is True:category='reserve'
            elif w.get('reserve_charge') is False and not (w.get('weekly_target') or w.get('weekly_policy')) and any(x.get('mode')=='sell' and x['start']>=w['end'] and not x.get('manual') and not x.get('conditional') for x in windows):
                category='automation'
            if category:purpose=dict(category=category,run_id=live['run_id'],plan_id=approved['id'],start=w['start'],end=w['end'])
    return dict(version=VERSION,ts=t,meters=meters,roles=roles,states=status,purpose=purpose,
                mode=runtime_mode,tariff_source='manual_schedule' if options.get('hdo_source')=='manual' else 'derived_schedule' if states.get('__hdo_inferred__') else 'measured_or_validated_schedule',
                topology='UPS includes possible EV/TUV; do not sum overlapping meters')

def meter_scope(obs):
    """Stable identity of both measurement boundary and SOC source.
    None is not a valid new mapping. Old snapshots without identity metadata
    remain readable, but cannot carry a cost lot across a mapping transition."""
    meters=obs.get('meters',{})
    keys=('grid','house','battery','pv')
    values=[(meters.get(k) or {}).get('scope') for k in keys]
    ids=[(meters.get(k) or {}).get('identity') for k in keys]
    if not all(values) or len(set(values))!=4:return None
    if any(ids) and (not all(ids) or len(set(ids))!=4):return None
    return values+[(obs.get('states',{}).get('soc') or {}).get('identity')]

def compatible(old,new,a,b):
    if not old or not new or not old.get('scope') or old['scope']!=new.get('scope'):return False
    if old.get('w') is None or new.get('w') is None:return False
    x,y=old.get('reported'),new.get('reported')
    return (x is not None and y is not None and 0<y-x<=site.MAX_GAP
            and 0<b-a<=site.MAX_GAP and site.fresh(a,x,180) and site.fresh(b,y,180))

def split_time(a,b):
    for day,seconds in site.day_parts(a,b):
        yield day,a,a+seconds
        a+=seconds

def update_flows(ledger,obs):
    """Independent per-channel integration so one missing meter does not
    invalidate every other physical measurement. Keep all daily history."""
    t=obs['ts'];samples=ledger.setdefault('flow_samples',{});days=ledger.setdefault('days',{})
    observed_roles=ledger.setdefault('energy_roles',{})
    for k,enabled in obs['roles'].items():
        if enabled:observed_roles[k]=True
    for role,(positive,negative) in FLOW_KEYS.items():
        new=obs['meters'][role];old=samples.get(role)
        if old and t<=old['t']:continue
        if not new['configured']:
            if old:samples.pop(role,None)
            continue
        if old and old['meter'].get('scope')==new.get('scope') and old['meter'].get('w') is not None and new.get('w') is not None and new.get('reported')==old['meter'].get('reported') and t-old['t']<=site.MAX_GAP:
            continue
        samples[role]=dict(t=t,meter=new)
        if not old or not compatible(old['meter'],new,old['t'],t):continue
        a=old['t'];left=old['meter']['w'];right=new['w']
        def power(at):return left+(right-left)*(at-a)/(t-a)
        for day,start,end in split_time(a,t):
            p,n=site.integrate_signed(power(start),power(end),end-start)
            row=days.setdefault(day,site.blank());flow=row.setdefault('flows',{})
            # battery positive=discharge, negative=charge
            vals={positive:n,negative:p} if role=='battery' else {positive:p}
            for key,energy in vals.items():
                entry=flow.setdefault(key,dict(kwh=0.,seconds=0.))
                entry['kwh']+=energy;entry['seconds']+=end-start

def tariff_source(raw,confirmed,options):
    """Differentiate physical tariff evidence from an inferred schedule."""
    if confirmed.get('tariff') not in ('on','off'):return 'unknown'
    from .engine import nt_baterie as n
    measured=raw.get(n.NT,{})
    if options.get('entities',{}).get('nt') and measured.get('state')==confirmed['tariff'] and site.fresh(confirmed['t'],measured.get('reported'),180):return 'measured'
    return 'manual_schedule' if options.get('hdo_source')=='manual' else 'schedule'

def purpose_blank(previous_import=0.):
    return dict(automation=0.,reserve=0.,other=0.,unknown=previous_import)

def purpose_cost_blank(row):
    # Legacy totals are retained, but do not attribute any historic money
    # to a purpose merely because a modern controller uses that purpose.
    return dict(legacy=row.get('cost',0.),**{k:dict(cost=0.,priced_kwh=0.) for k in PURPOSES})

def tariff_source_blank(previous_import=0.):
    return dict(measured=0.,schedule=0.,manual_schedule=0.,unknown=0.,legacy=previous_import)

def tariff_segment_source(old,new,tariff):
    if tariff not in ('on','off'):return 'unknown'
    a=(old.get('evidence') or {}).get('tariff_source')
    b=(new.get('evidence') or {}).get('tariff_source')
    if a=='measured' and b=='measured':
        if old.get('tariff')==new.get('tariff')==tariff:return 'measured'
        changed=new.get('tariff_changed')
        if old.get('tariff')!=new.get('tariff') and changed is not None and old['t']<=changed<=new['t']:return 'measured'
    if 'manual_schedule' in (a,b):return 'manual_schedule'
    if a in ('measured','schedule') or b in ('measured','schedule'):return 'schedule'
    return 'legacy'

def tariff_blank(previous_cost=0.):
    # Old money remains known in aggregate but unallocated to a tariff.
    return dict(nt=0.,vt=0.,unknown=0.,legacy=previous_cost,priced_nt_kwh=0.,priced_vt_kwh=0.)

def allocations(old,new,start,end,imp):
    """Conservative AC import partition, tied to the exact grid interval.
    Require coherent physical reports at both ends and no PV generation.
    Never add EV or TUV to UPS; residual is only counted with clear evidence."""
    result=purpose_blank(imp)
    if imp<=0:return result
    a,b=old['t'],new['t'];left=old.get('evidence') or {};right=new.get('evidence') or {}
    lm=left.get('meters',{});rm=right.get('meters',{})
    keys=('grid','battery','house','pv')
    if not all(compatible(lm.get(k),rm.get(k),a,b) for k in keys):return result
    for m in (lm,rm):
        reports=[m[k]['reported'] for k in keys]
        if max(reports)-min(reports)>30:return result
        if m['pv']['w']>1 or m['grid']['w']<0:return result
    def val(k,ts):return lm[k]['w']+(rm[k]['w']-lm[k]['w'])*(ts-a)/(b-a)
    # All metered import serves the configured UPS only in this strict case.
    if all(abs(m['battery']['w'])<=1 and m['grid']['w']<=m['house']['w'] for m in (lm,rm)):
        result.update(other=imp,unknown=0.);return result
    p=left.get('purpose')
    if not p or p!=right.get('purpose') or p.get('category') not in ('automation','reserve') or not p['start']<=a<b<=p['end']:return result
    for m in (lm,rm):
        ac=m['grid']['w']-m['house']['w'];dc=-m['battery']['w']
        if ac<=0 or dc<=100 or not .65<=dc/ac<=1.05:return result
    battery_ac=((val('grid',start)-val('house',start))+(val('grid',end)-val('house',end)))*(end-start)/7200000
    attributed=min(imp,max(0.,battery_ac))
    result[p['category']]=attributed
    result['other']=imp-attributed
    result['unknown']=0.
    return result

def account_segment(row,old,new,start,end,imp,tariff,rate):
    # Called before incrementing grid totals. Legacy import and cost are
    # carried as unknown/legacy, never reclassified from today's settings.
    purpose=row.setdefault('import_purpose',purpose_blank(row['import_kwh']))
    costs=row.setdefault('tariff_costs',tariff_blank(row['cost']))
    pc=row.setdefault('purpose_costs',purpose_cost_blank(row))
    sources=row.setdefault('tariff_sources',tariff_source_blank(row['import_kwh']))
    sources[tariff_segment_source(old,new,tariff)]+=imp
    for k,v in allocations(old,new,start,end,imp).items():
        purpose[k]+=v
        if rate is not None:pc[k]['cost']+=v*rate;pc[k]['priced_kwh']+=v
    if rate is not None:
        key='nt' if tariff=='on' else 'vt' if tariff=='off' else 'unknown'
        costs[key]+=imp*rate
        if key in ('nt','vt'):costs['priced_'+key+'_kwh']+=imp

def period(rows,span):
    from .financial_view import actual_site
    rows=list(rows)
    q=actual_site(rows,span)
    flows={}
    for role,keys in FLOW_KEYS.items():
        for key in filter(None,keys):
            values=[r.get('flows',{}).get(key,{}) for r in rows]
            seconds=sum(v.get('seconds',0) for v in values)
            flows[key]=dict(kwh=round(sum(v.get('kwh',0) for v in values),4) if seconds else None,
                            seconds=seconds,coverage=round(min(100,100*seconds/span),2) if span>0 and seconds else None,
                            complete=bool(seconds and span>0 and seconds>=span-1))
    purposes={k:sum(r.get('import_purpose',purpose_blank(r.get('import_kwh',0)))[k] for r in rows) for k in PURPOSES}
    q['purpose']={k:round(v,4) if q['available'] else None for k,v in purposes.items()}
    tc={k:sum(r.get('tariff_costs',tariff_blank(r.get('cost',0))).get(k,0) for r in rows) for k in tariff_blank()}
    q['tariff_cost']={}
    for k in ('nt','vt'):
        energy=sum(site.upgrade_row(dict(r))['import_'+k+'_kwh'] for r in rows)
        priced=tc['priced_'+k+'_kwh']
        q['tariff_cost'][k]=dict(known=round(tc[k],2) if q['available'] and (priced>0 or energy<=1e-8) else None,
                                  complete=bool(q['available'] and abs(energy-priced)<=1e-8),
                                  unpriced_kwh=round(max(0,energy-priced),4) if q['available'] else None)
    q['tariff_cost']['legacy_unallocated']=round(tc['legacy']+tc['unknown'],2) if q['available'] else None
    pc=[r.get('purpose_costs',purpose_cost_blank(r)) for r in rows]
    q['purpose_cost']={}
    for k in PURPOSES:
        priced=sum(v[k]['priced_kwh'] for v in pc)
        q['purpose_cost'][k]=dict(known=round(sum(v[k]['cost'] for v in pc),2) if q['available'] and (priced>0 or purposes[k]<=1e-8) else None,
                                  complete=bool(q['available'] and abs(purposes[k]-priced)<=1e-8),
                                  unpriced_or_unallocated_kwh=round(max(0,purposes[k]-priced),4) if q['available'] else None)
    q['purpose_cost']['legacy_unallocated']=round(sum(v['legacy'] for v in pc),2) if q['available'] else None
    q['tariff_sources']={k:round(sum(r.get('tariff_sources',tariff_source_blank(r.get('import_kwh',0))).get(k,0) for r in rows),4) if q['available'] else None for k in tariff_source_blank()}
    q['flows']=flows
    from .household_stats import period as household_period
    q['household']=household_period(rows,span)
    return q

def statistics(ledger,trade,t,obs=None):
    today=site.local_day(t);key=today.isoformat();days=ledger.get('days',{})
    closed={k:v for k,v in days.items() if k<key}
    first=dt.date.fromisoformat(min(closed)) if closed else today
    periods=[]
    specs=[('dnes','Dnes – průběžně',[(days[key])] if key in days else [],max(0,t-site.midnight(today)),site.midnight(today),t),
           *[(str(n),'Včera' if n==1 else str(n)+' dní', [v for k,v in closed.items() if k>=(today-dt.timedelta(days=n)).isoformat()],site.midnight(today)-site.midnight(today-dt.timedelta(days=n)),site.midnight(today-dt.timedelta(days=n)),site.midnight(today)) for n in (1,7,30,60)],
           ('celkem','Celkem bez dneška',list(closed.values()),site.midnight(today)-site.midnight(first),site.midnight(first),site.midnight(today))]
    for ident,label,rows,span,start,end in specs:
        value=period(rows,span)
        tag={'dnes':'dnes','1':'1den','7':'7dni','30':'30dni','60':'60dni','celkem':'celkem'}.get(ident)
        value['trade']={k[len(tag)+1:]:v for k,v in trade.items() if k.startswith(tag+'_')} if tag else {}
        periods.append(dict(id=ident,label=label,start=start,end=end,span_seconds=span,**value))
    roles=dict(ledger.get('energy_roles',{}))
    for k,v in (obs or {}).get('roles',{}).items():
        if v:roles[k]=True
    return dict(version=VERSION,as_of=t,periods=periods,roles=roles,measurement_basis='integrated_distinct_power_reports',
                house_boundary='UPS – může obsahovat EV/TUV, jejich kWh se nepřičítají',
                inventory={k:trade.get(k) for k in ('inventory_dc_kwh','inventory_known_cost','inventory_unknown_dc_kwh')})
