from . import energy_preferences as pref
"""Commercial cash constraint, durable plan selection and observed deviations.
No device writes. Existing controller remains authoritative for safety.
"""
import datetime as dt, math
from zoneinfo import ZoneInfo
TZ=ZoneInfo('Europe/Prague')
ECON='input_select.nt_baterie_ekonomika'
MIN='input_number.nt_baterie_min_vysledek_kc'
# Legacy helper is ignored at runtime and skipped on restore.
AUTO='input_boolean.nt_baterie_auto_prepocet'
EXTEND='input_boolean.nt_baterie_auto_doplnit'
EXTEND_TIME='input_datetime.nt_baterie_auto_doplnit_cas'
STOP='input_boolean.energie_centralni_stop'
ENABLE='input_boolean.nt_baterie_zapnuto'
MAX_NT='Maximální využití NT a prodeje'
OPT='Optimalizace včetně hodnoty zásoby'
MODES=('Nezáporný výsledek','Nezáporný výsledek – celý horizont',OPT,MAX_NT)

def state(s,e,default='unknown'):return s.get(e,{}).get('state',default)
def num(v,default=0):
 try:
  x=float(v);return x if math.isfinite(x) else default
 except (ValueError,TypeError):return default

def strict(s):return state(s,ECON,OPT) not in (OPT,MAX_NT)
def scope(s):return 'horizon' if state(s,ECON)=='Nezáporný výsledek – celý horizont' else 'day'
def automatic(s):return False # compatibility with the status attribute; full replans are always manual

def extension_time(s):
 try:
  t=dt.time.fromisoformat(state(s,EXTEND_TIME,'14:30:00'))
  return t if t.tzinfo is None else None
 except (ValueError,TypeError):return None

def extension_target(cache,s,now):
 """One daily append schedule, with persisted retry after midnight.
 Return the local date of the scheduled attempt and its exclusive horizon.
 Never schedule a new day early just because prices arrived.
 """
 if state(s,EXTEND,'off')!='on':return None,None
 t=extension_time(s)
 if t is None:return None,None
 local=dt.datetime.fromtimestamp(now,TZ);day=local.date()
 if local.time()>=t:due=day
 else:
  try:pending=dt.date.fromisoformat(cache.get('extension_pending_day',''))
  except (ValueError,TypeError):return None,None
  if pending!=day-dt.timedelta(days=1):return None,None
  due=pending
 target=dt.datetime.combine(due+dt.timedelta(days=2),dt.time(),TZ).timestamp()
 return due.isoformat(),target

def minimum(s):return max(0,num(state(s,MIN),0))

def day_key(t):return dt.datetime.fromtimestamp(t,TZ).date().isoformat()

def aggregate(cycles,limit,period):
 """Allocate a purchase sequence to the date of its first subsequent sale.
 Revenue belongs to its actual sale date. Unsold commercial purchases fail.
 Individual cycles are informational; only aggregate periods are gated.
 """
 groups={}
 def row(day):return groups.setdefault(day,dict(day=day,cost=0.,revenue=0.,sell_kwh=0.,buy_kwh=0.))
 for c in cycles:
  day=day_key(c.get('first_sale',c['start'])) if period=='day' else 'horizon'
  r=row(day);r['cost']+=c['cost'];r['buy_kwh']+=c['buy_kwh']
  sales=c.get('sale_days') or {day_key(c.get('first_sale',c['start'])):dict(revenue=c['revenue'],kwh=c['sell_kwh'])}
  for d,v in sales.items():
   r=row(d if period=='day' else 'horizon');r['revenue']+=v['revenue'];r['sell_kwh']+=v['kwh']
 for r in groups.values():
  net=r['revenue']-r['cost'];r['net']=round(net,4);r['ok']=bool(r['sell_kwh']>0 and net+1e-8>=limit)
 return sorted(groups.values(),key=lambda r:r['day']),all(c['sell_kwh']>0 for c in cycles) and all(r['ok'] for r in groups.values())

def sale_values(w,approved):
 """AC export valued by actual approved quarter, including local midnight/DST.
 Historic caller without approved prices retains its explicitly estimated average.
 """
 t=w['start'];days={};total=0.
 while t<w['end']:
  day=day_key(t);q=int(t//900)*900
  midnight=dt.datetime.combine(dt.date.fromisoformat(day)+dt.timedelta(days=1),dt.time(),TZ).timestamp()
  end=min(midnight,q+900,w['end'])
  price=num(w.get('avg'),None) if approved is None else num(approved.get(str(q)),None)
  if price is None:raise ValueError('Chybí schválená cena prodejního intervalu')
  if approved is not None:price/=1000
  energy=(end-t)/3600*w['power'];revenue=energy*price
  row=days.setdefault(day,dict(kwh=0.,revenue=0.));row['kwh']+=energy;row['revenue']+=revenue;total+=revenue;t=end
 return total,days

def economics(plan,s):
 """Conservative full requested AC charge and export. Reserve-only charging
 is separate; all other purchases must have a subsequent sale. Daily scope
 is the default, with cross-midnight acquisition assigned to first sale day.
 """
 from .energy_charge import charge_cost_power
 cycles=[];current=None;reserve=0;limit=minimum(s);buy=num(state(s,'input_number.nt_baterie_nakup_cena'),3.5)
 def close():
  nonlocal current
  if current:
   net=current['revenue']-current['cost']
   current['net']=round(net,4)
   current['ok']=bool(current['sell_kwh']>0 and net+1e-8>=limit) # informational only
   current['existing_stock']=current['buy_kwh']==0
   cycles.append(current);current=None
 from ..own_plan import accounting_windows
 for w in accounting_windows(plan):
  mode=w['mode']
  if w.get('manual'):close();continue
  if mode not in ('charge','sell'):continue
  kwh=max(0,w['end']-w['start'])/3600*(charge_cost_power(w) if mode=='charge' else max(0,w['power']))
  if w.get('reserve_charge') and mode=='charge':close();reserve+=kwh*buy;continue
  if mode=='charge' and current and current['sell_kwh']>0:close()
  if current is None:current=dict(start=w['start'],end=w['end'],buy_kwh=0.,sell_kwh=0.,cost=0.,revenue=0.,sale_days={})
  current['end']=w['end']
  if mode=='charge':current['buy_kwh']+=kwh;current['cost']+=kwh*buy
  else:
   revenue,days=sale_values(w,plan.get('approved_prices'))
   current.setdefault('first_sale',w['start']);current['sell_kwh']+=kwh;current['revenue']+=revenue
   for day,v in days.items():
    r=current['sale_days'].setdefault(day,dict(kwh=0.,revenue=0.));r['kwh']+=v['kwh'];r['revenue']+=v['revenue']
 close()
 groups,ok=aggregate(cycles,limit,scope(s))
 return dict(enabled=strict(s),strategy=state(s,ECON,OPT),minimum=limit,scope=scope(s),groups=groups,cycles=cycles,ok=ok,reserve_cost=round(reserve,2),net=round(sum(c['revenue']-c['cost'] for c in cycles),2),buy_price=buy,price_basis='approved_quarters' if plan.get('approved_prices') is not None else 'window_average_estimate')

def empty(now,reason):return dict(windows=[],created=now,horizon_end=now,target=99,reason=reason)

def choose(cache,s,now,signature,command,priority,owned,compute,extend=None):
 """Only a manual save can replace approved windows. A single time-gated
 automatic mode appends new days. The retry marker survives restarts."""
 central=state(s,STOP)=='on' or command=='central_stop'
 valid=cache.get('version')==25 and isinstance(cache.get('plan'),dict)
 if central:return {},'stop'
 if command=='save_plan':
  if owned:return (cache if valid else {}),'sale_active'
  p=compute();return dict(version=25,slot=int(now//900),signature=signature,car_priority=priority,soc=num(state(s,'sensor.deye_stridac_battery'),0),plan=p),'saved'
 if not valid:return {},'waiting'
 if state(s,EXTEND,'off')!='on':
  if 'extension_pending_day' in cache:cache={k:v for k,v in cache.items() if k!='extension_pending_day'}
  return cache,'locked'
 due,target=extension_target(cache,s,now)
 if due is None:return cache,'locked'
 if (cache['plan'].get('horizon_end') or 0)>=target:
  if 'extension_pending_day' in cache:cache={k:v for k,v in cache.items() if k!='extension_pending_day'}
  return cache,'locked'
 cache=dict(cache,extension_pending_day=due)
 if owned or extend is None:return cache,'locked'
 p=extend(cache['plan'])
 if p is not None and (p.get('horizon_end') or 0)<=target:
  cache=dict(cache,plan=p)
  if p['horizon_end']>=target:cache.pop('extension_pending_day',None)
  return cache,'extended'
 return cache,'locked'

def active(p,now):return next((w for w in p.get('windows',[]) if w['start']<=now<w['end']),{})

def runtime_block(p,s,prices,now):
 """Changed economics must not arm a new trade from an outdated locked plan.
 Current export price may be negative even though half-hour average is positive;
 compare the approved quarter (not individual threshold) to the live feed.
 """
 w=active(p,now);mode=w.get('mode');e=p.get('economics',{})
 if mode not in ('charge','sell') or w.get('manual'):return ''
 from ..own_plan import approved_window
 own=approved_window(p,w,now)
 if e.get('strategy') and e['strategy']!=state(s,ECON,OPT):return 'Změnila se ekonomická strategie; uložte nový plán'
 if mode=='sell' and num(state(s,'input_number.nt_baterie_prodej_kw'),w['power'])+1e-8<w['power'] and strict(s) and not own:return 'Prodejní limit se snížil proti schválenému cyklu; uložte nový plán'
 if mode=='charge' and not own and w.get('reserve_charge') and state(s,'input_boolean.nt_baterie_nt_do99')!='on':
  if not (w.get('weekly_charge') and state(s,'input_boolean.nt_baterie_tyden95')=='on'):return 'Dobíjení rezervy bylo vypnuto; uložte nový plán'
 if own:
  # The user approves profitability, not a change of quoted prices. All
  # physical checks and the configured minimum sale price remain in force.
  if mode=='charge' and num(state(s,'input_number.nt_baterie_nakup_cena'),3.5)>num(e.get('buy_price'),-1)+1e-8:return 'Nákupní cena vzrostla; vlastní plán vyhodnoť znovu'
  if mode=='sell':
   live={int(dt.datetime.fromisoformat(k).timestamp()):v for k,v in prices.items()}
   for q in range(int(now//900)*900,math.ceil(w['end']/900)*900,900):
    old=p.get('approved_prices',{}).get(str(q));new=live.get(q)
    if old is None or new is None or new<old-0.01:return 'Cena vlastního prodeje se změnila nebo chybí; vyhodnoť znovu'
 if strict(s) and not own:
  if not e.get('enabled') or not e.get('ok') or e.get('scope','day')!=scope(s) or minimum(s)>num(e.get('minimum'))+1e-8:return 'Změnila se ekonomická podmínka; uložte nový plán'
  if mode=='charge' and num(state(s,'input_number.nt_baterie_nakup_cena'),3.5)>num(e.get('buy_price'))+1e-8:return 'Nákupní cena vzrostla proti uloženému plánu; uložte nový plán'
  # Check remaining sales in the approved aggregate period, not only one cycle.
  if not w.get('reserve_charge'):
   c=next((c for c in e.get('cycles',[]) if c['start']<=now<c['end']),None)
   if c is None:return 'Obchodní cyklus nemá potvrzenou ekonomiku; uložte nový plán'
   if mode=='charge':
    from . import ai_engine
    if ai_engine.sale_floor(s)>num(p.get('sale_floor'),20)+1e-8:return 'Zvýšila se rezerva SOC; výnos cyklu už není potvrzen, uložte nový plán'
   approved=p.get('approved_prices',{});live={int(dt.datetime.fromisoformat(k).timestamp()):v for k,v in prices.items()}
   for sale in p.get('windows',[]):
    if sale['mode']!='sell' or sale['end']<=now:continue
    if scope(s)=='day' and day_key(sale['start'])!=day_key(c.get('first_sale',c['start'])) and not (c['start']<=sale['start']<c['end']):continue
    if num(state(s,'input_number.nt_baterie_prodej_kw'),sale['power'])+1e-8<sale['power'] or num(state(s,'input_number.nt_baterie_min_cena'),7)>sale['avg']+1e-8:return 'Změnil se limit budoucího prodeje; uložte nový plán'
    for t in range(int(max(now,sale['start'])//900)*900,math.ceil(sale['end']/900)*900,900):
     old=approved.get(str(t));new=live.get(t)
     if old is None or new is None or new<old-0.01:return 'Výkupní cena chybí nebo klesla proti uloženému plánu; uložte nový plán'
 if mode=='sell':
  live={int(dt.datetime.fromisoformat(k).timestamp()):v/1000 for k,v in prices.items()}
  t=int(now//900)*900
  if t not in live:return 'Chybí aktuální výkupní cena; čekám na data'
  # Use actual quarter prices over the original window; use the approved past
  # quarters only if they have already elapsed and are no longer in the feed.
  total=0.;seconds=0.
  for q in range(int(w['start']//900)*900,math.ceil(w['end']/900)*900,900):
   overlap=max(0,min(w['end'],q+900)-max(w['start'],q))
   v=live.get(q)
   if v is None and q<t:
    old=p.get('approved_prices',{}).get(str(q));v=old/1000 if old is not None else None
   if v is None:return 'Chybí cena části prodejního okna; čekám na data'
   total+=v*overlap;seconds+=overlap
  if seconds<=0 or total/seconds+1e-8<num(state(s,'input_number.nt_baterie_min_cena'),7):return 'Průměrná cena je pod aktuálním minimem prodeje; uložte nový plán'
 return ''

def sale_phase(s):
 from . import energy_timeline
 j=energy_timeline.journal(s,'input_text.fve_prodej_zurnal')
 return j.get('p','idle') if isinstance(j,dict) else 'idle'

def deviation(db,s,p,result,now,blocked=''):
 w=active(p,now);mode=w.get('mode');key=str(w.get('start',''))+':'+str(mode)
 previous=db.get('plan_deviation',{});phase=result.get('phase','idle');guard=result.get('car_guard',{})
 bp=num(state(s,'sensor.deye_stridac_battery_power'),None);grid=num(state(s,'sensor.deye_stridac_external_power'),None)
 if not 0<=now-num(s.get('sensor.deye_stridac_battery_power',{}).get('reported'),-1)<=180:bp=None
 if not 0<=now-num(s.get('sensor.deye_stridac_external_power',{}).get('reported'),-1)<=180:grid=None
 soc=num(state(s,'sensor.deye_stridac_battery'),None);planned=num(w.get('power'));actual=None;reason='';code='';resume=''
 if state(s,ENABLE)!='on' or state(s,STOP)=='on' or mode not in ('charge','sell') or w.get('manual'):
  db.pop('plan_deviation',None);return {}
 if mode=='charge':
  actual=max(0,-bp/1000) if bp is not None else None
  if blocked:code='economy';reason=blocked;resume='Ručně přepočítat a uložit plán.'
  elif state(s,'input_boolean.fve_prodej_zapnuto')=='on' and not result.get('sale_owned'):code='manual';reason='Přednost ručního prodeje';resume='Po ukončení ručního režimu, pokud ještě platí okno.'
  elif guard.get('pause_battery') or guard.get('car_present') and planned>3:code='car';reason=guard.get('reason') or 'Auto má přednost, nabíjení baterie nejvýše 3 kW';resume='Po potvrzeném ukončení auta a pokud stále platí NT a čas okna.'
  elif state(s,'binary_sensor.cez_hdo_lowtariffactive_2850_601d25h2190000000001_1')!='on' or (result.get('hdo',{}).get('remaining') is not None and result['hdo']['remaining']<=num(state(s,'input_number.nt_baterie_pred_koncem_nt'),5)):code='nt';reason='NT není potvrzen nebo zbývá ochranný čas před jeho koncem';resume='Pouze při potvrzeném NT, dostatku času a platném okně.'
  elif soc is not None and soc>=math.ceil(num(w.get('end_soc'),99)):code='target';reason='Cílové SOC dosaženo dříve';resume='Další naplánované okno; bez dalšího nabíjení v tomto okně.'
  elif result.get('charge_owner')!='ai' or phase!='charge' or actual is None or actual<.1:code='charge_wait';reason=result.get('status','Nabíjení nepotvrzeno');resume='Po potvrzení podmínek a nastavení Deye, pouze do konce okna.'
 else:
  actual=max(0,-grid/1000) if grid is not None else None
  if blocked:code='economy';reason=blocked;resume='Ručně přepočítat a uložit plán.'
  elif soc is not None and soc<=num(result.get('runtime_floor'),num(p.get('sale_floor'),20)):code='soc';reason='Dosažena ochranná hranice SOC';resume='Až bude SOC nad aktuální rezervou a stále platí prodejní okno.'
  elif not result.get('sale_owned') or sale_phase(s)!='run' or actual is None or actual<.1:code='sale_wait';reason=result.get('status','Prodej nepotvrzen');resume='Po splnění všech podmínek a potvrzení exportu, pouze do konce okna.'
 if not code and actual is not None and planned-actual>max(.5,planned*.15):code='power';reason='Měřený výkon je nižší než požadovaný limit (může jít o spotřebu, BMS nebo omezení zařízení)';resume='Po zvýšení dostupného výkonu v platném okně.'
 if not code:
  if previous.get('notified') and previous.get('mode')==mode and previous.get('end',0)>=now:
   result.setdefault('plan_notifications',[]).append(dict(kind='return',message=f"Baterie AI – návrat k plánu {dt.datetime.fromtimestamp(now,TZ):%d.%m. %H:%M}. {'Nabíjení' if mode=='charge' else 'Prodej'} v okně {dt.datetime.fromtimestamp(w['start'],TZ):%H:%M}–{dt.datetime.fromtimestamp(w['end'],TZ):%H:%M}, plán {planned:g} kW, měřeno {actual:.2f} kW, SOC {soc if soc is not None else 'nedostupné'} %. Původní odchylka: {previous.get('reason','')}."))
  db.pop('plan_deviation',None);return {}
 same=(previous.get('key')==key or (previous.get('mode')==mode and previous.get('end',0)>=now and previous.get('reason')==reason)) and previous.get('code')==code
 since=previous['since'] if same else now
 d=dict(key=key,code=code,since=since,notified=bool(same and previous.get('notified')),mode=mode,start=w['start'],end=w['end'],planned_kw=planned,actual_kw=round(actual,2) if actual is not None else None,actual_source='DC baterie' if mode=='charge' else 'AC síť (celkový export)',phase=phase,reason=reason,resume=resume,soc=soc,actual_mode=('nabíjení' if bp is not None and bp<-100 else 'dodávka' if grid is not None and grid<-100 else 'vybíjení / dům' if bp is not None and bp>100 else 'klid / nepotvrzeno'))
 if not d['notified'] and (code in ('economy','car','nt','soc','target','manual') or now-since>=120):
  d['notified']=True
  result.setdefault('plan_notifications',[]).append(dict(kind='deviation',message=f"Baterie AI – odchylka {dt.datetime.fromtimestamp(now,TZ):%d.%m. %H:%M}. Plán: {'nabíjení' if mode=='charge' else 'prodej'} {dt.datetime.fromtimestamp(w['start'],TZ):%d.%m. %H:%M}–{dt.datetime.fromtimestamp(w['end'],TZ):%d.%m. %H:%M}, limit {planned:g} kW. Měřeno: {d['actual_kw'] if actual is not None else 'nedostupné'} kW ({d['actual_source']}), SOC {soc if soc is not None else 'nedostupné'} %, režim {d['actual_mode']}, fáze {phase}. Důvod: {reason}. Pokračování: {resume} Změna plánu pouze podle zvoleného režimu a bezpečnostní kontroly."))
 db['plan_deviation']=d;return d


def _saving_plan(s,hdo,prices,model,now,*,allow_sale=True):
 import time,copy
 from .battery_saving import settings,choose
 profile,budget=settings(s)
 base=dict(s);base.pop('__saving_trade_penalty__',None)
 # Only explicit read-only variant searches supply this objective bias. It is
 # not a configured degradation cost and never changes the hardware limits.
 if base.get('__variant_trade_penalty__'):base['__saving_trade_penalty__']=base['__variant_trade_penalty__']
 plan=_commercial_plan(base,hdo,prices,model,now,allow_sale=allow_sale)
 candidates=[];complete=profile=='LOW' or plan.get('economic_projection',{}).get('complete') is True
 if profile!='LOW' and allow_sale and plan.get('economic_projection',{}).get('complete') and any(w['mode']=='sell' for w in plan.get('windows',[])):
  deadline=min(s.get('__compute_deadline__',float('inf')),time.monotonic()+6)
  cases=[('bez obchodního prodeje',False,0)]
  if budget>0:cases.insert(0,('menší obchodní průtok',True,budget/max(1,plan.get('capacity_kwh',1))))
  for label,sale,penalty in cases:
   try:
    if time.monotonic()>=deadline:raise TimeoutError('Časový limit šetření')
    q=_commercial_plan(dict(base,__compute_deadline__=deadline,__saving_trade_penalty__=penalty),hdo,prices,copy.deepcopy(model),now,allow_sale=sale)
    candidates.append((label,q))
   except (TimeoutError,ValueError):complete=False
 result,info=choose(plan,candidates,profile,budget,strict(s))
 info['comparison_complete']=complete
 result['battery_saving']=info
 if s.get('__trace__') is not None and profile!='LOW':
  s['__trace__'].append(dict(kind='battery_saving',variant='šetření baterie',status='comparison' if complete else 'incomplete',reason=info['selected'],comparison=copy.deepcopy(info)))
 return result

def commercial_plan(s,hdo,prices,model,now,*,allow_sale=True):
 """Always return the 30-minute executable plan; experimental variants are
 read-only diagnostics. Shared inputs, horizon, economic constraints."""
 import time, copy
 from .sale_duration import alternative, comparison_row, power_evidence
 from .economic_projection import rank
 requested=pref.state(s,pref.SALE_DURATION,'30 min')
 if requested not in pref.SALE_DURATIONS:requested='30 min'
 base=dict(s);base.pop('__sale_length_experiment__',None);base.pop('__sale_power_scenario__',None)
 trace=s.get('__trace__');start=len(trace) if trace is not None else 0
 plan=_saving_plan(base,hdo,prices,model,now,allow_sale=allow_sale)
 from .user_preferences import explanation
 if 'user_preference' not in plan:
  info=explanation(model,s)
  if info is not None:plan['user_preference']=info
 # Keep only compact peak statistics, not the underlying solver traces.
 from ..peak_replay import summarize
 def peaks(q,index,short=False,dynamic=False):
  q['peak_summary']=summarize(q,prices,now,num(state(s,'input_number.nt_baterie_min_cena'),7),
                             trace[index:] if trace is not None else (),single_quarter=short,dynamic_power=dynamic)
 peaks(plan,start)
 from ..charge_preference import report as interval_report
 interval=interval_report(plan,model,now,hdo)
 if interval is not None:plan['charge_interval_preference']=interval
 if requested=='30 min' or not allow_sale or not plan.get('windows'):return plan
 info=dict(requested=requested,effective='30 min',scope_start=now,scope_end=plan.get('horizon_end'),
           reason='15 min a proměnný výkon pouze hypoteticky; fyzická způsobilost Deye není ověřena',
           baseline=comparison_row(plan),alternatives=[],complete=False)
 deadline=min(s.get('__compute_deadline__',float('inf')),time.monotonic()+8)
 power=power_evidence(base,now)
 info['power_evidence']=power
 cases=[('15 min','configured',True,None)]
 if power is not None:cases.extend([('30 min','bms_projection',False,power),('15 min','bms_projection',True,power)])
 else:info['power_limitation']='Chybí soudržné BMS / spotřeba / krok registru; výkonová varianta nevyhodnocena'
 for length,basis,short,scenario in cases:
  index=len(trace) if trace is not None else 0
  trial=dict(base,__sale_length_experiment__=short,__sale_power_scenario__=scenario,__compute_deadline__=deadline)
  try:
   if time.monotonic()>=deadline:raise TimeoutError('Časový rozpočet vyčerpán')
   q=_saving_plan(trial,hdo,prices,copy.deepcopy(model),now,allow_sale=allow_sale)
   peaks(q,index,short,bool(scenario))
   row=alternative(q,plan,length,basis)
  except (TimeoutError,ValueError) as exc:
   row=dict(duration=length,power_basis=basis,complete=False,analysis_only=True,reason=type(exc).__name__+': '+str(exc))
  info['alternatives'].append(row)
 info['complete']=all(x['complete'] for x in info['alternatives']) and power is not None
 comparable=[x for x in info['alternatives'] if x['complete'] and rank(x) is not None]
 # Explicit 15 min displays the best short-enabled candidate, not an instruction
 # to execute every individual quarter. AI only prefers a better common metric.
 if requested=='15 min':comparable=[x for x in comparable if x['duration']=='15 min']
 base_rank=rank(info['baseline'])
 if comparable and base_rank is not None:
  best=max(comparable,key=lambda x:rank(x))
  if requested=='15 min' or rank(best)>base_rank:
   info['model_preference']=best['duration'];info['model_power_basis']=best['power_basis']
  else:info['model_preference']='30 min';info['model_power_basis']='configured'
 else:info['model_preference']='30 min';info['model_power_basis']='configured'
 if trace is not None:trace.append(dict(kind='sale_duration_comparison',variant='30 / 15 min',status='comparison' if info['complete'] else 'incomplete',reason=info['reason'],comparison=copy.deepcopy(info)))
 plan['sale_duration_comparison']=info
 return plan


def _commercial_plan(s,hdo,prices,model,now,*,allow_sale=True):
 # Compare alternate sale preferences only when explicitly selected; identical
 # financial metric, bounded number of attempts, strict constraints retained.
 if pref.state(s,pref.SALE)==pref.AI:
  import time
  candidates=[]
  deadline=min(s.get('__compute_deadline__',float('inf')),time.monotonic()+12)
  for mode in (pref.LEGACY,pref.CONT,pref.PEAK,pref.MIX):
   q=dict(s,**{pref.SALE:{'state':mode},'__compute_deadline__':deadline})
   try:r=_commercial_plan(q,hdo,prices,model,now,allow_sale=allow_sale)
   except TimeoutError:
    if s.get('__trace__') is not None:s['__trace__'].append(dict(variant='strategie prodeje '+mode,status='incomplete',reason='Časový limit výpočtu'))
    if not candidates:raise
    break
   candidates.append((mode,r))
  from .economic_projection import rank
  horizon=candidates[0][1].get('horizon_end')
  admissible=[(m,r) for m,r in candidates if r.get('horizon_end')==horizon and rank(r) is not None and (not strict(s) or r.get('economics',{}).get('ok') is True)]
  if admissible:
   bestmode,best=max(admissible,key=lambda x:rank(x[1]));basis='společný odhad ekonomické hodnoty'
  else:
   bestmode,best=max(candidates,key=lambda x:(x[1].get('economics',{}).get('ok',False) if strict(s) else True,x[1].get('economics',{}).get('net',0)));basis='nouzové původní pořadí podle peněžního toku; společná metrika neúplná'
  from .user_preferences import select as preference_select
  (bestmode,best),learned=preference_select((bestmode,best),admissible,model,s,strict(s),
                                            len(candidates)==4 and len(admissible)==4)
  if learned is not None:
   best['user_preference']=learned
   if learned['applied']:basis+='; '+learned['reason']
  best['ai_sale_preference']=bestmode
  best['sale_comparison']=[dict(mode=m,net=r.get('economics',{}).get('net'),valid=r.get('economics',{}).get('ok'),selected=m==bestmode,economic_projection=r.get('economic_projection')) for m,r in candidates]
  best['sale_comparison_complete']=len(candidates)==4 and len(admissible)==4
  best['reason']+='; AI preference: '+bestmode+' ('+basis+')'
  return best
 from . import ai_engine
 def optimize_variant(label,*args,**kwargs):
  try:return ai_engine.optimize(*args,**kwargs)
  except TimeoutError:
   if s.get('__trace__') is not None:s['__trace__'].append(dict(variant=label,status='incomplete',reason='Časový limit výpočtu'))
   raise
 def annotate(p):
  windows=p.get('windows',[])
  for i,w in enumerate(windows):
   w['reserve_charge']=bool(w.get('reserve_candidate') and w['mode']=='charge' and not any(x['mode']=='sell' for x in windows[i+1:]))
  p['approved_prices']={str(int(dt.datetime.fromisoformat(k).timestamp())):v for k,v in prices.items()}
  p['economics']=economics(p,s)
  from .economic_projection import evaluate
  p['economic_projection']=evaluate(p,sale_values)
  return p
 candidates=[];trace=[]
 def consider(label,p):
  p=annotate(p);e=p['economics']
  trace.append(dict(variant=label,accepted=e['ok'],net=e['net'],reserve_cost=e['reserve_cost'],cycles=e['cycles'],groups=e['groups'],windows=p.get('windows',[]),reason=p.get('reason','')))
  if s.get('__trace__') is not None:s['__trace__'].append(dict(trace[-1],status='accepted' if e['ok'] else 'rejected',reason=p.get('reason','') if e['ok'] else 'Nesplněna ekonomická podmínka; '+p.get('reason',''),score=p.get('objective_score'),preferences=p.get('preferences')))
  if e['ok']:candidates.append((label,p))
  return p
 if not strict(s):
  new_mode=state(s,ECON,OPT)==MAX_NT
  q=annotate(optimize_variant(MAX_NT if new_mode else OPT,s,hdo,prices,model,now,allow_sale=allow_sale,max_nt=new_mode or pref.state(s,pref.CHARGE)==pref.SMART,cash_only=pref.state(s,pref.CHARGE) in (pref.NEEDED,pref.MAX_SALE)))
  if s.get('__trace__') is not None:s['__trace__'].append(dict(variant=MAX_NT if new_mode else OPT,accepted=True,net=q['economics']['net'],windows=q.get('windows',[]),score=q.get('objective_score'),reason=q.get('reason'),preferences=q.get('preferences')))
  if s.get('__diagnostic__'):q['diagnostic_variants']=[dict(variant=MAX_NT if new_mode else 'optimalizace včetně hodnoty zásoby',accepted=True,net=q['economics']['net'],cycles=q['economics']['cycles'],groups=q['economics']['groups'],windows=q.get('windows',[]))]
  return q
 # Search all available quarters using the full configured charge limit; sales
 # must be consecutive pairs (30 min). No arbitrary lower power alternatives.
 # Cash objective excludes terminal inventory credit and house-saving rewards.
 primary=consider('maximum peněžního toku',optimize_variant('maximum peněžního toku',s,hdo,prices,model,now,cash_only=True,include_boost=False,allow_sale=allow_sale))
 # A cash-optimal aggregate can fail the daily minimum. Try alternative
 # trajectories by varying the opportunity cost of purchases, not the kW.
 if not primary['economics']['ok']:
  for bias in (.25,.75,1.5):
   consider('alternativa nákupu +'+str(bias)+' Kč/kWh',optimize_variant('alternativa nákupu +'+str(bias)+' Kč/kWh',s,hdo,prices,model,now,cash_only=True,include_boost=False,charge_bias=bias,allow_sale=allow_sale))
  bad_days={r['day'] for r in primary['economics']['groups'] if not r['ok']}
  failed=[(c['start'],c['end']) for c in primary['economics']['cycles'] if not c['sell_kwh'] or day_key(c.get('first_sale',c['start'])) in bad_days or 'horizon' in bad_days]
  for day in sorted(bad_days-{'horizon'}):
   consider('bez prodeje v nevyhovujícím dni '+day,optimize_variant('bez prodeje v nevyhovujícím dni '+day,s,hdo,prices,model,now,cash_only=True,include_boost=False,blocked_sale_days=(day,),allow_sale=allow_sale))
  for spans in ([w] for w in failed[:6]):
   consider('vynechání nevýnosného úseku '+str(spans[0][0]),optimize_variant('vynechání nevýnosného úseku '+str(spans[0][0]),s,hdo,prices,model,now,cash_only=True,include_boost=False,blocked_trade=spans,allow_sale=allow_sale))
  if len(failed)>1:consider('vynechání nevýnosných úseků',optimize_variant('vynechání nevýnosných úseků',s,hdo,prices,model,now,cash_only=True,include_boost=False,blocked_trade=failed,allow_sale=allow_sale))
  consider('prodej pouze dostupné zásoby',optimize_variant('prodej pouze dostupné zásoby',s,hdo,prices,model,now,cash_only=True,include_boost=False,allow_charge=False,allow_sale=allow_sale))
 if not candidates or not any(p['economics']['cycles'] for _,p in candidates):
  consider('bez obchodování',optimize_variant('bez obchodování',s,hdo,prices,model,now,cash_only=True,include_boost=False,allow_charge=False,allow_sale=False))
 label,best=max(candidates,key=lambda v:(v[1]['economics']['net'], -sum(c['buy_kwh'] for c in v[1]['economics']['cycles'])))
 if state(s,'input_boolean.nt_baterie_nt_do99')=='on' and best.get('windows'):
  boosted=consider('oddělené dobíjení rezervy po obchodování',optimize_variant('oddělené dobíjení rezervy po obchodování',s,hdo,prices,model,now,best,cash_only=True,allow_charge=False,allow_sale=allow_sale))
  # User-enabled reserve charging may reduce the cash maximum, but must
  # not make the approved aggregate fail. All charge before a later sale
  # remains commercial (not free reserve). Preserve the selected sale slots.
  if boosted['economics']['ok'] and boosted.get('boost_nt'):best=boosted;label='dobíjení NT + schválené prodeje'
  elif boosted is not best and not boosted['economics']['ok']:
   flexible=consider('dobíjení NT + nová optimalizace prodejních oken',optimize_variant('dobíjení NT + nová optimalizace prodejních oken',s,hdo,prices,model,now,best,cash_only=True,allow_charge=True,allow_sale=allow_sale,flex_boost=True))
   alternatives=[flexible] if flexible['economics']['ok'] and flexible.get('boost_nt') else []
   for day in sorted({g['day'] for g in flexible['economics']['groups'] if not g['ok']}-{'horizon'}):
    q=consider('dobíjení NT bez prodeje v nevyhovujícím dni '+day,optimize_variant('dobíjení NT bez prodeje v nevyhovujícím dni '+day,s,hdo,prices,model,now,best,cash_only=True,allow_charge=True,allow_sale=allow_sale,flex_boost=True,blocked_sale_days=(day,)))
    if q['economics']['ok'] and q.get('boost_nt'):alternatives.append(q)
   if alternatives:best=max(alternatives,key=lambda p:p['economics']['net']);label='dobíjení NT + nová optimalizace prodejních oken'
   else:
    best['reason']+='; dobíjení 99 % před prodejem by porušilo ekonomickou podmínku'
    for note in best.get('nt_notes',[]):
     if note['reason'].startswith('Nabíjení nebylo'):note['reason']+='; 99 % omezeno schválenou ekonomikou'
 best['economics']['search']=dict(objective='maximalizace očekávaného peněžního toku',selected=label,variants=len(trace),global_optimum_guaranteed=False)
 if not primary['economics']['ok']:best['economics']['rejected_net']=primary['economics']['net']
 best['reason']+='; odhad dostupného výkonu podle BMS, optimalizace časových oken a peněžního toku' if state(s,'input_boolean.nt_baterie_bms_plan')=='on' else '; plný nastavený výkon, optimalizace časových oken a peněžního toku'
 if not best['economics']['cycles']:best['reason']+='; obchod splňující ekonomickou podmínku nenalezen'
 # Diagnostics are stored only in the on-demand report, not in every event.
 if s.get('__diagnostic__'):
  reference=annotate(optimize_variant('srovnávací model',s,hdo,prices,model,now,include_boost=False,allow_sale=allow_sale))
  trace.append(dict(variant='srovnávací model včetně úspory domu a hodnoty zásoby (není kandidát pro výběr)',accepted=reference['economics']['ok'],comparison_only=True,net=reference['economics']['net'],cycles=reference['economics']['cycles'],groups=reference['economics']['groups'],windows=reference.get('windows',[])))
  if s.get('__trace__') is not None:s['__trace__'].append(dict(trace[-1],status='comparison'))
  best['diagnostic_variants']=trace
 return best

def extend_plan(old,s,hdo,prices,model,now):
 """Append only a complete newly published remainder of a local day. Old windows
 remain byte-for-byte identical; past gaps are never executed retroactively.
 Forecast starts at previous end SOC, or live SOC if the horizon has expired.
 """
 from . import ai_engine
 from .energy_charge import charge_cost_power
 import copy
 end=old.get('horizon_end') or old.get('created') or 0
 if not end:return None
 start=max(end,now);anchor=int(start//900)*900
 points={int(dt.datetime.fromisoformat(k).timestamp()) for k in prices}
 next_midnight=dt.datetime.combine(dt.datetime.fromtimestamp(start,TZ).date()+dt.timedelta(days=1),dt.time(),TZ).timestamp()
 if next_midnight<=start or not all(t in points for t in range(anchor,int(next_midnight),900)):return None
 old_e=old.get('economics',{})
 if old_e.get('strategy') and old_e['strategy']!=state(s,ECON):return None
 # A change in the approved tariff/economic policy needs an explicit new plan;
 # don't silently reinterpret old purchase costs and minimums.
 if old_e.get('enabled')!=strict(s) or old_e.get('scope','day')!=scope(s) or abs(num(old_e.get('buy_price'),-1)-num(state(s,'input_number.nt_baterie_nakup_cena'),3.5))>1e-8 or abs(num(old_e.get('minimum'))-minimum(s))>1e-8:return None
 if old.get('sale_floor') is not None and abs(num(old['sale_floor'])-ai_engine.sale_floor(s))>1e-8:return None
 projected=dict(s,__solar_forecast_now__=now)
 if start>now:
  if not old.get('windows'):return None
  soc=old['windows'][-1].get('end_soc')
  if soc is None:return None
  projected['sensor.deye_stridac_battery']=dict(s.get('sensor.deye_stridac_battery',{}),state=str(soc))
 if num(state(projected,'sensor.deye_stridac_battery'),None) is None:return None
 future_hdo=dict(hdo)
 if start>now:
  windows=[dict(start=max(start,w['start']),end=w['end']) for w in hdo['windows'] if w['end']>start]
  if hdo.get('nt') and hdo.get('current_end',0) and hdo['current_end']>start:windows.append(dict(start=start,end=hdo['current_end']))
  current=next((w for w in windows if w['start']<=start<w['end']),None)
  future_hdo.update(windows=windows,nt=bool(current),current_end=current['end'] if current else None)
 future_prices={k:v for k,v in prices.items() if anchor<=int(dt.datetime.fromisoformat(k).timestamp())<next_midnight}
 if start>now:
  from . import energy_charge
  model=copy.deepcopy(model)
  live=energy_charge.read(s,now)
  if live['bms_kw'] is not None:model['last_bms_kw']=live['bms_kw'];model['last_bms_at']=now
 q=commercial_plan(projected,future_hdo,future_prices,model,start)
 if q.get('horizon_end',0)!=next_midnight or not q.get('windows'):return None
 # Previously approved reserve purchases must not turn into free trading stock
 # on extension. Charge their entire conservative AC cost to the first new sale.
 last_sale=max((w['end'] for w in old.get('windows',[]) if w['mode']=='sell'),default=0)
 reserve_windows=[dict(start=w['start'],end=w['end'],cost=(w['end']-w['start'])/3600*charge_cost_power(w)*old_e['buy_price']) for w in old.get('windows',[]) if w.get('reserve_charge') and w['end']>last_sale]
 reserve=sum(w['cost'] for w in reserve_windows)
 e=copy.deepcopy(q['economics']);first=e['cycles'][0] if e['cycles'] else None
 if strict(s) and reserve and first:
  trial=copy.deepcopy(e['cycles']);trial[0]['cost']+=reserve;trial[0]['net']-=reserve
  if not aggregate(trial,minimum(s),scope(s))[1]:
   q=commercial_plan(projected,future_hdo,future_prices,model,start,allow_sale=False)
   e=copy.deepcopy(q['economics']);first=None
  else:
   first['cost']+=reserve;first['prior_reserve_cost']=round(reserve,4);first['prior_reserve_windows']=reserve_windows;first['net']=round(first['net']-reserve,4);first['ok']=first['net']+1e-8>=minimum(s);e['net']=round(e['net']-reserve,2);e['groups'],e['ok']=aggregate(e['cycles'],minimum(s),scope(s))
 if not q.get('windows') or q.get('horizon_end',0)!=next_midnight:return None
 # Keep the current local day and any older cycle that is still in progress.
 day_start=dt.datetime.combine(dt.datetime.fromtimestamp(now,TZ).date(),dt.time(),TZ).timestamp()
 cutoff=min([day_start]+[c['start'] for c in old_e.get('cycles',[]) if c['end']>now])
 # Retain today's past windows; never change any retained approved interval.
 result=copy.deepcopy(old)
 previous=[w for w in result.get('windows',[]) if w['end']>cutoff]
 appended=[dict(w,conditional=True,appended=True) if start>now else dict(w,appended=True) for w in q['windows']]
 result['windows']=previous+appended;result['horizon_end']=q['horizon_end'];result['extended_at']=now
 # Forecast summary belongs to the actual newly calculated segment. Do not
 # label a prior same-day estimate as current or double count retained PV.
 result['solar_forecast_days']=copy.deepcopy(q.get('solar_forecast_days',{}))
 # Analysis is scoped to the newly computed segment, not the combined historical plan.
 result.pop('sale_duration_comparison',None)
 # Prior purchase costs and retained windows alter the combined horizon.
 # Never label a segment estimate as the combined value.
 for field in ('economic_projection','resource_estimates','peak_summary','sale_comparison','sale_comparison_complete','night_readiness','battery_saving','weekly95'):result.pop(field,None)
 if q.get('sale_duration_comparison'):result['sale_duration_comparison']=copy.deepcopy(q['sale_duration_comparison'])
 result['reason']=old.get('reason','')+'; doplněn další den' if not old.get('extended_at') else old.get('reason','')
 result['nt_notes']=[w for w in old.get('nt_notes',[]) if w['end']>cutoff and w['start']<end]+[w for w in q.get('nt_notes',[]) if w['end']>start]
 result['approved_prices']={**q.get('approved_prices',{}),**{k:v for k,v in old.get('approved_prices',{}).items() if cutoff-900<=int(k)<end}}
 old_cycles=[c for c in old_e.get('cycles',[]) if c['end']>cutoff]
 cycles=old_cycles+e['cycles'];used=reserve if first and first.get('prior_reserve_cost') else 0
 # Only kept windows contribute to reserve cost; avoid counting an already
 # attributed reserve twice after another extension.
 old_reserve=sum((w['end']-w['start'])/3600*charge_cost_power(w)*old_e['buy_price'] for w in previous if w.get('reserve_charge'))
 kept={(w['start'],w['end']) for w in previous if w.get('reserve_charge')}
 old_used=sum(v['cost'] for c in old_cycles for v in c.get('prior_reserve_windows',[]) if (v['start'],v['end']) in kept)
 used=sum(v['cost'] for v in first.get('prior_reserve_windows',[]) if (v['start'],v['end']) in kept) if first else 0
 groups,ok=aggregate(cycles,minimum(s),scope(s))
 if strict(s) and not ok:return None
 result['economics']=dict(e,cycles=cycles,groups=groups,ok=ok,net=round(sum(c['net'] for c in cycles),2),reserve_cost=round(max(0,old_reserve-old_used-used)+e.get('reserve_cost',0),2))
 result['boost_nt']=bool(old.get('boost_nt') or q.get('boost_nt'));result['night_priority']=bool(old.get('night_priority') or q.get('night_priority'))
 result.pop('charge_interval_preference',None)
 from ..charge_preference import report as interval_report
 interval=interval_report(result,model,now,hdo)
 if interval is not None:result['charge_interval_preference']=interval
 return result

def fingerprint(p,now):
 return (p.get('horizon_end'),tuple((max(now,w['start']),w['end'],w['mode'],w.get('power'),bool(w.get('manual')),bool(w.get('reserve_charge'))) for w in p.get('windows',[]) if w['end']>now and w['mode'] in ('charge','sell')))

def plan_message(p,old,now,trigger='Ruční uložení'):
 def describe(q):
  windows=[w for w in q.get('windows',[]) if w['end']>now and w['mode'] in ('charge','sell')]
  return '; '.join(f"{dt.datetime.fromtimestamp(w['start'],TZ):%d.%m. %H:%M}–{dt.datetime.fromtimestamp(w['end'],TZ):%H:%M} {'nabít' if w['mode']=='charge' else 'prodat'} {w['power']:g} kW" for w in windows[:8]) or 'bez obchodního okna'
 return f"Baterie AI – uložený plán {dt.datetime.fromtimestamp(now,TZ):%d.%m. %H:%M}. Původní: {describe(old)}. Nový: {describe(p)}. Důvod přepočtu: {trigger}. Vyhodnocení: {p.get('reason','ruční přepočet')}. Odhad obchodního peněžního výsledku {p.get('economics',{}).get('net','—')} Kč (bez oddělené rezervy)."


def presentation(p,s,prices,now,selection):
 horizon=p.get('horizon_end',0) or 0
 available=max((dt.datetime.fromisoformat(k).timestamp()+900 for k in prices),default=0)
 status={'stop':'Centrální STOP – zrušen','waiting':'Čeká na ruční uložení','locked':'Uzamčen','saved':'Uložen','automatic':'Automatický','automatic_cycle':'Automatický – zachován zahájený obchodní cyklus','extended':'Uzamčen – doplněn další den','adaptive':'Automaticky přepočítán podle skutečného SOC','preview':'Pouze náhled','sale_active':'Probíhá prodej – změna odmítnuta','hdo_wait':'HDO v rozporu – původní plán zachován'}.get(selection,selection)
 if selection in ('locked','automatic','automatic_cycle','saved','extended','adaptive') and horizon<=now:status='Vypršel – čekám na '+('platné ceny / doplnění dalšího dne' if automatic(s) or state(s,EXTEND,'off')=='on' else 'ruční přepočet')
 return dict(mode=selection,status=status,automatic=False,auto_extend=state(s,EXTEND,'off')=='on',extend_time=extension_time(s).strftime('%H:%M') if extension_time(s) else None,extended_at=p.get('extended_at'),created=p.get('created'),horizon_end=horizon,new_prices=bool(horizon and available>horizon),expired=horizon<=now,available_until=available)
