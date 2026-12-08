"""Opt-in adaptive planning. No device writes, never owns a sale or a timer.
Only the existing controller executes a validated candidate.
"""
import copy
import datetime as dt
import time
import math
from . import energy_plan_policy as policy
from . import energy_charge
from . import energy_preferences as pref
from .learning_quality import physical,coherent
from .adaptive_policy import EVIDENCE_LIMIT, EVIDENCE_SOURCE

DURING='input_boolean.nt_baterie_prepocet_behem'
AFTER='input_boolean.nt_baterie_prepocet_po'
INTERVAL='input_number.nt_baterie_prepocet_interval'
SOC='sensor.deye_stridac_battery'
BP='sensor.deye_stridac_battery_power'
NT='binary_sensor.cez_hdo_lowtariffactive_2850_601d25h2190000000001_1'

def interval(s):
 return max(5,min(60,policy.num(policy.state(s,INTERVAL),15)))*60

def live_charge(s,now):
 return physical(s,BP,now,('W',),-100000,-100.000001) is not None

def fresh_soc(s,now):
 return physical(s,SOC,now,('%',),0,100) is not None

def hdo_block(s,hdo):
 """Never approve a new automatic plan with conflicting/unavailable tariff data."""
 if hdo.get('live_fresh') is False:return 'HDO: neaktuální živá data; původní plán zachován'
 if hdo.get('conflict'):return 'HDO: rozpor rozvrhu a živého stavu; původní plán zachován'
 if not hdo.get('valid'):return 'HDO: neplatný rozvrh; původní plán zachován'
 if policy.state(s,NT) not in ('on','off'):return 'HDO: neznámý aktuální tarif; původní plán zachován'
 if policy.state(s,NT)=='on' and (hdo.get('remaining') is None or hdo.get('remaining')<=0):return 'HDO: neznámý zbývající čas NT; původní plán zachován'
 return ''

def active_charge(db,now):
 return policy.active(db.get('ai_cache',{}).get('plan',{}),now).get('mode')=='charge'

def charge_still_needed(plan,s,now):
 """An actually reached charge target is a real completion even before the window ends."""
 w=policy.active(plan,now)
 if w.get('mode')!='charge':return False
 target=policy.num(w.get('end_soc'),None)
 return target is None or not fresh_soc(s,now) or policy.num(policy.state(s,SOC),-1)<math.ceil(target)

def observed_power(s,now,mode):
 """Attributable AC power only. PV-mixed or inconsistent measurements are unknown."""
 prefix='sensor.deye_stridac_'
 rows=[physical(s,prefix+k,now,('W',),lo,hi) for k,lo,hi in (
  ('battery_power',-100000,100000),('external_power',-100000,100000),
  ('load_ups_power',0,100000),('pv_power',0,100))]
 if not coherent(*rows):return None
 bp,grid,house,pv=(r[0] for r in rows)
 if mode=='charge':
  ac=grid-house
  if bp<-100 and ac>0 and .65<=-bp/ac<=1.05:kw=ac/1000
  elif bp>=-100 and ac<=100:kw=0.
  else:return None
 elif mode=='sell':
  ac=max(0,-grid)
  if bp>100 and .65<=(ac+house)/bp<=1.05:kw=ac/1000
  elif bp<=100 and grid>=-100:kw=0.
  else:return None
 else:return None
 return kw,tuple(r[1] for r in rows)

def observe_power(db,s,p,now,action,phase):
 """Compare measurements with the active AI plan, not with invented readback.
 Two-minute debounce on new reports; missing data never proves recovery.
 """
 notice=db.setdefault('power_notice',{})
 w=policy.active(p,now);mode=w.get('mode')
 db.pop('plan_deviation',None)
 eligible=bool(action and phase=='run' and 'battery_ai' in action.get('owners',[]) and not w.get('manual') and mode in ('charge','sell') and action.get('kind') in (('charge','charge_car') if mode=='charge' else ('sell',)))
 key=str(w.get('start'))+':'+str(w.get('end'))+':'+str(mode) if eligible else None
 if notice.get('key')!=key:
  for k in ('since','reports','sample_at','active'):notice.pop(k,None)
  notice['key']=key
 actual=observed_power(s,now,mode) if eligible else None
 planned=policy.num(w.get('power'),None)
 if actual is None or planned is None or planned<=0:
  notice['quality']='neznámé nebo nepřiřaditelné měření'
  notice.pop('actual_kw',None);notice.pop('planned_kw',None)
  if not notice.get('active'):notice.pop('since',None)
  return None
 kw,reports=actual;stamp=max(reports);previous=notice.get('reports')
 notice['quality']='skutečné AC měření'
 if previous and not all(a>b for a,b in zip(reports,previous)):
  if now-notice.get('sample_at',now)>90:
   notice['quality']='čeká na nové reporty'
   if not notice.get('active'):notice.pop('since',None)
  return None
 if stamp-notice.get('sample_at',stamp)>90 and not notice.get('active'):notice.pop('since',None)
 notice.update(reports=list(reports),sample_at=stamp,actual_kw=round(kw,4),planned_kw=planned)
 if planned-kw>=max(.5,planned*.15):
  since=notice.setdefault('since',stamp)
  if stamp-since>=120 or notice.get('active'):
   row=dict(at=now,reported=stamp,code='power',mode=mode,start=w['start'],end=w['end'],planned_kw=planned,actual_kw=round(kw,4),notified=True,source='AC',owners=list(action['owners']))
   if not notice.get('active'):notice['last_deviation']=row
   notice['active']=True;db['plan_deviation']=row;return row
 else:
  notice.pop('since',None)
  if notice.pop('active',False):notice['return_at']=now
 return None

def deviation_view(ctx,now):
 notice=ctx.get('power_notice',{});stamp=policy.num(notice.get('sample_at'),None)
 fresh=notice.get('quality')=='skutečné AC měření' and stamp is not None and 0<=now-stamp<=90 and notice.get('actual_kw') is not None
 return dict(quality='skutečné AC měření' if fresh else 'neaktuální nebo nedostupné',sample_at=stamp,actual_kw=notice.get('actual_kw') if fresh else None,planned_kw=notice.get('planned_kw') if fresh else None,active=bool(notice.get('active')) if fresh else None,last_deviation=copy.deepcopy(notice.get('last_deviation')),return_at=notice.get('return_at'),last_soc_deviation=copy.deepcopy(ctx.get('soc_notice',{}).get('last_deviation')),autonomy_policy=copy.deepcopy(ctx.get('autonomy_policy')),last_soc_review=copy.deepcopy(ctx.get('soc_notice',{}).get('last_review')))

def observe(db,s,now,command,hdo=None,*,allow_during=True):
 """Persistent session marker; detect end only after the hardware restore phase.
 Disabling AI/central stop clears the marker rather than scheduling a restart.
 """
 if policy.state(s,policy.STOP)=='on' or policy.state(s,policy.ENABLE)!='on' or command in ('central_stop','batt_stop','stop_home','sale_stop'):
  db.pop('adaptive',None);db.pop('charge_test_replan',None);return None
 if not allow_during:db.pop('charge_test_replan',None)
 reaction=pref.state(s,pref.DEVIATION);deviation=db.get('plan_deviation',{});test=db.get('charge_test_replan',False)
 if not any(policy.state(s,e)=='on' for e in (DURING,AFTER)) and reaction not in (pref.REPLAN,pref.MAJOR) and not test:
  db.pop('adaptive',None);return None
 a=db.setdefault('adaptive',{});phase=db.get('phase','idle');owner=db.get('charge_owner')
 if phase=='charge' and owner in ('ai','manual') and live_charge(s,now):
  if not a.get('session'):
   a.pop('pending_after',None);a.pop('completed_at',None)
   a.update(session=True,owner=owner,started=now,last_attempt=now)
  a['last_charging']=now
 if phase=='idle':db.pop('charge_test_replan',None)
 if phase=='idle' and a.get('session'):
  a['session']=False
  if a.get('last_charging') is not None:
   a['completed_at']=now
   if policy.state(s,AFTER)=='on':a['pending_after']=now
 if command!='tick' or db.get('sale') or db.get('manual_pending') or db.get('pending_car_command') or not fresh_soc(s,now):return None
 if policy.state(s,'input_boolean.fve_prodej_zapnuto')=='on':return None
 if hdo is not None:
  blocked=hdo_block(s,hdo)
  if blocked:a['status']=blocked;return None
  if a.get('status','').startswith('HDO:'):a['status']='HDO potvrzeno – původní plán zachován'
 # A pending after-charge event is serviced once, when actual control is idle.
 # Do not plan with an active manual reservation: retain it for the next tick.
 if policy.state(s,'input_boolean.nt_baterie_plan_zapnuto')=='on':
  from . import energy_timeline
  start=energy_timeline.epoch(s,'input_datetime.nt_baterie_od')
  end=energy_timeline.epoch(s,'input_datetime.nt_baterie_do')
  if start is not None and end is not None and start<=now<end:return None
 if allow_during and phase=='charge' and owner=='ai' and live_charge(s,now) and test:
  db.pop('charge_test_replan',None);return 'during'
 # Waiting for NT, preparation or manual priority is not a finished charge.
 if allow_during and reaction in (pref.REPLAN,pref.MAJOR) and deviation.get('notified') and deviation.get('code')=='power' and deviation.get('mode')=='charge' and deviation.get('start',now)<=now<deviation.get('end',now) and now-a.get('last_deviation_attempt',0)>=900:
  actual=deviation.get('actual_kw');planned=deviation.get('planned_kw',0)
  significant=(actual is not None and planned-actual>=max(.5,planned*.25)) or abs(deviation.get('soc_error') or 0)>=policy.num(policy.state(s,'input_number.nt_baterie_odchylka_soc'),5)
  if (reaction==pref.REPLAN or significant) and phase=='charge' and owner=='ai' and live_charge(s,now):
   a['last_deviation_attempt']=now;return 'during'
 if phase=='idle' and a.get('pending_after') is not None:
  if policy.state(s,AFTER)!='on':a.pop('pending_after',None);return None
  if not 0<=now-a['pending_after']<=3600:a.pop('pending_after',None);return None
  if charge_still_needed(db.get('ai_cache',{}).get('plan',{}),s,now):
   a['status']='Čekám na pokračování platného nabíjecího okna';return None
  if now-a.get('last_after_attempt',0)<300:return None
  a['last_after_attempt']=now;return 'after'
 if allow_during and phase=='charge' and owner=='ai' and a.get('session') and policy.state(s,DURING)=='on' and live_charge(s,now) and now-a.get('last_attempt',now)>=interval(s):
  a['last_attempt']=now;return 'during'
 return None

def soc_replan_ready(db,pending,now):
 """The independent SOC-reaction setting remains effective after measured charge.
 A missed charge or an intermediate boundary cannot masquerade as its completion."""
 if active_charge(db,now):return False
 if pending.get('mode')=='sell':return True
 a=db.get('adaptive',{});done=a.get('completed_at');last=a.get('last_charging');at=pending.get('at',now)
 return (pending.get('mode')=='charge' and done is not None and last is not None
         and 0<=now-done<=300 and abs(done-at)<=300 and abs(last-at)<=300)

def past_windows(old,now):
 """Keep the old *forecast*, not measured history, separate from executable plan."""
 day=dt.datetime.fromtimestamp(now,policy.TZ).date()
 cutoff=dt.datetime.combine(day-dt.timedelta(days=1),dt.time(),policy.TZ).timestamp()
 result=[]
 for w in old.get('elapsed_plan',[])+old.get('windows',[]):
  if w['start']>=now or w['end']<=cutoff:continue
  q=dict(w,start=max(w['start'],cutoff),end=min(w['end'],now))
  if q['end']>q['start']:
   # A truncated window did not necessarily reach its original forecast SOC.
   if q['end']<w['end']:q.pop('end_soc',None)
   result.append(q)
 # The old executable suffix and the past forecast are disjoint by construction.
 return sorted(result,key=lambda w:w['start'])

def strict_carry(candidate,old,s,now):
 """Do not turn planned past NT purchases into free stock by replanning.
 Conservatively debit elapsed approved charge, without claiming past revenue.
 This is a feasibility guard, not a reconstruction of actual trades.
 """
 if not policy.strict(s):return True
 e=candidate.get('economics',{});prior=old.get('economics',{})
 if not e.get('ok') or not prior.get('enabled') or prior.get('scope')!=policy.scope(s):return False
 if prior.get('strategy') and prior['strategy']!=policy.state(s,policy.ECON):return False
 if abs(policy.num(prior.get('buy_price'),-1)-policy.num(e.get('buy_price'),0))>1e-8:return False
 # Retain conservative acquisition cost since the approved plan began, even if
 # some elapsed sales may have occurred. Never count them as measured revenue.
 past=past_windows(old,now)
 # A forecast cost can be lower than the configured requested power when BMS
 # is limiting. Use the actual configured ceiling for the elapsed acquisition.
 # This may reject a feasible strict replan; it cannot inflate projected profit.
 from .energy_charge import charge_cost_power
 cap=policy.num(policy.state(s,'input_number.nt_baterie_nabijeni_kw'),12)
 cost=sum(max(charge_cost_power(w),cap)*(w['end']-w['start'])/3600*prior['buy_price'] for w in past if w['mode']=='charge' and not w.get('manual') and not w.get('reserve_charge'))
 cost+=sum(max(charge_cost_power(w),cap)*(w['end']-w['start'])/3600*prior['buy_price'] for w in past if w['mode']=='charge' and not w.get('manual') and w.get('reserve_charge'))
 if cost<=1e-8:return True
 if not e.get('cycles'):return False
 cycles=copy.deepcopy(e['cycles']);cycles[0]['cost']+=cost;cycles[0]['net']-=cost;cycles[0]['prior_adaptive_cost']=round(cost,4)
 cycles[0]['ok']=bool(cycles[0]['sell_kwh'] and cycles[0]['net']>=policy.minimum(s))
 groups,ok=policy.aggregate(cycles,policy.minimum(s),policy.scope(s))
 if not ok:return False
 e.update(cycles=cycles,groups=groups,ok=True,net=round(sum(c['net'] for c in cycles),2),prior_adaptive_cost=round(cost,2))
 return True

def apply(cache,s,hdo,prices,model,now,db,reason,compute):
 """Return (new cache, accepted). Never extend an approved horizon here.
 During charge only accept a continuation; preserve an already armed timer.
 Missing data/timeout -> keep approved plan and let normal controller run.
 """
 a=db.setdefault('adaptive',{});old=cache.get('plan',{})
 if not reason or not old.get('windows') or old.get('horizon_end',0)<=now:return cache,False
 def skip(msg):
  a['status']=msg;return cache,False
 blocked=hdo_block(s,hdo)
 if blocked:return skip(blocked)
 if reason=='after' and (a.get('pending_after') is None or not 0<=now-a['pending_after']<=3600 or policy.state(s,AFTER)!='on'):
  return skip('Přepočet po nabíjení odmítnut: žádné potvrzené dokončení')
 if reason=='after' and charge_still_needed(old,s,now) or reason=='soc_deviation' and policy.active(old,now).get('mode')=='charge':
  return skip('Platné nabíjecí okno zachováno; čekám na jeho dokončení')
 horizon=old['horizon_end']
 # Limit to approved horizon. Appending another day is still independent.
 limited={k:v for k,v in prices.items() if dt.datetime.fromisoformat(k).timestamp()<horizon}
 planning=dict(s,__compute_deadline__=time.monotonic()+8)
 if reason=='during' and db.get('timer_window'):planning['__active_timer_end__']=db['timer_window'][1]
 try:q=compute(planning,hdo,limited,model,now)
 except TimeoutError:return skip('Přepočet překročil časový rozpočet; původní plán zachován')
 if not q.get('windows') or q.get('horizon_end',0)<horizon:return skip('Neúplné ceny; původní plán zachován')
 if q['horizon_end']>horizon:return skip('Změna horizontu vyžaduje samostatné doplnění')
 if reason=='during':
  w=policy.active(q,now)
  if w.get('mode')!='charge' or w.get('manual') or policy.num(w.get('end_soc'),-1)<=policy.num(policy.state(s,SOC),0):
   return skip('Probíhající nabíjení zachováno; pokračování přepočtu po dokončení')
  if db.get('timer_window') and abs(w['end']-db['timer_window'][1])>1:
   return skip('Původní potvrzená časová pojistka zachována; přepočet po ukončení')
 if not strict_carry(q,old,s,now):return skip('Přísná ekonomika: nelze potvrdit přínos včetně předchozího nákupu; plán zachován')
 q['elapsed_plan']=past_windows(old,now)
 q['adaptive_at']=now;q['adaptive_reason']=reason
 a['last_success']=now;a['status']={'during':'Přepočteno během nabíjení','after':'Přepočteno po nabíjení','soc_deviation':'Přepočteno po odchylce SOC','manual':'Ruční přepočet LIVE dokončen','inputs':'Přepočteno po změně vstupů'}.get(reason,'Přepočteno')
 if reason=='after':a.pop('pending_after',None)
 return dict(cache,plan=q,slot=int(now//900),soc=policy.num(policy.state(s,SOC),0)),True

def sale_fingerprint(p,now):
 return tuple((max(now,w['start']),w['end'],w.get('power')) for w in p.get('windows',[]) if w['mode']=='sell' and w['end']>now)

def status(db,s,now):
 a=db.get('adaptive',{})
 return dict(during=policy.state(s,DURING)=='on',after=policy.state(s,AFTER)=='on',interval_minutes=interval(s)/60,last_success=a.get('last_success'),status=a.get('status','Čekám na nabíjení'),next_at=a.get('last_attempt',now)+interval(s) if a.get('session') and policy.state(s,DURING)=='on' else None,pending_after=bool(a.get('pending_after')))


def soc_observe(model,s,p,now,*,evidence_key=None):
 """Measure forecast error once at a real boundary, not a fictional earlier plan."""
 if not fresh_soc(s,now):return None
 if policy.state(s,policy.ENABLE)!='on' or policy.state(s,policy.STOP)=='on':return None
 report=physical(s,SOC,now,('%',),0,100)[1]
 ended=[w for w in p.get('windows',[]) if w.get('mode') in ('charge','sell') and not w.get('manual') and 0<=now-w['end']<=90 and w['end']<=report<=now and w.get('end_soc') is not None]
 if not ended:return None
 w=max(ended,key=lambda q:q['end']);key=str(w['end'])+':'+str(w['mode'])
 if model.get('last_soc_error_key')==key:return None
 actual=policy.num(policy.state(s,SOC));error=actual-w['end_soc'];row=model.setdefault('soc_error',{'n':0,'mae':0.,'bias':0.});n=row['n'];weight=1/min(n+1,100)
 row.update(n=n+1,mae=round((1-weight)*row['mae']+weight*abs(error),3),bias=round((1-weight)*row['bias']+weight*error,3),last=dict(at=now,planned=w['end_soc'],actual=actual,error=round(error,3),mode=w['mode']))
 if evidence_key and not w.get('conditional') and 0<=w['end_soc']<=100 and math.isfinite(error):
  recent=row.get('qualified_recent',[])
  if not isinstance(recent,list):recent=[]
  recent=[x for x in recent if isinstance(x,dict) and x.get('boundary')!=key][-(EVIDENCE_LIMIT-1):]
  recent.append(dict(at=now,reported=report,error=round(error,3),boundary=key,context=evidence_key,source=EVIDENCE_SOURCE))
  row['qualified_recent']=recent
 model['last_soc_error_key']=key;return row['last']
