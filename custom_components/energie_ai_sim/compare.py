"""Read-only counterfactual planning. No device adapter."""
from .const import VERSION
import copy, datetime as dt, hashlib, json, time
from .engine import nt_baterie as n
from .engine import energy_charge as charge, energy_coordination as car, energy_plan_policy as policy, energy_timeline as timeline

P='sensor.deye_stridac_'
REF='sensor.nt_baterie_plan'
PRICE='sensor.current_sell_electricity_price_15min'
STOP='input_boolean.energie_centralni_stop'
POWER={'battery':n.BP,'grid':P+'external_power','pv':P+'pv_power','house':P+'load_ups_power','car':'sensor.myenergi_wallbox1_power_charging'}
LABEL={'charge':'Nabíjení','sell':'Prodej','hold':'Bez obchodu','idle':'Bez obchodu'}
def encode(obj):
    return json.dumps(obj,ensure_ascii=False,sort_keys=True,default=str,allow_nan=False,separators=(',',':')).encode()
def digest(obj):
    return hashlib.sha256(encode(obj)).hexdigest()
def state(s,k):
    return s.get(k,{}).get('state')
def age(s,k,t):
    return round(t-n.number(s.get(k,{}).get('reported'),0),1)
def measured(s,k,t):
    if not -1<=age(s,k,t)<=300:return None
    return n.number(state(s,k))
def normalize(s):
    for k in POWER.values():
        if k not in s:continue
        a=s[k].get('attributes',{})
        unit=a.get('unit_of_measurement')
        v=n.number(state(s,k))
        if unit not in ('W','kW') or v is None:s[k]['state']='unknown'
        elif unit=='kW':
            s[k]['state']=str(v*1000)
            a['unit_of_measurement']='W'
    return s
def inputs(s,t):
    b=charge.read(s,t)
    h=n.hdo_info(s,t)
    prices=n.price_data(s)
    spot=prices.get(dt.datetime.fromtimestamp(int(t//900)*900,n.TZ).isoformat())
    errors=[]
    if state(s,STOP)!='off':errors.append('CENTRÁLNÍ STOP aktivní nebo neznámý')
    if not b['fresh'] or s.get(n.SOC,{}).get('attributes',{}).get('unit_of_measurement')!='%':errors.append('Chybí platné aktuální SOC v %')
    if b['bms_kw'] is None:errors.append('Chybí limit BMS nebo napětí')
    if not h['valid'] or h['conflict'] or state(s,n.NT) not in ('on','off'):errors.append('Neplatný nebo rozporný HDO')
    if spot is None:errors.append('Chybí aktuální čtvrthodinová cena v Kč/MWh')
    for key in ('kapacita','nabijeni_kw','prodej_kw','min_soc','nakup_cena','ucinnost_cyklu'):
        k='input_number.nt_baterie_'+key
        if n.number(state(s,k)) is None:errors.append('Chybí '+k)
    if state(s,policy.ECON) in (None,'unknown','unavailable'):errors.append('Chybí ekonomická strategie 2.x')
    if state(s,policy.ECON) not in policy.MODES:errors.append('Neplatný ekonomický režim')
    if not 0<n.number(state(s,'input_number.nt_baterie_ucinnost_cyklu'),0)<=100:errors.append('Neplatná účinnost cyklu')
    if n.number(state(s,'input_number.nt_baterie_kapacita'),0)<=0:errors.append('Neplatná kapacita baterie')
    return b,h,prices,spot,errors
def calculate(s,t,model,h,prices,trace=None,*,deadline=None,cancel=None,allow_sale=True,variant_bias=0.,variant_scope=None,variant_blocked_trade=None):
    limit=time.monotonic()+35
    data=dict(s,__diagnostic__=True,__trace__=trace if trace is not None else [],__compute_deadline__=min(limit,deadline) if deadline is not None else limit)
    if cancel is not None:data['__compute_cancel__']=cancel
    if variant_bias:data['__variant_trade_penalty__']=variant_bias
    if variant_scope is not None:data['__variant_scope__']=variant_scope
    if variant_blocked_trade:data['__variant_blocked_trade__']=tuple(tuple(v) for v in variant_blocked_trade)
    from .export_guard import cap_kw
    key='input_number.nt_baterie_prodej_kw'
    if key in data:data[key]=dict(data[key],state=str(cap_kw(state(data,key))))
    data['binary_sensor.energie_auto_rezerva']={'state':'on' if car.planning_priority({},s,t) else 'off'}
    if variant_scope is not None and 'own_blocks' in variant_scope:
        from .own_plan import evaluate
        result=evaluate(data,h,prices,model,t,variant_scope)
    else:
        result=policy.commercial_plan(data,h,prices,copy.deepcopy(model),t) if allow_sale else policy.commercial_plan(data,h,prices,copy.deepcopy(model),t,allow_sale=False)
    # Detailed solver evidence is returned through trace, not embedded in
    # every executable plan, checkpoint and measurement sample.
    from .planning_history import calendar_days
    result['calendar_days']=calendar_days(t,prices,h)
    return result
def actual(bp,grid):
    if bp is None:return 'Bez měření'
    if bp < -0.1:return 'Baterie se nabíjí'
    if bp > 0.1:return 'Vybíjení při přetoku' if grid is not None and grid < -0.1 else 'Baterie se vybíjí'
    return 'Malý výkon'
def action(plan,t):
    w=policy.active(plan,t)
    mode=w.get('mode')
    if not mode:return None,None
    return LABEL.get(mode,mode),n.number(w.get('power'))
def reference(s,t):
    x=s.get(REF,{})
    a=x.get('attributes',{})
    if x.get('state') in (None,'unknown','unavailable') or a.get('nahled') in (True,'true','on'):return {}
    p=a.get('ai')
    if not isinstance(p,dict) or not isinstance(p.get('windows'),list):return {}
    if any(not isinstance(w,dict) or not all(isinstance(w.get(k),(float,int)) for k in ('start','end')) for w in p['windows']):return {}
    return p
def row(s,t,b,h,spot,p,ref,why,source):
    watts={k:measured(s,e,t) for k,e in POWER.items()}
    kw={k:round(v/1000,4) if v is not None else None for k,v in watts.items()}
    sim,sp=action(p,t)
    old,op=action(ref,t)
    same=None if None in (sim,old,sp,op) else sim==old and abs(sp-op)<0.01
    return dict(ts=t,local=dt.datetime.fromtimestamp(t,n.TZ).isoformat(),version=VERSION,
        status=why or 'SIMULACE',model=source,soc=measured(s,n.SOC,t),bms=b['bms_kw'],temperature=b['temperature_c'],
        tariff={'on':'NT','off':'VT'}.get(state(s,n.NT)),price=None if spot is None else spot/1000,
        sim=sim,sim_kw=sp,legacy=old,legacy_kw=op,match=same,actual=actual(kw['battery'],kw['grid']),
        legacy_enabled=state(s,n.ENABLE),stop=state(s,STOP),owner=state(s,'sensor.energie_vlastnik_deye'),
        auto=state(s,'sensor.energie_stav_auto'),home=state(s,'sensor.energie_stav_domacnost_nt'),
        controller=state(s,'sensor.energie_stav_baterie'),manual_sale=state(s,'sensor.energie_stav_prodej_manual'),
        manual_charge=state(s,'sensor.energie_stav_nabiti_manual'),car_priority=car.planning_priority({},s,t),
        soc_age=age(s,n.SOC,t),legacy_age=age(s,REF,t) if REF in s else None,
        measured_ages={k:age(s,e,t) if e in s else None for k,e in POWER.items()},
        sim_created=p.get('created'),legacy_created=ref.get('created'),**kw)
