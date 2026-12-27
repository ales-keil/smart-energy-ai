"""Battery decision path, on an isolated state and journal."""
import copy, datetime as dt
from ..engine import energy_charge as charge
from ..compare import n
from .common import *

def manual_charge(s,raw,t,cfg,*,continuing=False):
    from ..live import CHARGING, POWERS, SOCS, TOU, GRID, prog
    p=cfg['parameters'];b=charge.read(s,t)
    if not b['fresh'] or b['bms_kw'] is None or not within(b['soc'],0,100) or not within(b['bms_max_a'],0,2000):return None,'Chybí ověřený BMS limit / SOC'
    target=min(99,p['charge_target']);power=min(p['charge_kw'],b['bms_kw'])
    if target<=b['soc']:return None,'Cíl nabíjení dosažen'
    if b['bms_kw']<.1:return None,'BMS nepovoluje výkon alespoň 100 W'
    if power<.1:return None,'Nastavený nabíjecí výkon je menší než 100 W'
    if target<ref.number(state(raw,LOW),100)!=99:return None,'Cíl je pod Low SOC'
    layout=charge.time_layout(p['charge_from'],p['charge_to'],t)
    if layout is None:return None,'Nelze vytvořit bezpečné časové okno'
    here=dt.datetime.fromtimestamp(t,n.TZ);mid=dt.datetime.combine(here.date(),dt.time(),n.TZ).timestamp();end=min(p['charge_to']//60*60,mid+1439*60)
    if not continuing and end-t<180:return None,'Na zahájení nabíjení zbývají méně než 3 minuty'
    device=charge.device_ceiling(raw,POWERS,power,t)
    registers=charge.register_power(raw,POWERS,device,t)
    if registers is None:return None,'Neplatný rozsah nebo krok nabíjecích registrů'
    power_values,power=registers
    vals={**{e:state(raw,e) for e in SOCS},**power_values,TOU:'Week',GRID:'on'}
    for i,(clock,ch) in enumerate(layout,1):
        vals[prog(i,'time')]=clock;vals[prog(i,'charging')]=ch
        if ch=='Grid':vals[prog(i,'soc')]=target
    return make('charge',['manual_charge'],vals,end,'manual:'+str(p['charge_from'])+':'+str(p['charge_to']),target,power),'Ruční nabíjení'

