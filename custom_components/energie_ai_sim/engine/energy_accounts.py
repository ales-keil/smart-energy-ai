"""Measured-flow cash ledger and FIFO cost basis. Unknown origin is never zero cost."""
import datetime as dt
from zoneinfo import ZoneInfo
TZ=ZoneInfo('Europe/Prague');P='sensor.deye_stridac_'
def number(v):
 try:
  x=float(v);return x if abs(x)<1e12 else None
 except (ValueError,TypeError):return None
def state(s,e):return number(s.get(e,{}).get('state'))
def add(l,energy,cost):
 if energy<=1e-8:return
 lots=l.setdefault('lots',[])
 # Merge adjacent purchases with equal unit cost only, keeping FIFO order.
 unit=cost/energy if cost is not None else None
 if lots and ((unit is None and lots[-1]['cost'] is None) or (unit is not None and lots[-1]['cost'] is not None and abs(lots[-1]['cost']/lots[-1]['dc']-unit)<.00001)):
  lots[-1]['dc']+=energy
  if cost is not None:lots[-1]['cost']+=cost
 else:lots.append(dict(dc=energy,cost=cost))
 # Keep chronological distinct-price lots; collapsing them changes FIFO.
def take(l,energy):
 total=energy;known=0;cost=0;lots=l.setdefault('lots',[])
 while energy>1e-8 and lots:
  x=lots[0];amount=min(energy,x['dc']);ratio=amount/x['dc']
  if x['cost'] is not None:
   part=x['cost']*ratio;known+=amount;cost+=part;x['cost']-=part
  x['dc']-=amount;energy-=amount
  if x['dc']<=1e-8:lots.pop(0)
 return dict(dc=total,known=known,cost=cost)
def blank():return dict(buy_kwh=0,sell_kwh=0,cost=0,revenue=0,cogs=0,matched_revenue=0,matched_sell_kwh=0,unpriced_sell_kwh=0,house_cost=0,unallocated_cost=0,unvalued_buy_kwh=0,unvalued_export_kwh=0,observed_seconds=0,gap_seconds=0,confirmed_seconds=0)
def sample(s,now,mode):
 values={k:state(s,P+k) for k in ('battery_power','external_power','pv_power','load_ups_power','battery')}
 fresh=all(v is not None and 0<=now-(number(s.get(P+k,{}).get('reported')) or 0)<=180 for k,v in values.items())
 times=[number(s.get(P+k,{}).get('reported')) or 0 for k in ('battery_power','external_power','pv_power','load_ups_power')]
 fresh=fresh and all(s.get(P+k,{}).get('attributes',{}).get('unit_of_measurement')=='W' for k in ('battery_power','external_power','pv_power','load_ups_power')) and s.get(P+'battery',{}).get('attributes',{}).get('unit_of_measurement')=='%'
 fresh=fresh and max(times)-min(times)<=30 and values['battery'] is not None and 0<=values['battery']<=100 and all(values[k] is not None and abs(values[k])<=100000 for k in ('battery_power','external_power','pv_power','load_ups_power')) and values['pv_power']>=0 and values['load_ups_power']>=0
 e='sensor.current_sell_electricity_price_15min';price=state(s,e)
 reported=number(s.get(e,{}).get('reported'))
 if s.get(e,{}).get('attributes',{}).get('unit_of_measurement')!='Kč/MWh' or reported is None or not 0<=now-reported<=1000 or int(reported//900)!=int(now//900):price=None
 tariff_key='binary_sensor.cez_hdo_lowtariffactive_2850_601d25h2190000000001_1'
 tariff=s.get(tariff_key,{}).get('state')
 if not 0<=now-(number(s.get(tariff_key,{}).get('reported')) or 0)<=180 or tariff not in ('on','off'):tariff=None
 from .site_stats import schedule_intervals,scheduled,SCHEDULE,EXPIRY
 expected=scheduled(schedule_intervals(s.get(SCHEDULE,{}).get('attributes',{}).get('schedule'),s.get(EXPIRY,{}).get('state'),now),now)
 if expected is not None and tariff!=expected:tariff=None
 buy=state(s,'input_number.nt_baterie_nakup_cena' if tariff=='on' else 'input_number.energie_bilance_cena_vt') if tariff is not None else None
 if buy is not None and not 0<=buy<=100:buy=None
 return dict(time=now,mode=mode,ok=fresh,v=values,reports=times,tariff_changed=number(s.get(tariff_key,{}).get('changed')),price=price/1000 if price is not None else None,buy=buy,tariff=tariff)
def inventory(l):
 l['inventory_dc_kwh']=round(sum(x['dc'] for x in l.get('lots',[])),4)
 l['inventory_known_cost']=round(sum(x['cost'] for x in l.get('lots',[]) if x['cost'] is not None),4)
 l['inventory_unknown_dc_kwh']=round(sum(x['dc'] for x in l.get('lots',[]) if x['cost'] is None),4)
def reset_inventory(l,x,cap):
 l['lots']=[];l['inventory_initialized']=bool(x['ok'])
 if x['ok']:add(l,max(0,x['v']['battery'])*cap/100,None)
 inventory(l)
def gap(l,start,end):
 from .site_stats import day_parts
 for day,seconds in day_parts(start,end):
  row=l.setdefault('days',{}).setdefault(day,blank())
  row['gap_seconds']=row.get('gap_seconds',0)+seconds

def update(l,s,now,mode,cap=50,scope=None,*,mapping_valid=True):
 if l.get('schema')!=2:
  # Preserve earlier cashflow but never invent cost basis for historical exports.
  l['schema']=2;l.pop('sample',None);l['lots']=[];l['inventory_initialized']=False
  for row in list(l.get('days',{}).values())+[l.get('carry',{})]:
   row.setdefault('unpriced_sell_kwh',row.get('sell_kwh',0));row.setdefault('cogs',0);row.setdefault('matched_revenue',0);row.setdefault('matched_sell_kwh',0)
 x=sample(s,now,mode);old=l.get('sample')
 if old is not None and now<=old['time']:return
 # Keep historic money/day rows; only reset the cost basis of the current
 # physical inventory. Do not mix two meter mappings or battery capacities.
 capacity=number(cap)
 valid_capacity=capacity is not None and 0<capacity<=1000
 x['capacity']=capacity
 x['scope']=scope
 x['ok']=bool(x['ok'] and mapping_valid and valid_capacity)
 if old and (old.get('capacity')!=capacity or old.get('scope')!=scope):
  l['sample']=x;gap(l,old['time'],now);reset_inventory(l,x,capacity);return
 if not mapping_valid or not valid_capacity:
  if old:gap(l,old['time'],now)
  l['sample']=x;reset_inventory(l,x,capacity);return
 cap=capacity
 if old and old['ok'] and x['ok'] and old.get('reports') and not all(a>b for a,b in zip(x['reports'],old['reports'])) and now-old['time']<=90:
  # Wait for distinct reports from every power meter.
  if old['mode']!=mode:old['interrupted']=True
  return
 l['sample']=x
 if old is None:
  # Explicitly initialized legacy callers without a mapping retain their lots.
  # A production mapping without a preceding sample cannot establish continuity.
  if x['ok'] and (not l.get('inventory_initialized') or scope is not None):reset_inventory(l,x,cap)
  return
 elapsed=now-old['time']
 if not x['ok'] or not old['ok'] or elapsed>90 or not old.get('reports') or not all(0<a-b<=90 for a,b in zip(x['reports'],old['reports'])):
  gap(l,old['time'],now);reset_inventory(l,x,cap);return
 if not l.get('inventory_initialized'):
  reset_inventory(l,x,cap);gap(l,old['time'],now);return
 if old['v']['battery_power']*x['v']['battery_power']<0:
  gap(l,old['time'],now);reset_inventory(l,x,cap);return
 changed=x.get('tariff_changed')
 switch=old.get('tariff') in ('on','off') and x.get('tariff') in ('on','off') and old['tariff']!=x['tariff'] and changed is not None and old['time']<=changed<=now
 def power(key,t):
  return old['v'][key]+(x['v'][key]-old['v'][key])*(t-old['time'])/elapsed
 # Split at local midnight and price quarter boundaries; fresh endpoint prices select correct quarter.
 cursor=old['time']
 while cursor<now-.00001:
  end=min(now,(int(cursor//900)+1)*900)
  if switch and cursor<changed<end:end=changed
  seconds=end-cursor;h=seconds/3600
  key=dt.datetime.fromtimestamp(cursor,TZ).date().isoformat();r=l.setdefault('days',{}).setdefault(key,blank())
  for k,v in blank().items():r.setdefault(k,v)
  mid=(cursor+end)/2
  bp=power('battery_power',mid);grid=power('external_power',mid);house=power('load_ups_power',mid)
  no_pv=abs(old['v']['pv_power'])<=1 and abs(x['v']['pv_power'])<=1
  steady=old['mode']==mode and not old.get('interrupted')
  price=old['price'] if int(cursor//900)==int(old['time']//900) else x['price']
  rate=(old if mid<changed else x).get('buy') if switch else old.get('buy') if old.get('tariff') is not None and old.get('tariff')==x.get('tariff') and old.get('buy')==x.get('buy') else None
  r['observed_seconds']+=seconds
  dc=abs(bp)*h/1000
  if bp < -100:
   # UPS includes the wallbox. Do NOT subtract it a second time.
   ac=(grid-house)*h/1000
   physical=no_pv and steady and mode=='charge' and ac>0 and .65<=dc/ac<=1.05 and house>=0
   confirmed=physical and rate is not None
   cost=ac*rate if confirmed else None
   add(l,dc,cost)
   if confirmed:
    eff=l.setdefault('efficiency',dict(charge_ac=0,charge_dc=0,discharge_ac=0,discharge_dc=0));eff['charge_ac']+=ac;eff['charge_dc']+=dc
    if .65<=dc/ac<=1:
     verified=l.setdefault('physical_efficiency',dict(charge_ac=0.,charge_dc=0.,discharge_ac=0.,discharge_dc=0.));verified['charge_ac']+=ac;verified['charge_dc']+=dc
    r['buy_kwh']+=ac;r['cost']+=cost;r['confirmed_seconds']+=seconds
   elif mode=='charge':
    if physical:r['unvalued_buy_kwh']+=ac
    r['gap_seconds']+=seconds
  elif bp>100:
   consumed=take(l,dc)
   physical=no_pv and steady and mode=='sell' and grid<-100 and house>=0 and .65<=(-grid+house)/bp<=1.05
   if physical and price is not None:
    eff=l.setdefault('efficiency',dict(charge_ac=0,charge_dc=0,discharge_ac=0,discharge_dc=0));eff['discharge_dc']+=dc;eff['discharge_ac']+=(-grid+house)*h/1000
    if .65<=(-grid+house)/bp<=1:
     verified=l.setdefault('physical_efficiency',dict(charge_ac=0.,charge_dc=0.,discharge_ac=0.,discharge_dc=0.));verified['discharge_dc']+=dc;verified['discharge_ac']+=(-grid+house)*h/1000
    export=-grid*h/1000;share=-grid/(-grid+house);known_fraction=consumed['known']/dc if dc else 0
    matched=export*known_fraction
    r['sell_kwh']+=export;r['revenue']+=export*price;r['matched_sell_kwh']+=matched;r['matched_revenue']+=matched*price
    r['cogs']+=consumed['cost']*share;r['house_cost']+=consumed['cost']*(1-share)
    r['unpriced_sell_kwh']+=export-matched;r['confirmed_seconds']+=seconds
   else:
    if mode=='sell':r['gap_seconds']+=seconds
    if physical:r['unvalued_export_kwh']+=-grid*h/1000
    if steady and no_pv and grid>=0 and house>0 and .65<=house/bp<=1.05:
     r['house_cost']+=consumed['cost']
    else:r['unallocated_cost']+=consumed['cost']
  cursor=end
 inventory(l)

def summary(l,now):
 today=dt.datetime.fromtimestamp(now,TZ).date();closed={k:v for k,v in l.get('days',{}).items() if k<today.isoformat()};out={}
 for tag,rows in [('dnes',[l.get('days',{}).get(today.isoformat(),{})]),('celkem',list(closed.values())+([l['carry']] if l.get('carry') else [])),('7dni',[v for k,v in closed.items() if k>=(today-dt.timedelta(days=7)).isoformat()]),('30dni',[v for k,v in closed.items() if k>=(today-dt.timedelta(days=30)).isoformat()]),('1den',[v for k,v in closed.items() if k>=(today-dt.timedelta(days=1)).isoformat()]),('60dni',[v for k,v in closed.items() if k>=(today-dt.timedelta(days=60)).isoformat()])]:
  measured=any(r.get('confirmed_seconds',0)>0 for r in rows)
  for k in ('buy_kwh','sell_kwh','cost','revenue','cogs','matched_revenue','matched_sell_kwh','unpriced_sell_kwh','house_cost'):
   out[tag+'_'+k]=round(sum(r.get(k,0) for r in rows),4) if measured else None
  matched=sum(r.get('matched_sell_kwh',0) for r in rows)>0
  out[tag+'_profit']=round(sum(r.get('matched_revenue',0)-r.get('cogs',0) for r in rows),2) if matched else None
  out[tag+'_cashflow']=round(sum(r.get('revenue',0)-r.get('cost',0) for r in rows),2) if measured else None
  for k in ('unvalued_buy_kwh','unvalued_export_kwh','unallocated_cost','observed_seconds'):
   out[tag+'_'+k]=round(sum(r.get(k,0) for r in rows),4) if any(k in r for r in rows) else None
  out[tag+'_confirmed_seconds']=sum(r.get('confirmed_seconds',0) for r in rows)
  out[tag+'_gap_seconds']=sum(r.get('gap_seconds',0) for r in rows)
  out[tag+'_quality']='Neúplná měření / neznámá pořizovací cena' if out[tag+'_gap_seconds'] or sum(r.get('unpriced_sell_kwh',0) for r in rows)>.00001 else 'Potvrzené změřené úseky' if measured else 'Bez potvrzeného obchodování'
 gaps=sum(x.get('gap_seconds',0) for x in closed.values())+l.get('carry',{}).get('gap_seconds',0)
 missing=sum(x.get('unpriced_sell_kwh',0) for x in closed.values())+l.get('carry',{}).get('unpriced_sell_kwh',0)
 out.update(gap_seconds=gaps,closed_until=(today-dt.timedelta(days=1)).isoformat(),quality='Neúplné: mezery nebo neznámá pořizovací cena' if gaps or missing>.00001 else 'Potvrzené změřené úseky' if closed else 'Čekám na uzavřený den',inventory_dc_kwh=l.get('inventory_dc_kwh'),inventory_known_cost=l.get('inventory_known_cost'),inventory_unknown_dc_kwh=l.get('inventory_unknown_dc_kwh'),measurement_basis='sampled_AC_DC_power_estimate')
 return out
