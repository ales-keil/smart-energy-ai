"""Optional two-tank settings. No physical control or automatic mapping."""
import math
from .setup_sources import parse_intervals

NUM={
    'tuv_b1_min':(43,1,95),
    'tuv_b1_max':(None,1,95),
    'tuv_b2_min':(None,1,95),
    'tuv_b2_max':(None,1,95),
    'tuv_b2_target':(None,1,95),
    'tuv_evening_minute':(None,0,1439),
    'tuv_b1_l':(None,1,2000),
    'tuv_b2_l':(None,1,2000),
    'tuv_pump_w':(None,1,2000),
    'tuv_delta_on':(None,0.1,50),
    'tuv_delta_off':(None,0,50),
    'tuv_transfer_reserve':(None,0,30),
    'tuv_pump_start_below_max':(10,0.1,50),
    'tuv_pump_stop_below_max':(15,0.1,60),
    'tuv_temp_hysteresis':(None,0.1,20),
    'tuv_power_hysteresis_w':(None,0,5000),
    'tuv_power_confirm_s':(None,0,3600),
    'tuv_transient_s':(None,0,300),
    'tuv_b1_min_run_s':(None,0,3600),
    'tuv_b1_pause_s':(None,0,3600),
    'tuv_b1_max_run_s':(None,1,86400),
    'tuv_pump_min_run_s':(None,0,3600),
    'tuv_pump_pause_s':(None,0,3600),
    'tuv_pump_max_run_s':(None,1,86400),
    'tuv_nt_target':(None,1,95),
    'tuv_nt_approval_min':(None,1,1440),
    'tuv_nt_notice_min':(None,0,1440),
    'tuv_manual_target':(None,1,95),
    'tuv_manual_max_min':(None,1,1440),
    'tuv_replan_min':(None,1,60),
    'tuv_lead_min':(None,0,720),
    'tuv_transfer_kw':(None,0.01,30),
    'tuv_loss_b1_kw':(None,0,5),
    'tuv_loss_b2_kw':(None,0,5),
    'tuv_draw_kw':(None,0,20),
    'tuv_efficiency':(None,1,100),
}
BASE_NUM={'heater_kw':(2,.1,20),'water_target':(55,10,90),'summer_soc':(80,0,100),'margin_kw':(.2,0,10)}
PANEL_NUM={**NUM,**BASE_NUM}
BOOL={
    'tuv_enabled':False,
    'tuv_live_confirmed':False,
    'tuv_priority':False,
    'tuv_b2_enabled':False,
    'tuv_adaptive':False,
    'tuv_house_includes':False,
    'tuv_hydraulic_confirmed':False,
}
TEXT={'tuv_windows':'','tuv_priority_order':'battery_first'}
REQUIRED_MAP=('water','water2','heater_switch','pump_switch','pv','house','battery','grid')

def active(o):
    return o.get('summer') is True and o.get('tuv_enabled') is True

def validate(o, *, complete=None):
    if complete is None:complete=active(o)
    out={'tuv_b2_type':o.get('tuv_b2_type','pump'),'tuv_simple':o.get('tuv_simple',False)}
    element=out['tuv_b2_type']=='element'
    if out['tuv_b2_type'] not in ('pump','element'):raise ValueError('Neznámý typ ohřevu B2')
    for k,(default,lo,hi) in NUM.items():
        if k=='tuv_pump_w' and element:hi=20000
        v=o.get(k,default)
        if v is None:
            if complete:raise ValueError('Chybí '+k)
        elif type(v) not in (int,float) or not math.isfinite(v) or not lo<=v<=hi:
            raise ValueError('Neplatný rozsah '+k)
        out[k]=v
    for k,d in BOOL.items():
        v=o.get(k,d)
        if type(v) is not bool:raise ValueError('Neplatná volba '+k)
        out[k]=v
    for k,d in TEXT.items():
        v=o.get(k,d)
        if not isinstance(v,str):raise ValueError('Neplatná volba '+k)
        out[k]=v
    from .setup_sources import weekly_schedule
    weekly_schedule(out['tuv_windows'],out['tuv_windows'])
    if out['tuv_priority_order'] not in ('battery_first','surplus_first'):
        raise ValueError('Neplatné pořadí TUV')
    for k,(d,lo,hi) in BASE_NUM.items():
        v=o.get(k,d)
        if type(v) not in (int,float) or not math.isfinite(v) or not lo<=v<=hi:raise ValueError('Neplatný rozsah '+k)
        out[k]=v
    if not complete:return out
    ent=o.get('entities',{})
    if not isinstance(ent,dict) or any(not isinstance(ent.get(k),str) or not ent[k] for k in REQUIRED_MAP):
        labels=dict(water='teplota B1 (°C)',water2='teplota B2 (°C)',heater_switch='spirála B1 (switch)',
                    pump_switch='spirála B2 (switch)' if element else 'čerpadlo B2 (switch)',
                    pv='výroba FVE',house='spotřeba domu',battery='výkon baterie',grid='výkon sítě')
        raise ValueError('Chybí mapování TUV – '+', '.join(labels[k] for k in REQUIRED_MAP if not isinstance(ent,dict) or not isinstance(ent.get(k),str) or not ent[k]))
    roles=(*REQUIRED_MAP,*(k for k in ('heater','pump_power','car') if ent.get(k)))
    if len({ent[k] for k in roles})!=len(roles):
        raise ValueError('Duplicitní zdroj TUV')
    if any(not ent[k].startswith('switch.') for k in ('heater_switch','pump_switch')):
        raise ValueError('B1 a B2 vyžadují dva různé spínače (switch)')
    from .device_profile import aliases
    if {ent['heater_switch'],ent['pump_switch']} & set(aliases(o).values()):
        raise ValueError('TUV relé nesmí být ovládací registr Deye/Zappi')
    if not out['tuv_house_includes'] or not out['tuv_hydraulic_confirmed']:
        raise ValueError('Nepotvrzená měřicí hranice nebo hydraulika')
    g=out.get
    if not (g('tuv_b1_min')+g('tuv_temp_hysteresis')<=g('tuv_b1_max') and
            g('tuv_b2_min')+g('tuv_temp_hysteresis')<=g('tuv_b2_target')<=g('tuv_b2_max') and
            g('tuv_b1_min')<=g('tuv_nt_target')<=g('tuv_b1_max') and
            g('tuv_b1_min')<=g('tuv_manual_target')<=g('tuv_b1_max') and
            g('tuv_b1_min')<=g('water_target')<=max(g('tuv_b1_max'),g('tuv_b2_max')) and
            g('tuv_b1_min')+g('tuv_transfer_reserve')<g('tuv_b1_max') and
            g('tuv_delta_off')<g('tuv_delta_on')):
        raise ValueError('Neslučitelné minimum, cíl, maximum nebo hystereze')
    if g('water_target')>g('tuv_b1_max'):
        raise ValueError('Večerní cíl nelze obnovit elektrickým ohřevem B1 ani pasivním přenosem')
    if not element and g('tuv_b2_enabled') and g('tuv_b2_target')>g('tuv_b1_max')-g('tuv_delta_off'):
        raise ValueError('Cíl B2 není dosažitelný pasivním přenosem z B1')
    if g('tuv_pump_stop_below_max')<=g('tuv_pump_start_below_max'):
        raise ValueError('Cirkulace: vypínací pokles musí být větší než spouštěcí')
    if not element and g('tuv_b2_enabled') and circulation_thresholds(out)[0]<=circulation_thresholds(out)[1]:
        raise ValueError('Cirkulace: spouštěcí teplota musí být nad ochranným minimem B1')
    if int(g('tuv_evening_minute'))!=g('tuv_evening_minute'):
        raise ValueError('Termín musí být celá minuta')
    for k in ('b1','pump'):
        if g('tuv_'+k+'_min_run_s')>g('tuv_'+k+'_max_run_s'):
            raise ValueError('Minimální běh je delší než maximální')
    return out

def circulation_thresholds(q):
    """User-editable start/stop offsets; independent protected B1 minimum."""
    start=q['tuv_b1_max']-q['tuv_pump_start_below_max']
    stop=max(q['tuv_b1_max']-q['tuv_pump_stop_below_max'],q['tuv_b1_min']+q['tuv_transfer_reserve'])
    return start,stop


def panel_owns_numbers(options):
    """Keep initial setup and repair possible when the panel cannot edit TUV."""
    if not active(options):return False
    try:validate(options)
    except ValueError:return False
    return True
