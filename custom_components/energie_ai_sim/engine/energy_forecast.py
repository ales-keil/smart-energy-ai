"""Bounded local historical PV/house forecast. No weather or external service assumed."""
from . import energy_preferences as pref
import bisect,datetime as dt,math,sqlite3,time,statistics
from zoneinfo import ZoneInfo
TZ=ZoneInfo('Europe/Prague');P='sensor.deye_stridac_';CAR='sensor.myenergi_wallbox1_power_charging'
def number(v):
 try:
  x=float(v);return x if math.isfinite(x) else None
 except (TypeError,ValueError):return None
def fresh(s,e,now):
 v=number(s.get(e,{}).get('state'));t=number(s.get(e,{}).get('reported'))
 return v if v is not None and 0<=v<=100000 and t is not None and 0<=now-t<=180 else None
def record(m,kind,stamp,kw):
 if kw is None or not math.isfinite(kw) or not 0<=kw<=100:return
 local=dt.datetime.fromtimestamp(stamp,TZ);day=local.date().isoformat();slot=str(local.hour*2+local.minute//30)
 m.setdefault('profiles',{}).setdefault(kind,{}).setdefault(day,{})[slot]=round(kw,4)
 # Keep 365 days for retrospective/seasonal learning; default forecast still uses recent 14.
 cutoff=(local.date()-dt.timedelta(days=364)).isoformat()
 for k in list(m['profiles'][kind]):
  if k<cutoff:del m['profiles'][kind][k]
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
def distribution(m,kind,stamp):
 date=dt.datetime.fromtimestamp(stamp,TZ);slot=str(date.hour*2+date.minute//30)
 return [r[slot] for day,r in m.get('profiles',{}).get(kind,{}).items() if slot in r and (date.date()-dt.timedelta(days=14)).isoformat()<=day<date.date().isoformat()]
def predict(m,s,stamp,now):
 pv=distribution(m,'pv',stamp);house=distribution(m,'house',stamp)
 # Lower historical quartile, reduced by measured forecast error.
 err=m.get('forecast_error',{});mae=err.get('mae',0)
 solar=max(0,sorted(pv)[int((len(pv)-1)*.25)]-.5*mae) if len(pv)>=3 else 0
 ups=fresh(s,P+'load_ups_power',now);car=fresh(s,CAR,now)
 house_now=ups/1000 if ups is not None and s.get('__house_aggregate__') else max(0,(ups-car)/1000) if ups is not None and car is not None else None
 fallback=house_now if house_now is not None else 1
 demand=sorted(house)[int((len(house)-1)*.75)] if len(house)>=3 else fallback
 mode=pref.state(s,pref.LOAD)
 if mode in ('Historie','Historie + aktuální trend'):
  local=dt.datetime.fromtimestamp(stamp,TZ);slot=str(local.hour*2+local.minute//30)
  same=[]
  for day,row in m.get('profiles',{}).get('house',{}).items():
   date=dt.date.fromisoformat(day);age=(local.date()-date).days
   if 0<age<=90 and (date.weekday()<5)==(local.weekday()<5) and slot in row:same.append(row[slot])
  if len(same)>=3:demand=sorted(same)[int((len(same)-1)*.75)]
 if mode=='Pevná spotřeba':demand=max(0,number(pref.state(s,'input_number.nt_baterie_spotreba_kw','1')) or 0)
 elif mode=='Historie + aktuální trend' and house_now is not None:demand=.65*demand+.35*fallback
 return dict(pv_kw=round(solar,3),house_kw=round(demand,3),samples=len(pv),confidence='historie ≥3 dnů' if len(pv)>=3 else 'málo dat: FVE 0',mae_kw=round(mae,3) if err.get('n') else None)
def update(m,s,now):
 history_data=m.setdefault('forecast_live',{});previous=history_data.get('sample')
 pv=fresh(s,P+'pv_power',now);ups=fresh(s,P+'load_ups_power',now);car=fresh(s,CAR,now)
 x=dict(t=now,pv=pv/1000 if pv is not None else None,house=ups/1000 if ups is not None and s.get('__house_aggregate__') else max(0,(ups-car)/1000) if ups is not None and car is not None else None)
 if previous and now<=previous['t']:return
 history_data['sample']=x
 if previous and 0<now-previous['t']<=90:
  cursor=previous['t']
  while cursor<now:
   slot=int(cursor//1800);end=min(now,(slot+1)*1800);bucket=history_data.setdefault('buckets',{}).setdefault(str(slot),{})
   for kind in ('pv','house'):
    if previous[kind] is not None and x[kind] is not None:
     row=bucket.setdefault(kind,[0,0]);row[0]+=(previous[kind]+x[kind])/2*(end-cursor);row[1]+=end-cursor
   cursor=end
 for key,bucket in list(history_data.get('buckets',{}).items()):
  if (int(key)+1)*1800>now:continue
  for kind,(total,seconds) in bucket.items():
   if seconds>=1200:
    actual=total/seconds;record(m,kind,int(key)*1800,actual)
    if kind=='pv':
     predicted=m.setdefault('forecast_pending',{}).pop(key,None)
     if predicted is not None:
      e=m.setdefault('forecast_error',dict(n=0,mae=0));error=abs(actual-predicted);e['mae']=.95*e['mae']+.05*error if e['n'] else error;e['n']=min(e['n']+1,1000)
  del history_data['buckets'][key]
 pending=m.setdefault('forecast_pending',{})
 for stamp in range((int(now//1800)+1)*1800,(int(now//1800)+49)*1800,1800):pending.setdefault(str(stamp//1800),predict(m,s,stamp,now)['pv_kw'])
 for key in list(pending):
  if int(key)*1800<now-86400:del pending[key]
 m['forecast_status']=predict(m,s,now,now)
