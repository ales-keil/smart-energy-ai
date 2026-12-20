"""Reference 2.6.4 battery decision path, on an isolated state and journal."""
import copy, datetime as dt
from ..engine import energy_charge as charge
from ..compare import n
from .common import *

def evaluate(s,t,h,cfg,mem,plan,model,blocked):
    p=cfg['parameters']; manual=cfg['enabled']['manual_charge'] and p['charge_from']<=t<p['charge_to'];mode='manual_charge' if manual else 'battery_ai'
    if not manual and not cfg['enabled']['battery_ai']:
        return Decision(mode,False,'Vypnuto'),{}
    if blocked:
        return Decision(mode,False,blocked),{}
    if manual and (not within(value(s,ref.SOC,t,300),0,100) or value(s,ref.SOC,t,300)>=p['charge_target']):
        return Decision(mode,False,'Cíl dosažen nebo nedostupné SOC'),{}
    # Reference calculates the actual register intent, not just economic windows.
    # Do not mutate physical state or reuse its live recovery journal in SIM.
    db=copy.deepcopy(mem.get('battery_ref',{}))
    result=ref.plan({'states':s,'now':t,'command':'tick','ai':plan or None,'charge_model':model},db)
    mem['battery_ref']=db
    actions={a['entity']:a['value'] for a in result.get('actions',[]) if a['entity'] in ref.CONTROLS+ref.TIMES or a['entity']==EXPORT}
    if result.get('command')=='sale_start' and db.get('sale'):
        owned=db['sale'];actions.update({LOW:owned['min'],EXPORT:owned['power'],ZAPPI:'Stopped'})
    requested=bool(actions or result.get('phase') not in ('idle',None) or result.get('sale_owned'))
    return Decision(mode,requested,result.get('status','Bez požadavku'),('deye',) if requested else (),actions),result

def manual_charge(s,raw,t,cfg,*,continuing=False):
    from ..live import CHARGING, POWERS, SOCS, TOU, GRID, prog
    p=cfg['parameters'];b=charge.read(s,t)
    if not b['fresh'] or b['bms_kw'] is None or not within(b['soc'],0,100) or not within(b['bms_max_a'],0,2000):return None,'Chybí ověřený BMS limit / SOC'
    target=min(99,p['charge_target']);power=min(p['charge_kw'],b['bms_kw'])
    if target<=b['soc']:return None,'Cíl nabíjení dosažen'
    if b['bms_kw']<.1:return None,'BMS nepovoluje výkon alespoň 100 W'
    if power<.1:return None,'Nastavený nabíjecí výkon je menší než 100 W'
    if target<ref.number(state(raw,LOW),100):return None,'Cíl je pod Low SOC'
    layout=charge.time_layout(p['charge_from'],p['charge_to'],t)
    if layout is None:return None,'Nelze vytvořit bezpečné časové okno'
    here=dt.datetime.fromtimestamp(t,n.TZ);mid=dt.datetime.combine(here.date(),dt.time(),n.TZ).timestamp();end=min(p['charge_to'],mid+1439*60)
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

