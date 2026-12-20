"""Versioned, local, bounded diagnostic journal. Never writes to devices."""
import datetime as dt, json, sqlite3, shutil, zipfile, time, os, logging, zlib, math, hashlib
from contextlib import closing
from pathlib import Path
from ..const import VERSION
SCHEMA=2
BUILD='2026-12-07'

LOG='input_select.nt_baterie_logovani'
PERIOD='input_select.nt_baterie_export_obdobi'

def state(s,e,d=None): return s.get(e,{}).get('state',d)
def metadata(s):
 return dict(version=VERSION,planner_version=VERSION,controller_version=VERSION,model_schema=2,diagnostic_schema=SCHEMA,build_date=BUILD,package_version=state(s,'__package_version__','nezjištěna'),ha_version=state(s,'__ha_version__','nezjištěna'),log_level=state(s,LOG,'DEBUG'))
def digest(x):
 return hashlib.sha256(json.dumps(x,sort_keys=True,ensure_ascii=False,default=str,separators=(',',':')).encode()).hexdigest()
def plan_ref(plan):
 if not isinstance(plan,dict) or not plan.get('windows'):return None
 return digest({k:plan.get(k) for k in ('created','adaptive_at','extended_at','windows','economics','approved_prices')})[:24]

def clean(x):
 if isinstance(x,dict):return {k:clean(v) for k,v in x.items() if not any(w in k.lower() for w in ('password','token','secret','api_key','authorization')) and not k.startswith('__')}
 if isinstance(x,(list,tuple)):return [clean(v) for v in x]
 return x

def connect(root):
 path=Path(root)/'Logs/energie_ai_262.sqlite';path.parent.mkdir(parents=True,exist_ok=True)
 c=sqlite3.connect(path,timeout=.25);c.execute('CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, ts REAL NOT NULL, kind TEXT NOT NULL, version TEXT NOT NULL, payload TEXT NOT NULL)');c.execute('CREATE INDEX IF NOT EXISTS events_ts ON events(ts)');return c

def record(root,s,now,kind,data):
 """Best effort. Full disk or busy database must not abort controller."""
 try:
  if shutil.disk_usage(root).free<128*1024**2:return 'Nedostatek místa – diagnostika pozastavena'
  with closing(connect(root)) as c, c:
   if kind in ('decision','save_plan','preview'):
    data=dict(data,plan_id=plan_ref(data.get('plan')),decision_id=digest([now,kind,plan_ref(data.get('plan'))])[:24])
   c.execute('INSERT INTO events(ts,kind,version,payload) VALUES(?,?,?,?)',(now,kind,VERSION,zlib.compress(json.dumps(clean(dict(metadata(s),**data)),ensure_ascii=False,separators=(',',':'),default=str).encode(),3)))
   # Keep detailed measurement 180 days; decisions are retained. Limit pruning work.
   if kind=='summary_5m':
    c.execute("DELETE FROM events WHERE id IN (SELECT id FROM events WHERE kind='sample' AND ts<? LIMIT 2000)",(now-180*86400,))
    c.execute("DELETE FROM events WHERE id IN (SELECT id FROM events WHERE kind='summary_5m' AND ts<? LIMIT 100)",(now-730*86400,))
  return None
 except (OSError,sqlite3.Error,ValueError,TypeError) as e:
  logging.warning('Energie AI %s diagnostika: %s',VERSION,type(e).__name__);return 'Diagnostika nedostupná: '+type(e).__name__

def number(x):
 try:
  v=float(x);return v if math.isfinite(v) else None
 except (TypeError,ValueError):return None

def summarize(db,s,now):
 # Persistent bucket with individual quality counts; no imputed gaps.
 slot=int(now//300);old=db.get('summary_bucket',{});finished=None
 if old.get('slot')!=slot:
  if old.get('rows'):finished=old
  old={'slot':slot,'rows':{}};db['summary_bucket']=old
 if now-old.get('at',0)<20:return finished
 old['at']=now
 for e in ('sensor.deye_stridac_battery','sensor.deye_stridac_battery_power','sensor.deye_stridac_external_power','sensor.deye_stridac_pv_power','sensor.deye_stridac_load_ups_power','sensor.myenergi_wallbox1_power_charging','sensor.deye_stridac_battery_temperature','sensor.deye_stridac_battery_voltage','sensor.deye_stridac_battery_current'):
  r=s.get(e,{});v=number(r.get('state'));t=number(r.get('reported'))
  if v is None or t is None or not 0<=now-t<=180:continue
  q=old['rows'].setdefault(e,dict(n=0,sum=0.,min=v,max=v));q['n']+=1;q['sum']+=v;q['min']=min(q['min'],v);q['max']=max(q['max'],v)
 if finished:
  for v in finished['rows'].values():v['mean']=v['sum']/v['n']
 return finished

def tick(root,s,now,db,result,model,selection,trace,previous):
 d=db.setdefault('diagnostics262',{});free=shutil.disk_usage(root).free;requested=state(s,LOG,'DEBUG');debug=requested=='DEBUG' and free>=512*1024**2;interval=30 if debug else 300
 errors=[]
 if requested=='DEBUG' and not debug:errors.append('Nízké volné místo – DEBUG omezen na NORMAL')
 finished=summarize(d,s,now)
 if finished:errors.append(record(root,s,now,'summary_5m',finished))
 if d.get('version')!=VERSION or now-d.get('last_tick',now)>600:
  errors.append(record(root,s,now,'startup',dict(settings={k:v for k,v in s.items() if k.startswith(('input_select.nt_baterie_','input_boolean.nt_baterie_','input_number.nt_baterie_'))})));d['version']=VERSION
 d['last_tick']=now
 if now-d.get('sample_at',0)>=interval:
  subset={k:v for k,v in s.items() if k.startswith(('sensor.deye_stridac_','sensor.fve_deye_','binary_sensor.deye_stridac_','binary_sensor.fve_deye_','sensor.myenergi_','binary_sensor.cez_hdo_','sensor.cez_hdo_','sensor.current_sell_'))}
  # Forecast and full price schedule are recorded on plan decisions, not each sample.
  for k,v in list(subset.items()):
   if k!='sensor.deye_stridac_battery':subset[k]={a:b for a,b in v.items() if a!='attributes'}
  if not debug:subset={k:v for k,v in subset.items() if not any(ch.isdigit() for ch in k.split('battery_')[-1]) or 'battery_' not in k or k.endswith(('_alarm','_fault'))}
  errors.append(record(root,s,now,'sample',dict(states=subset,phase=result.get('phase'),owner=result.get('charge_owner'),availability=result.get('charge_availability'),deviation=result.get('deviation'),test=model.get('charge_test_last'),statistics=result.get('statistics'),forecast=result.get('forecast'),plan_created=result.get('ai',{}).get('created'),plan_version=result.get('ai',{}).get('version'),plan_id=plan_ref(result.get('ai',{})))));d['sample_at']=now
 if trace or selection in ('saved','adaptive','extended') or previous!=result.get('status') or result.get('actions') or result.get('alerts') or result.get('plan_notifications'):
  plan=result.get('ai',{});info=dict(selection=selection,controller={k:db.get(k) for k in ('phase','charge_owner','car_guard','adaptive','snapshot_active','timer_window','sale')},statistics=result.get('statistics'),status=result.get('status'),plan=plan,actions=result.get('actions'),alerts=result.get('alerts'),notifications=result.get('plan_notifications'),deviation=result.get('deviation'),model=model if debug else {'charge_characteristic':model.get('charge_characteristic',{}),'forecast_status':model.get('forecast_status')})
  if debug:info.update(inputs=s,variants=trace)
  else:info['variants']=[{k:v for k,v in x.items() if k not in ('windows','cycles','groups','inputs','model','hdo','prices_kc_mwh','baseline','slots')} for x in trace]
  errors.append(record(root,s,now,'decision',info))
 error=next((x for x in errors if x),None)
 if error and now-d.get('last_warning',0)>3600:
  result.setdefault('plan_notifications',[]).append(dict(kind='diagnostic',message='Energie AI: '+error));d['last_warning']=now
 return dict(metadata(s),effective_level='DEBUG' if debug else 'NORMAL',free_mb=round(free/1048576),status=error or 'Aktivní',last_sample=d.get('sample_at'),size_bytes=(Path(root)/'Logs/energie_ai_262.sqlite').stat().st_size if (Path(root)/'Logs/energie_ai_262.sqlite').exists() else 0)

def export_rows(path,dest,since,deadline,limit=150000):
 """Short read transactions prevent a long reader from holding the old journal locked."""
 count=0;truncated=False;error=None;cursor=None
 if not path.exists():return dict(records=0,truncated=False,available=False)
 try:
  with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True,timeout=.25)) as c:
   high=c.execute('SELECT COALESCE(MAX(id),0) FROM events').fetchone()[0]
   while True:
    if time.monotonic()>deadline or count>=limit:truncated=True;break
    query='SELECT id,ts,kind,version,payload FROM events WHERE ts>=? AND id<=?';args=[since,high]
    if cursor is not None:query+=' AND (ts<? OR (ts=? AND id<?))';args.extend([cursor[0],cursor[0],cursor[1]])
    batch=c.execute(query+' ORDER BY ts DESC,id DESC LIMIT 100',args).fetchall()
    if not batch:break
    for id_,ts,kind,ver,payload in batch:
     if time.monotonic()>deadline or count>=limit:truncated=True;break
     try:data=clean(json.loads(zlib.decompress(payload) if isinstance(payload,bytes) else payload))
     except (ValueError,zlib.error,TypeError):truncated=True;error='Nečitelný záznam';continue
     dest.write((json.dumps(dict(id=id_,ts=ts,kind=kind,version=ver,data=data),ensure_ascii=False)+'\n').encode());count+=1
    cursor=(batch[-1][1],batch[-1][0])
    if truncated or len(batch)<100:break
 except (OSError,sqlite3.Error) as e:truncated=True;error=type(e).__name__
 return dict(records=count,truncated=truncated,available=True,error=error)

def export(root,s,now,report):
 root=Path(root);folder=root/'Logs';folder.mkdir(exist_ok=True);target=folder/'energie_ai_export.zip';tmp=folder/'energie_ai_export.tmp'
 days={'24 hodin':1,'7 dní':7,'30 dní':30,'Vše':None}.get(state(s,PERIOD,'7 dní'),7);since=0 if days is None else now-days*86400
 deadline=time.monotonic()+15;truncated=False
 try:
  with zipfile.ZipFile(tmp,'w',zipfile.ZIP_DEFLATED,compresslevel=3) as z:
   z.writestr('aktualni_diagnostika.json',json.dumps(clean(report),ensure_ascii=False,indent=2,default=str))
   detail=folder/'energie_ai_2621_detail.sqlite'
   with z.open('historie.jsonl','w') as f:
    old=export_rows(folder/'energie_ai_262.sqlite',f,since,min(deadline,time.monotonic()+7) if detail.exists() else deadline)
   with z.open('historie_rozsirena.jsonl','w') as f:
    extra=export_rows(detail,f,since,deadline)
   truncated=old['truncated'] or extra['truncated']
   legacy=[]
   for name in ('energie_ai_diagnostika.jsonl','energie_ai_diagnostika.jsonl.1','energie_ai_diagnostika.jsonl.2','energie_ai_diagnostika.jsonl.3','nt_baterie.jsonl','nt_baterie.jsonl.1','nt_baterie.jsonl.2','nt_baterie.jsonl.3'):
    p=folder/name
    if not p.is_file():continue
    if p.stat().st_size>6*1024**2 or time.monotonic()>=deadline:truncated=True;legacy.append(dict(name=name,status='skipped'));continue
    with p.open(encoding='utf-8',errors='replace') as source, z.open('starsi_logy/'+name,'w') as dest:
     complete=True
     for line in source:
      if time.monotonic()>deadline:truncated=True;complete=False;break
      try:row=clean(json.loads(line))
      except ValueError:continue
      dest.write((json.dumps(row,ensure_ascii=False)+'\n').encode())
    legacy.append(dict(name=name,status='complete' if complete else 'truncated'))
   z.writestr('manifest.json',json.dumps(dict(metadata(s),exported_at=now,from_ts=since,records=old['records'],detail_records=extra['records'],truncated=truncated,streams=dict(original=old,detail=extra),legacy=legacy,order='newest first'),ensure_ascii=False,indent=2))
  os.replace(tmp,target);return str(target)
 finally:
  if tmp.exists():tmp.unlink()


def trace_solver(s,hdo,prices,model,now,slots,choices,initial,step,eta,sell,threshold,minimum,cap,allow_sale,blocked_sale_days,baseline,flex_boost,boost,fixed_sales,score,flags):
 """Observational reconstruction of the chosen DP path; no alternate solve.
 Eligibility reasons are local to the selected path, not proof about all paths.
 Only DEBUG; never return data to the optimiser or mutate its state/model.
 """
 try:
  trace=s.get('__trace__')
  if trace is None or state(s,LOG,'DEBUG')!='DEBUG' or not s.get('__detail_allowed__',True):return
  if sum(x.get('kind')=='solver_detail' for x in trace)>=32:
   if not any(x.get('kind')=='solver_detail_limit' for x in trace):trace.append(dict(kind='solver_detail_limit',reason='Detail omezen na 32 výpočtů; souhrn variant pokračuje'))
   return
  import copy
  from .sale_duration import pair_price
  e,mode=initial,0;rows=[];n=len(slots)
  for i,x in enumerate(slots):
   choice=choices.get((i,e,mode))
   if choice is None:break
   action,ne,nm=choice;reasons=[]
   pair=(i+1<n and not slots[i+1]['manual'] and not slots[i+1]['trade_blocked'] and x['h']>=.249999 and slots[i+1]['h']>=.249999)
   mean=pair_price(x,slots[i+1]) if i+1<n else None
   need=math.ceil((x['sale_kw']+x['load'])*x['h']/eta/step)
   if x['sale_kw']<.1:reasons.append('power_below_minimum')
   if not allow_sale:reasons.append('sale_disabled_for_variant')
   if mode==4:reasons.append('charge_transition')
   if mode!=3 and not (s.get('__sale_length_experiment__') is True and x['h']>=.249999 and x['price']>=threshold):
    if not pair:reasons.append('no_complete_30min_pair')
    elif mean is None or mean<threshold:reasons.append('price_or_power_below_minimum')
   if x['manual']:reasons.append('manual_priority')
   if x['trade_blocked']:reasons.append('blocked_trade_interval')
   if x['day'] in blocked_sale_days:reasons.append('blocked_sale_day')
   if need>e:reasons.append('insufficient_energy_above_sale_floor')
   if baseline is not None:
    if flex_boost and any(a<x['end'] and b>x['start'] for a,b in boost):reasons.append('nt_boost_excludes_sale')
    elif not flex_boost and i not in fixed_sales:reasons.append('baseline_sale_windows_fixed')
   if action=='sell':reasons=[]
   elif not reasons:reasons=['eligible_but_not_selected_by_objective_or_future_constraints']
   rows.append(dict(start=x['start'],end=x['end'],price_kwh=x['price'],pair_mean_price=mean,sale_kw=x['sale_kw'],action=action,soc_before=round(minimum+e*step/cap*100,3),soc_after=round(minimum+ne*step/cap*100,3),energy_above_reserve_kwh=round(e*step,4),sale_energy_needed_kwh=round(need*step,4),load_kw=x['load'],pv_kw=x['pv'],charge_hours=x['charge_h'],sale_reasons=reasons))
   e,mode=ne,nm
  trace.append(dict(kind='solver_detail',variant='DP',at=now,score=score,reason='Podmínky pro prodej podél skutečně zvolené trajektorie (nikoliv všechny DP stavy)',inputs=copy.deepcopy({k:v for k,v in s.items() if not k.startswith('__')}),hdo=copy.deepcopy(hdo),prices_kc_mwh=copy.deepcopy(prices),model=copy.deepcopy({k:v for k,v in model.items() if k!='published_price_history'}),flags=copy.deepcopy(dict(flags,active_timer_end=s.get('__active_timer_end__'),sale_length_experiment=s.get('__sale_length_experiment__') is True,sale_power_scenario=s.get('__sale_power_scenario__'))),baseline=copy.deepcopy(baseline),sale_floor=minimum,capacity_kwh=cap,eta=eta,step_kwh=step,sell_kw=sell,threshold=threshold,slots=rows))
 except Exception:
  # Diagnostic failures must never change a plan or its exception behaviour.
  return
