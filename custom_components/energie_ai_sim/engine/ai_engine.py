from . import energy_preferences as pref
import time
"""Local energy scheduling, bounded learning and confirmed-flow accounting. No inverter I/O."""
import datetime as dt, json, math, sqlite3, statistics, time
from . import energy_forecast, energy_timeline, energy_charge
from .learning_quality import physical,coherent
from pathlib import Path
from zoneinfo import ZoneInfo
TZ=ZoneInfo('Europe/Prague')
P='sensor.deye_stridac_'
def num(x,d=None):
 try:
  v=float(x);return v if math.isfinite(v) else d
 except (TypeError,ValueError):return d
def val(s,e,d=None):return num(s.get(e,{}).get('state'),d)
def cfg(s,k,d):return val(s,'input_number.nt_baterie_'+k,d)
def fresh(s,e,now,age=180):return e in s and 0<=now-num(s[e].get('reported'),0)<=age
def learn_sample(model,hour,value,weight=1):
 if value is None or not math.isfinite(value) or value<0:return
 key=str(hour);r=model.setdefault('load',{}).setdefault(key,dict(mean=value,var=0,n=0))
 a=min(.15,max(.01,weight/100));delta=value-r['mean'];r['mean']+=a*delta;r['var']=(1-a)*(r['var']+a*delta*delta);r['n']+=1

def history(root,model,now):
 """One read-only recorder import per day. No raw history persisted."""
 if now-model.get('history_checked',0)<86400:return
 model['history_checked']=now
 path=root/'home-assistant_v2.db'
 if not path.exists():model['history_status']='Recorder SQLite nenalezen; učení z živých dat';return
 try:
  con=sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True,timeout=1)
  until=time.monotonic()+8;con.set_progress_handler(lambda: int(time.monotonic()>until),1000)
  since=max(now-14*86400,model.get('history_cursor',0))
  q='SELECT s.last_updated_ts,s.state FROM states s JOIN states_meta m ON m.metadata_id=s.metadata_id WHERE m.entity_id=? AND s.last_updated_ts>? ORDER BY s.last_updated_ts'
  rows=con.execute(q,(P+'load_ups_power',since)).fetchall();con.close()
  buckets={}
  for (a,x),(b,_) in zip(rows,rows[1:]):
   x=num(x)
   if x is None or not 0<=x<=100000 or not 0<b-a<=900:continue
   key=int(a//1800);r=buckets.setdefault(key,[0,0]);r[0]+=x*(b-a);r[1]+=b-a
  for key,(total,seconds) in sorted(buckets.items()):
   if seconds>=600:learn_sample(model,dt.datetime.fromtimestamp(key*1800,TZ).hour,total/seconds/1000)
  if rows:model['history_cursor']=rows[-1][0]
  model['history_status']=f'Historie HA: {len(buckets)} půlhodinových vzorků; dostupná část posledních 14 dní'
 except (sqlite3.Error,OSError,ValueError) as e:model['history_status']='Historii nelze načíst; učení z živých dat ('+type(e).__name__+')'

def learning(model,s,now):
 if now-model.get('live_at',0)<1800:return
 load=val(s,P+'load_ups_power');car_e='sensor.myenergi_wallbox1_power_charging';car=val(s,car_e)
 car_valid=physical(s,car_e,now,('W',),0,100000) is not None
 measured=False
 if physical(s,P+'load_ups_power',now,('W',),0,100000) and (s.get('__house_aggregate__') or coherent(physical(s,P+'load_ups_power',now,('W',),0,100000),physical(s,car_e,now,('W',),0,100000))):
  demand=load if s.get('__house_aggregate__') else max(0,load-car)
  learn_sample(model,dt.datetime.fromtimestamp(now,TZ).hour,demand/1000);measured=True
 bp=val(s,P+'battery_power');grid=val(s,P+'external_power');pv=val(s,P+'pv_power')
 if coherent(*(physical(s,P+k,now,('W',),-100000 if k!='pv_power' else 0,50 if k=='pv_power' else 100000) for k in ('battery_power','external_power','pv_power'))):
  if bp < -500 and car_valid and car<=100 and s.get('binary_sensor.energie_auto_rezerva',{}).get('state')!='on' and s.get('input_boolean.nabijeni_auta_nizky_tarif',{}).get('state')!='on':
   old=model.get('observed_charge_kw',-bp/1000);model['observed_charge_kw']=.9*old+.1*(-bp/1000);measured=True
  if bp > 500 and grid < -500:
   old=model.get('observed_sell_kw',-grid/1000);model['observed_sell_kw']=.9*old+.1*(-grid/1000);measured=True
 if measured:model['live_at']=now;model['updated']=now

def sale_floor(s):
 return max(20,cfg(s,'min_soc',30),20+cfg(s,'dum_rezerva_soc',10) if s.get('input_boolean.nt_baterie_rezerva_dum',{}).get('state')=='on' else 20)

def capacity_sample(model,s,now):
 """DC energy / SOC change over >=10 percentage points, single direction, fresh endpoints."""
 soc=val(s,P+'battery');power=val(s,P+'battery_power');old=model.get('capacity_sample')
 valid=soc is not None and power is not None and 0<soc<99 and abs(power)<=100000 and all(fresh(s,P+k,now) for k in ('battery','battery_power'))
 valid=valid and s.get(P+'battery',{}).get('attributes',{}).get('unit_of_measurement')=='%' and s.get(P+'battery_power',{}).get('attributes',{}).get('unit_of_measurement')=='W'
 if not valid:model.pop('capacity_segment',None);model.pop('capacity_sample',None);return
 report=num(s[P+'battery_power'].get('reported'));soc_report=num(s[P+'battery'].get('reported'))
 if report is None or soc_report is None or abs(report-soc_report)>30:
  model.pop('capacity_segment',None);model.pop('capacity_sample',None);return
 if old and (report<=old.get('reported',old['time']) or now<=old['time']):return
 direction=1 if power>200 else -1 if power<-200 else 0
 now=report
 model['capacity_sample']=dict(time=now,reported=report,soc_reported=soc_report,soc=soc,power=power,direction=direction)
 seg=model.get('capacity_segment')
 if not old or direction==0 or old['direction']!=direction or not 0<now-old['time']<=90:
  model['capacity_segment']=dict(soc=soc,energy=0,direction=direction);return
 if not seg or seg['direction']!=direction:seg=dict(soc=old['soc'],energy=0,direction=direction);model['capacity_segment']=seg
 # Reject a SOC reset/jump or movement opposite to power rather than learning it.
 if abs(soc-old['soc'])>2 or (soc-old['soc'])*direction>1 or soc!=old['soc'] and soc_report<=old.get('soc_reported',old['time']):
  model['capacity_segment']=dict(soc=soc,energy=0,direction=direction);return
 seg['energy']+=(abs(old['power'])+abs(power))/2*(now-old['time'])/3600000
 delta=(seg['soc']-soc)*direction
 if delta>=10:
  estimate=seg['energy']*100/delta;nominal=cfg(s,'kapacita',50)
  if .5*nominal<=estimate<=1.5*nominal:
   samples=model.setdefault('capacity_estimates',[]);samples.append(estimate);del samples[:-20]
   model['capacity_kwh']=round(statistics.median(samples),2)
  model['capacity_segment']=dict(soc=soc,energy=0,direction=direction)

def usable_capacity(s,model):
 nominal=cfg(s,'kapacita',50);samples=model.get('capacity_estimates',[])
 valid=[num(x) for x in samples] if isinstance(samples,list) else []
 valid=[x for x in valid if x is not None and .5*nominal<=x<=1.5*nominal]
 return round(statistics.median(valid),2) if len(valid)>=3 else nominal

def optimize(s,hdo,prices,model,now,_baseline=None,*,allow_charge=True,allow_sale=True,cash_only=False,include_boost=True,charge_bias=0.,blocked_trade=(),flex_boost=False,blocked_sale_days=(),max_nt=False):
 """Finite-horizon dynamic program; 15-min steps, minimum 30-min sale, switching penalty.
 Energy discretization floors all gains and ceils withdrawals to avoid overstating SOC.
 Optional new NT strategy prices household self-use separately from trade cashflow.
 """
 scope=s.get('__variant_scope__') or {};start=scope.get('start',now)
 own=scope.get('own_blocks');forced=own is not None
 requested_actions={t:w['mode'] for w in (own or []) for t in range(w['start'],w['end'],900)}
 cap=num(usable_capacity(s,model));minimum=sale_floor(s);charge_strategy=pref.state(s,pref.CHARGE);sale_strategy=pref.state(s,pref.SALE);soc=scope.get('soc') if scope.get('soc') is not None else val(s,P+'battery');cycle=num(model.get('efficiency_cycle',cfg(s,'ucinnost_cyklu',85)))
 if cap is None or cap<=0 or soc is None or not 0<=soc<=100 or cycle is None or not 0<cycle<=100:return dict(windows=[],reason='Čekám na SOC a platné parametry účinnosti/kapacity',target=99)
 eta=math.sqrt(cycle/100)
 if pref.state(s,pref.RESERVE) in ('Dynamická podle spotřeby','Pevná + dynamická') and cap>0:
  demand=sum(max(0,energy_forecast.predict(model,s,now+i*1800,now)['house_kw']-energy_forecast.predict(model,s,now+i*1800,now)['pv_kw'])*.5 for i in range(8))
  base=max(20,cfg(s,'min_soc',30));minimum=min(99,max(minimum,base+demand/cap*100) if pref.state(s,pref.RESERVE)=='Pevná + dynamická' else max(minimum,20+demand/cap*100))
 if forced:minimum=max(minimum,val(s,'number.deye_stridac_battery_low_soc',minimum))
 if soc is None or cap<=0 or eta<=0:return dict(windows=[],reason='Čekám na SOC a platné parametry',target=99)
 max_e=max(0,(99-minimum)*cap/100)
 if max_e<=0:return dict(windows=[],reason='Rezerva a minimální SOC neponechávají energii pro prodej',target=99)
 step=max(.05,cap/1000);top=int(max_e/step)
 # Negative energy represents a real deficit below the protected sale reserve.
 bottom=math.ceil((-minimum*cap/100)/step)
 initial=max(bottom,min(top,math.floor(((soc-minimum)*cap/100)/step)))
 # Sale reserve protects energy for household use, not from household use.
 # In the cash optimiser, model self-use down to the physical 20% baseline.
 house_floor=math.ceil(((20-minimum)*cap/100)/step) if cash_only else 0
 kw=cfg(s,'nabijeni_kw',3);sell=cfg(s,'prodej_kw',4.8)
 # The configured ceiling is independent of historical forecast derating.
 command_ceiling=kw
 program_keys=[f'number.deye_stridac_program_{i}_power' for i in range(1,7)]
 device=energy_charge.device_ceiling(s,program_keys,kw,now)
 if device is not None:command_ceiling=device;kw=device
 power_scenario=s.get('__sale_power_scenario__')
 saving_penalty=max(0,num(s.get('__saving_trade_penalty__'),0))
 from ..charge_preference import MODEL_KEY,overlap
 preferred_interval=model.get(MODEL_KEY)
 from .sale_duration import projected_power, pair_price
 if (s.get('binary_sensor.energie_auto_rezerva',{}).get('state')=='on' if 'binary_sensor.energie_auto_rezerva' in s else s.get('input_boolean.nabijeni_auta_nizky_tarif',{}).get('state')=='on' or val(s,'sensor.myenergi_wallbox1_power_charging',0)>100):kw=min(kw,3)
 # Configured power stays the actuator ceiling; a separate optional BMS
 # and learned characteristic estimate is used for scheduling.
 charge_info=energy_charge.estimate(s,model,now,kw,soc=soc if scope else None,hdo=hdo)
 requested_kw=kw
 kw=charge_info['available_kw']
 if forced:
  if device is None or charge_info['bms_kw'] is None:raise ValueError('Chybí ověřený nabíjecí limit BMS nebo zařízení')
  command_ceiling=min(command_ceiling,requested_kw)
  attrs=s.get(P+'battery',{}).get('attributes',{})
  amps=num(attrs.get('BMS Discharging Current'));maxamps=num(attrs.get('BMS Max Discharging Current'));volts=charge_info.get('voltage_v')
  discharge=min(amps,maxamps)*volts/1000 if None not in (amps,maxamps,volts) else None
  if any(w['mode']=='sell' for w in own) and (discharge is None or discharge<=0):raise ValueError('Chybí platný limit vybíjení BMS')
 buy=cfg(s,'nakup_cena',3.5);vt=val(s,'input_number.energie_bilance_cena_vt',None);vt=buy if vt is None or vt<0 else vt;threshold=cfg(s,'min_cena',7);margin=cfg(s,'pred_koncem_nt',5)*60
 points={}
 for key,v in prices.items():
  try:
   stamp=dt.datetime.fromisoformat(key)
   if stamp.tzinfo is not None and num(v) is not None:points[int(stamp.timestamp())]=num(v)/1000
  except (ValueError,TypeError):pass
 # Do not plan across missing price data; today's and tomorrow's actual timestamps only.
 anchor=int(start//900)*900;end=min(scope.get('end',float('inf')),dt.datetime.combine(dt.datetime.fromtimestamp(now,TZ).date()+dt.timedelta(days=2),dt.time(),TZ).timestamp())
 # The manual-sale schedule checkbox only selects the time constraint; it
 # does not arm a sale. Reserve only a real armed/active sale, as the HA
 # sale state machine does. Forecast past reservations without crediting
 # unconfirmed manual charge; replan from live SOC on every handoff.
 manual=energy_timeline.manual_reservations(s,now,end)
 blocked_trade=tuple(blocked_trade)+tuple(s.get('__tuv_blocked_trade__',()))+tuple(s.get('__variant_blocked_trade__',()))
 horizon=end
 slots=[]
 nt_windows=[w for w in hdo['windows'] if w['start']>now+1]
 if hdo['nt'] and hdo['current_end'] is not None:nt_windows.append(dict(start=now,end=hdo['current_end']))
 for t in range(anchor,int(end),900):
  if t not in points or t+900>horizon:break
  seconds=900 if t>=start else t+900-start
  if seconds<1:continue
  hour=dt.datetime.fromtimestamp(t,TZ).hour;r=model.get('load',{}).get(str(hour),{})
  prediction=energy_forecast.predict(model,s,t,now)
  solar=prediction['pv_kw'];load=max(0,prediction['house_kw']-solar)
  surplus=max(0,solar-prediction['house_kw'])
  reservation=next((v for v in manual if v['start']<t+900 and v['end']>max(t,start)),None)
  # The tariff can start/end between price quarters (e.g. 16:10–19:10).
  # A charge uses only its actual allowed subinterval. No charge/sale overlap.
  spans=[(max(w['start'],t,start),min(w['end']-margin,t+900)) for w in nt_windows]
  a,b=max(spans,key=lambda ab:ab[1]-ab[0],default=(0,0))
  charge_h=max(0,b-a)/3600 if reservation is None else 0
  sale_kw=projected_power(power_scenario,prediction['house_kw'],sell) if power_scenario else sell
  if forced:sale_kw=max(0,min(sell,4.6,(discharge or 0)-prediction['house_kw']))
  slots.append(dict(sale_kw=sale_kw,t=t,day=dt.datetime.fromtimestamp(t,TZ).date().isoformat(),start=max(t,start),end=t+900,h=seconds/3600,load=load,surplus=surplus,pv=solar,pv_source=prediction['pv_source'],nt=charge_h>0,charge_start=a,charge_end=b,charge_h=charge_h,price=points[t],manual=reservation,trade_blocked=any(a<t+900 and b>max(t,start) for a,b in blocked_trade)))
 if not slots:return dict(windows=[],reason='Čekám na souvislá aktuální cenová data',target=99,created=now)
 horizon=slots[-1]['end']
 power_by_band={k:energy_charge.estimate(s,model,now,requested_kw,k)['available_kw'] for k in range(0,100,10)} if pref.dynamic(s) or pref.state(s,pref.CHARGE)==pref.MAX_SALE else {}
 n=len(slots);memo={};choices={};starts={};own_fail=[]
 short=s.get('__sale_length_experiment__') is True
 experiment=short or bool(power_scenario)
 # New mode values retained energy at avoided VT cost, never counts it as cash revenue.
 terminal_value=max(buy/eta,vt*eta)+.001 if max_nt or charge_strategy==pref.MAX_NT else 0 if charge_strategy==pref.NEEDED else buy/eta
 cutoff=s.get('__active_timer_end__')
 if cutoff is not None:
  # The existing hardware deadline is not extended by an adaptive calculation.
  for x in slots:
   if x['charge_start']<cutoff<x['charge_end']:
    x['charge_end']=cutoff;x['charge_h']=max(0,cutoff-x['charge_start'])/3600;x['nt']=x['charge_h']>0
 # Optional winter top-up is a second pass. Keep every baseline sale slot,
 # and only top up a fully price-covered NT block that has no sale overlap.
 boost=[];fixed_sales=set();frozen_charge=set();last_sale_end=now
 if _baseline is not None:
  sales=[w for w in _baseline.get('windows',[]) if w['mode']=='sell']
  last_sale_end=max((v['end'] for v in sales),default=now)
  owned=energy_timeline.journal(s,'input_text.nt_baterie_prodej')
  if owned and isinstance(owned.get('start'),(int,float)) and isinstance(owned.get('end'),(int,float)):sales.append(owned)
  for w in nt_windows:
   a,b=w['start'],w['end']
   if b<=now or b>slots[-1]['end'] or any(v['start']<b and v['end']>a for v in sales+manual):continue
   if a<=now and not hdo['nt']:continue
   boost.append((a,b))
  fixed_sales={i for i,x in enumerate(slots) if any(w['start']<x['end'] and w['end']>x['start'] for w in _baseline['windows'] if w['mode']=='sell')}
  frozen_charge={i for i,x in enumerate(slots) if any(w['mode']=='charge' and w['start']<x['end'] and w['end']>x['start'] for w in _baseline['windows'])}
  if not boost:return _baseline
 for i,x in enumerate(slots):x['future_sale']=any(y['price']>max(threshold,buy/(eta*eta)) for y in slots[i+1:])
 for x in slots:x['boost']=x['nt'] and any(a<=x['charge_start']+1 and x['charge_end']<=b-margin for a,b in boost)
 if _baseline is not None and not any(x['boost'] for x in slots):return _baseline

 # Prefer early high SOC in real overnight NT. Known prices are authoritative;
 # incomplete next-day prices cannot authorize a fictitious sale. The existing
 # explicit NT reserve / maximum-NT policy can still prepare energy for the house.
 from . import price_statistics
 night_target=max(0,min(99,cfg(s,'nocni_cil_soc',95)))
 night_goal=min(top,math.ceil(((night_target-minimum)*cap/100)/step))
 two=energy_charge.enabled(s,energy_charge.TWO) and night_target>0
 reserve_enabled=energy_charge.enabled(s,'input_boolean.nt_baterie_nt_do99')
 fallback_allowed=not cash_only and allow_charge and charge_strategy!=pref.NEEDED and (reserve_enabled or max_nt or charge_strategy==pref.MAX_NT)
 for i,x in enumerate(slots):
  local=dt.datetime.fromtimestamp(x['t'],TZ);hour=local.hour
  date=local.date()+dt.timedelta(days=1 if hour>=22 else 0)
  coverage=price_statistics.daylight(points,date)
  day_prices=[]
  if night_target>minimum and (hour>=22 or hour<6):
   for a,b in zip(slots[i+1:],slots[i+2:]):
    start=dt.datetime.fromtimestamp(a['t'],TZ);end_local=dt.datetime.fromtimestamp(b['t'],TZ)
    if not a['manual'] and not b['manual'] and not a['trade_blocked'] and not b['trade_blocked'] and a['h']>=.249999 and b['h']>=.249999 and start.date()==date and end_local.date()==date and 6<=start.hour<22 and 6<=end_local.hour<22:
     avg=pair_price(a,b)
     if avg is not None and avg>=threshold and avg>buy/(eta*eta):day_prices.append(avg)
  reason='known_profitable_pair' if day_prices else 'incomplete_prices_reserve' if fallback_allowed and not coverage['complete'] and night_target>minimum and (hour>=22 or hour<6) else None
  x['night_priority']=bool(reason and x['nt'] and not x['manual'] and not x['trade_blocked'])
  x['night_reason']=reason if x['night_priority'] else None
  x['night_price_coverage']=coverage if x['night_priority'] else None
  x['day_price']=max(day_prices,default=None)
 # Retain the whole contiguous NT block when its night portion qualifies.
 for w in nt_windows:
  group=[x for x in slots if x['nt'] and not x['manual'] and not x['trade_blocked'] and w['start']<=x['charge_start'] and x['charge_end']<=w['end']]
  source=next((x for x in group if x['night_priority']),None)
  if source and two:
   for x in group:
    if not x['night_priority']:
     x.update(night_priority=True,night_reason=source['night_reason'],night_price_coverage=source['night_price_coverage'],day_price=source['day_price'])
 # Penalize missing the overnight target at the end of the last eligible slot;
 # a small earlier-charge premium breaks ties in favour of earlier readiness.
 for i,x in enumerate(slots):
  x['night_end']=x['night_priority'] and (i+1==n or not slots[i+1]['night_priority'])
  x['boost_end']=x['boost'] and (i+1==n or not slots[i+1]['boost'])
 from . import weekly_charge
 weekly_config=charge_info['weekly']
 weekly=weekly_config['due']
 weekly_target=weekly_config['target']
 weekly_goal=min(top,math.ceil((weekly_target-minimum)*cap/100/step))
 weekly_slots=[i for i,x in enumerate(slots) if x['nt'] and not x['manual'] and not x['trade_blocked'] and weekly_charge.eligible(x['charge_start'],x['charge_end'],weekly_config)]
 # First available contiguous NT block; if impossible report deficit and try again after new plan.
 if weekly_slots and weekly_config['mode']==weekly_charge.LEGACY:
  contiguous=[weekly_slots[0]]
  for i in weekly_slots[1:]:
   previous=contiguous[-1]
   if i!=previous+1 or slots[i]['charge_start']>slots[previous]['charge_end']+1:break
   contiguous.append(i)
  weekly_slots=contiguous
 # Retry in each eligible fragment; only real evidence confirms completion.
 weekly_set=set(weekly_slots)
 weekly_ends={i for i in weekly_slots if i+1 not in weekly_set or slots[i+1]['charge_start']>slots[i]['charge_end']+1} if weekly else set()
 for i,x in enumerate(slots):
  x['weekly']=weekly and i in weekly_slots
  x['early_checkpoint']=False;x['night_early']=False
  if two and x['night_priority']:
   # Prefer first phase at start; reserve at least 30 min before end for finishing.
   remaining=0
   for y in slots[i+1:]:
    if not y['night_priority']:break
    remaining+=y['charge_h']
   # Leave enough time for the final 95–99% increment plus a configurable buffer.
   final_hours=(99-night_target)*cap/100/max(.001,kw*eta)+energy_charge.cfg(s,'nocni_rezerva_min',30)/60
   x['night_early']=remaining>=final_hours
   x['early_checkpoint']=final_hours<=remaining<final_hours+.25
 readiness_value=max(1,buy/(eta*eta))*2

 # Modes: 0 hold, 1 charge, 2 completed sale, 3 first half of a sale requiring continuation.
 def solve(i,e,mode):
  key=(i,e,mode)
  if key in memo:return memo[key]
  if len(memo)%1024==0:
   if s.get('__compute_cancel__') is not None and s['__compute_cancel__']():raise TimeoutError('Generování zrušeno')
   if s.get('__compute_deadline__') is not None and time.monotonic()>s['__compute_deadline__']:raise TimeoutError('Překročen časový rozpočet plánovače')
  if i==n:
   if mode in (3,4) or (scope.get('target_soc') is not None and round(minimum+e*step/cap*100,1)!=scope['target_soc']):return -1e8
   return 0 if cash_only else max(0,e-house_floor if max_nt else e)*step*terminal_value
  x=slots[i];h=x['h'];load=x['load'];opts=[]
  avoided=(buy*x['charge_h']+vt*max(0,h-x['charge_h']))/h if max_nt and h>0 else buy
  if x['manual']:
   if mode not in (3,4):
    # Conservative projected depletion during manual sale; no speculative
    # energy from a manual charge. Actual SOC replaces it at handoff.
    floor=math.ceil(((x['manual'].get('min_soc',0)-minimum)*cap/100)/step)
    ne=min(e,max(bottom,floor)) if x['manual']['kind']=='sale' else e
    ne=max(bottom,ne-min(max(0,ne-house_floor),math.ceil(load*h/eta/step)))
    opts.append(('hold',ne,0,0))
  if not x['manual'] and mode not in (3,4):
   consumed=min(max(0,e-house_floor),math.ceil(load*h/eta/step));solar_gain=min(top-e,int(min(x['surplus'],kw)*h*eta/step));opts.append(('hold',e-consumed+solar_gain,0,0 if cash_only else min(load*h,max(0,e-house_floor if max_nt else e)*step*eta)*avoided))
  if (allow_charge or x['boost'] or x['weekly'] or (cash_only and _baseline is not None and i in frozen_charge)) and mode!=3 and x['nt'] and not x['trade_blocked'] and e<top and (x['charge_h']>=.249 or mode in (1,4) or (i+1<n and slots[i+1]['nt'] and slots[i+1]['charge_start']<=x['charge_end']+1)):
   ch=x['charge_h'];outside=max(0,h-ch)
   base_e=e-min(max(0,e-house_floor),math.ceil(load*outside/eta/step))
   slot_kw=power_by_band.get(int(max(0,min(99,minimum+base_e*step/cap*100))//10)*10,kw)
   gain=min(top-base_e,int(slot_kw*ch*eta/step))
   # First phase is a readiness checkpoint, not a cap: reaching the high
   # target early must not artificially delay the final safe increment.
   if x['weekly'] and not x['boost'] and not two and not allow_sale:gain=min(gain,max(0,weekly_goal-base_e))
   if gain>0:
    bonus=max(0,min(base_e+gain,night_goal)-min(base_e,night_goal))*step*(.00001 if cash_only else .15) if x['night_priority'] else 0
    if x['night_priority']:
     goal=top if two else night_goal
     bonus+=max(0,min(base_e+gain,goal)-min(base_e,goal))*step*(n-i)/n*(.015 if cash_only else .25)
    # In the additional strategy prefer use of NT where the stored energy has value;
    # a small tie-breaker favours readiness without inventing revenue.
    # A small bounded objective preference, never a cashflow or authority.
    # Only an already eligible charge action can receive this reward.
    if preferred_interval and ch>0:
     bonus+=.05*gain*step*overlap(preferred_interval,x['charge_start'],x['charge_end'])/(ch*3600)
    if max_nt:bonus+=gain*step*.02
    if charge_strategy==pref.MAX_NT and not cash_only:bonus+=gain*step*max(0,vt-buy+.1)
    if charge_strategy==pref.MAX_SALE and not cash_only and x['future_sale']:bonus+=gain*step*.05
    opts.append(('charge',base_e+gain,1 if h>=.249 else 4,-(slot_kw*ch*(buy+charge_bias) if cash_only else min(slot_kw*ch,(top-base_e)*step/eta)*buy)+bonus))
  # Begin only when >=30min remains and the next pair's mean meets user minimum.
  sale_kw=x['sale_kw']
  mean=pair_price(x,slots[i+1]) if i+1<n else None
  begin=i+1<n and not slots[i+1]['manual'] and not slots[i+1]['trade_blocked'] and x['h']>=.249999 and slots[i+1]['h']>=.249999 and mean is not None and mean>=threshold
  single=short and x['h']>=.249999 and x['price']>=threshold
  allowed=mode!=4 and (mode==3 or begin or single)
  if allow_sale and allowed and (not power_scenario or sale_kw>=.1) and (not forced or sale_kw>=.1 and x['price']>=0) and not x['manual'] and not x['trade_blocked'] and x['day'] not in blocked_sale_days:
   need=math.ceil((sale_kw+load)*h/eta/step)
   if need<=e:
    reward=sale_kw*h*x['price']+(0 if cash_only else load*h*avoided) - (0.25 if sale_strategy==pref.CONT and mode not in (2,3) else 0.08 if sale_strategy==pref.MIX and mode not in (2,3) else 0) + (0.02*sale_kw*h*max(0,x['price']-threshold) if sale_strategy==pref.PEAK else 0)
    reward-=saving_penalty*need*step
    if mode==3 or begin:opts.append(('sell',e-need,2 if mode==3 else 3,reward))
    if single and mode!=3:opts.append(('sell',e-need,2,reward))
  if _baseline is not None:
   if flex_boost:
    # Boost and sell cannot share any part of an NT window.
    if any(a<x['end'] and b>x['start'] for a,b in boost):opts=[o for o in opts if o[0]!='sell']
   else:opts=[o for o in opts if (o[0]=='sell')==(i in fixed_sales)]
   if not flex_boost and cash_only and x['start']<last_sale_end and not x['boost'] and i not in frozen_charge and i not in fixed_sales:
    opts=[o for o in opts if o[0]=='hold']
  if forced:
   wanted=requested_actions.get(x['t'],'hold')
   # At the physical upper target there is nothing to charge. Do not
   # invent an extra purchase or reject an otherwise safe idle remainder.
   opts=[o for o in opts if o[0]==wanted or (wanted=='charge' and e>=top and o[0]=='hold' and not x['manual'] and not x['trade_blocked'] and x['nt'])]
   if not opts and len(own_fail)<20:
    why='SOC, dostupný výkon nebo minimální délka okna'
    if x['manual'] or x['trade_blocked']:why='Kolize s prioritním režimem'
    elif wanted=='charge' and not x['nt']:why='Mimo povolené NT / ochranný čas před koncem NT'
    elif wanted=='sell' and sale_kw<.1:why='Nedostupný výkon vybíjení BMS po odečtení domu'
    elif wanted=='sell' and x['price']<0:why='Záporná výkupní cena'
    elif wanted=='sell' and mode!=3 and (not begin):why='Minimální délka 30 min nebo průměrná prodejní cena pod nastaveným limitem'
    elif wanted=='sell' and math.ceil((sale_kw+load)*h/eta/step)>e:why='Nedostatek energie nad chráněným SOC'
    own_fail.append((x['start'],wanted,why))
  best=(-1e9,None);best_starts=10**9
  for action,ne,nm,reward in opts:
   score=reward+solve(i+1,ne,nm)
   if x['night_end'] and not cash_only:score-=max(0,(top if two else night_goal)-ne)*step*readiness_value
   if x['early_checkpoint']:score-=max(0,night_goal-ne)*step*(.02 if cash_only else readiness_value)
   if i in weekly_ends:score-=max(0,weekly_goal-ne)*step*100
   if x['boost_end']:score-=max(0,top-ne)*step*1000
   switches=int(action=='sell' and mode not in (2,3))+starts.get((i+1,ne,nm),0) if experiment else 0
   if score>best[0] or experiment and abs(score-best[0])<=1e-9 and switches<best_starts:
    best=(score,(action,ne,nm));best_starts=switches
  memo[key]=best[0];choices[key]=best[1]
  if experiment:starts[key]=best_starts
  return best[0]
 score=solve(0,initial,0)
 if (forced or scope.get('target_soc') is not None) and score<=-1e7:
  if _baseline is not None:return _baseline
  if forced:
   fail=min(own_fail,key=lambda v:v[0]) if own_fail else None
   detail=(dt.datetime.fromtimestamp(fail[0],TZ).strftime('%d.%m. %H:%M')+' – '+fail[2]) if fail else 'Nesouhlasí konečný SOC nebo souvislý prodej alespoň 30 min'
   return dict(windows=[],reason='Vlastní plán není proveditelný: '+detail,target=99,created=now,horizon_end=horizon)
  return dict(windows=[],reason='Nelze dosáhnout půlnočního SOC zachovaného dne v povolených mezích',target=99,created=now,horizon_end=horizon)
 # Diagnostic-only path reconstruction. The optimiser's options, scores and result are untouched.
 if s.get('__trace__') is not None and s.get('input_select.nt_baterie_logovani',{}).get('state','DEBUG')=='DEBUG':
  try:
   from . import energy_diagnostics
   energy_diagnostics.trace_solver(s,hdo,prices,model,now,slots,choices,initial,step,eta,sell,threshold,minimum,cap,allow_sale,blocked_sale_days,_baseline,flex_boost,boost,locals().get('fixed_sales',set()),score,dict(allow_charge=allow_charge,allow_sale=allow_sale,cash_only=cash_only,include_boost=include_boost,charge_bias=charge_bias,blocked_trade=blocked_trade,flex_boost=flex_boost,blocked_sale_days=blocked_sale_days,max_nt=max_nt))
  except Exception:pass
 if _baseline is not None and score<=-1e7:return _baseline
 e=initial;mode=0;windows=[];conditional=False
 night_charge_kwh=0.;night_checkpoints=[]
 for i,x in enumerate(slots):
  choice=choices.get((i,e,mode))
  if choice is None:break
  action,ne,nm=choice
  label=x['manual']['kind'] if x['manual'] else ''
  conditional=conditional or bool(label)
  def emit(kind,a,b,energy):
   if b<=a:return
   h=(b-a)/3600;end_soc=round(minimum+(energy*step)/cap*100,1)
   reserve=bool(kind=='charge' and (x['boost'] or x['weekly'] or reserve_enabled and x['night_reason']=='incomplete_prices_reserve'))
   # Use the same pre-charge SOC as the selected DP option, including load
   # outside a partial HDO slot. The emitted power is a forecast, not a command.
   base_e=e-min(max(0,e-house_floor),math.ceil(x['load']*max(0,x['h']-x['charge_h'])/eta/step))
   planned_power=power_by_band.get(int(max(0,min(99,minimum+base_e*step/cap*100))//10)*10,kw) if kind=='charge' else x['sale_kw'] if kind=='sell' else 0
   if forced and kind=='charge':planned_power=min(planned_power,max(0,(energy-base_e)*step/max(1e-9,h*eta)))
   nonlocal night_charge_kwh
   # Actual model-implied AC input from the selected quantised DC gain.
   # Keep the existing executable window and command ceiling unchanged.
   expected_ac=min(h*planned_power,max(0,(energy-base_e)*step/eta)) if kind=='charge' else 0.
   if kind=='charge' and x['night_priority']:night_charge_kwh+=expected_ac
   stage=('první' if x['night_early'] else 'dobití') if kind=='charge' and two and x['night_priority'] else ''
   if windows and not (scope and a==scope.get('mid')) and windows[-1].get('reserve_candidate',False)==reserve and windows[-1]['mode']==kind and windows[-1].get('weekly_charge',False)==bool(kind=='charge' and x['weekly']) and windows[-1]['power']==planned_power and windows[-1].get('night_stage','')==stage and windows[-1]['end']==a and windows[-1].get('manual','')==label and windows[-1].get('conditional',False)==conditional:
    w=windows[-1];w['end']=b;w['price_sum']+=x['price']*h;w['hours']+=h;w['end_soc']=end_soc
   else:windows.append(dict(mode=kind,start=a,end=b,power=planned_power,night_stage=stage if kind=='charge' else '',weekly_charge=bool(kind=='charge' and x['weekly']),price_sum=x['price']*h,hours=h,end_soc=end_soc,manual=label,conditional=conditional,reserve_candidate=reserve))
   if kind=='charge':
    windows[-1].setdefault('charge_forecast',[]).append(dict(start=a,end=b,ac_kwh=expected_ac,dc_gain_kwh=max(0,(energy-base_e)*step),soc_before=round(minimum+base_e*step/cap*100,4),soc_after=end_soc,nominal_kw=planned_power))
  if action=='charge':
   a,b=x['charge_start'],x['charge_end'];emit('hold',x['start'],a,e);emit('charge',a,b,ne);emit('hold',b,x['end'],ne)
  else:emit(action,x['start'],x['end'],ne)
  if x['night_end']:night_checkpoints.append(dict(end=x['end'],soc=round(minimum+ne*step/cap*100,1),conditional=conditional))
  e,mode=ne,nm
 for w in windows:
  w['avg']=round(w.pop('price_sum')/w.pop('hours'),4)
  if w['mode']=='charge':
   w['charge_command_ceiling_kw']=max(w['power'],command_ceiling)
   if w.get('weekly_charge') and weekly_config['mode']!=weekly_charge.LEGACY:w.update(weekly_policy=weekly_config['mode'],weekly_target=weekly_target,weekly_window=weekly_charge.window_key(weekly_config))
 target=next((w['end_soc'] for w in windows if w['mode']=='charge'),99)
 result=dict(windows=windows,target=min(99,math.ceil(max(minimum,target))),capacity_kwh=cap,sale_floor=minimum,night_target_soc=night_target,night_priority=any(x['night_priority'] for x in slots),reason='Plán podle cen, NT, rezervy a spotřeby; přednost nočnímu NT při výhodném denním prodeji',horizon_end=horizon,replan_after_manual=bool(manual),manual_reservations=manual,created=now,confidence='historie' if model.get('load') else 'výchozí odhad',charge_kw=kw,charge_availability=charge_info,sell_kw=sell,pv_forecast_kwh=round(sum(x['pv']*x['h'] for x in slots),2),forecast=energy_forecast.predict(model,s,now,now),efficiency_cycle=round(eta*eta*100,2),boost_nt=bool(boost))
 solar_days={}
 for x in slots:
  day=solar_days.setdefault(x['day'],dict(kwh=0.,external_hours=0.,fallback_hours=0.))
  day['kwh']+=x['pv']*x['h'];day['external_hours' if x['pv_source']=='Forecast.Solar' else 'fallback_hours']+=x['h']
 result['solar_forecast_days']={k:{n:round(v,4) for n,v in d.items()} for k,d in solar_days.items()}
 if cash_only:result['house_forecast_floor_soc']=20
 if max_nt:result['reason']='Maximální využití NT a výhodného prodeje; zbývající zásoba má hodnotu úspory VT';result['strategy']='max_nt';result['vt_value']=vt
 if manual:result['reason']+='; po ručním režimu je plán podmíněný skutečným SOC'
 if boost:result['reason']+='; dobíjení NT bez prodeje až na 99 %'
 from .economic_projection import path_resources
 result['charge_availability']['command_ceiling_kw']=command_ceiling
 result['night_readiness']=dict(target_soc=99 if two else night_target,first_checkpoint_soc=night_target if two else None,
  price_coverage=[dict(x['night_price_coverage'],reason=x['night_reason'],best_pair_kwh=x['day_price']) for i,x in enumerate(slots) if x['night_priority'] and (i==0 or not slots[i-1]['night_priority'])],
  planned_charge_kwh=round(night_charge_kwh,4),
  checkpoints=night_checkpoints,
  forecast_only=True,prices_not_invented=True)
 result['resource_estimates']=path_resources(slots,choices,initial,step,eta,minimum,cap,house_floor,hdo,buy,vt,sell)
 if experiment:result['analysis_only']=True
 result['objective_score']=round(score,4);result['preferences']=dict(charge=charge_strategy,sale=sale_strategy,reserve=pref.state(s,pref.RESERVE),load=pref.state(s,pref.LOAD));result['weekly95']=dict(weekly_config,planned=any(w.get('end_soc',0)>=weekly_target and w['mode']=='charge' and (weekly_config['mode']==weekly_charge.LEGACY or w.get('weekly_charge')) for w in windows),eligible_nt_hours=round(sum(slots[i]['charge_h'] for i in weekly_slots),3) if weekly else None,forecast_only=True)
 weekly_windows=[w for w in windows if w.get('weekly_charge') and w['mode']=='charge']
 result['weekly95'].update(planned_windows=[dict(start=w['start'],end=w['end'],end_soc=w['end_soc'],conditional=w.get('conditional',False)) for w in weekly_windows],
  planned_charge_kwh=round(sum(sum(q['ac_kwh'] for q in w['charge_forecast']) for w in weekly_windows),4),
  upper_purchase_cost_kc=round(sum((w['end']-w['start'])*energy_charge.charge_cost_power(w)/3600*buy for w in weekly_windows),2),
  cost_includes_other_purposes=True)
 result['nt_notes']=[]
 for w in sorted(nt_windows,key=lambda w:w['start']):
  a,b=w['start'],w['end']
  if a>=end:continue
  covered=[v for v in windows if v['start']<b and v['end']>a]
  if any(v['mode']=='charge' for v in covered):why='Plánované nabíjení'
  elif a>=horizon or b>horizon:why='Chybí část cenových dat'
  elif any(v['start']<b and v['end']>a for v in manual):why='Přednost ručního režimu'
  elif any(v['mode']=='sell' for v in covered):why='Přednost prodeje'
  elif b-a<=margin:why='Ochranný čas před koncem NT'
  else:why='Nabíjení nebylo vybráno (SOC, spotřeba a ekonomika plánu)'
  result['nt_notes'].append(dict(start=a,end=b,reason=why))
 if _baseline is None and include_boost and s.get('input_boolean.nt_baterie_nt_do99',{}).get('state')=='on':return optimize(s,hdo,prices,model,now,result,allow_charge=allow_charge,allow_sale=allow_sale,cash_only=cash_only,include_boost=include_boost,charge_bias=charge_bias,blocked_trade=blocked_trade,max_nt=max_nt)
 return result

def account(ledger,s,now,ai_mode):
 """Only fresh, nighttime/no-PV, grid-confirmed flow. Ambiguous periods are explicit gaps."""
 keys=['battery_power','external_power','pv_power','load_ups_power']
 values={k:val(s,P+k) for k in keys};ok=all(v is not None and fresh(s,P+k,now) for k,v in values.items())
 car=val(s,'sensor.myenergi_wallbox1_power_charging');ok=ok and car is not None and fresh(s,'sensor.myenergi_wallbox1_power_charging',now)
 sample=dict(time=now,mode=ai_mode,ok=bool(ok),values=values,car=car,price=val(s,'sensor.current_sell_electricity_price_15min') if fresh(s,'sensor.current_sell_electricity_price_15min',now,1000) else None,buy=cfg(s,'nakup_cena',3.5))
 old=ledger.get('sample');ledger['sample']=sample
 if not old:return
 elapsed=now-old['time'];day=dt.datetime.fromtimestamp(old['time'],TZ).date().isoformat()
 if old['mode'] not in ('charge','sell'):return
 row=ledger.setdefault('days',{}).setdefault(day,dict(buy_kwh=0,sell_kwh=0,cost=0,revenue=0,gap_seconds=0,confirmed_seconds=0))
 if not 0<elapsed<=90 or dt.datetime.fromtimestamp(now,TZ).date().isoformat()!=day or not ok or not old['ok'] or old['mode']!=ai_mode:
  row['gap_seconds']+=max(0,elapsed);return
 vals=old['values'];pv=vals['pv_power'];grid=vals['external_power'];bp=vals['battery_power'];house=vals['load_ups_power'];car=old['car'];h=elapsed/3600
 # Only non-ambiguous no-PV intervals; no inferred solar/grid split is recorded as confirmed.
 if abs(pv)>1 or abs(values['pv_power'])>1 or house<0 or car<0:
  row['gap_seconds']+=elapsed;return
 if ai_mode=='charge' and bp<-100 and grid>0 and car<=1:
  watts=grid-house
  if watts>0 and .65<=-bp/watts<=1.05:
   energy=watts*h/1000;row['buy_kwh']+=energy;row['cost']+=energy*old['buy'];row['confirmed_seconds']=row.get('confirmed_seconds',0)+elapsed;return
 if ai_mode=='sell' and grid<-100 and bp>100 and old['price'] is not None and s.get('sensor.current_sell_electricity_price_15min',{}).get('attributes',{}).get('unit_of_measurement')=='Kč/MWh':
  energy=-grid*h/1000;row['sell_kwh']+=energy;row['revenue']+=energy*old['price']/1000;row['confirmed_seconds']=row.get('confirmed_seconds',0)+elapsed;return
 row['gap_seconds']+=elapsed

def summary(ledger,now):
 today=dt.datetime.fromtimestamp(now,TZ).date();closed={k:v for k,v in ledger.get('days',{}).items() if k<today.isoformat()};out={}
 valid={k:v for k,v in closed.items() if v.get('confirmed_seconds',1)>0}
 for tag,rows in [('celkem',valid),('7dni',{k:v for k,v in valid.items() if k>=(today-dt.timedelta(days=7)).isoformat()})]:
  for key in ['buy_kwh','sell_kwh','cost','revenue']:out[tag+'_'+key]=round(sum(v.get(key,0) for v in rows.values())+(ledger.get('carry',{}).get(key,0) if tag=='celkem' else 0),3) if rows or (tag=='celkem' and ledger.get('carry')) else None
  out[tag+'_profit']=round(out[tag+'_revenue']-out[tag+'_cost'],2) if out[tag+'_revenue'] is not None else None
 out['gap_seconds']=sum(r.get('gap_seconds',0) for r in closed.values())+ledger.get('carry',{}).get('gap_seconds',0);out['closed_until']=(today-dt.timedelta(days=1)).isoformat();out['quality']='Potvrzené úseky; neúplné' if out['gap_seconds'] else 'Potvrzené úseky' if closed else 'Čekám na první uzavřený den'
 return out
