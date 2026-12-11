"""Bounded PV/house forecast with optional native weather-based solar series."""
from .. import solar_forecast as external
from . import energy_preferences as pref
from .learning_quality import physical,coherent
import bisect,datetime as dt,math,sqlite3,time,statistics
from zoneinfo import ZoneInfo
TZ=ZoneInfo('Europe/Prague');P='sensor.deye_stridac_';CAR='sensor.myenergi_wallbox1_power_charging'
def number(v):
 try:
  x=float(v);return x if math.isfinite(x) else None
 except (TypeError,ValueError):return None
def fresh(s,e,now):
 row=physical(s,e,now,('W',),0,100000)
 return row[0] if row is not None else None

def observed(s,now):
 pv=physical(s,P+'pv_power',now,('W',),0,100000)
 ups=physical(s,P+'load_ups_power',now,('W',),0,100000)
 car=physical(s,CAR,now,('W',),0,100000)
 house=None
 if ups is not None and s.get('__house_aggregate__'):house=(ups[0]/1000,ups[1],(ups[1],))
 elif coherent(ups,car) and 0<=car[0]<=ups[0]:
  house=((ups[0]-car[0])/1000,max(ups[1],car[1]),(ups[1],car[1]))
 return {'pv':(pv[0]/1000,pv[1],(pv[1],)) if pv is not None else None,'house':house}

def record(m,kind,stamp,kw,seconds=None,source='legacy'):
 """Keep epoch evidence; two autumn folds form one weighted civil profile.
 Never sum overlapping Recorder and live estimates for the same epoch.
 """
 if kw is None or not math.isfinite(kw) or not 0<=kw<=100:return
 local=dt.datetime.fromtimestamp(stamp,TZ);day=local.date().isoformat();slot=str(local.hour*2+local.minute//30)
 profile=m.setdefault('profiles',{}).setdefault(kind,{}).setdefault(day,{})
 if seconds is None:
  if slot not in m.get('profile_evidence',{}).get(kind,{}).get(day,{}):profile[slot]=round(kw,4)
  return
 if not 0<seconds<=1800:return
 evidence=m.setdefault('profile_evidence',{}).setdefault(kind,{}).setdefault(day,{}).setdefault(slot,{})
 key=str(int(stamp//1800)*1800);old=evidence.get(key)
 if old and (old[1]>seconds or old[1]==seconds and old[2]=='live' and source!='live'):return
 evidence[key]=[round(kw,4),round(seconds,3),source]
 total=sum(v[1] for v in evidence.values())
 profile[slot]=round(sum(v[0]*v[1] for v in evidence.values())/total,4)

def source_change(m,mapped):
 old=m.get('mapped_history_sources')
 if old==mapped:return
 if old is not None or m.get('profiles'):
  affected=[k for k in ('pv','house') if old is None or old.get(k)!=mapped.get(k) or k=='house' and any(old.get(x)!=mapped.get(x) for x in ('car','aggregate_house'))]
  archive={'sources':old,'profiles':{},'profile_evidence':{},'forecast_errors':{}}
  for k in affected:
   for name in ('profiles','profile_evidence','forecast_errors'):
    if k in m.get(name,{}):archive[name][k]=m[name].pop(k)
  if 'pv' in affected and 'forecast_error' in m:archive['forecast_error']=m.pop('forecast_error')
  if 'pv' in affected and 'solar_calibration' in m:archive['solar_calibration']=m.pop('solar_calibration')
  if 'pv' in affected and 'solar_forecast_errors' in m:archive['solar_forecast_errors']=m.pop('solar_forecast_errors')
  if affected:
   archive['backtest']=m.pop('forecast_backtest',None)
   m.pop('forecast_backtest_day',None)
   m.pop('forecast_live',None);m.pop('forecast_pending',None)
   if any(archive[x] for x in ('profiles','profile_evidence','forecast_errors')) or archive.get('forecast_error') or archive.get('solar_calibration') or archive.get('solar_forecast_errors'):
    m.setdefault('profile_source_history',[]).append(archive)
 m['mapped_history_sources']=dict(mapped)
 m.pop('mapped_history_cursor',None);m.pop('mapped_history_checked',None)

def history(root,m,now):
 if now-m.get('forecast_history_checked',0)<86400:return
 m['forecast_history_checked']=now
 path=root/'home-assistant_v2.db'
 if not path.exists():m['history_status']='Recorder SQLite nenalezen; učení ze živých dat';return
 con=None
 try:
  con=sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True,timeout=1);limit=time.monotonic()+8;con.set_progress_handler(lambda:int(time.monotonic()>limit),1000)
  since=max(now-14*86400,m.get('forecast_history_cursor',0)-1800)
  query='SELECT s.last_updated_ts,s.state FROM states s JOIN states_meta m ON m.metadata_id=s.metadata_id WHERE m.entity_id=? AND s.last_updated_ts>=? AND s.last_updated_ts<=? ORDER BY s.last_updated_ts'
  data={e:con.execute(query,(e,since,now)).fetchall() for e in [P+'pv_power',P+'load_ups_power',CAR]}
  car=data[CAR];ct=[a for a,_ in car];valid_buckets=0
  for kind,e in [('pv',P+'pv_power'),('house',P+'load_ups_power')]:
   buckets={}
   for (a,value),(b,_) in zip(data[e],data[e][1:]):
    value=number(value)
    if value is None or not 0<=value<=100000 or not 0<b-a<=180:continue
    if kind=='house':
     i=bisect.bisect_right(ct,a)-1
     if i<0 or a-ct[i]>180:continue
     car_w=number(car[i][1])
     if car_w is None or not 0<=car_w<=100000:continue
     value=max(0,value-car_w)
    cursor=a
    while cursor<b:
     end=min(b,(int(cursor//1800)+1)*1800);slot=int(cursor//1800);r=buckets.setdefault(slot,[0,0]);r[0]+=value*(end-cursor);r[1]+=end-cursor;cursor=end
   for slot,(total,seconds) in sorted(buckets.items()):
    if seconds>=600:record(m,kind,slot*1800,total/seconds/1000);valid_buckets+=1
  m['forecast_history_cursor']=now;m['history_status']=f'Historie HA: {valid_buckets} použitelných úseků domu/FVE, dostupná část 14 dní'
 except (sqlite3.Error,OSError,ValueError) as e:m['history_status']='Historie nedostupná; živé učení ('+type(e).__name__+')'
 finally:
  if con:con.close()
def history_values(m,kind,date,slot,days=14,same_weekday_type=False):
 rows=m.get('profiles',{}).get(kind,{})
 out=[]
 for i in range(1,days+1):
  prior=date-dt.timedelta(days=i)
  if same_weekday_type and (prior.weekday()<5)!=(date.weekday()<5):continue
  value=number(rows.get(prior.isoformat(),{}).get(slot))
  if value is not None and 0<=value<=100:out.append(value)
 return out

def distribution(m,kind,stamp):
 date=dt.datetime.fromtimestamp(stamp,TZ);slot=str(date.hour*2+date.minute//30)
 return history_values(m,kind,date.date(),slot)

def quantile(values,fraction):
 return sorted(values)[int((len(values)-1)*fraction)]

def predict(m,s,stamp,now):
 overlay=s.get('__tuv_forecast__',{}).get(str(int(stamp//900)*900))
 if overlay is not None:
  # This is an analysis-only resource reservation, not a sensor or learned sample.
  plain=dict(s);plain.pop('__tuv_forecast__',None)
  base=predict(m,plain,stamp,now)
  return dict(base,pv_kw=overlay['pv_kw'],house_kw=overlay['house_kw'],pv_source='zůstatek FVE po rezervaci TUV/auta (SIM)',house_source=overlay['house_source'])
 local=dt.datetime.fromtimestamp(stamp,TZ);slot=str(local.hour*2+local.minute//30)
 pv=history_values(m,'pv',local.date(),slot);house=history_values(m,'house',local.date(),slot)
 err=m.get('forecast_error',{});mae=number(err.get('mae',0)) or 0
 solar=max(0,quantile(pv,.25)-.5*max(0,mae)) if len(pv)>=3 else 0
 actual=observed(s,now)['house'];house_now=actual[0] if actual else None
 fixed=number(pref.state(s,'input_number.nt_baterie_spotreba_kw','1'))
 fixed=1 if fixed is None or fixed<0 else fixed
 fallback=house_now if house_now is not None else fixed
 demand=quantile(house,.75) if len(house)>=3 else fallback
 house_source='historie 14 dní' if len(house)>=3 else 'aktuální měření' if house_now is not None else 'nastavený odhad'
 mode=pref.state(s,pref.LOAD)
 if mode in ('Historie','Historie + aktuální trend'):
  same=history_values(m,'house',local.date(),slot,90,True)
  if len(same)>=3:
   demand=quantile(same,.75);house=same;house_source='pracovní den/víkend'
 if mode=='Pevná spotřeba':
  demand=fixed;house_source='nastavená pevná spotřeba'
 elif mode=='Historie + aktuální trend' and house_now is not None:
  weight=.35*max(0,1-max(0,stamp-now)/21600)
  demand=(1-weight)*demand+weight*house_now
  if weight>0:house_source+=' + aktuální trend'
 errors=m.get('forecast_errors',{})
 result=dict(pv_kw=round(solar,3),house_kw=round(demand,3),samples=len(pv),pv_samples=len(pv),house_samples=len(house),
  pv_source='historie 14 dní' if len(pv)>=3 else 'bez historie – konzervativní odhad 0',house_source=house_source,
  confidence='historie ≥3 dnů' if len(pv)>=3 else 'málo dat: FVE 0',
  mae_kw=round(mae,3) if err.get('n') else None,house_mae_kw=number(errors.get('house',{}).get('mae')))
 forecast_now=s.get('__solar_forecast_now__',now)
 raw=external.raw_kw(s,stamp,forecast_now)
 result['external_status']=external.status(s,forecast_now)
 external_row=s.get(external.KEY)
 if isinstance(external_row,dict) and external.finite(external_row.get('reported')):
  result['external_last_issued']=external_row['reported']
 if raw is None and external.valid_row(s,forecast_now):
  result['external_status']+='; pro tento interval chybí data – použit historický odhad'
 if raw is not None:
  result.update(external.calibrated(m,raw))
  result['mae_kw']=number(m.get('solar_forecast_errors',{}).get('pv',{}).get('mae'))
 return result

def score(errors,kind,predicted,actual):
 e=errors.setdefault(kind,dict(n=0,absolute=0.,squared=0.,signed=0.))
 residual=actual-predicted;e['n']+=1;e['absolute']+=abs(residual);e['squared']+=residual**2;e['signed']+=residual
 e.update(mae=round(e['absolute']/e['n'],4),rmse=round(math.sqrt(e['squared']/e['n']),4),bias=round(e['signed']/e['n'],4))

def backtest(m,now,days=14):
 """Walk-forward history-only baseline, no current sensor or future date."""
 today=dt.datetime.fromtimestamp(now,TZ).date();errors={}
 for kind,fraction in (('pv',.25),('house',.75)):
  profiles=m.get('profiles',{}).get(kind,{})
  for offset in range(days,0,-1):
   date=today-dt.timedelta(days=offset)
   for slot,value in profiles.get(date.isoformat(),{}).items():
    actual=number(value)
    if actual is None or not 0<=actual<=100:continue
    values=history_values(m,kind,date,slot,90,True) if kind=='house' else []
    if len(values)<3:values=history_values(m,kind,date,slot)
    if len(values)>=3:score(errors,kind,quantile(values,fraction),actual)
 return dict(through=(today-dt.timedelta(days=1)).isoformat(),days=days,method='history_only_walk_forward',errors=errors)

def update(m,s,now):
 history_data=m.setdefault('forecast_live',{});previous=history_data.get('sample')
 if previous and now<=previous['t']:return
 readings=observed(s,now);anchors=history_data.setdefault('anchors',{})
 history_data['sample']=dict(t=now,**{kind:row[0] if row is not None else None for kind,row in readings.items()})
 buckets=history_data.setdefault('buckets',{})
 # Legacy buckets used polling rather than distinct reports; do not score them.
 if history_data.get('schema')!=2:
  buckets.clear();anchors.clear();history_data['schema']=2
 for kind,row in readings.items():
  if row is None:
   anchors.pop(kind,None);continue
  value,stamp,reports=row;old=anchors.get(kind)
  if old is not None and len(reports)==len(old['reports']) and not all(a>b for a,b in zip(reports,old['reports'])):
   # Don't move the physical integration anchor on repeated polls.
   if now-old['t']>90:anchors.pop(kind,None)
   continue
  anchors[kind]=dict(t=stamp,kw=value,reports=list(reports))
  if old is None or len(reports)!=len(old['reports']) or not 0<stamp-old['t']<=90:continue
  cursor=old['t'];duration=stamp-old['t']
  while cursor<stamp:
   slot=int(cursor//1800);end=min(stamp,(slot+1)*1800)
   middle=(cursor+end)/2
   average=old['kw']+(value-old['kw'])*(middle-old['t'])/duration
   bucket=buckets.setdefault(str(slot),{}).setdefault(kind,[0.,0.])
   bucket[0]+=average*(end-cursor);bucket[1]+=end-cursor;cursor=end
 pending=m.setdefault('forecast_pending',{})
 for key,bucket in list(buckets.items()):
  end=(int(key)+1)*1800
  if now<end:continue
  if now<end+90 and any(anchors.get(k,{}).get('t',0)<end for k in bucket):continue
  forecast=pending.pop(key,None)
  for kind,(total,seconds) in bucket.items():
   if 1200<=seconds<=1800:
    actual=total/seconds;record(m,kind,int(key)*1800,actual,seconds,'live')
    if isinstance(forecast,dict) and forecast.get('issued',end)<int(key)*1800:
     predicted=number(forecast.get(kind))
     if predicted is not None:
      if kind=='pv' and forecast.get('external_source_id'):
       if seconds>=1710:
        external.observe(m,forecast['external_source_id'],forecast.get('external_raw_kw'),actual)
        score(m.setdefault('solar_forecast_errors',{}),'pv',predicted,actual)
      else:
       errors=m.setdefault('forecast_errors',{})
       score(errors,kind,predicted,actual)
       if kind=='pv':m['forecast_error']={'n':errors['pv']['n'],'mae':errors['pv']['mae']}
  del buckets[key]
 for stamp in range((int(now//1800)+1)*1800,(int(now//1800)+49)*1800,1800):
  key=str(stamp//1800)
  if key not in pending or not isinstance(pending[key],dict):
   pred=predict(m,{k:v for k,v in s.items() if k!=external.KEY},stamp,now)
   pending[key]=dict(issued=now,pv=pred['pv_kw'],house=pred['house_kw'],pv_source=pred['pv_source'],house_source=pred['house_source'])
  a=external.raw_kw(s,stamp,now);b=external.raw_kw(s,stamp+900,now)
  if a is not None and b is not None and a['source_id']==b['source_id'] and a['issued']==b['issued'] and a['issued']<=now<stamp:
   old=pending[key]
   if old.get('external_issued',-1)<a['issued']:
    raw=dict(a,kw=(a['kw']+b['kw'])/2);pred=external.calibrated(m,raw)
    old.update(pv=pred['pv_kw'],pv_source=pred['pv_source'],external_source_id=a['source_id'],external_raw_kw=raw['kw'],external_issued=a['issued'])
 for key in list(pending):
  if int(key)*1800<now-86400:del pending[key]
 day=dt.datetime.fromtimestamp(now,TZ).date().isoformat()
 if m.get('forecast_backtest_day')!=day:
  m['forecast_backtest']=backtest(m,now);m['forecast_backtest_day']=day
 m['forecast_status']=predict(m,s,now,now)
