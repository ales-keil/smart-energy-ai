from .common import *
from ..engine import energy_charge as charge
from ..compare import measured, POWER, n
from ..export_guard import cap_w

def evaluate(s,t,h,cfg,mem):
    mode='manual_sale';p=cfg['parameters']
    if not cfg['enabled'][mode]:
        mem.pop('sale_started',None);mem.pop('sale_done',None)
        return Decision(mode,False,'Vypnuto')
    if p['sale_window'] and not p['sale_from']<=t<p['sale_to']:
        return Decision(mode,False,'Mimo časové okno prodeje')
    if mem.get('sale_done'):return Decision(mode,False,'Prodej ukončen – znovu povol režim')
    soc=value(s,ref.SOC,t,300)
    if not within(soc,0,100):return Decision(mode,False,'Chybí platné SOC')
    floor=max(p['sale_low_soc'],p['sale_min_soc'] if p['sale_soc_limit'] else 0)
    if soc<=floor:
        mem['sale_done']=True;return Decision(mode,False,'Dosaženo minimální SOC')
    price=value(s,PRICE,t,900)
    price_report=ref.number(s.get(PRICE,{}).get('reported'))
    if p['sale_price_limit'] and (price is None or price_report is None or int(price_report//900)!=int(t//900) or s.get(PRICE,{}).get('attributes',{}).get('unit_of_measurement')!='Kč/MWh' or price<p['sale_min_price']):
        if 'sale_started' in mem:mem['sale_done']=True
        return Decision(mode,False,'Cena chybí nebo je pod limitem')
    if p['sale_duration_limit'] and t-mem.get('sale_started',t)>=60*p['sale_minutes']:
        mem['sale_done']=True;return Decision(mode,False,'Uplynula doba prodeje')
    return Decision(mode,True,'Požadavek ručního prodeje',('deye','low_soc','zappi'),{LOW:p['sale_low_soc'],EXPORT:cap_w(p['sale_power']),ZAPPI:'Stopped'})

def manual_sale(s,raw,t,cfg,mem,decision,existing=None):
    from ..live import SOLAR, EXPORT
    p=cfg['parameters'];a=s.get(n.SOC,{}).get('attributes',{});b=charge.read(s,t);amp=ref.number(a.get('BMS Discharging Current'));maxamp=ref.number(a.get('BMS Max Discharging Current'));load=measured(s,POWER['house'],t)
    if not b['fresh'] or not within(amp,0.01,2000) or not within(maxamp,0.01,2000) or not within(b['voltage_v'],30,70) or not within(load,0,100000):return None,'BMS nepovoluje vybíjení'
    floor=max(20,p['sale_low_soc'],p['sale_min_soc'] if p['sale_soc_limit'] else 0)
    kw=min(cap_w(p['sale_power'])/1000,max(0,min(amp,maxamp)*b['voltage_v']/1000-max(0,load/1000)))
    step=max(1,ref.number(raw[EXPORT]['attributes'].get('step'),1));watts=math.floor(kw*1000/step)*step
    if b['soc']<=floor+1:
        if 'sale_started' in mem:mem['sale_done']=True
        return None,'Prodej: dosaženo bezpečnostní rezervy SOC'
    if watts<100:return None,'Prodej: nedostatek výkonu'
    if p['sale_after']>20:return None,'Bezpečnost: výkon po prodeji musí být 0–20 W'
    start=mem.get('sale_started',t);end=min(p['sale_to'] if p['sale_window'] else start+86400,start+p['sale_minutes']*60 if p['sale_duration_limit'] else start+86400)
    if end-t<90:return None,'Prodej: nedostatek času'
    return make('sell',['manual_sale'],{LOW:math.ceil(floor),EXPORT:watts},end,'sale:'+str(start),floor,watts/1000),'Ruční prodej'

