"""Charge readiness model; BMS attributes are advisory, never override hardware."""
import math, datetime as dt
from . import energy_preferences as pref
from .learning_quality import physical,coherent
import statistics
from zoneinfo import ZoneInfo
TZ=ZoneInfo('Europe/Prague'); P='sensor.deye_stridac_'
DYNAMIC='input_boolean.nt_baterie_bms_plan'; TWO='input_boolean.nt_baterie_nocni_dve_faze'; WEEK='input_boolean.nt_baterie_tyden95'; TIMER='input_boolean.nt_baterie_casova_pojistka'
def number(v,d=None):
 try:
  x=float(v);return x if math.isfinite(x) else d
 except (ValueError,TypeError):return d
def state(s,e,d=None):return s.get(e,{}).get('state',d)
def enabled(s,e):return state(s,e)=='on'
def fresh(s,e,now,age=300):return 0<=now-number(s.get(e,{}).get('reported'),-1e20)<=age
def cfg(s,k,d):return number(state(s,'input_number.nt_baterie_'+k),d)
def read(s,now):
 a=s.get(P+'battery',{}).get('attributes',{}); valid=physical(s,P+'battery',now,('%',),0,100) is not None
 i=number(a.get('BMS Charging Current'));v=number(a.get('BMS Voltage'));m=number(a.get('BMS Max Charging Current'))
 temp=next((number(a[k]) for k in ('BMS Temperature','Battery Temperature','BMS Battery Temperature') if valid and k in a and number(a[k]) is not None),None)
 if temp is None:
  for k in ('battery_temperature','battery_temp'):
   reading=physical(s,P+k,now,('°C','C'),-40,100)
   if reading is not None:temp=reading[0];break
 # Use the coldest fresh module cell temperature for new adaptive modes.
 if pref.state(s,pref.POWER)==pref.ADAPT or pref.state(s,pref.CHARGE)==pref.MAX_SALE:
  cells=[r[0] for k in s if k.endswith('_min_cell_temperature') and 'deye' in k for r in [physical(s,k,now,('°C','C'),-40,100)] if r is not None]
  cells=[x for x in cells if x is not None and -40<=x<=100]
  if cells:temp=min(cells)
 if temp is not None and not -40<=temp<=100:temp=None
 cap=min(i,m) if i is not None and m is not None and m>=0 else i if m is None else None
 limit=cap*v/1000 if valid and cap is not None and 0<=cap<=2000 and v is not None and 30<=v<=70 else None
 power=physical(s,P+'battery_power',now,('W',),-100000,100000);actual=max(0,-power[0]/1000) if power is not None else None
 return dict(bms_current_a=i,bms_max_a=m,voltage_v=v,temperature_c=temp,soc=number(state(s,P+'battery')),bms_kw=limit,measured_kw=actual,fresh=valid)
def bucket(soc,temp):return f'{int(max(0,min(99,soc))//10)*10}:{int(temp//5)*5 if temp is not None else "unknown"}'
def quiet_inputs(s,now):
 # Unknown/stale power is not evidence that the car or PV is inactive.
 pv=physical(s,P+'pv_power',now,('W',),0,100)
 car=physical(s,'sensor.myenergi_wallbox1_power_charging',now,('W',),0,100)
 return pv is not None and (bool(s.get('__house_aggregate__')) or coherent(pv,car))
def physical_grid_charge(s,now):
 """Actual meter evidence plus fresh real registers, not a plan or shadow command."""
 rows=[physical(s,P+k,now,('W',),lo,hi) for k,lo,hi in (
  ('battery_power',-100000,-100),('external_power',0,100000),
  ('load_ups_power',0,100000),('pv_power',0,100))]
 if not coherent(*rows) or not quiet_inputs(s,now):return False
 bp,grid,house,pv=(r[0] for r in rows);ac=grid-house
 if ac<=0 or not .65<=-bp/ac<=1.05:return False
 active=False
 for i in range(1,7):
  key=f'select.deye_stridac_program_{i}_charging';row=s.get(key,{})
  if row.get('hypothetical_register') or not fresh(s,key,now,300) or state(s,key) not in ('Disabled','Grid','Generator','Both'):return False
  if state(s,key) in ('Grid','Both'):
   power=f'number.deye_stridac_program_{i}_power'
   if s.get(power,{}).get('hypothetical_register') or not fresh(s,power,now,300) or number(state(s,power),-1)<cfg(s,'nabijeni_kw',3)*1000-100:return False
   active=True
 return active

def observe(model,s,now,charging=False,hdo=None):
 from . import weekly_charge
 weekly_charge.observe(model,s,now,hdo)
 r=read(s,now);hist=model.setdefault('charge_characteristic',{})
 if weekly_charge.verified(s,now) is not None and r['fresh'] and r['soc'] is not None and 95<=r['soc']<=100:
  old=number(model.get('last_soc95'),0);stamp=number(s[P+'battery'].get('reported'),0)
  if old>now or stamp>old:model['last_soc95']=stamp
 report=number(s.get(P+'battery',{}).get('reported'))
 if r['bms_kw'] is not None and report is not None and report>model.get('last_bms_at',0):
  model['last_bms_kw']=r['bms_kw'];model['last_bms_at']=report
 if not charging or not r['fresh'] or r['soc'] is None or r['bms_kw'] is None or r['bms_kw']<=0 or r['measured_kw'] is None or not .1<=r['measured_kw']<=r['bms_kw']*1.05 or not coherent(physical(s,P+'battery',now,('%',),0,100),physical(s,P+'battery_power',now,('W',),-100000,100000)):return
 if now-model.get('charge_sample_at',0)<60:return
 reported=number(s.get(P+'battery_power',{}).get('reported'))
 if reported is None or reported<=model.get('charge_sample_reported',0):return
 if not quiet_inputs(s,now) or state(s,'binary_sensor.energie_auto_rezerva')=='on':return
 if any(state(s,f'select.deye_stridac_program_{i}_charging') in ('Grid','Both') and number(state(s,f'number.deye_stridac_program_{i}_power'),0)<cfg(s,'nabijeni_kw',3)*1000-100 for i in range(1,7)):return
 key=bucket(r['soc'],r['temperature_c']);old=hist.get(key,{});n=old.get('n',0);x=r['measured_kw'];hist[key]=dict(n=min(10000,n+1),kw=round(.8*old.get('kw',x)+.2*x,3),bms_kw=r['bms_kw'],at=now);model['charge_sample_at']=now;model['charge_sample_reported']=reported
 # retain last observed reliable limit for a temporary missing report
 # last_bms_at is the physical report timestamp, not polling time.

def estimate(s,model,now,requested,soc=None,hdo=None):
 r=read(s,now);limit=requested;source='nastavený výkon'
 if pref.dynamic(s) or (pref.state(s,pref.CHARGE)==pref.MAX_SALE and pref.state(s,pref.POWER)!=pref.FIXED):
  b=r['bms_kw'];previous=model.get('last_bms_kw')
  if b is not None:limit=min(limit,b);source='BMS (odhad pro celou sestavu)'
  elif previous is not None and 0<=now-model.get('last_bms_at',0)<=86400:limit=min(limit,max(0,previous));source='poslední známý BMS limit – neaktuální'
  else:source='BMS nedostupná – pouze nastavený odhad'
  q=r['soc'] if soc is None else soc
  if q is not None and pref.adaptive(s):
   sample=model.get('charge_characteristic',{}).get(bucket(q,r['temperature_c']),{})
   if sample.get('n',0)>=3 and 0<=now-sample.get('at',0)<14*86400:
    # Recent live BMS increase takes precedence over obsolete lower samples.
    if b is None or (sample.get('bms_kw') is not None and b<=sample['bms_kw']*1.3) or sample['kw']>=.7*b:limit=min(limit,sample['kw']);source+=' + historie SOC/teploty'
   test=model.get('charge_test_last',{})
   if test.get('samples',0)>=4 and 0<=now-test.get('at',0)<3600 and test.get('soc') is not None and bucket(q,r['temperature_c'])==bucket(test['soc'],test.get('temperature_c')) and b is not None and test.get('bms_kw') is not None and b<=test['bms_kw']*1.15:
    limit=min(limit,test['kw']);source+=' + pětiminutové měření'
 last95=number(model.get('last_soc95'))
 if last95 is not None and not 0<last95<=now:last95=None
 from . import weekly_charge
 weekly=weekly_charge.status(s,model,now,hdo)
 r.update(requested_kw=requested,available_kw=round(max(0,limit),3),source=source,last_soc95=last95,weekly_due=weekly['due'],weekly=weekly)
 return r

def register_power(raw,entities,ceiling_kw,now):
 """Maximum legal setpoint per program, never round upward. Return actual
 maximum written power (all programs may have different register steps)."""
 ceiling=number(ceiling_kw)
 if ceiling is None or ceiling<.1:return None
 rows={}
 for key in entities:
  a=raw.get(key,{}).get('attributes',{})
  lo=number(a.get('min'));hi=number(a.get('max'));step=number(a.get('step'))
  if not fresh(raw,key,now) or None in (lo,hi,step) or not 0<=lo<=hi or step<=0:return None
  top=min(hi,ceiling*1000)
  if top<lo:return None
  value=lo+math.floor((top-lo)/step+1e-10)*step
  if value>top+1e-7 or value<100:return None
  rows[key]=value
 return (rows,max(rows.values())/1000) if rows else None

def device_ceiling(raw,entities,requested,now):
 """Common hardware ceiling for all six programs; no guessed register range."""
 maxima=[]
 for key in entities:
  a=raw.get(key,{}).get('attributes',{})
  v=number(a.get('max'))
  if v is None or v<0 or not fresh(raw,key,now):return None
  maxima.append(v/1000)
 return min([requested]+maxima)

def charge_cost_power(window):
 """Conservative approved AC upper bound for newly planned charges.
 Legacy approved windows keep their original power semantics."""
 return max(0,number(window.get('charge_command_ceiling_kw',window.get('power')),0))

def time_layout(start,end,now):
 """Six sorted minute boundaries, only one non-wrapping daily Grid interval.
 Reject DST transition day, too short window and ambiguous midnight crossover.
 Long windows are cut at midnight; next tick must explicitly re-arm.
 """
 here=dt.datetime.fromtimestamp(now,TZ);day=here.date();mid=dt.datetime.combine(day,dt.time(),TZ);nextmid=dt.datetime.combine(day+dt.timedelta(days=1),dt.time(),TZ)
 if nextmid.timestamp()-mid.timestamp()!=86400:return None
 a=max(0,int((max(start,mid.timestamp())-mid.timestamp())//60));b=min(1439,int((end-mid.timestamp())//60));current=(now-mid.timestamp())/60
 if not a<=current<b or b-a<2:return None
 boundaries={0,a,b}
 for x in sorted(range(1,1440),key=lambda x:(a<x<b,abs(x%240),x)):
  if len(boundaries)>=6:break
  boundaries.add(x)
 times=sorted(boundaries)
 return [(f'{x//60:02d}:{x%60:02d}:00','Grid' if a<=x<b else 'Disabled') for x in times]


def test_observe(model,s,now,charging):
 if pref.state(s,pref.TEST)!='on' or pref.state(s,pref.CHARGE)!=pref.MAX_SALE or not charging or state(s,'input_boolean.energie_centralni_stop')=='on' or state(s,'binary_sensor.cez_hdo_lowtariffactive_2850_601d25h2190000000001_1')!='on':
  model.pop('charge_test_session',None);return False
 r=read(s,now)
 if not r['fresh'] or not quiet_inputs(s,now) or r['bms_kw'] is None or r['bms_kw']<=0 or r['measured_kw'] is None or not .1<=r['measured_kw']<=r['bms_kw']*1.05 or not coherent(physical(s,P+'battery',now,('%',),0,100),physical(s,P+'battery_power',now,('W',),-100000,100000)):
  model.pop('charge_test_session',None);return False
 if state(s,'binary_sensor.energie_auto_rezerva')=='on' or any(state(s,f'select.deye_stridac_program_{i}_charging') in ('Grid','Both') and number(state(s,f'number.deye_stridac_program_{i}_power'),0)<cfg(s,'nabijeni_kw',3)*1000-100 for i in range(1,7)):
  model.pop('charge_test_session',None);return False
 if model.get('charge_test_last',{}).get('at',0)>now-3600:return False
 a=model.setdefault('charge_test_session',dict(start=now,rows=[]))
 reported=number(s.get(P+'battery_power',{}).get('reported'),0)
 if a['rows']:
  last=a['rows'][-1]
  if reported<=last['reported']:
   if now-last['reported']>90:model.pop('charge_test_session',None)
   return False
  if reported-last['reported']>90 or bucket(r['soc'],r['temperature_c'])!=bucket(last['soc'],last.get('temperature_c')) or abs(r['bms_kw']-last['bms_kw'])>max(.1,.15*last['bms_kw']):
   a.update(start=reported,rows=[])
 if not a['rows']:a['start']=reported
 a['rows'].append(dict(at=now,reported=reported,**r))
 if reported-a['start']<300 or len(a['rows'])<5:return False
 rows=a['rows'][1:];kw=statistics.median(x['measured_kw'] for x in rows)
 model['charge_test_last']=dict(at=now,start=a['start'],kw=kw,samples=len(rows),soc=r['soc'],temperature_c=r['temperature_c'],bms_kw=r['bms_kw'],rows=rows)
 model.pop('charge_test_session',None);return True
