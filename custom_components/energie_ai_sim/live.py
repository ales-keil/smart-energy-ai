"""Native battery controller for Deye/Zappi.
Durable intent before write; confirm in subsequent samples.
Restart restores the last selected mode after any pending physical recovery. No legacy service is called.
"""
from .runtime_audit import persistent
from .const import VERSION, CONTROL_MAX_AGE, PRICE_MAX_AGE, TOMORROW_PRICE_MAX_AGE
from . import decision_evidence as evidence
from .runtime_audit import append_log
import asyncio, copy, datetime as dt, json, math, os, tempfile, time, logging
from pathlib import Path
from .compare import STOP, PRICE, POWER, state, measured, digest, normalize, n, inputs, calculate
from .adapter import prepare
from .monitoring import validity
from .engine import energy_charge as charge, energy_plan_policy as policy, ai_engine, energy_forecast, energy_preferences as pref
from . import native_runtime as native
from .settings_presentation import presentation_schema
from .export_guard import LIMIT_W, cap_kw, number as export_number, configuration as export_configuration
from .engine.adaptive_policy import PROFILES, NEW_DEFAULTS
from .mode_coordinator import DEFAULT as MODE_DEFAULT, clean as clean_modes, change as change_mode, NUM as MODE_NUM, BOOL as MODE_BOOL, LABELS as MODE_LABELS, NAMES as MODE_NAMES, battery_mode, change_battery_mode, battery_settings, battery_policy_status

FLAGS=['nt_baterie_zapnuto','nt_baterie_plan_zapnuto','fve_prodej_zapnuto','fve_prodej_plan','domacnost_nizky_tarif','nabijeni_auta_nizky_tarif']
P='deye_stridac_'
LOW='number.'+P+'battery_low_soc'; EXPORT='number.'+P+'export_surplus_power'; SOLAR='switch.'+P+'export_surplus'
TOU='select.'+P+'time_of_use'; GRID='switch.'+P+'battery_grid_charging'
WALL='sensor.myenergi_wallbox1_power_charging'; ZAPPI='select.myenergi_zappi_24038085_charge_mode'; PLUG='sensor.myenergi_zappi_24038085_plug_status'
def prog(i,f):return ('select' if f=='charging' else 'time' if f=='time' else 'number')+'.'+P+f'program_{i}_{f}'
CHARGING=[prog(i,'charging') for i in range(1,7)]
TIMES=[prog(i,'time') for i in range(1,7)]
POWERS=[prog(i,'power') for i in range(1,7)]
SOCS=[prog(i,'soc') for i in range(1,7)]
GRID_AMPS='number.'+P+'battery_grid_charging_current'
MAX_AMPS='number.'+P+'battery_max_charging_current'
OVERLAP_LIMITS=POWERS+[GRID_AMPS]
CONTROLS=CHARGING+TIMES+POWERS+SOCS+[TOU,GRID,LOW,EXPORT]
ALARMS=['binary_sensor.deye_stridac_battery_1_alarm', 'binary_sensor.deye_stridac_battery_1_fault', 'binary_sensor.deye_stridac_battery_2_alarm', 'binary_sensor.deye_stridac_battery_2_fault', 'binary_sensor.deye_stridac_battery_3_alarm', 'binary_sensor.deye_stridac_battery_3_fault', 'binary_sensor.deye_stridac_battery_4_alarm', 'binary_sensor.deye_stridac_battery_4_fault', 'binary_sensor.deye_stridac_battery_alarm', 'binary_sensor.deye_stridac_battery_fault', 'binary_sensor.fve_deye_stridac_battery_10_alarm', 'binary_sensor.fve_deye_stridac_battery_10_fault', 'binary_sensor.fve_deye_stridac_battery_5_alarm', 'binary_sensor.fve_deye_stridac_battery_5_fault', 'binary_sensor.fve_deye_stridac_battery_6_alarm', 'binary_sensor.fve_deye_stridac_battery_6_fault', 'binary_sensor.fve_deye_stridac_battery_7_alarm', 'binary_sensor.fve_deye_stridac_battery_7_fault', 'binary_sensor.fve_deye_stridac_battery_8_alarm', 'binary_sensor.fve_deye_stridac_battery_8_fault', 'binary_sensor.fve_deye_stridac_battery_9_alarm', 'binary_sensor.fve_deye_stridac_battery_9_fault']
EXTRA=set(CONTROLS+[GRID_AMPS,MAX_AMPS,SOLAR,WALL,ZAPPI,PLUG,n.NT,n.DUR,n.HDO_VALID,n.HDO_SCHEDULE,n.SOC,n.BP,'sensor.el999hb_state_of_charge']+ALARMS)
# Only whitelisted local settings are imported, never old enables/journals or secrets.
from .setting_limits import NUM
SELECT={'ekonomika':list(policy.MODES),'vykon_rezim':['Dosavadní nastavení','Nastavený výkon','Aktuální BMS','Adaptivní BMS a historie'],'strategie_nabijeni':['Dosavadní nastavení','Pouze pro plánovaný prodej','Maximální využití NT','Adaptivní podle cen a domu','Maximalizace následného prodeje'],'strategie_prodeje':['Dosavadní nastavení','Souvislý prodej','Cenové špičky','Kombinace podle cen','AI preference'],'rezerva_rezim':['Dosavadní nastavení','Pevná rezerva','Dynamická podle spotřeby','Pevná + dynamická'],'spotreba_rezim':['Dosavadní nastavení','Pevná spotřeba','Historie','Historie + aktuální trend'],'odchylka_rezim':[pref.NOTIFY,pref.REPLAN,pref.MAJOR],'logovani':['LOW','MED','HIGH','DEBUG'],'export_obdobi':['1 hodina','2 hodiny','24 hodin','7 dní','30 dní','Vše'],'ai_autonomy':list(PROFILES),'sale_duration':list(pref.SALE_DURATIONS),'battery_saving':['LOW','MED','HIGH','EXTRA HIGH'],'weekly_policy':['Dosavadní 95 %','Noční NT – libovolné skutečné dosažení','Noční NT – dosažení v nočním NT']}
BOOL={'rezerva_dum':True,'bms_plan':True,'nt_do99':True,'nocni_dve_faze':True,'tyden95':False,'test_nabijeni':False,'prepocet_behem':False,'prepocet_po':False,'prepocet_vstupy':True,'auto_doplnit':True,'notify_plan':False,'notify_odchylka':False,'notify_navrat':False,'notify_sale_end':True,'odchylka_auto':NEW_DEFAULTS['odchylka_auto']}
DEFAULT={**{k:v[0] for k,v in NUM.items()},**{k:(policy.OPT if k=='ekonomika' else v[0]) for k,v in SELECT.items()},**BOOL}
DEFAULT['export_obdobi']='Vše'
DEFAULT['logovani']='MED'

def clean_settings(raw):
 if not isinstance(raw,dict) or set(raw)-set(DEFAULT):raise ValueError('Neznámý parametr')
 out=dict(DEFAULT,**raw)
 from .diagnostic_policy import normalize
 out['logovani']=normalize(out['logovani'])
 for k,(d,lo,hi) in NUM.items():
  x=n.number(out[k]);
  if k in ('grid_limit_w','grid_overlap_w') and (x is None or type(out[k]) is bool or not x.is_integer()):raise ValueError('Limit ve W musí být celé číslo')
  if x is None or not lo<=x<=hi:raise ValueError('Neplatný rozsah '+k)
  out[k]=x
 for k,v in SELECT.items():
  if out[k] not in v:raise ValueError('Neplatná volba '+k)
 for k in BOOL:
  if type(out[k]) is not bool:raise ValueError('Neplatný přepínač '+k)
 if out['weekly_policy']!='Dosavadní 95 %' and int(out['weekly_start_minute'])==int(out['weekly_end_minute']):raise ValueError('Začátek a konec nočního okna musí být odlišné')
 return out

def own_states(raw,t,opts,settings,cfg=None):
 if cfg is not None:settings=battery_settings(settings,cfg)
 s=copy.deepcopy(raw);prepare(s,t,opts);normalize(s)
 for k in list(s):
  if k.startswith(('input_number.nt_baterie_','input_select.nt_baterie_','input_boolean.nt_baterie_','input_datetime.nt_baterie_','input_boolean.fve_prodej_','input_text.fve_prodej_','input_text.auto_rizeni_','input_text.nt_baterie_','input_boolean.auto_','input_boolean.nabijeni_auta_','input_boolean.domacnost_')):s.pop(k)
 for k,v in settings.items():
  if k=='prodej_kw':v=cap_kw(v)
  if k=='cena_vt':s['input_number.energie_bilance_cena_vt']={'state':str(v),'reported':t};continue
  if k=='auto_doplnit_minuta':s[policy.EXTEND_TIME]={'state':f'{int(v)//60:02}:{int(v)%60:02}:00','reported':t};continue
  d='input_number' if k in NUM else 'input_select' if k in SELECT else 'input_boolean';s[d+'.nt_baterie_'+k]={'state':('on' if v else 'off') if k in BOOL else str(v),'reported':t,'attributes':{}}
 for k in FLAGS:s['input_boolean.'+k]={'state':'off'}
 s[STOP]={'state':'off'};s[n.ENABLE]={'state':'on'}
 s['input_boolean.nt_baterie_casova_pojistka']={'state':'on'}
 s['input_text.nt_baterie_prodej']={'state':'{}'}
 return s

def atomic(path,value):
 path.parent.mkdir(parents=True,exist_ok=True)
 fd,tmp=tempfile.mkstemp(dir=path.parent,prefix=path.name+'.')
 try:
  with os.fdopen(fd,'w',encoding='utf-8') as f:json.dump(value,f,ensure_ascii=False,allow_nan=False);f.flush();os.fsync(f.fileno())
  os.replace(tmp,path)
  fd=os.open(path.parent,os.O_RDONLY);os.fsync(fd);os.close(fd)
 finally:
  if os.path.exists(tmp):os.unlink(tmp)

async def stop_aware_executor(live,fn,*args):
 """Only for read-only computation on private inputs. Never cancel writes/IO.
 A running executor thread may finish later; its result cannot be adopted."""
 signal=getattr(getattr(live,'parent',live),'_stop_signal',None)
 if signal is None:return True,await live.hass.async_add_executor_job(fn,*args)
 if signal.is_set():return False,None
 job=asyncio.ensure_future(live.hass.async_add_executor_job(fn,*args))
 waiter=asyncio.create_task(signal.wait())
 try:
  await asyncio.wait((job,waiter),return_when=asyncio.FIRST_COMPLETED)
  if signal.is_set():return False,None
  return True,job.result()
 finally:
  for future in (job,waiter):
   if not future.done():future.cancel()
  await asyncio.gather(job,waiter,return_exceptions=True)

def equal(a,b):
 x,y=n.number(a),n.number(b);return abs(x-y)<.01 if x is not None and y is not None else str(a)==str(b)

def fresh(s,k,t,age=180):return 0<=t-n.number(s.get(k,{}).get('reported'),-1e20)<=age

def control_ok(s,e,v,t):
 if (e not in CONTROLS and e not in (GRID_AMPS,MAX_AMPS)) or not fresh(s,e,t,CONTROL_MAX_AGE) or state(s,e) in (None,'unknown','unavailable'):return False
 a=s[e].get('attributes',{})
 if e.startswith('number.'):
  unit=a.get('unit_of_measurement')
  if e in POWERS+[EXPORT] and unit not in (None,'W'):return False
  if e in SOCS+[LOW] and unit not in (None,'%'):return False
  if e in (GRID_AMPS,MAX_AMPS) and (a.get('unit_of_measurement')!='A' or n.number(a.get('step'),0)<=0
                       or n.number(a.get('min'),-1)<0 or n.number(state(s,e)) is None):return False
  x=n.number(v);lo=n.number(a.get('min'));hi=n.number(a.get('max'));step=n.number(a.get('step'),1)
  return None not in (x,lo,hi) and lo<=x<=hi and step>0 and abs((x-lo)/step-round((x-lo)/step))<.001
 if e.startswith('select.'):return v in a.get('options',[])
 if e.startswith('switch.'):return v in ('on','off')
 try:dt.time.fromisoformat(v);return True
 except (ValueError,TypeError):return False

def export_ready(s,t,*,charging=False):
 # Battery charging never writes either export control. An explicitly
 # disabled export switch is fine for charging, never for a sale.
 return fresh(s,SOLAR,t,CONTROL_MAX_AGE) and (state(s,SOLAR)=='on' or (charging and state(s,SOLAR)=='off'))

def baseline(s,t,*,charging=False):
 errors=[]
 if any(not control_ok(s,k,state(s,k),t) for k in CONTROLS):errors.append('Neplatné nebo neaktuální ovládací entity Deye')
 if any(state(s,k)!='Disabled' for k in CHARGING):errors.append('Program 1–6 Charging musí být Disabled')
 if state(s,TOU)!='Week' and not (charging and state(s,TOU)=='Disabled' and control_ok(s,TOU,'Week',t)):
  errors.append('Time of Use nelze přepnout na Week' if charging else 'Time of Use musí být Week')
 if not export_ready(s,t,charging=charging):errors.append('Export Surplus není potvrzen')
 if not 0<=n.number(state(s,EXPORT),-1)<=LIMIT_W:errors.append('Výchozí exportní limit mimo smluvní strop 4600 W')
 if not 0<=n.number(state(s,LOW),-1)<=100:errors.append('Výchozí Low SOC mimo rozsah registru')
 return errors

def valid_plan(plan,t):
 if plan.get('analysis_only'):return False
 ws=plan.get('windows')
 if not isinstance(ws,list) or not ws or len(ws)>200:return False
 last=-1
 for w in ws:
  if not isinstance(w,dict) or w.get('analysis_only'):return False
  a,b,p=n.number(w.get('start')),n.number(w.get('end')),n.number(w.get('power'))
  if None in (a,b,p) or a<last-0.01 or a>=b or p<0 or w.get('mode') not in ('hold','charge','sell'):return False
  if w['mode']=='charge' and not 0<=n.number(w.get('end_soc'),-1)<=99:return False
  if w['mode']=='charge' and 'charge_command_ceiling_kw' in w:
   ceiling=n.number(w['charge_command_ceiling_kw']);
   if ceiling is None or not p<=ceiling<=15 or ceiling<=0:return False
  last=b
 return last>t

def trusted_prices(s, t):
 # Current feed takes precedence; a day-ahead feed may be older by design.
 sources = ((PRICE, PRICE_MAX_AGE),
            ('sensor.tomorrow_sell_electricity_15min_order', TOMORROW_PRICE_MAX_AGE))
 return n.price_data({key: s[key] for key, limit in sources
                      if key in s and fresh(s, key, t, limit-1)})


def action_for(plan,s,raw,t,settings,*,continuing=False,standalone=False):
 from .own_plan import runtime_view
 plan=runtime_view(plan,t)
 w=policy.active(plan,t);mode=w.get('mode');b=charge.read(s,t)
 if plan.get('analysis_only') or w.get('analysis_only'):return None,'Experimentální prodejní varianta není povolena pro řízení'
 from .own_plan import approved_window
 own=approved_window(plan,w,t)
 info=plan.get('own_plan')
 if info is not None:
  if not isinstance(info,dict) or info.get('approved') is not True:return None,'Vlastní plán není potvrzen'
  if mode in ('charge','sell') and info.get('start',0)<=t<info.get('end',0) and not own:return None,'Akce mimo schválené vlastní intervaly'
 if not w or mode not in ('charge','sell') or (w.get('conditional') and not own) or w.get('manual'):return None,'Čekám podle schváleného plánu'
 # Only standalone battery execution has checked ownership for live NT alone.
 direct_charge=standalone and mode=='charge'
 if not direct_charge:
  h=n.hdo_info(s,t)
  if not h['valid'] or h['conflict'] or validity(s,t,h,{}) or state(raw,n.NT) not in ('on','off') or any(state(raw,k) in (None,'unknown','unavailable') for k in (n.HDO_SCHEDULE,n.HDO_VALID)):return None,'HDO: čekám na platné údaje; plán zachován'
 if any(not control_ok(raw,k,state(raw,k),t) for k in CONTROLS) or not export_ready(raw,t,charging=direct_charge):return None,'Neaktuální nebo neplatný registr Deye'
 if not b['fresh'] or b['soc'] is None or not 0<=b['soc']<=100 or b['bms_kw'] is None:return None,'Chybí platné SOC/BMS'
 prices=trusted_prices(s,t)
 spot=prices.get(dt.datetime.fromtimestamp(int(t//900)*900,n.TZ).isoformat())
 # Fixed-tariff AI charging can run without the current export quote.
 # Own intervals and sales keep their live price check. Trade policy follows.
 if spot is None and (mode=='sell' or own):return None,'Chybí aktuální ověřená cena'
 if mode=='sell' and spot<0:return None,'Záporná aktuální výkupní cena'
 block=policy.runtime_block(plan,s,prices,t)
 if block:return None,block
 if mode=='charge':
  if plan.get('__weekly_block__') and not own:return None,plan['__weekly_block__']
  if own and 'charge_intents' in info and not w.get('runtime_intent'):return None,'Mimo schválené nabíjecí okno NT'
  _,interval=native.current_tariff(raw,t)
  if not interval:return None,'Čekám na potvrzený NT a platný odpočet HDO'
  nt_start,nt_end=interval
  if not direct_charge:nt_end=min(nt_end,h['expiry'])
  deadline=nt_end-settings['pred_koncem_nt']*60
  if deadline<=t:return None,'Konec nabíjení před koncem NT'
  target=99 if own else min(99,math.ceil(n.number(w.get('end_soc'),-1)))
  if target<=b['soc']:return None,'Cíl nabíjení dosažen'
  if target<n.number(state(raw,LOW),100)!=99:return None,'Cíl nabíjení je pod Low SOC'
  if b['bms_kw']<.1:return None,'BMS nepovoluje výkon alespoň 100 W'
  # Old approved windows stay locked to their original power; newly generated
  # ones explicitly approve a conservative cost ceiling independent of estimate.
  ceiling=n.number(w.get('charge_command_ceiling_kw',w.get('power')),0)
  if w.get('charge_command_ceiling_kw') is not None and not 0<ceiling<=15:return None,'Neplatný schválený nabíjecí strop'
  if own:
   # New own intents approve the configured ceiling, not the forecast or
   # the old snapshot's car/BMS restriction. Legacy own plans keep time bounds.
   ceiling=w['charge_command_ceiling_kw'] if w.get('runtime_intent') else settings['nabijeni_kw']
  power=min(settings['nabijeni_kw'],ceiling,b['bms_kw'])
  if power<.1:return None,'Schválený nabíjecí výkon je menší než 100 W'
  device=charge.device_ceiling(raw,POWERS,power,t)
  registers=charge.register_power(raw,POWERS,device,t)
  if registers is None:return None,'Neplatný rozsah nebo krok nabíjecích registrů'
  power_values,power=registers
  # The device-side timer ends independently of HA; never extend beyond approved end.
  end=min(w['end'],deadline)
  # Deye stores only HH:MM. A whole-minute HDO countdown makes the
  # reconstructed deadline oscillate by up to 59s within that same minute.
  # Use the earlier physical boundary both for writes and revalidation.
  end=math.floor(end/60)*60
  start=max(w['start'],nt_start) if nt_start is not None else w['start']
  if end<=t:return None,'Skončilo časové okno Deye'
  if not continuing and end-t<180:return None,'Na zahájení nabíjení zbývají méně než 3 minuty'
  layout=charge.time_layout(start,end,t)
  if layout is None:return None,'Nelze vytvořit bezpečné časové okno'
  vals={**{e:state(raw,e) for e in SOCS},**power_values,TOU:'Week',GRID:'on'}
  for i,(clock,ch) in enumerate(layout,1):
   vals[prog(i,'time')]=clock;vals[prog(i,'charging')]=ch
   if ch=='Grid':vals[prog(i,'soc')]=target
  return dict(mode=mode,end=end,key=f'{w["start"]}:{w["end"]}',values=vals,target=target,kw=power),'Nabíjení'
 # Preserve physical Low SOC and use live BMS discharge limit. No discharge limit is ever increased.
 a=s.get(n.SOC,{}).get('attributes',{}); amps=n.number(a.get('BMS Discharging Current'));volts=b['voltage_v']; maxa=n.number(a.get('BMS Max Discharging Current'))
 if amps is None or maxa is None or volts is None or min(amps,maxa)<=0:return None,'BMS nepovoluje vybíjení'
 load=measured(s,POWER['house'],t)
 if load is None:return None,'Chybí měření spotřeby domu pro prodej'
 floor=max(n.number(plan.get('sale_floor'),100),ai_engine.sale_floor(s),n.number(state(raw,LOW),100))
 kw=min(cap_kw(settings['prodej_kw']),cap_kw(settings['prodej_kw']) if own else n.number(w.get('power'),0),max(0,min(amps,maxa)*volts/1000-max(0,load/1000)))
 step=max(1,n.number(raw[EXPORT]['attributes'].get('step'),1));watts=math.floor(kw*1000/step)*step
 if own:
  attrs=raw[EXPORT]['attributes'];lo=n.number(attrs.get('min'));hi=n.number(attrs.get('max'));step=n.number(attrs.get('step'))
  if None in (lo,hi,step) or not 0<=lo<=hi or step<=0 or min(hi,kw*1000)<lo:return None,'Neplatný rozsah exportního registru'
  watts=lo+math.floor((min(hi,kw*1000)-lo)/step+1e-10)*step
 if b['soc']<=floor+1 or watts<100 or w['end']-t<90:return None,'Prodej: nedostatek energie nebo času'
 return dict(mode=mode,end=w['end'],key=f'{w["start"]}:{w["end"]}',values={LOW:math.ceil(floor),EXPORT:watts},target=floor,kw=watts/1000),'Prodej'

class Live:
 def __init__(self,co,folder):
  self.co=co;self.hass=co.hass;self.folder=Path(folder);self.path=self.folder/'live_state.json';self.model_path=self.folder/'learned_model.json';self.event_path=self.folder/'live_events.jsonl';self.gate=asyncio.Lock();self.preview=None;self.generation=0;self.task=None;self.closing=False;self.error='';self.status='STOP – bez zápisu';self.pending=None;self.corrupt=False;self._last_transition=None;self._restore_retry={};self.maintenance_result=None;self.backup_busy=False;self.maintenance_fault=False
  self.preheat_enabled=False
  self._stop_requests=0;self._stop_signal=asyncio.Event();self._wake=asyncio.Event();self._shutting_down=False
  self.data={'version':VERSION,'mode':'STOP','settings':None,'plan':{},'snapshot':{},'phase':'idle','done':[]}
  if self.path.exists():
   try:
    old=json.loads(self.path.read_text());
    if not isinstance(old,dict) or old.get('mode') not in ('SIM','STOP','LIVE') or not isinstance(old.get('snapshot'),dict):raise ValueError('invalid journal')
    # Earlier snapshots never owned grid current. Extend only their canonical mapping.
    if isinstance(old.get('device_registers'),dict) and GRID_AMPS not in old['snapshot']:
     old['device_registers'].setdefault(GRID_AMPS,GRID_AMPS)
    if isinstance(old.get('device_registers'),dict) and MAX_AMPS not in old['snapshot']:
     old['device_registers'].setdefault(MAX_AMPS,MAX_AMPS)
    former_mode=old['mode']
    saved_modes=old.get('mode_config',MODE_DEFAULT)
    clean_modes(saved_modes)
    pending=old.get('pending')
    if pending is not None and (not isinstance(pending,dict) or not {'entity','value','at'}<=pending.keys() or not isinstance(pending['entity'],str) or pending['entity'] not in old['snapshot'] or n.number(pending['at']) is None):raise ValueError('pending without valid recovery snapshot')
    if old.get('phase') not in ('idle','prepare','enable','run','restore','charge','sell','wait','cooldown',None):raise ValueError('unknown journal phase')
    from .tuv_control import recovery as tuv_recovery
    tuv_recovery(old)
    if former_mode=='SIM':
     # Preserve the old plan privately, but never turn a historical simulated
     # transaction into a physical recovery or an approved production plan.
     if old['snapshot'] or pending or old.get('tuv_owned') or old.get('native_cancelled_writes'):
      raise ValueError('Historical non-physical journal contains an ambiguous recovery')
     archive=self.folder/'backup'/('controller_before_production_'+digest(old)[:16]+'.json')
     if not archive.exists():atomic(archive,old)
     old.update(mode='STOP',plan={},plan_id=None,run_id=None,done=[],native_memory={},adaptive_runtime={},phase='idle')
     old.pop('action',None);old.pop('restart_resume',None)
    # Persist only the last genuine native production intent, never a historic SIM.
    resume=old.get('native') is True and not self.co.journal.options.get('paired',True) and (old['mode']=='LIVE' or old.get('restart_resume') is True)
    if former_mode=='SIM':resume=False
    if resume:old['restart_resume']=True
    else:old.pop('restart_resume',None)
    self.data.update(old);self.data['version']=VERSION;self.pending=pending
    if self.data.get('tuv_b2_mode')=='Manuál':self.data['tuv_b2_mode']='Vypnuto'
    if old.get('tuv_owned'):self.data['mode']='STOP';self.status='Restart – TUV obnova bez startu'
    if old.get('mode')=='LIVE' or old.get('snapshot'):
     self.data['mode']='STOP';self.data['phase']='restore' if old.get('snapshot') else 'idle';self.status='Restart – obnova zařízení' if old.get('snapshot') else 'STOP – bez zápisu'
     for key in ('native_stop_since','native_stop_report','native_disable_since'):self.data.pop(key,None)
    elif old.get('mode')=='STOP':self.status='STOP – bez zápisu'
    if resume:self.status='Zapnuto – čekám na obnovení řízení po restartu'
   except Exception:self.error='Nečitelný live_state.json; obnovu nelze potvrdit';self.data['mode']='STOP';self.corrupt=True
  if getattr(co.journal,'restore_fault',None):
   self.maintenance_fault=True
   self.error=self.error or co.journal.restore_fault
   self.data.update(mode='STOP',phase='restore' if self.data.get('snapshot') else 'idle');self.data.pop('restart_resume',None)
 async def persist(self):
  if self.data.get("mode")!="LIVE":self.preheat_enabled=False
  if self.corrupt:raise ValueError('Poškozený žurnál se nesmí přepsat')
  self.data['pending']=copy.deepcopy(self.pending)
  journal=self.co.journal
  if getattr(journal,'revisions',None) is None or (getattr(journal,'storage_fault',None) and self.data['mode']=='STOP'):
   await self.hass.async_add_executor_job(atomic,self.path,copy.deepcopy(self.data));return
  from .storage_runtime import save_checkpoint
  try:
   await self.hass.async_add_executor_job(save_checkpoint,journal,self.path,copy.deepcopy(self.data),self.settings(),self.mode_config())
  except Exception as exc:
   journal.storage_fault='Zápis revize/checkpointu: '+str(exc)
   self.data['mode']='STOP';self.data['phase']='restore' if self.data.get('snapshot') else 'idle'
   self.error=journal.storage_fault;self.data.pop('restart_resume',None)
   # Preserve the physical recovery journal even when SQLite cannot commit.
   await self.hass.async_add_executor_job(atomic,self.path,copy.deepcopy(self.data))
   raise OSError(self.error) from exc
 async def notify_phone(self,title,message):
  target=self.co.journal.options.get('notify_service','')
  if not isinstance(target,str) or not target.startswith('notify.mobile_app_'):return False
  service=target.split('.',1)[1]
  notice=evidence.PHONE.get(title)
  if not notice:
   scope=next((k for k,v in self.data.get('native_memory',{}).get('notices',{}).items() if v==message),'alert')
   notice='action_fault' if scope.startswith('fault:') else scope
  try:
   if not self.hass.services.has_service('notify',service):raise ValueError('Služba telefonu není dostupná')
   await asyncio.wait_for(self.hass.services.async_call('notify',service,{'title':'Smart Energy AI – '+title,'message':message},blocking=True),timeout=5)
   await self.event('phone_notification',title='Smart Energy AI – '+title,message=message,
                    channel='phone',delivered=True,reason_code=notice,reason=title)
   return True
  except Exception as exc:
   await self.event('phone_notification_error',title='Smart Energy AI – '+title,message=message,
                    channel='phone',delivered=False,reason_code=notice,reason=str(exc))
   return False
 async def event(self,kind,**data):
  level='ERROR' if kind=='error' else 'WARNING' if kind in ('restore_retry','phone_notification_error') or (kind=='transition' and ('KRITICKÉ' in str(data.get('status','')) or data.get('error'))) else 'INFO'
  rec={'version':VERSION,'ts':time.time(),'event':kind,'level':level,'plan_id':self.data.get('plan_id'),'run_id':self.data.get('run_id'),'mode':self.data['mode'],'phase':self.data['phase'],**data}
  try:
   if kind in ('error','phone_notification_error','restore_retry','deye_write_error','native_action_fault','native_notice','backup_error','manual_recalculate_finalize_error'):
    rec.update(evidence.exception_fields())
   try:evidence.enrich(self,rec)
   except Exception as exc:
    # Preserve the original audit even when a diagnostic reading fails.
    rec['evidence_error']=evidence.exception_fields(exc)
   await self.hass.async_add_executor_job(append_log,self.folder,'live_events.jsonl',rec)
   return True
  except Exception:
   logging.getLogger(__name__).exception('Live journal write failed');return False
 def raw(self):return self.co.collect(extra=True)
 async def weekly_plan(self,raw,t):
  # Read-only gate shared by LIVE and final write revalidation. Never
  # rewrite the approved plan, never authorize new actions from the model.
  from .engine import weekly_charge
  plan=self.data.get('plan',{});w=policy.active(plan,t);settings=self.settings()
  if not w.get('weekly_charge') or not w.get('reserve_charge') or settings.get('nt_do99',True) or (settings.get('weekly_policy',weekly_charge.LEGACY)==weekly_charge.LEGACY and not w.get('weekly_policy')):return plan
  s=own_states(raw,t,self.co.journal.options,settings,self.mode_config());h=n.hdo_info(s,t)
  model,source=await self.hass.async_add_executor_job(self.co.journal.model)
  reason='Model týdenního SOC nedostupný' if 'bez přepsání' in source else weekly_charge.guard(w,s,model,t,h if self.co.journal.options.get('hdo_source')!='manual' else None)
  return dict(plan,__weekly_block__=reason) if reason else plan
 def health_errors(self):
  check=getattr(self.co,'production_blockers',None)
  return [x for x in check() if not x.startswith('AI model: ')] if callable(check) else []
 def ai_health_errors(self):
  check=getattr(self.co,'production_blockers',None)
  return [x for x in check() if x.startswith('AI model: ')] if callable(check) else []
 def settings(self):
  if self.data.get('settings'):return clean_settings(self.data['settings'])
  opts=self.co.journal.options
  if not opts.get('paired',True):
   values={k:v for k,v in opts.items() if k in NUM}
   # Old profiles can have limits outside the stricter LIVE schema.
   # Never silently arm or clamp those values; require an explicit settings save.
   try:return clean_settings(values)
   except ValueError:return dict(DEFAULT)
  return dict(DEFAULT)
 def mode_config(self):return clean_modes(self.data.get('mode_config',MODE_DEFAULT))
 def native_profile(self):return not self.co.journal.options.get('paired',True)
 def owns_device(self,raw):
  from .device_profile import aliases
  actual=aliases(self.co.journal.options)
  if not self.data.get('native'):
   # Only a persisted physical recovery from an earlier integration can
   # use canonical registers. No former automation or helper is required.
   return (self.data['mode']=='STOP' and self.data.get('phase')=='restore' and
           bool(self.data.get('snapshot')) and all(k==v for k,v in actual.items()))
  saved=self.data.get('device_registers')
  # Old recovery journals used only the canonical IDs. Never restore through
  # a changed mapping after a restart or an external edit to HA options.
  if (self.data.get('snapshot') or self.data['mode']=='LIVE' or self.restart_pending) and (saved is None and any(k!=v for k,v in actual.items()) or saved is not None and actual!=saved):return False
  return native.ownership(raw,self.co.journal.options)
 def valid_control(self,raw,e,v,t):return native.control_ok(raw,e,v,t) if self.data.get('native') else control_ok(raw,e,v,t)
 def deviation_status(self):
  from .engine.energy_adaptive import deviation_view
  return deviation_view(self.data.get('adaptive_runtime',{}),time.time()) if self.data['mode']=='LIVE' else {}
 def preparing_charge(self):
  return (self.data['mode']=='LIVE' and self.data.get('native') and
          self.data.get('phase') in ('prepare','enable') and
          (self.data.get('action') or {}).get('kind') in ('charge','charge_car'))
 def charge_stage(self):
  if not self.preparing_charge():return self.status
  label='Příprava nabíjení' if self.data['phase']=='prepare' else 'Povolení nabíjení'
  if self.pending:
   register=self.pending['entity']
   mapped=(self.data.get('device_registers') or {}).get(register,register)
   return f"{label} – čekám na potvrzení {mapped} = {self.pending['value']}"
  action=self.data['action']
  if 'timer_prepared_at' in action and not action.get('timer_checked'):
   attempt=native.timer_retry_count(self.data.get('native_memory',{}),time.time())
   if attempt:return f'Deye – opakování {attempt}/{native.TIMER_RETRIES}, ověřuji šest časů před Grid ({native.TIMER_SETTLE_S} s)'
   return 'Deye – čekám na nový odečet šesti časů před Grid'
  return label+' – čekám na ověření střídače'
 @property
 def restart_pending(self):return self.data.get('restart_resume') is True and not self.corrupt and not self.maintenance_fault
 @property
 def enabled_mode(self):return 'LIVE' if self.restart_pending else self.data['mode']
 def public(self):
  from .tuv_control import status as tuv_status
  return dict(preheat=native.preheat.status(self),grid_control=self.data.get('native_memory',{}).get('grid_control'),last_overlap=self.data.get('last_overlap'),register_issues=native.register_issues(self),car_configured=bool(self.co.journal.options.get('wallbox') or self.co.journal.options.get('vehicle')),stop_requested=self.stop_requested,tuv=tuv_status(self),tuv_recovery_pending=bool(self.data.get('tuv_owned')),export_limit=dict(configuration=export_configuration(self.settings(),self.mode_config()),measurement=copy.deepcopy(getattr(self.co.journal,'export_alert_state',None))),deviation=self.deviation_status(),layout=copy.deepcopy((getattr(self.co.journal,'config_cache',None) or {}).get('layout',{})),layout_revision=getattr(self.co.journal,'config_revision',None),backup_busy=self.backup_busy,replan_pending=self.data['mode']=='LIVE' and self.data.get('adaptive_runtime',{}).get('manual_request') is not None,replan_result=self.data.get('adaptive_runtime',{}).get('manual_result'),car_flow_confirmed=bool(self.data.get('car_flow_confirmed')),configuration_pending=getattr(self.co,'configuration_pending',False),corrupt=self.corrupt,command_pending=bool(self.pending),adaptive_status=self.data.get('adaptive_status','Čekám na podmínky'),active_action={k:v for k,v in (self.data.get('action') or {}).items() if k in ('kind','owners','end','target','kw')},last_sale_end=self.data.get('last_sale_end'),native_profile=self.native_profile(),native_ready=native.ownership(self.raw(),self.co.journal.options) if self.native_profile() else False,native_active=bool(self.data.get('native')),maintenance_result=self.maintenance_result,owners=(self.data.get('action') or {}).get('owners',[]),mode_config=self.mode_config(),battery_ai=battery_policy_status(self.settings(),self.mode_config()),mode_schema={'number':MODE_NUM,'boolean':MODE_BOOL,'labels':MODE_LABELS,'names':MODE_NAMES},mode=self.enabled_mode,restart_pending=self.restart_pending,phase=self.data['phase'],status=self.charge_stage(),error=self.error,settings=self.settings(),preview=self.preview,plan_id=self.data.get('plan_id'),plan=self.data.get('plan',{}),recovery_pending=bool(self.data.get('snapshot') or self.data.get('tuv_owned') or self.restart_pending),version=VERSION,settings_schema={'number':NUM,'select':SELECT,'boolean':BOOL,'presentation':presentation_schema()})
 async def start(self):
  if not self.error:
   try:await self.persist()
   except OSError as exc:self.error='Žurnál nelze uložit: '+str(exc);self.data['mode']='STOP'
  background=getattr(self.hass,'async_create_background_task',None)
  self.task=background(self.loop(),'smart_energy_ai_live') if background else self.hass.async_create_task(self.loop())
 def telemetry(self):
  action=self.data.get('action') or {}
  return dict(plan_id=self.data.get('plan_id'),run_id=self.data.get('run_id'),
              mode=self.data['mode'],selected_mode=self.enabled_mode,restart_pending=self.restart_pending,phase=self.data['phase'],status=self.charge_stage(),
              error=self.error,action=action.get('kind') if action.get('mode')=='native' else action.get('mode'),target=action.get('target'),
              owners=action.get('owners',[]),native=bool(self.data.get('native')),kw=action.get('kw'),recovery_pending=bool(self.data.get('snapshot') or self.data.get('tuv_owned')))
 async def publish_transition(self):
  current=self.telemetry()
  self.co.journal.mode_config=self.mode_config()
  self.co.journal.live_context=current
  self.co.journal.runtime_mode=current['mode']
  self.co.journal.live_action=('charge' if current['action']=='charge_car' else current['action']) if current['mode']=='LIVE' and current['phase']=='run' else 'idle'
  plan_id=current['plan_id']
  if plan_id and (self.co.journal.live_plan or {}).get('id')!=plan_id:
   self.co.journal.live_plan=dict(id=plan_id,plan=copy.deepcopy(self.data.get('plan',{})),settings=copy.deepcopy(self.settings()),version=VERSION)
  if current!=self._last_transition:
   previous=self._last_transition;self._last_transition=copy.deepcopy(current)
   await self.event('transition',**{k:v for k,v in current.items() if k not in ('plan_id','run_id')})
   if current['recovery_pending'] and ('KRITICKÉ' in self.status or self.error):
    try:
     from homeassistant.components import persistent_notification
     await persistent(self.hass,'recovery_alert',self.status+' '+self.error,title='Smart Energy AI – obnova',notification_id='smart_energy_ai_live_fault',live=self)
    except (ImportError,AttributeError):pass
    except Exception:logging.getLogger(__name__).exception('Upozornění o obnově se nepodařilo vytvořit')
 async def loop(self):
  while not self.closing:
   async with self.gate:
    if self.closing:return
    try:
     await self.tick()
     await self.publish_transition()
     audit=getattr(self.co,'audit',None)
     if audit is not None:
      await audit.record(self.hass,'controller_cycle','DEBUG',mode=self.data['mode'],phase=self.data['phase'],status=self.charge_stage(),plan_id=self.data.get('plan_id'),run_id=self.data.get('run_id'),action=self.data.get('action'),pending=self.pending,recovery_pending=bool(self.data.get('snapshot') or self.data.get('tuv_owned')),error=self.error)
    except asyncio.CancelledError:raise
    except Exception as exc:
     if self.error!='Chyba řadiče: '+str(exc):logging.getLogger(__name__).exception('Chyba cyklu řadiče')
     self.error='Chyba řadiče: '+str(exc)
     self.data['mode']='STOP';self.data.pop('restart_resume',None)
     self.data['phase']='restore' if self.data.get('snapshot') else 'idle'
     try:await self.persist()
     except Exception:logging.getLogger(__name__).exception('Nepodařilo se uložit STOP; záloha může vyžadovat ruční obnovu')
     await self.event('error',reason_code='controller_error',message=self.error)
     await self.publish_transition()
     try:
      from homeassistant.components import persistent_notification
      await persistent(self.hass,'controller_error',self.error,title='Smart Energy AI – STOP / kontrola obnovy',notification_id='smart_energy_ai_live_fault',live=self)
     except (ImportError,AttributeError):pass
     except Exception:logging.getLogger(__name__).exception('Upozornění STOP se nepodařilo vytvořit')
   # For an active charge setup, progress on confirmed register changes.
   # The event only wakes the loop. send() still checks value and timestamp.
   delay=1 if self.preparing_charge() and not self.pending else 5
   try:await asyncio.wait_for(self._wake.wait(),timeout=delay)
   except asyncio.TimeoutError:pass
   self._wake.clear()
 async def backup_command(self,body):
  cmd=body['command']
  if body.get('confirm')!=cmd:raise ValueError('Nutné potvrzení zálohy')
  async with self.gate:
   if self.closing or self.backup_busy or self.corrupt or self.maintenance_fault or self.data.get('tuv_owned'):raise ValueError('Záloha není nyní dostupná')
   settings=copy.deepcopy(self.settings());cfg=copy.deepcopy(self.mode_config())
   self.backup_busy=True
  try:
   # Do not keep the physical controller gate while writing archives.
   if cmd=='data_backup':
    from .data_backup import maintenance
    result=await self.hass.async_add_executor_job(maintenance,self.co.journal,'backup',settings,cfg)
    path=result['path']
   else:
    from .model_store import maintenance
    path=await self.hass.async_add_executor_job(maintenance,self.co.journal,'backup')
   self.maintenance_result={'command':cmd,'path':str(path)}
   await self.event(cmd,path=Path(path).name)
  except Exception as exc:
   await self.event('backup_error',command=cmd,reason=str(exc));raise
  finally:self.backup_busy=False
  return self.public()
 @property
 def stop_requested(self):
  return bool(getattr(self,'_stop_requests',0)) or bool(getattr(getattr(self,'parent',None),'stop_requested',False))
 async def shutdown(self):
  # HA shutdown is not the user's STOP. Save the previous selection before
  # best-effort recovery and prevent restarting in the terminating HA process.
  self._shutting_down=True
  if self.enabled_mode=='LIVE' or self.data.get('snapshot') or self.data.get('tuv_owned') or self.pending:
   await self.command({'command':'stop'},_restart=True)
 async def command(self,body,*,_restart=False):
  cmd=body.get('command')
  central=cmd in ('stop','stop_all_modes')
  if not central:
   if self.stop_requested or self._shutting_down:raise ValueError('STOP požadován nebo HA se ukončuje')
   return await self._command(body)
  # No await before latching STOP. Do not mutate the active transaction while
  # the gate is held by a service call or checkpoint.
  self._stop_requests+=1;self._stop_signal.set();self._wake.set()
  self.generation+=1;self.preview=None
  async def finish():
   try:return await self._command(body,_restart=_restart)
   finally:
    self._stop_requests-=1
    if not self._stop_requests:self._stop_signal.clear()
    self._wake.set()
  task=asyncio.create_task(finish())
  # HTTP disconnect/cancellation must not revoke an accepted STOP.
  def report(done):
   if not done.cancelled() and done.exception() is not None:
    logging.getLogger(__name__).error('STOP nebylo možné potvrdit: %s',done.exception())
  task.add_done_callback(report)
  result=await asyncio.shield(task)
  result['stop_requested']=self.stop_requested
  return result
 async def _command(self,body,*,_restart=False):
  cmd=body.get('command')
  if cmd=='set_battery_mode' and body.get('value')=='off':
   cmd='set_mode_enabled'
   body=dict(body,command=cmd,key='battery_ai',value=False)
  if cmd in ('data_backup','model_backup'):return await self.backup_command(body)
  if self.restart_pending and cmd in ('start','preview','settings','set_parameter','mode_settings','set_mode_parameter','set_battery_mode','data_restore','model_restore','model_reset','live_recalculate'):
   raise ValueError('Zapnuto – probíhá obnovení řízení po restartu')
  if self.maintenance_fault and cmd not in ('stop','stop_all_modes','stop_battery_modes','stop_car_modes','stop_house_modes'):raise ValueError('Nedokončená obnova dat; znovu načti integraci a ověř diagnostiku')
  if cmd in ('preview','start') and self.health_errors():
   raise ValueError('Self-check blokuje LIVE: '+'; '.join(self.health_errors()))
  if cmd in ('preview','start') and getattr(self.co,'configuration_pending',False):
   raise ValueError('Konfigurace se mění; nejprve znovu načti integraci')
  if cmd in ('preview','start') and getattr(self.co,'_missing_config',None) and self.mode_config()['enabled']['battery_ai']:
   raise ValueError('Chybí povinné nastavení: '+', '.join(self.co._missing_config))
  if cmd in ('preview','start'):
   async with self.gate:
    if self.closing or self.stop_requested:raise ValueError('Integrace se ukončuje nebo STOP požadován')
    if self.data['mode']=='LIVE' or self.data.get('snapshot') or self.data.get('tuv_owned'):raise ValueError('Nejdřív STOP a obnova')
    if not self.native_profile() or self.pending or self.backup_busy or self.corrupt or self.data.get('native_cancelled_writes') or self.data.get('phase')=='restore':raise ValueError('Zapnutí vyžaduje samostatný řadič a dokončenou obnovu')
    settings=copy.deepcopy(self.settings());raw=self.raw();t=time.time();opts=copy.deepcopy(self.co.journal.options);generation=self.generation;cfg=self.mode_config()
   result=await self.hass.async_add_executor_job(self.co.journal.activation_preview,raw,t,opts,settings,cfg)
   async with self.gate:
    if self.closing or self.stop_requested or self.health_errors() or getattr(self.co,'configuration_pending',False) or generation!=self.generation or settings!=self.settings() or cfg!=self.mode_config() or self.data['mode']=='LIVE' or self.data.get('snapshot'):raise ValueError('Stav se změnil, přepočítejte znovu')
    self.preview=result;await self.event('preview',plan=result)
    if cmd=='preview':return self.public()
  async with self.gate:
   if self.closing:raise ValueError('Integrace se ukončuje')
   if self.stop_requested and cmd not in ('stop','stop_all_modes'):raise ValueError('STOP požadován; dokonči obnovu')
   if cmd in ('stop','stop_all_modes'):
    if self.preheat_enabled:
     self.preheat_enabled=False
     await self.event('preheat_changed',enabled=False,season=native.preheat.season(self),reason_code='restart' if _restart else 'central_stop')
    if _restart and self.enabled_mode=='LIVE' and self.data.get('native') is True and self.native_profile():self.data['restart_resume']=True
    else:self.data.pop('restart_resume',None)
    if cmd=='stop_all_modes':
     cfg=self.mode_config();cfg['enabled']={k:False for k in cfg['enabled']};self.data['mode_config']=cfg
     from .tuv_config import active as tuv_active
     if tuv_active(self.co.journal.options):self.data.update(tuv_b1_enabled=False,tuv_b2_mode='Vypnuto')
    self.generation+=1;self.preview=None
    from .tuv_control import memory as tuv_memory,stop_owned as tuv_stop
    tuv_memory(self).clear()
    cancelled=[]
    ctx=self.data.get('adaptive_runtime',{})
    if ctx.pop('manual_request',None) is not None and ctx.get('manual_request_id'):cancelled.append(ctx['manual_request_id'])
    if ZAPPI in self.data.get('snapshot',{}):
     self.data['action']['zappi_stop']=dict(reason_code='restart' if _restart else 'central_stop',
                                           reason='Ukončení HA' if _restart else 'Centrální STOP')
    if not _restart and self.pending and self.pending.get('entity')==ZAPPI and self.pending.get('restore') and time.time()-self.pending.get('first',self.pending['at'])>=native.ZAPPI_TOTAL_S:
     now=time.time();self.pending.update(first=now,at=now-native.ZAPPI_MODE_S,attempts=0,timeout_logged=False)
     self.data.get('native_memory',{}).get('notices',{}).pop('zappi_stop',None)
    self.data['mode']='STOP';self.data['phase']='restore' if self.data.get('snapshot') else 'idle';self.status='STOP – obnova' if self.data.get('snapshot') or self.data.get('tuv_owned') else 'STOP – bez zápisu';await self.persist();await self.event('shutdown_restart_intent' if _restart else 'stop',restart_resume=self.restart_pending)
    if self.data.get('tuv_owned'):await tuv_stop(self,time.time())
    for ident in set(cancelled):
     try:await self.hass.async_add_executor_job(self.co.journal.finish_manual_request,ident,'cancelled',time.time(),'CENTRÁLNÍ STOP')
     except Exception:await self.event('manual_recalculate_finalize_error',request_id=ident)
   elif cmd=='repair_register':
    await native.repair_register(self,body.get('token'))
   elif cmd=='live_recalculate':
    from .adaptive_runtime import request_manual
    await request_manual(self,time.time())
   elif cmd=='diagnostic_settings':
    values=body.get('settings')
    if not isinstance(values,dict) or set(values)-{'logovani','export_obdobi'}:raise ValueError('Neplatné nastavení diagnostiky')
    if self.corrupt:raise ValueError('Poškozený žurnál')
    changed=clean_settings(dict(self.settings(),**values));previous=self.data.get('settings');self.data['settings']=changed
    try:await self.persist()
    except Exception:self.data['settings']=previous;raise
    self.co.journal.local_settings=changed;self.preview=None;self.generation+=1
    audit=getattr(self.co,'audit',None)
    if audit is not None:audit.level=changed['logovani']
    await self.event('diagnostic_settings',settings={k:changed[k] for k in values})
   elif cmd in ('settings','set_parameter'):
    if getattr(self.co,'configuration_pending',False) or self.corrupt:raise ValueError('Nejprve dokonči konfiguraci nebo obnovu')
    running=self.data['mode']=='LIVE' and self.data.get('native')
    if self.error or not running and (self.data['mode']=='LIVE' or self.pending or self.data.get('snapshot') or self.data.get('tuv_owned') or self.data.get('phase')=='restore'):raise ValueError('Nejprve dokonči obnovu řízení')
    if cmd=='set_parameter':
     if body.get('key') not in DEFAULT:raise ValueError('Neznámý parametr')
     changed=clean_settings(dict(self.settings(),**{body['key']:body.get('value')}))
    else:
     values=body.get('settings')
     if not isinstance(values,dict):raise ValueError('Neplatné nastavení')
     changed=clean_settings(dict(self.settings(),**values))
    current=self.settings()
    diff={k for k,v in changed.items() if v!=current.get(k)}
    owners=set((self.data.get('action') or {}).get('owners',[]))
    if 'battery_ai' in owners and diff-{'tyden95','logovani','export_obdobi'}:
     raise ValueError('Pro změnu parametrů probíhající akce vypni pouze Baterii AI.')
    previous=self.data.get('settings');self.data['settings']=changed
    try:await self.persist()
    except Exception:self.data['settings']=previous;raise
    self.co.journal.local_settings=changed;self.co.journal.force=True;self.generation+=1;self.preview=None
    audit=getattr(self.co,'audit',None)
    if audit is not None:audit.level=changed['logovani']
    await self.event('settings',settings=self.settings())
   elif cmd=='preheat':
    await native.preheat.change(self,body)
   elif cmd in ('set_mode_enabled','set_mode_parameter','mode_settings','set_battery_mode','stop_car_modes','stop_house_modes','stop_battery_modes'):
    if getattr(self.co,'configuration_pending',False) and not cmd.startswith('stop_') and not (cmd=='set_mode_enabled' and body.get('value') is False):raise ValueError('Nejprve dokonči konfiguraci')
    if self.pending and (cmd=='set_battery_mode' or cmd=='set_mode_enabled' and body.get('value') is True):raise ValueError('Nejprve dokonči probíhající povel')
    if self.error or self.corrupt:raise ValueError('Nejdříve vyřeš chybu')
    in_live=self.enabled_mode=='LIVE'
    if (self.data.get('snapshot') or self.data.get('tuv_owned')) and not in_live:raise ValueError('Nejdříve dokonči obnovu')
    if in_live and not self.data.get('native'):raise ValueError('Vyžadován samostatný řadič')
    if not in_live and cmd in ('mode_settings','set_mode_parameter') and (self.pending or self.data.get('phase')=='restore'):raise ValueError('Nejprve dokonči obnovu')
    cfg=self.mode_config()
    if cmd=='stop_car_modes' and self.preheat_enabled:
     await native.preheat.change(self,dict(enabled=False),'mode_disabled')
    if cmd.startswith('stop_'):
     for k in cfg['enabled']:
      if (cmd=='stop_car_modes' and k.startswith('auto_')) or (cmd=='stop_house_modes' and not k.startswith('auto_')) or (cmd=='stop_battery_modes' and k in ('battery_ai','manual_charge')):cfg['enabled'][k]=False
    elif cmd=='set_battery_mode':
     cfg=change_battery_mode(cfg,body.get('value'))
    elif cmd=='mode_settings':
     values=body.get('parameters')
     if not isinstance(values,dict) or ('battery_ai_policy' in values and values['battery_ai_policy']!=cfg['parameters']['battery_ai_policy']):raise ValueError('Změna strategie pouze přes režim Baterie AI')
     cfg=clean_modes({'enabled':cfg['enabled'],'parameters':dict(cfg['parameters'],**values)})
    else:
     group='enabled' if cmd=='set_mode_enabled' else 'parameters'
     key=body.get('key')
     if key not in cfg[group] or key=='battery_ai_policy':raise ValueError('Neznámý parametr režimu')
     cfg=change_mode(cfg,group,key,body.get('value'))
    if cmd in ('mode_settings','set_mode_parameter'):
     old=self.mode_config()['parameters']
     diff={k for k,v in cfg['parameters'].items() if v!=old.get(k)}
     for owner in (self.data.get('action') or {}).get('owners',[]):
      prefix={'manual_charge':'charge','manual_sale':'sale'}.get(owner,owner)+'_'
      if any(k.startswith(prefix) for k in diff):raise ValueError(('Dokončuje se obnova režimu ' if self.data.get('phase')=='restore' else 'Nejdřív vypni pouze režim ')+MODE_LABELS[owner])
    if in_live and (cmd=='set_mode_enabled' and body.get('value') is True or cmd=='set_battery_mode' and cfg['enabled']['battery_ai']):
     if self.health_errors():raise ValueError('Self-check blokuje aktivaci')
     if self.data.get('phase')=='restore' or self.pending:raise ValueError('Nejprve dokončete probíhající povel nebo obnovu')
     errs=native.errors(self.raw(),time.time(),self.co.journal.options,cfg)
     if errs:raise ValueError('; '.join(errs))
    before=self.data.get('mode_config');previous_memory=copy.deepcopy(self.data.get('native_memory',{}));previous_adaptive=copy.deepcopy(self.data.get('adaptive_runtime',{}));self.data['mode_config']=cfg
    if (cmd=='set_mode_enabled' and body.get('value') is True) or (cmd=='set_battery_mode' and cfg['enabled']['battery_ai']):
     key='battery_ai' if cmd=='set_battery_mode' else body['key']
     mem=self.data.setdefault('native_memory',{});mem.get('faulted_modes',{}).pop(key,None)
     mem['notices']={k:v for k,v in mem.get('notices',{}).items() if not k.startswith('fault:')}
    if not cfg['enabled']['battery_ai']:self.data.get('adaptive_runtime',{}).pop('manual_request',None)
    if clean_modes(before or MODE_DEFAULT)['enabled']['manual_sale']!=cfg['enabled']['manual_sale']:
     mem=self.data.setdefault('native_memory',{});mem.pop('sale_started',None);mem.pop('sale_done',None)
    try:await self.persist()
    except Exception:self.data['mode_config']=before;self.data['native_memory']=previous_memory;self.data['adaptive_runtime']=previous_adaptive;raise
    self.co.journal.mode_config=cfg;self.co.journal.force=True
    self.generation+=1;self.preview=None;await self.event('mode_settings',settings=cfg)
   elif cmd=='data_restore':
    if self.data['mode']=='LIVE' or self.data.get('snapshot') or self.data.get('tuv_owned') or self.data.get('native_cancelled_writes') or self.data.get('phase')=='restore' or self.pending or self.error or self.corrupt or self.backup_busy:raise ValueError('Úplná obnova vyžaduje STOP bez aktivní transakce či zálohy')
    if body.get('confirm')!=cmd:raise ValueError('Nutné potvrzení zálohy/obnovy')
    from .data_backup import maintenance, recover_interrupted, fsync_dir
    self.generation+=1;self.preview=None
    try:result=await self.hass.async_add_executor_job(maintenance,self.co.journal,cmd[5:],self.settings(),self.mode_config(),body.get('archive'))
    except Exception:
     if await self.hass.async_add_executor_job((self.co.journal.folder/'restore_pending.json').exists):
      self.maintenance_fault=True;self.error='KRITICKÉ: nedokončená obnova dat; znovu načti integraci'
     raise
    if cmd=='data_restore':
     previous=copy.deepcopy(self.data);self.data.update(settings=result['settings'],mode_config=result['mode_config'],plan={},plan_id=None,run_id=None,done=[],native_memory={},adaptive_runtime={})
     try:
      await self.persist()
      if getattr(self.co.journal,'storage_fault',None) or self.data['mode']!=previous['mode']:
       raise OSError('Obnova checkpointu nebyla potvrzena')
      if not await self.event('data_restore_committing',path=Path(result['path']).name):
       raise OSError('Audit obnovy nebyl potvrzen')
     except Exception:
      # persist() can enter STOP without raising. Do not revive the old mode.
      self.data=previous;self.data.update(mode='STOP',phase='idle',plan={},plan_id=None,run_id=None,done=[],native_memory={},adaptive_runtime={})
      try:
       await self.hass.async_add_executor_job(recover_interrupted,self.co.journal)
       if getattr(self.co.journal,'config_revision',None) is not None:self.data['config_revision']=self.co.journal.config_revision
       await self.hass.async_add_executor_job(atomic,self.path,copy.deepcopy(self.data))
      except Exception:
       self.maintenance_fault=True;self.error='KRITICKÉ: rollback dat vyžaduje kontrolu';raise
      self.maintenance_fault=True;self.error='Obnova vrácena; znovu načti integraci'
      raise
     def finish_restore():
      Path(result['marker']).unlink();fsync_dir(self.co.journal.folder)
     try:await self.hass.async_add_executor_job(finish_restore)
     except Exception:
      self.maintenance_fault=True;self.error='KRITICKÉ: nelze potvrdit dokončení obnovy dat; znovu načti integraci';raise
     self.co.journal.local_settings=self.settings();self.co.journal.mode_config=self.mode_config();self.co.journal.force=True
     from .tuv_control import memory as tuv_memory
     self._daily_records={}
     tuv_memory(self).clear();self._tuv_status={}
    self.maintenance_result={'command':cmd,'path':result['path']};await self.event(cmd,path=str(Path(result['path']).name))
   elif cmd in ('model_restore','model_reset'):
    if self.data.get('snapshot') or self.data.get('tuv_owned') or self.data.get('native_cancelled_writes') or self.data.get('phase')=='restore' or self.pending or self.error or self.corrupt or self.backup_busy:raise ValueError('Počkej na dokončení aktivní transakce, obnovy nebo zálohy')
    if body.get('confirm')!=cmd:raise ValueError('Nutné potvrzení operace AI')
    from .model_store import maintenance
    self.generation+=1;self.preview=None
    path=await self.hass.async_add_executor_job(maintenance,self.co.journal,cmd[6:])
    self.maintenance_result={'command':cmd,'path':str(path)};await self.event(cmd,path=str(Path(path).name))
   elif cmd=='start':
    if cmd=='start' and (self.preview is not result or generation!=self.generation or opts!=self.co.journal.options or not self.native_profile() or self.pending or self.backup_busy or self.corrupt or self.maintenance_fault or getattr(self.co,'configuration_pending',False) or self.data.get('phase')=='restore' or self.data.get('native_cancelled_writes')):raise ValueError('Podmínky zapnutí se změnily')
    if self.health_errors():raise ValueError('Self-check blokuje LIVE: '+'; '.join(self.health_errors()))
    if self.data.get('snapshot') or self.data.get('tuv_owned') or self.data['mode']=='LIVE':raise ValueError('Nejdříve bezpečný STOP bez obnovy')
    if not self.preview:raise ValueError('Chybí aktuální plán')
    raw=self.raw();t=time.time();cfg=self.mode_config()
    e=native.errors(raw,t,self.co.journal.options,cfg,True)
    if self.preview.get('native') is not True or self.preview.get('mode_config')!=cfg:e.append('Náhled režimů se změnil')
    if not 0<=t-self.preview['created']<=300 or abs(n.number(state(raw,n.SOC),-100)-self.preview['soc'])>3:e.append('Náhled zastaral / SOC se změnilo')
    if cfg['enabled']['battery_ai'] and not self.preview['plan'].get('awaiting_inputs'):
     s=own_states(raw,t,self.co.journal.options,self.settings(),self.mode_config());_,h,prices,_,issues=inputs(s,t);issues+=validity(s,t,h,trusted_prices(s,t))
     if dt.datetime.fromtimestamp(int(t//900)*900,n.TZ).isoformat() not in trusted_prices(s,t):issues.append('Chybí aktuální ověřená cena')
     if issues:
      waiting={'windows':[],'reason':'AI čeká na vstupy: '+'; '.join(dict.fromkeys(issues)),'created':t,'awaiting_inputs':True}
      self.preview=dict(self.preview,plan=waiting,id=digest([waiting,cfg,self.settings()]))
    if self.preview['settings']!=self.settings():e.append('Změněné nastavení')
    if e:raise ValueError('; '.join(dict.fromkeys(e)))
    from .device_profile import aliases
    from .own_plan import locked,selected_window
    previous=self.data.get('plan') or {}
    if self.data.get('native') and cfg['enabled']['battery_ai'] and locked(previous,t):
     info=previous['own_plan']
     if not valid_plan(previous,t) or not self.data.get('plan_id') or self.data.get('device_registers',aliases(opts))!=aliases(opts):
      raise ValueError('Uložený vlastní plán nebo mapování zařízení není platné')
     rows=[w for w in previous['windows'] if w['start']<info['end'] and w['end']>info['start']]
     if not rows or rows[0]['start']!=info['start'] or rows[-1]['end']!=info['end'] or any(a['end']!=b['start'] for a,b in zip(rows,rows[1:])) or any(w.get('manual') or (w['mode']!='hold' and not selected_window(info,w)) for w in rows):
      raise ValueError('Neúplný vlastní plán, start zastaven')
     self.preview=dict(result,plan=copy.deepcopy(previous),id=self.data['plan_id'])
    self.data['device_registers']=aliases(opts)
    from .tuv_control import memory as tuv_memory
    tuv_memory(self).clear()
    self.data.update(mode='LIVE',native=True,native_memory={},adaptive_runtime={},adaptive_status='Čekám na podmínky',phase='idle',plan=self.preview['plan'],plan_id=self.preview['id'],run_id=digest([self.preview['id'],t]),done=[]);self.status='Zapnuto – aktivní plán'
    try:
     await self.persist()
     await self.event('start',plan_id=self.data['plan_id'],plan=self.data['plan'],settings=self.settings())
     self.error=''
    except BaseException:
     self.data.update(mode='STOP',phase='idle');self.status='STOP – zapnutí selhalo';self.preview=None
     raise
    if self.settings()['notify_plan']:await self.notify_phone('Plán schválen','Zapnuto – aktivní plán a režimy')
   else:raise ValueError('Neznámý příkaz')
   await self.publish_transition()
   # Notify native entities even when the last measurement cycle failed.
   notify=getattr(self.co,'async_update_listeners',None)
   if callable(notify):
    try:notify()
    except Exception:logging.getLogger(__name__).exception('Oznámení změny nativním entitám selhalo')
   return self.public()
 async def send(self,raw,e,v,restoring=False,force=False):
  if not restoring and self.stop_requested:return False
  t=time.time()
  if not self.owns_device(raw):raise ValueError('Výhradní vlastnictví není potvrzeno; žádný zápis')
  if not restoring and (self.data['mode']!='LIVE' or not self.data.get('native') or not self.native_profile() or self.health_errors()):raise ValueError('Zápis zakázán mimo aktivní řadič nebo při chybě Self-check')
  if e==EXPORT and not restoring and (export_number(v) is None or not 0<=export_number(v)<=LIMIT_W):
   self.data['mode']='STOP';self.data['phase']='restore' if self.data.get('snapshot') else 'idle'
   self.status='STOP – smluvní limit ČEZ 4600 W, nový exportní povel odmítnut'
   self.preview=None;self.generation+=1
   await self.persist();await self.event('contract_export_command_blocked',entity=e,requested=v,limit_w=LIMIT_W)
   raise ValueError(self.status)
  stop_zappi=restoring and e==ZAPPI and v=='Stopped' and self.data.get('snapshot',{}).get(ZAPPI)=='Stopped'
  if not stop_zappi and not self.valid_control(raw,e,v,t):raise ValueError('Neplatná ovládací entita nebo hodnota '+e)
  if self.pending:
   p=self.pending
   if p['entity']==e and equal(p['value'],v):
    if equal(state(raw,e),v) and fresh(raw,e,t,300) and raw[e]['reported']>p['at']:
     self.pending=None;await self.persist()
     audited=await self.event('confirmed',entity=e,value=v,actual=state(raw,e),owners=self.data.get('action',{}).get('owners',[]),restore=restoring,command_id=p.get('id'),latency_s=round(t-p['at'],3))
     if not audited and not restoring:
      self.data['mode']='STOP';self.data['phase']='restore' if self.data.get('snapshot') else 'idle'
      self.status='STOP – nelze uložit potvrzení povelu';await self.persist();raise ValueError(self.status)
     return True
    if t-p['at']>(native.ZAPPI_MODE_S if e==ZAPPI else 60):raise ValueError('Nepotvrzený příkaz '+e)
    return False
   if not restoring:raise ValueError('Předchozí povel dosud nepotvrzen')
   self.pending=None
  if equal(state(raw,e),v) and not force:return True
  self.pending=dict(entity=e,value=v,at=t,restore=restoring,id=digest([self.data.get('run_id'),e,v,t]))
  if e==ZAPPI:
   self.pending.update(first=t,attempts=1)
   if not restoring and v=='Fast':self.data['action']['fast_issued']=True
  try:await self.persist()
  except OSError:
   if not restoring:raise
   # The original recovery snapshot was committed before activation; try safe restoration even if disk is full.
  evidence=dict(owners=self.data.get('action',{}).get('owners',[]),original=self.data.get('snapshot',{}).get(e))
  if e==ZAPPI:
   cause=self.data['action'].get('zappi_stop',dict(reason_code='restore',reason=self.status)) if restoring else dict(reason_code='fast_requested',reason='Požadavek nabíjení auta')
   evidence=dict(**cause,**native.zappi_inputs(self,raw,t),timeout_s=native.ZAPPI_MODE_S,attempt=1,compensating=force)
  audited=await self.event('command',entity=e,previous=state(raw,e),value=v,restore=restoring,command_id=self.pending['id'],**evidence)
  if not audited and not restoring:
   self.data['mode']='STOP';self.data['phase']='restore' if self.data.get('snapshot') else 'idle';self.status='STOP – nelze uložit audit před povelem'
   await self.persist();raise ValueError(self.status)
  # Read optional model evidence before the final physical state re-read.
  weekly_plan=await self.weekly_plan(self.raw(),time.time()) if not restoring else None
  # Re-read lock immediately before each native service call.
  check=self.raw();now=time.time()
  if not self.owns_device(check):raise ValueError('Vlastnictví se změnilo před zápisem')
  if e==ZAPPI and not force and state(check,e)==v:
   # The requested mode arrived during persistence. Keep the readback gate,
   # and never claim ownership of a foreign FAST we did not send.
   skipped_id=self.pending['id']
   if not restoring:
    self.data['action']['fast_issued']=False
    self.pending=None
    await self.persist()
   await self.event('zappi_write_skipped',command_id=skipped_id,value=v,reason_code='mode_already_set')
   return False
  if not stop_zappi and not self.valid_control(check,e,v,now):raise ValueError('Registr se změnil před zápisem '+e)
  if restoring and self.data.get('native') and not native.restore_dependencies(check,now,self.data,e):
   # No delivery has taken place. Cancel this intent so a newly unsafe
   # Grid/FAST state can be stopped on the next cycle, not after a timeout.
   self.pending=None
   try:await self.persist()
   except OSError:logging.getLogger(__name__).exception('Obnova: potvrzení zrušení zápisu nelze uložit')
   await self.event('restore_retry',entity=e,message='Bezpečné STOP/Grid potvrzení se změnilo před obnovou')
   raise ValueError('Závislé registry nelze obnovit bez potvrzeného STOP/Grid')
  if not restoring:
   if self.health_errors():raise ValueError('Self-check se změnil před zápisem')
   if self.data.get('native'):
    if e not in self.data.get('action',{}).get('values',{}) or not equal(self.data['action']['values'][e],v):raise ValueError('Povel není součástí schválené akce')
    if 'battery_ai' in self.data['action'].get('owners',[]) and self.ai_health_errors():
     raise ValueError('AI model nedostupný; ukončuji pouze baterii AI')
    cfg=native.preheat.config(self)
    frame=native.decision_frame(check,now,self.co.journal.options,cfg,self.settings(),weekly_plan,self.data.get('native_memory',{}),self.data.get('action'),completed=self.data.get('done',()))
    if frame['blockers']:raise ValueError('Bezpečnostní podmínky se změnily před zápisem')
    a=frame['action']
    if self.data['action'].get('grid_change'):
     if (not native.grid_control.safe_change(check,now,self.data['action'])
         or not a or e not in OVERLAP_LIMITS+[MAX_AMPS] or not equal(a['values'].get(e),v)):
      raise ValueError('Před zápisem se změnily podmínky regulace Grid')
    if self.data['action'].get('adjusting'):
     if (not native.shared.tuning_safe(check,now,self.data['action'],self.data['snapshot'])
         or not a or e not in OVERLAP_LIMITS or not equal(a['values'].get(e),v)):
      raise ValueError('Mezi kontrolami se změnily podmínky souběhu')
    if e in (GRID_AMPS,MAX_AMPS) and not (self.data['action'].get('grid_original') or self.data['action'].get('adjusting')=='leave'):
     raise ValueError('Změna proudu bez regulace Grid není povolena')
    if self.data['action'].get('kind') in ('charge','charge_car') and self.data['phase']=='prepare':
     if any(state(check,k)!='Disabled' for k in CHARGING):raise ValueError('Během přípravy se změnil program nabíjení')
    if e==ZAPPI and v=='Fast' and native.preheat.OWNER in self.data['action']['owners']:
     if not a or native.preheat.OWNER not in a['owners']:raise ValueError('Požadavek předehřevu skončil')
     reserve=a['values'][LOW]
     if not control_ok(check,LOW,reserve,now) or not equal(state(check,LOW),reserve):
      raise ValueError('Předehřev čeká na potvrzenou rezervu Deye')
    if e==ZAPPI and v=='Fast' and 'auto_nt' in self.data['action']['owners'] and not (control_ok(check,LOW,99,now) and equal(state(check,LOW),99)):
     raise ValueError('Auto NT – před Fast chybí potvrzení Low SOC 99 %')
    if e==ZAPPI and v=='Fast' and self.data['action'].get('kind')=='car':
     owner=next((k for k in self.data['action']['owners'] if k.startswith('auto_')),None)
     if not native.car_start_safe(check,now,self.data.get('native_memory',{}),owner):raise ValueError('FAST bez aktuálního potvrzení bezpečného startu je zakázán')
    if e in CHARGING and v in ('Grid','Both'):
     if not native.deye_program.valid_window(self.data['action'],now):
      raise ValueError('Neplatné časové okno nebo cíl programu Grid')
     retained=self.data['action'].get('retained_fast') and self.data['action']['kind']=='charge_car'
     if retained:
      if not native.shared.ev_ready(check,now,self.data['action']) or self.data['snapshot'].get(ZAPPI)!='Stopped':
       raise ValueError('Nepotvrzené převzetí aktivního FAST')
     elif not native.stopped(check,now):raise ValueError('Nabíjení baterie bez potvrzeného STOP Zappi je zakázáno')
     if self.data['action'].get('kind') in ('charge','charge_car'):
      values=self.data['action']['values']
      if (any(not control_ok(check,k,value,now) or not equal(state(check,k),value) for k,value in values.items() if k not in CHARGING+[ZAPPI])
          or any(state(check,k) not in ('Disabled',values[k]) for k in CHARGING)
          or (all(state(check,k)=='Disabled' for k in CHARGING) and not (
              native.car_battery_ready(check,now) if retained else native.charge_start_ready(check,now,self.data['action']['kind'])))):
       raise ValueError('Před povolením Grid se změnilo nastavení Deye')
     if self.data['action'].get('kind')=='charge_car' and (not native.overlap_registers(check,now,self.data['action']) or not native.overlap_readback(check,now,OVERLAP_LIMITS,self.data.get('native_memory',{}).get('overlap_prepared_at'))):raise ValueError('Grid bez nově potvrzených limitů je zakázán')
    if e==ZAPPI and v=='Fast' and self.data['action'].get('kind')=='charge_car':
     if (not native.overlap_start_safe(check,now,self.data['action'],self.data.get('native_memory',{}))
         or any(not equal(state(check,k),value) for k,value in self.data['action']['values'].items() if k!=ZAPPI)):
      raise ValueError('FAST bez potvrzeného souběhu je zakázán')
   else:raise ValueError('Nové povely vyžadují samostatný řadič')
   if not a or a['key']!=self.data.get('action',{}).get('key'):raise ValueError('Platné okno se změnilo před zápisem')
   old=self.data['action']
   if now>=old['end']:raise ValueError('Před zápisem skončilo schválené okno')
   if (old.get('kw') is not None and (a.get('kw') or 0)+.1<old['kw']) or a['end']+5<old['end']:raise ValueError('Dostupný výkon nebo časové okno se zkrátilo před zápisem')
   if self.data.get('native') and native.restrictive_change(old,a):raise ValueError('Bezpečný rozsah akce se změnil před zápisem')
  if not restoring and self.stop_requested:return False
  try:await self.deliver(e,v,restoring)
  except Exception as exc:
   if e!=ZAPPI:
    await self.event('deye_write_error',entity=e,command_id=self.pending['id'],value=v,actual=state(self.raw(),e),
                     owners=self.data.get('action',{}).get('owners',[]),restore=restoring,error=type(exc).__name__)
    raise ValueError('Povel zařízení selhal: '+str(exc)) from exc
   await self.event('native_notice',scope='zappi',reason=str(exc))
  return False
 async def deliver(self,e,v,restoring=False):
  # The physical transport cannot be called by offline test adapters.
  if getattr(self,'hypothetical',False):raise RuntimeError('Fyzický transport mimo řadič zakázán')
  if not restoring and (self.data['mode']!='LIVE' or not self.data.get('native') or not self.native_profile()):raise ValueError('Fyzický zápis pouze v aktivním samostatném řadiči')
  domain=e.split('.')[0];service,field={'number':('set_value','value'),'select':('select_option','option'),'time':('set_value','time'),'switch':('turn_on' if v=='on' else 'turn_off',None)}[domain]
  from .device_profile import entity_for
  payload={'entity_id':entity_for(self.co.journal.options,e) if self.data.get('native') else e};
  if field:payload[field]=float(v) if domain=='number' else v
  async def transport():
   # wait_for schedules a coroutine; check inside that coroutine, not just
   # before scheduling. Once submitted, let the command finish/read back.
   if not restoring and (self.stop_requested or self.data['mode']!='LIVE'):return
   if e==ZAPPI and state(self.raw(),e)==v and not (restoring and e in self.data.get('native_cancelled_writes',{})):
    if not restoring and self.pending and self.pending.get('attempts')==1:
     self.data['action']['fast_issued']=False
     await self.persist()
    return
   await self.hass.services.async_call(domain,service,payload,blocking=True)
  await asyncio.wait_for(transport(),timeout=10)
 async def batch(self,raw,values,restoring=False):
  if not restoring and self.stop_requested:return False
  # At most one new register write per tick; subsequent ticks confirm before next.
  if any(not self.valid_control(raw,e,v,time.time()) for e,v in values.items()):raise ValueError('Neaktuální registr při přípravě / obnově')
  if self.pending and self.pending['entity'] in values:
   # Space retry writes instead of sending six clocks in an immediate burst.
   if (not restoring and self.pending['entity'] in TIMES and self.preparing_charge()
       and native.timed_ai_charge(self.data['action'])
       and native.timer_retry_count(self.data.get('native_memory',{}),time.time())
       and time.time()-self.pending['at']<3):return False
   if not await self.send(raw,self.pending['entity'],values[self.pending['entity']],restoring):return False
  for e,v in values.items():
   if not equal(state(raw,e),v):return await self.send(raw,e,v,restoring)
  return True
 async def restore_batch(self,raw,values):
  """Restore available registers independently; keep unresolved intent durable."""
  now=time.time()
  unresolved=[]
  priority=getattr(self,'_priority_restore',None)
  if priority in values:values={priority:values[priority],**values}
  for entity,value in values.items():
   if not self.valid_control(raw,entity,value,now) and not (entity==ZAPPI and value=='Stopped' and self.data.get('snapshot',{}).get(ZAPPI)=='Stopped'):
    unresolved.append(entity)
    continue
   # Missing telemetry holds dependent writes. Repeating an acknowledged
   # mode cannot refresh a meter. A cancelled Fast still needs compensation.
   force=entity in self.data.get('native_cancelled_writes',{})
   if equal(state(raw,entity),value) and not force:continue
   # Reserving the EV in a proposed overlap is not ownership of a foreign Fast.
   # The physical stop check still holds the dependent Deye restoration.
   if (entity==ZAPPI and value=='Stopped' and not force
       and self.data.get('action',{}).get('fast_issued') is False):continue
   if self._restore_retry.get(entity,0)>now:
    unresolved.append(entity)
    continue
   try:
    await self.send(raw,entity,value,True,force=force)
   except Exception as exc:
    self._restore_retry[entity]=now+60
    self.status='KRITICKÉ: neúplná obnova '+entity
    await self.event('restore_retry',entity=entity,message=str(exc))
   return False
  if unresolved:
   self.status='KRITICKÉ: neúplná obnova: '+', '.join(unresolved)
   return False
  return not self.pending
 async def restore(self,raw,*,ev_only=False):
  snap=self.data.get('snapshot',{});kind=self.data.get('action',{}).get('mode')
  if not snap:return
  if not self.data.get('native'):
   expected=set(CHARGING+TIMES+POWERS+SOCS+[TOU,GRID]) if kind=='charge' else {LOW,EXPORT} if kind=='sell' else set()
   if set(snap)!=expected or kind=='charge' and any(snap.get(e)!='Disabled' for e in CHARGING):
    self.status='KRITICKÉ: neplatná záloha registrů, nelze potvrdit obnovu';return
  if not self.owns_device(raw):self.status='KRITICKÉ: vlastnictví ztraceno, ruční obnova nutná';return
  action=self.data.get('action') or {}
  keep=action.get('keep_ev') and action.get('kind')=='charge_car'
  if keep and not native.shared.car_successor(self,raw,time.time()):
   action.pop('keep_ev',None)
   keep=False
  if ZAPPI in snap and not keep:
   if 'zappi_stop' not in action:
    action['zappi_stop']=dict(reason_code='safety_stop' if self.data['mode']=='STOP' else 'restore',reason=self.error or self.status)
   cause=action['zappi_stop']
   if not action.get('zappi_stop_logged'):
    action['zappi_stop_logged']=await self.event('zappi_stop_requested',requested_mode='Stopped',**cause,
                                                **native.zappi_inputs(self,raw,time.time()))
    raw=self.raw()
  # A pending EV-only stop must never block emergency Grid disable.
  if not ev_only and action.get('release_ev') and self.pending and self.pending['entity']==ZAPPI and self.pending.get('restore'):
   if any(state(raw,k)!='Disabled' for k in CHARGING):
    action['deferred_stop']=self.pending
    self.pending=None
    await self.persist()
  if not self.pending and action.get('deferred_stop') and all(state(raw,k)=='Disabled' for k in CHARGING):
   self.pending=action.pop('deferred_stop')
   await self.persist()
  # Serialize all pending writes, including a write from a later restoration stage.
  # A missed readback is not a reason to block other available programs indefinitely.
  if self.pending:
   p=self.pending;now=time.time();entity=p['entity']
   confirmed=(equal(state(raw,entity),p['value']) and fresh(raw,entity,now,CONTROL_MAX_AGE)
              and raw[entity]['reported']>p['at'])
   if entity==ZAPPI and p.get('restore'):
    first=p.get('first',p['at'])
    if now-p['at']>=native.ZAPPI_MODE_S or now-first>=native.ZAPPI_TOTAL_S:
     raw=self.raw();now=time.time()
    reason=native.stop_feedback(raw,now,first)
    confirmed=native.stop_acknowledged(raw,now,first)
    if not confirmed and now-first<native.ZAPPI_TOTAL_S:
     self.status=reason
     # An old acknowledgement cannot authorize Deye, but expiry alone
     # is not evidence that the charger changed back to Fast.
     if (state(raw,ZAPPI)!='Stopped' and now-p['at']>=native.ZAPPI_MODE_S
         and p.get('attempts',1)<native.ZAPPI_ATTEMPTS and snap.get(ZAPPI)=='Stopped'):
      p.update(at=now,attempts=p.get('attempts',1)+1)
      await self.persist()
      await self.event('command',entity=entity,value=p['value'],attempt=p['attempts'],restore=True,
                       command_id=p.get('id'),elapsed_s=now-first,timeout_s=native.ZAPPI_MODE_S,
                       **cause,**native.zappi_inputs(self,raw,now))
      check=self.raw()
      if state(check,ZAPPI)=='Stopped' or not self.owns_device(check):return
      try:await self.deliver(entity,p['value'],True)
      except Exception as exc:await self.event('restore_retry',entity=entity,message=str(exc))
     return
    if not confirmed:
     self.status=reason+' – obnova Deye pozastavena'
     if not p.get('timeout_logged'):
      p['timeout_logged']=await self.event('zappi_mode_timeout',reason_code='stop_unconfirmed',reason=reason,
                 requested_mode='Stopped',command_id=p.get('id'),elapsed_s=now-first,
                 timeout_s=native.ZAPPI_TOTAL_S,**native.zappi_inputs(self,raw,now))
     await native.notify_once(self,'zappi_stop',f'Po {native.ZAPPI_TOTAL_S} s chybí potvrzení zastavení Zappi. Deye čeká na ověření režimu, výkonu a zásuvky. Zkontroluj údaje v panelu.')
     return
   # For native STOP, cancel an unconfirmed enable intent and issue the safe restore sequence.
   preempt=self.data.get('native') and not p.get('restore')
   if not confirmed and not preempt and now-p['at']<(native.ZAPPI_MODE_S if entity==ZAPPI else 60):return
   if confirmed:
    if p.get('restore'):self.data.get('native_cancelled_writes',{}).pop(entity,None)
    if entity==ZAPPI:await native.notify_once(self,'zappi_stop',None)
    await self.event('confirmed',entity=entity,value=p['value'],actual=state(raw,entity),owners=action.get('owners',[]),restore=bool(p.get('restore')),command_id=p.get('id'),latency_s=round(now-p.get('first',p['at']),3))
   else:
    if not preempt:self._restore_retry[entity]=now+60
    else:
     self._restore_retry.pop(entity,None)
     # A delayed write may arrive after an apparently safe readback. Persist
     # the need for an explicit compensating write even if it already looks safe.
     self.data.setdefault('native_cancelled_writes',{})[entity]=p['value']
    await self.event('restore_retry',entity=entity,message='Nepotvrzený zápis při obnově',command_id=p.get('id'))
   self.pending=None
   try:await self.persist()
   except OSError:logging.getLogger(__name__).exception('Obnova: žurnál nedostupný, původní záloha zůstává')
  if ev_only:
   if not await self.restore_batch(raw,{ZAPPI:'Stopped'}):return False
   return native.confirmed_car_stop(self,self.raw(),time.time())
  if action.get('deferred_stop'):
   await self.restore_batch(raw,{k:'Disabled' for k in CHARGING})
   return False
  if kind=='native':
   restored=await native.restore_values(self,raw,snap)
   if not restored:return
   if action.get('kind') in ('charge','charge_car'):
    await native.register_report(self,self.raw(),'grid_current_restored' if GRID_AMPS in snap else 'charge_registers_restored',restore=True,house=isinstance(restored,dict))
   if isinstance(restored,dict):
    previous=copy.deepcopy(self.data)
    self.data.update(snapshot={k:snap[k] for k in restored['values']},action=restored,phase='run',started=time.time())
    if restored['kind']=='car':
     self.data['native_memory']['car_active_key']=restored['key']
     for key in ('battery_flow_since','battery_flow_confirmed','flow_deadline'):self.data.pop(key,None)
    for key in ('native_stop_since','native_stop_report','native_disable_since','native_cancelled_writes'):self.data.pop(key,None)
    try:await self.persist()
    except OSError:
     self.data=previous;self.status='KRITICKÉ: nelze uložit předání ochrany domácnosti';return
    if restored['kind']=='car':
     self.status='Baterie obnovena, FAST pokračuje'
     await self.event('native_owners_changed',owners=restored['owners'],reason_code='release_battery',ev_reason_code='ev_continues',battery_reason_code='release_battery')
     return
    self.status='Domácnost NT – ochrana zachována';await self.event('native_house_handoff',owners=restored['owners']);return
   vals={}
  elif kind=='charge':
   if set(snap)!=set(CHARGING+TIMES+POWERS+SOCS+[TOU,GRID]) or any(snap.get(e)!='Disabled' for e in CHARGING):raise ValueError('Neplatná záloha nabíjení')
   if not await self.restore_batch(raw,{e:'Disabled' for e in CHARGING}):return
   vals={e:v for e,v in snap.items() if e not in CHARGING}
  elif kind=='sell':
   if set(snap)!={LOW,EXPORT}:raise ValueError('Neplatná záloha prodeje')
   if not await self.restore_batch(raw,{EXPORT:snap[EXPORT]}):return
   vals={LOW:snap[LOW]}
  else:raise ValueError('Neznámá záloha, nutná ruční obnova')
  if not await self.restore_batch(raw,vals):return
  # Keep the recovery intent in memory if final durable confirmation fails.
  previous=copy.deepcopy(self.data)
  if (self.data.get('action') or {}).get('kind')=='sell' and 'manual_sale' in (self.data.get('action') or {}).get('owners',[]):self.data['last_sale_end']={'at':time.time(),'reason':self.status}
  self.data['snapshot']={};self.data['phase']='idle';self.data.pop('action',None);self.data.pop('native_stop_since',None);self.data.pop('native_stop_report',None);self.data.pop('native_disable_since',None);self.data.pop('native_cancelled_writes',None)
  native.reset_car_guard(self.data.setdefault('native_memory',{}))
  for key in ('car_flow_since','car_flow_deadline','car_flow_confirmed','battery_flow_since','battery_flow_confirmed'):self.data.pop(key,None)
  try:await self.persist()
  except OSError:
   self.data=previous
   self.status='KRITICKÉ: hodnoty obnoveny, nelze uložit potvrzení'
   return
  action=previous.get('action') or {}
  self.status='Obnova potvrzena'
  await self.event('restored',restore=True,owners=action.get('owners',[]),snapshot=previous['snapshot'],
                   stop_reason_code=action.get('zappi_stop',{}).get('reason_code'))
  if action.get('kind')=='sell' and 'manual_sale' in action.get('owners',[]) and self.settings()['notify_sale_end']:
   await self.notify_phone('Ruční prodej ukončen','Obnova Deye potvrzena. '+str((self.data.get('last_sale_end') or {}).get('reason','')))
 async def resume_after_restart(self):
  if self._shutting_down or self.stop_requested or self.closing or self.backup_busy:return
  if not getattr(self.co,'startup_complete',True):
   self.status='Zapnuto – čekám na dokončení startu HA';return
  if not self.restart_pending:return
  errors=self.health_errors()
  if getattr(self.co,'configuration_pending',False):errors.append('Konfigurace se mění')
  raw=self.raw();t=time.time();cfg=self.mode_config()
  if not self.owns_device(raw):errors.append('Konflikt řízení nebo změněné mapování Deye/Zappi')
  plan=self.data.get('plan') or {}
  if plan.get('windows') and not valid_plan(plan,0):errors.append('Uložený plán není platný')
  if any(cfg['enabled'].values()):
   errors+=native.errors(raw,t,self.co.journal.options,cfg,plan=plan)
  if errors:
   self.status='Zapnuto – čekám po restartu: '+'; '.join(dict.fromkeys(errors));return
  # Keep the approved plan ID, completed windows, user settings and schedule;
  # reset only observations which must be freshly established after restart.
  mem=self.data.get('native_memory',{});self.data.update(mode='LIVE',phase='idle',native_memory={k:copy.deepcopy(mem[k]) for k in ('faulted_modes','sale_started','sale_done','notices','deye_five_minutes','timer_retry') if k in mem})
  self.data.pop('restart_resume',None)
  self.error=''
  self.status='Zapnuto – řízení obnoveno po restartu'
  await self.persist()
  await self.event('restart_resumed',plan_id=self.data.get('plan_id'),run_id=self.data.get('run_id'))
 async def monitor_hdo(self):
  """Independent read-only tariff monitoring, including STOP and recovery."""
  if (getattr(self,'hypothetical',False) or self.closing or self._shutting_down
      or not getattr(self.co,'startup_complete',True) or not getattr(self.hass,'is_running',True)):
   return
  opts=self.co.journal.options
  raw=self.raw();now=time.time()
  calendar,nt=native.current_tariff(raw,now)
  known_vt=state(raw,n.NT)=='off' and fresh(raw,n.NT,now,180) and not n.live_hdo_info(raw,now)['conflict']
  # A valid NT countdown can coexist with a missing calendar. Losing the
  # actual tariff later is a distinct event affecting execution.
  issue=('tariff' if not nt and not known_vt else 'schedule' if not calendar else None)
  path=self.folder/'hdo_notice.json'
  if not hasattr(self,'_hdo_notice'):
   def load_notice():
    try:return json.loads(path.read_text(encoding='utf-8'))
    except (OSError,ValueError):return {}
   saved=await self.hass.async_add_executor_job(load_notice)
   self._hdo_notice=saved if isinstance(saved,dict) else {}
  previous=self._hdo_notice
  if not issue:
   if not previous:return
   self._hdo_notice={}
   await self.hass.async_add_executor_job(atomic,path,{})
   try:
    from homeassistant.components import persistent_notification
    persistent_notification.async_dismiss(self.hass,'smart_energy_ai_hdo')
   except (ImportError,AttributeError):pass
   return
  if previous.get('issue')=='tariff' and issue=='schedule':
   # Partial recovery of an existing outage is not a new outage.
   issue='tariff'
  target=opts.get('notify_service','')
  if previous.get('issue')==issue:
   if previous.get('sent') or not target:return
   if now<getattr(self,'_hdo_retry',0):return
  cfg=self.mode_config();p=cfg['parameters']
  manual=(self.data['mode']=='LIVE' and cfg['enabled']['manual_charge'] and p['charge_from']<=now<p['charge_to'])
  if issue=='schedule' or nt or known_vt:
   message='Chybí platný rozvrh HDO. Aktuální tarif je '+('NT.' if nt else 'VT.')
  elif manual:
   message='Ruční nabíjení: HDO není známé. Ruční časový plán zůstává v platnosti.'
  else:
   message='HDO není známé. Automatické úkony závislé na tarifu čekají na potvrzení dat.'
  self._hdo_retry=now+60
  sent=await self.notify_phone('HDO',message)
  record={'issue':issue,'sent':bool(sent)}
  if previous==record:return
  self._hdo_notice=record
  await self.event('native_notice',scope='hdo',reason=message)
  await self.hass.async_add_executor_job(atomic,path,record)
  if not sent:
   try:
    from homeassistant.components import persistent_notification
    await persistent(self.hass,'hdo',message,title='Smart Energy AI – HDO',notification_id='smart_energy_ai_hdo',live=self)
   except (ImportError,AttributeError):pass

 async def tick(self):
  await self.control_tick()
  try:await self.monitor_hdo()
  except Exception:
   # Failed notification or an unreadable marker must not stop operation.
   logging.getLogger(__name__).exception('Upozornění na výpadek HDO se nezdařilo')

 async def control_tick(self):
  if self.stop_requested:return
  recovering=bool(self.data.get('snapshot') or self.data.get('tuv_owned') or self.pending or self.data.get('native_cancelled_writes'))
  # Startup postponed SQLite activation until physical recovery was complete.
  # Also complete it for an explicit STOP, without activating the controller.
  if (not recovering and getattr(self.co,'storage_deferred',False) and getattr(self.co,'startup_complete',True)
      and not (self._shutting_down or self.closing or self.corrupt or self.maintenance_fault or self.backup_busy)):
   await self.co.activate_recovered_storage()
   if self.stop_requested:return
  if self.restart_pending and not recovering:
   await self.resume_after_restart();return
  if self.data['mode']=='LIVE' and (not self.data.get('native') or not self.native_profile()):
   self.data.update(mode='STOP',phase='restore' if self.data.get('snapshot') else 'idle')
   self.status='STOP – starší řadič nelze spustit'
   await self.persist()
   return
  if not getattr(self,'hypothetical',False) and self.data['mode']=='LIVE' and not self.corrupt and self.native_profile():
   from .daily_plan import register, STORAGE_ERRORS
   try:await register(self,time.time())
   except STORAGE_ERRORS:
    # A scheduler storage fault must never prevent safety checks or recovery.
    self.data['adaptive_status']='Denní přepočet: nelze uložit požadavek'
  if not getattr(self,'hypothetical',False):
   from .tuv_control import cycle as tuv_cycle
  # A wall-clock rollback or prolonged scheduler gap invalidates the
  # approved timing context. Restoration remains available in STOP.
  now=time.time();last=getattr(self,'_last_tick_time',None);self._last_tick_time=now
  monotonic=time.monotonic();last_monotonic=getattr(self,'_last_tick_monotonic',None);self._last_tick_monotonic=monotonic
  if self.data['mode']=='LIVE' and ((last is not None and (now<last or now-last>300)) or (last_monotonic is not None and not 0<=monotonic-last_monotonic<=300)):
   self.data['mode']='STOP';self.data['phase']='restore' if self.data.get('snapshot') else 'idle'
   self.preview=None;self.generation+=1
   self.status='STOP – skok času nebo výpadek cyklu řadiče'
   await self.persist();await self.event('clock_guard_stop',reason=self.status,previous=last,current=now)
   if not getattr(self,'hypothetical',False) and self.data.get('tuv_owned'):await tuv_cycle(self)
   return
  if self.data['mode']=='LIVE' and self.health_errors():
   self.data['mode']='STOP';self.data['phase']='restore' if self.data.get('snapshot') else 'idle'
   self.status='STOP – Self-check: '+'; '.join(self.health_errors());self.preview=None;self.generation+=1
   await self.persist();await self.event('self_check_stop',reason=self.status)
   if not getattr(self,'hypothetical',False) and self.data.get('tuv_owned'):await tuv_cycle(self)
   return  # restoration continues on the next tick, never blocked by Self-check
  if not getattr(self,'hypothetical',False) and await tuv_cycle(self):return
  if self.corrupt or (self.error and not self.data.get('snapshot')):return
  if self.data['mode']!='LIVE' and not self.data.get('snapshot'):return
  if self.data.get('native'):
   try:await native.tick(self)
   except (ValueError,RuntimeError,TimeoutError) as exc:
    if self.data.get('snapshot') and self.data['mode']=='LIVE' and self.owns_device(self.raw()) and not self.health_errors():
     await native.action_fault(self,'Úkon ukončen: '+str(exc),latch=self.data['phase']!='restore')
    else:raise
   return
  if self.data.get('snapshot'):await self.restore(self.raw())
