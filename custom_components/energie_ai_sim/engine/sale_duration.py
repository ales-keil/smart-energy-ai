"""Read-only candidate comparison; never an executable schedule."""
import copy
import math
from .learning_quality import physical,number,coherent

def finite(v):
    return type(v) in (int,float) and math.isfinite(v)

def power_evidence(s,now):
    soc=physical(s,'sensor.deye_stridac_battery',now,('%',),0,100)
    house=physical(s,'sensor.deye_stridac_load_ups_power',now,('W',),0,100000)
    meter=s.get('sensor.deye_stridac_battery',{}).get('attributes',{})
    amps=number(meter.get('BMS Discharging Current'));maximum=number(meter.get('BMS Max Discharging Current'));volts=number(meter.get('BMS Voltage'))
    reg=s.get('number.deye_stridac_export_surplus_power',{});attrs=reg.get('attributes',{})
    stamp=number(reg.get('reported'));step=number(attrs.get('step'));lo=number(attrs.get('min'));hi=number(attrs.get('max'))
    if not coherent(soc,house) or any(v is None for v in (amps,maximum,volts,stamp,step,lo,hi)) or not 0<=now-stamp<=300 or not 30<=volts<=70 or not 0<=min(amps,maximum)<=2000 or not 0<=lo<=hi or step<=0 or reg.get('hypothetical_register'):
        return None
    return dict(bms_dc_kw=min(amps,maximum)*volts/1000,house_kw=house[0]/1000,register_step_w=step,register_min_w=lo,register_max_w=hi,as_of=now,
                basis='current BMS and house measurement, forecast load; not future guaranteed capability')

def projected_power(e,house,requested):
    ceiling=max(0,min(4600,requested*1000,e['register_max_w'],1000*(e['bms_dc_kw']-max(e['house_kw'],house))))
    step=e['register_step_w'];lo=e['register_min_w']
    if ceiling<lo:return 0.
    watts=lo+math.floor((ceiling-lo)/step)*step
    return watts/1000 if watts>=100 else 0.

def pair_price(a,b):
    x,y=a['sale_kw'],b['sale_kw']
    if x<.1 or y<.1:return None
    if x==y:return (a['price']+b['price'])/2
    return (x*a['price']+y*b['price'])/(x+y)

def comparison_row(plan):
    e=plan.get('economics',{});projection=plan.get('economic_projection',{})
    sales=[w for w in plan.get('windows',[]) if w.get('mode')=='sell' and not w.get('manual')]
    return dict(horizon_end=plan.get('horizon_end'),objective_score=plan.get('objective_score'),
                cashflow_kc=e.get('net'),reserve_cost_kc=e.get('reserve_cost'),economic_ok=e.get('ok'),
                sale_kwh=round(sum((w['end']-w['start'])*w['power']/3600 for w in sales),4),
                sale_blocks=projection.get('sale_blocks',len(sales)),terminal_soc=plan['windows'][-1].get('end_soc') if plan.get('windows') else None,
                conditional=any(w.get('manual') or w.get('conditional') for w in plan.get('windows',[])),
                economic_projection=copy.deepcopy(projection),peak_summary=copy.deepcopy(plan.get('peak_summary')),
                complete=bool(plan.get('windows')) and projection.get('complete') is True and plan.get('sale_comparison_complete') is not False)

def alternative(plan,baseline,duration='15 min',basis='configured'):
    row=comparison_row(plan);base=comparison_row(baseline)
    row['duration']=duration;row['power_basis']=basis;row['analysis_only']=True
    row['windows']=[dict(copy.deepcopy(w),analysis_only=True) for w in plan.get('windows',[])]
    row['complete']=bool(row['complete'] and base['complete'] and row['horizon_end']==base['horizon_end']
                         and not row['conditional'] and not base['conditional']
                         and (not plan.get('economics',{}).get('enabled') or row['economic_ok'] is True)
                         and (not baseline.get('economics',{}).get('enabled') or base['economic_ok'] is True))
    row['objective_delta']=round(row['objective_score']-base['objective_score'],4) if row['complete'] and finite(row['objective_score']) and finite(base['objective_score']) else None
    row['economic_delta_kc']=round(row['economic_projection']['total_value_kc']-base['economic_projection']['total_value_kc'],6) if row['complete'] else None
    return row
