"""Shared pure coordinator: preferences, priority, conflict resolution and audit.
No device transport in this module. Reference commands are explicitly hypothetical.
"""
import copy, datetime as dt, json, math
from .automation_modes.common import *
from .automation_modes import car, house, sale, battery
from .engine import energy_coordination
from . import priority_matrix

# Reference range/units; conservative defaults are local, disabled on initial install.
NUM={
 'auto_nt_target':(80,1,100,'%'), 'auto_nt_hysteresis':(5,1,30,'%'), 'auto_nt_stop':(5,1,60,'min'), 'auto_nt_restart':(20,1,180,'min'),
 'auto_fve_target':(80,1,100,'%'), 'auto_fve_min':(50,0,99,'%'), 'auto_fve_hysteresis':(10,1,100,'%'), 'auto_grid_target':(80,1,100,'%'),
 'sale_low_soc':(20,0,100,'%'), 'sale_power':(4600,0,24000,'W'), 'sale_after':(20,0,20,'W'), 'sale_min_soc':(20,0,100,'%'), 'sale_min_price':(7000,-100000,100000,'Kč/MWh'), 'sale_minutes':(60,1,1440,'min'),
 'sale_from':(0,0,4102444800,'epoch'), 'sale_to':(0,0,4102444800,'epoch'), 'charge_from':(0,0,4102444800,'epoch'), 'charge_to':(0,0,4102444800,'epoch'), 'charge_target':(99,10,100,'%'), 'charge_kw':(3,.5,15,'kW')}
BOOL=('sale_soc_limit','sale_price_limit','sale_duration_limit','sale_window')
NAMES={'auto_nt_target':'Cílové SOC auta','auto_nt_hysteresis':'Hystereze auta','auto_nt_stop':'Vypnout před koncem NT','auto_nt_restart':'Minimum pro restart','auto_fve_target':'Cílové SOC auta','auto_fve_min':'Minimální SOC Deye','auto_fve_hysteresis':'Hystereze Deye','auto_grid_target':'Cílové SOC auta','sale_low_soc':'Low SOC při prodeji','sale_power':'Výkon prodeje','sale_after':'Výkon po ukončení','sale_min_soc':'Konečné SOC','sale_min_price':'Minimální cena','sale_minutes':'Délka prodeje','sale_from':'Začátek prodeje','sale_to':'Konec prodeje','charge_from':'Začátek nabíjení','charge_to':'Konec nabíjení','charge_target':'Cílové SOC baterie','charge_kw':'Nabíjecí výkon','sale_soc_limit':'Použít limit SOC','sale_price_limit':'Použít cenový limit','sale_duration_limit':'Použít délku','sale_window':'Použít časové okno'}
DEFAULT={'enabled':{k:k=='battery_ai' for k in MODES},'parameters':{**{k:v[0] for k,v in NUM.items()},**{k:k=='sale_soc_limit' for k in BOOL},'battery_ai_policy':'manual'}}

def clean(raw):
    if not isinstance(raw,dict) or set(raw)-{'enabled','parameters'}:raise ValueError('Neplatné nastavení režimů')
    out=copy.deepcopy(DEFAULT)
    for group in out:
        v=raw.get(group,{})
        if not isinstance(v,dict) or set(v)-set(out[group]):raise ValueError('Neznámý parametr režimu')
        out[group].update(v)
    for k in MODES:
        if type(out['enabled'][k]) is not bool:raise ValueError(k)
    for k,(_,lo,hi,_) in NUM.items():
        v=out['parameters'][k]
        if type(v) not in (int,float) or not math.isfinite(v) or not lo<=v<=hi:raise ValueError('Neplatný rozsah '+k)
    for k in BOOL:
        if type(out['parameters'][k]) is not bool:raise ValueError(k)
    p=out['parameters']
    if p['battery_ai_policy'] not in ('manual','ai'):raise ValueError('Neplatná strategie režimu Baterie AI')
    if sum(out['enabled'][k] for k in ('auto_nt','auto_fve','auto_grid'))>1:raise ValueError('Pouze jeden režim auta')
    if p['auto_fve_min']+p['auto_fve_hysteresis']>100:raise ValueError('FVE minimum + hystereze > 100 %')
    if out['enabled']['manual_charge'] and not 0<p['charge_from']<p['charge_to']:raise ValueError('Neplatné okno nabíjení')
    if out['enabled']['manual_sale'] and p['sale_window'] and not 0<p['sale_from']<p['sale_to']:raise ValueError('Neplatné okno prodeje')
    if out['enabled']['manual_sale'] and not any(p[k] for k in BOOL):raise ValueError('Prodej musí mít ukončovací podmínku')
    return out

def change(raw,group,key,value):
    v=clean(raw);v[group][key]=value
    if group=='enabled' and value and key.startswith('auto_'):
        for k in ('auto_nt','auto_fve','auto_grid'):
            if k!=key:v[group][k]=False
    return clean(v)

def battery_mode(cfg):
    """Three positions; the existing enable bit remains the compatibility gate."""
    if not cfg.get('enabled',{}).get('battery_ai',True):
        return 'off'
    return cfg.get('parameters',{}).get('battery_ai_policy','manual')

def change_battery_mode(raw,mode):
    if mode not in ('off','manual','ai'):raise ValueError('Neplatný režim Baterie AI')
    cfg=clean(raw)
    cfg['enabled']['battery_ai']=mode!='off'
    if mode!='off':cfg['parameters']['battery_ai_policy']=mode
    return clean(cfg)

def battery_settings(settings,cfg):
    """Effective copy only: use the existing bounded strategy optimizer in AI.
    Never change limits, economic gate, reserve, consents or the saved settings.
    """
    from .engine import energy_preferences as pref
    effective=dict(settings)
    if battery_mode(cfg)=='ai':
        effective.update(strategie_prodeje=pref.AI,strategie_nabijeni=pref.SMART)
    return effective

def battery_policy_status(settings,cfg):
    mode=battery_mode(cfg);effective=battery_settings(settings,cfg)
    keys=('strategie_nabijeni','strategie_prodeje')
    return dict(mode=mode,configured={k:settings.get(k) for k in keys},
        effective={k:effective.get(k) for k in keys} if mode!='off' else {},
        reason={'off':'Automatické řízení baterie vypnuto','manual':'Vlastní uložené strategie',
                'ai':'Adaptivní nabíjení podle cen a domu; porovnání prodejních strategií ve stávajících mezích'}[mode])

def inject(s,t,cfg,stopped=False):
    """Virtual settings use reference keys internally, never create input_* entities."""
    s=copy.deepcopy(s);p=cfg['parameters'];e=cfg['enabled']
    def put(k,v):s[k]={'state':('on' if v else 'off') if type(v) is bool else str(v),'reported':t,'attributes':{}}
    flags={'input_boolean.energie_centralni_stop':stopped,'input_boolean.nabijeni_auta_nizky_tarif':e['auto_nt'],'input_boolean.domacnost_nizky_tarif':e['house_nt'],'input_boolean.nt_baterie_zapnuto':e['battery_ai'],'input_boolean.nt_baterie_plan_zapnuto':e['manual_charge'],'input_boolean.fve_prodej_zapnuto':e['manual_sale']}
    for k,v in flags.items():put(k,v)
    fields={'input_number.auto_cilove_soc':'auto_nt_target','input_number.auto_nt_hystereze':'auto_nt_hysteresis','input_number.auto_nt_stop_minuty':'auto_nt_stop','input_number.auto_nt_restart_minuty':'auto_nt_restart','input_number.auto_fve_cilove_soc':'auto_fve_target','input_number.auto_fve_min_soc':'auto_fve_min','input_number.auto_fve_hystereze':'auto_fve_hysteresis','input_number.auto_grid_cilove_soc':'auto_grid_target','input_number.nt_baterie_plan_soc':'charge_target','input_number.nt_baterie_plan_kw':'charge_kw','input_number.fve_prodej_low_soc':'sale_low_soc','input_number.fve_prodej_vykon':'sale_power','input_number.fve_prodej_vykon_po':'sale_after','input_number.fve_prodej_min_soc':'sale_min_soc','input_number.fve_prodej_min_cena':'sale_min_price','input_boolean.fve_prodej_soc':'sale_soc_limit','input_boolean.fve_prodej_cena':'sale_price_limit','input_boolean.fve_prodej_cas':'sale_duration_limit','input_boolean.fve_prodej_plan':'sale_window'}
    from .export_guard import cap_w
    for k,v in fields.items():put(k,cap_w(p[v]) if v=='sale_power' else p[v])
    for k,v in {'input_datetime.nt_baterie_od':'charge_from','input_datetime.nt_baterie_do':'charge_to','input_datetime.fve_prodej_od':'sale_from','input_datetime.fve_prodej_do':'sale_to'}.items():put(k,dt.datetime.fromtimestamp(p[v],ref.TZ).strftime('%Y-%m-%d %H:%M:%S'))
    put('input_text.fve_prodej_delka',f"{int(p['sale_minutes'])//60:02}:{int(p['sale_minutes'])%60:02}")
    put('input_text.fve_prodej_zurnal','v1:{"p":"idle"}')
    put('input_text.nt_baterie_prodej','{}')
    put('input_text.auto_rizeni_zurnal','v1:{"m":"none","p":"idle","n":"none","h":false}')
    return s

def intents(s,t,h,cfg,mem):
    """Shared mode-level decisions, without device transport or arbitration."""
    result={k:car.evaluate(k,s,t,h,cfg,mem) for k in ('auto_nt','auto_fve','auto_grid')}
    result['house_nt']=house.evaluate(s,t,h,cfg,mem)
    result['manual_sale']=sale.evaluate(s,t,h,cfg,mem)
    return result

class Coordinator:
    def __init__(self):self.memory={};self.last=None
    def evaluate(self,s,t,cfg,plan,model,mode,raw=None,opts=None,settings=None):
        cfg=clean(cfg);s=inject(s,t,cfg,mode=='STOP');h=ref.hdo_info(s,t)
        if mode!='SIM':
            restore=self.memory.get('hypothetical_baseline',{});self.memory={}
            return {'restore_intent':restore if mode=='STOP' else {},'mode':mode,'owner':None,'decisions':[Decision(k,False,'STOP' if mode=='STOP' else 'SIM neaktivní v LIVE').public() for k in MODES],'commands':[],'reference':{},'blocked':[]}
        m=self.memory
        if m.get('config')!=cfg:
            prior=m.get('hypothetical_baseline',{});m.clear();m.update(config=copy.deepcopy(cfg),hypothetical_baseline=prior)
        if t<m.get('last_time',t) or t-m.get('last_time',t)>120:m.clear();m['config']=copy.deepcopy(cfg)
        m['last_time']=t
        dec=intents(s,t,h,cfg,m)
        # Sale requires exclusive device ownership; car can coexist with house protection, not grid charge above 3 kW.
        chosen=[];blocked=[];commands={};owner=None
        def take(d):
            nonlocal owner
            chosen.append(d.mode)
            if owner is None:owner=d.mode
            for e,v in d.commands.items():
                if e in commands and commands[e][0]!=v:raise ValueError('Konflikt '+e)
                commands[e]=(v,d.mode)
        priority=priority_matrix.resolve({k:dec[k].requested for k in ('manual_sale','auto_grid','auto_fve','auto_nt','house_nt')})
        if priority['primary']=='manual_sale':
            take(dec['manual_sale']);m.setdefault('sale_started',t)
        else:
            k=priority['car']
            if k:
                guard=energy_coordination.prepare(m.setdefault('coordination',{}),s,t,{'auto_grid':'Grid','auto_fve':'FVE','auto_nt':'NT'}[k])
                if guard.get('allowed'):
                    take(dec[k]);m['previous_car']=k
                else:blocked.append({'mode':k,'reason':guard['reason']})
            if not any(k.startswith('auto_') for k in chosen):m.pop('previous_car',None)
            if dec['house_nt'].requested:take(dec['house_nt'])
        auto_pending=any(dec[k].requested for k in ('auto_nt','auto_fve','auto_grid'))
        # Inject a reservation so the reference battery controller can limit its own intent.
        blocked_battery='Přednost ručního prodeje' if 'manual_sale' in chosen else 'Auto – čekám na bezpečné předání výkonu' if auto_pending else 'Přednost ochrany domácnosti NT' if 'house_nt' in chosen else ''
        bd,reference=battery.evaluate(s,t,h,cfg,m,plan,model,blocked_battery)
        dec[bd.mode]=bd
        for k in ('manual_charge','battery_ai'):
            dec.setdefault(k,Decision(k,False,'Čekám na časové okno' if cfg['enabled'][k] else 'Vypnuto'))
        if bd.requested:take(bd)
        for d in dec.values():
            if d.requested and d.mode not in chosen and not any(b['mode']==d.mode for b in blocked):blocked.append({'mode':d.mode,'reason':'Přednost '+str(owner)})
        result={'mode':'SIM','owner':owner,'selected':chosen,'decisions':[dec[k].public() for k in MODES],'commands':[{'entity':e,'value':v,'owner':k} for e,(v,k) in commands.items()],'reference':reference,'blocked':blocked}
        # Exact native gateway proposal, evaluated on real registers, never on a fictitious readback.
        if raw is not None and opts is not None and settings is not None:
            from . import native_runtime as native
            try:
                shadow=m.setdefault('native_preview',{})
                proposal,why=native.desired(raw,t,opts,cfg,settings,plan,shadow)
                prior=m.setdefault('hypothetical_baseline',{})
                now_values=(proposal or {}).get('values',{})
                result['restore_intent']={e:v for e,v in prior.items() if e not in now_values}
                m['hypothetical_baseline']={e:prior.get(e,state(raw,e)) for e in now_values if e in raw}
                result['native_preview']={'owners':(proposal or {}).get('owners',[]),'reason':why,'commands':[{'entity':e,'value':v} for e,v in now_values.items()], 'safety_errors':native.errors(raw,t,opts,cfg,True)}
            except (KeyError,ValueError,TypeError) as exc:result['native_preview']={'reason':'Chybí ověřený fyzický profil: '+str(exc),'commands':[],'owners':[],'safety_errors':['Nedostupné registry']}
        self.last=result;return result
