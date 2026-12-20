"""Read-only, bounded actual history from existing compressed samples.

No plan/commands, current prices, estimated device operation or DB migration.
Time-weighted interpolation only between compatible distinct reports with
the same measurement boundary, within the operational 90-second gap limit.
"""
import datetime as dt
import json
import math
import zlib
from .engine import site_stats as site
from .planning_history import TZ

MAX_ROWS=6000
MAX_PACKED=2*1024*1024
MAX_RAW=8*1024*1024
MAX_TOTAL=192*1024*1024
POWER=('pv','house','battery','grid','car','heater','pump_power')
SCALARS=('soc','water','water2','heater_switch','pump_switch','carsoc')
FIELDS=POWER+SCALARS+('spot',)
CORE=('pv','house','battery','grid','soc')
RELAYS=('heater_switch','pump_switch')

def finite(v):
    return float(v) if type(v) in (float,int) and math.isfinite(v) else None

def limits(day,now,start=None,end=None):
    if not isinstance(day,str) or len(day)!=10:raise ValueError('Vyber datum YYYY-MM-DD')
    d=dt.date.fromisoformat(day)
    if d.isoformat()!=day or d.year<1970 or d>dt.datetime.fromtimestamp(now,TZ).date():
        raise ValueError('Historie je dostupná pouze do dneška')
    a=int(site.midnight(d));b=int(site.midnight(d+dt.timedelta(days=1)))
    if start is None and end is None:return a,b,None,None
    if type(start) is not int or type(end) is not int or not a<=start<end<=b or (start-a)%60 or (end-a)%60:
        raise ValueError('Vyber celé minuty v jednom kalendářním dni')
    return a,b,start,end

def decode(blob):
    if not isinstance(blob,bytes) or len(blob)>MAX_PACKED:raise ValueError('Neplatný vzorek')
    z=zlib.decompressobj();raw=z.decompress(blob,MAX_RAW+1)
    if len(raw)>MAX_RAW or not z.eof or z.unused_data or z.unconsumed_tail:raise ValueError('Neplatná velikost vzorku')
    value=json.loads(raw)
    if not isinstance(value,dict):raise ValueError('Neplatný vzorek')
    return value,len(raw)

def reading(v,reported,scope,t,lo,hi):
    v=finite(v);reported=finite(reported)
    if v is None or not lo<=v<=hi or not site.fresh(t,reported,180):return None
    return dict(v=v,reported=reported,scope=scope if isinstance(scope,str) and scope else None)

def normalize(t,row):
    """Legacy values only if persisted actual quality proves a recent report.
    Never substitute legacy fields for an explicitly unknown modern meter.
    """
    p=row.get('profile_id');p=p if isinstance(p,str) and p else None
    values={};roles={};a=row.get('actual_energy')
    if isinstance(a,dict):
        roles={k:True for k,v in (a.get('roles') or {}).items() if k in POWER and v is True}
        if finite(a.get('ts')) is None or abs(a['ts']-t)>1:return dict(t=t,values={},roles=roles,legacy=False)
        for k in POWER:
            m=(a.get('meters') or {}).get(k) or {}
            if not isinstance(m,dict) or not m.get('configured'):continue
            w=finite(m.get('w'));v=None if w is None else w/1000
            values[k]=reading(v,m.get('reported'),m.get('scope'),t,-100 if k in ('battery','grid') else 0,100)
        for k in SCALARS:
            s=(a.get('states') or {}).get(k) or {}
            if not isinstance(s,dict) or not s.get('configured'):continue
            v=s.get('value')
            if k in RELAYS:v={'on':1.,'off':0.}.get(v) if isinstance(v,str) else None
            lo,hi=(-40,125) if k in ('water','water2') else (0,1) if k in RELAYS else (0,100)
            values[k]=reading(v,s.get('reported'),'scalar:'+p if p else None,t,lo,hi)
        price=finite(a.get('spot_kc_kwh'))
        if a.get('tariff') in ('NT','VT'):values['nt']=dict(v=int(a['tariff']=='NT'),reported=t,scope='recorded_tariff')
    else:
        ages=row.get('measured_ages') or {}
        if not isinstance(ages,dict):ages={}
        for k in POWER[:5]:
            age=finite(ages.get(k))
            v=reading(row.get(k),t-age if age is not None else None,'legacy:'+p if p else None,t,-100 if k in ('battery','grid') else 0,100)
            if v is not None:values[k]=v;roles[k]=True
        report=finite(row.get('soc_reported'));age=finite(row.get('soc_age'))
        values['soc']=reading(row.get('soc'),report if report is not None else t-age if age is not None else None,'legacy:'+p if p else None,t,0,100)
        # Earlier versions did not store age/scope of optional relays or TUV.
        # A legacy heater/summer prediction is NOT evidence of actual running.
        price=finite(row.get('price')) if site.fresh(t,finite(row.get('price_reported')),86400) else None
    if price is not None:values['spot']=dict(v=price,reported=t,scope='recorded_spot')
    return dict(t=t,values={k:v for k,v in values.items() if v is not None},roles=roles,legacy=not isinstance(a,dict))

def rows_in(db,a,b):
    # Index sample_time; no full history/export scan. Padding can corroborate
    # a boundary but never extends the requested interval.
    sql='SELECT ts,CASE WHEN length(data)<=? THEN data ELSE NULL END FROM samples WHERE ts>=? AND ts<=? ORDER BY ts,id LIMIT ?'
    rows=[];bad=0;total=0
    for i,(t,blob) in enumerate(db.execute(sql,(MAX_PACKED,a-site.MAX_GAP,b+site.MAX_GAP,MAX_ROWS+1))):
        if i>=MAX_ROWS:raise ValueError('Příliš mnoho vzorků pro jeden dotaz; vyber kratší úsek')
        try:
            row,size=decode(blob);total+=size
            if finite(row.get('ts')) is None or abs(row['ts']-t)>1:raise ValueError('Nesouhlasí čas vzorku')
            item=normalize(t,row)
        except (ValueError,TypeError,KeyError,AttributeError,OverflowError,RecursionError,zlib.error):
            # Invalid sample is an explicit continuity break, not a skipped bridge.
            bad+=1;item=dict(t=t,values={},roles={},legacy=False)
        if total>MAX_TOTAL:raise ValueError('Překročen bezpečný objem čtení historie')
        if rows and t==rows[-1]['t']:
            # Duplicate timestamps: keep the most recent committed row,
            # never integrate the same timestamp twice.
            rows[-1]=item
        else:rows.append(item)
    return rows,bad

def evidence(rows,key):
    """Return stored points plus non-overlapping intervals. Missing or changed
    mapping breaks continuity; repeated report cannot create energy."""
    points=[];segments=[];prev=None
    for row in rows:
        t=row['t'];x=row['values'].get(key)
        if x is None:prev=None;continue
        if key=='grid' and -.1<x['v']<0:x=dict(x,v=0.)
        points.append((t,x['v'],x['reported']))
        if prev is not None:
            a,y=prev;gap=t-a
            compatible=0<gap<=site.MAX_GAP and x['scope'] is not None and x['scope']==y['scope']
            if compatible:
                if key=='spot':
                    boundary=(int(a//900)+1)*900
                    if t>=boundary or x['v']==y['v']:
                        e=min(t,boundary)
                        if e>a:segments.append((a,e,y['v'],y['v']))
                elif key in RELAYS or key=='nt':
                    # Relay state only, not electrical or thermal power.
                    if x['v']==y['v'] and x['reported']>=y['reported']:segments.append((a,t,y['v'],y['v']))
                elif x['reported']==y['reported'] and x['v']==y['v']:
                    continue
                elif 0<x['reported']-y['reported']<=site.MAX_GAP:
                    segments.append((a,t,y['v'],x['v']))
        prev=(t,x)
    return points,segments

def portion(s,a,b):
    t,u,v,w=s;lo=max(t,a);hi=min(u,b)
    if hi<=lo:return None
    return lo,hi,v+(w-v)*(lo-t)/(u-t),v+(w-v)*(hi-t)/(u-t)

def metric(points,segments,a,b,power=False):
    selected=[(t,v,r) for t,v,r in points if a<=t<b]
    seconds=area=pos=neg=0.
    for s in segments:
        q=portion(s,a,b)
        if q is None:continue
        lo,hi,v,w=q;duration=hi-lo
        seconds+=duration;area+=(v+w)*duration/2
        if power:
            x,y=site.integrate_signed(v*1000,w*1000,duration);pos+=x;neg+=y
    first=selected[0] if selected else None;last=selected[-1] if selected else None
    result=dict(first=dict(at=first[0],value=first[1],reported=first[2]) if first else None,
                last=dict(at=last[0],value=last[1],reported=last[2]) if last else None,
                avg=round(area/seconds,5) if seconds else None,seconds=round(seconds,3),
                coverage=round(min(100.,100*seconds/(b-a)),3),count=len(selected))
    if power:
        result.update(positive_kwh=round(pos,6) if seconds else None,negative_kwh=round(neg,6) if seconds else None)
        for direction,energy,sign in (('positive',pos,1),('negative',neg,-1)):
            seen=any(sign*v>0 and a<=r<b for _,v,r in selected)
            result[direction]='yes' if seen or energy>1e-12 else 'no' if seconds>=b-a-1e-6 else 'unknown'
    if selected:result['min']=min(x[1] for x in selected);result['max']=max(x[1] for x in selected)
    else:result.update(min=None,max=None)
    return result

def summarize(ev,roles,a,b):
    m={k:metric(*ev[k],a,b,k in POWER) for k in FIELDS}
    def state(k,direction):
        q=m[k]
        return dict(state=q[direction],kwh=q[direction+'_kwh'],coverage=q['coverage'])
    acts={'battery_charge':state('battery','negative'),'grid_import':state('grid','positive'),'grid_export':state('grid','negative')}
    for k in ('car','heater','pump_power'):
        if roles.get(k):acts[k]=state(k,'positive')
    # A relay can corroborate its electrical command/state, but never proves
    # that water heated or a pump physically rotated. No invented kWh.
    for k,relay in (('heater','heater_switch'),('pump_power','pump_switch')):
        if k not in acts:continue
        q=m[relay];v=q['last'];acts[k]['relay']=dict(on_seen=q['max']==1,off_seen=q['min']==0,last=('on' if v['value']==1 else 'off') if v else None,reported=v['reported'] if v else None)
    if roles.get('pump_power'):acts['water2']=dict(state='unknown',kwh=None,coverage=None,reason='Samostatný ohřev/přenos B2 není měřen')
    return dict(start=a,end=b,metrics={k:v for k,v in m.items() if k in CORE or k=='spot' or roles.get(k) or k in ('water','heater_switch') and roles.get('heater') or k in ('water2','pump_switch') and roles.get('pump_power') or k=='carsoc' and roles.get('car')},activities=acts)

def chart(ev,a,b,columns=CORE):
    count=(b-a)//60
    # Minute bins are time-weighted averages of covered portions; otherwise
    # last actual observation in the minute, with coverage flag false.
    out=[[a+i*60]+[None]*len(columns)+[0] for i in range(count)]
    for j,k in enumerate(columns):
        points,segments=ev[k];area=[0.]*count;seconds=[0.]*count
        for t,v,r in points:
            i=int((t-a)//60)
            if 0<=i<count:out[i][j+1]=round(v,5)
        for s in segments:
            start=max(0,int((s[0]-a)//60));end=min(count,math.ceil((s[1]-a)/60))
            for i in range(start,end):
                q=portion(s,a+i*60,a+(i+1)*60)
                if q is None:continue
                lo,hi,v,w=q;seconds[i]+=hi-lo;area[i]+=(v+w)*(hi-lo)/2
        for i in range(count):
            if seconds[i]>0:out[i][j+1]=round(area[i]/seconds[i],5)
            if seconds[i]>=60-1e-6:out[i][-1]|=1<<j
    return out

def query(journal,day,start,end,now):
    day_a,day_b,a,b=limits(day,now,start,end)
    if journal.storage is None or journal.storage_fault or journal.restore_fault:
        raise OSError('Úložiště historie není dostupné')
    # Prevent file replacement during a pinned read; no monitoring lock,
    # no controller gate, no long wait behind backup/restore.
    if not journal.export_lock.acquire(blocking=False):raise OSError('Probíhá záloha nebo obnova, zkus načíst znovu')
    try:
        if (journal.folder/'restore_pending.json').exists():raise OSError('Probíhá obnova dat')
        with journal.storage.transaction() as db:
            archived=None
            if a is None and day_b<=now:
                from .dashboard_view import archived_plan
                from .monitoring import get
                try:archived=archived_plan(get(db,'plan_day:'+day,{}))
                except (ValueError,TypeError,AttributeError):pass
            rows,bad=rows_in(db,a if a is not None else day_a,b if b is not None else day_b)
    finally:journal.export_lock.release()
    # Do CPU aggregation outside DB transaction and backup/restore lock.
    roles={k:True for r in rows for k in r['roles']}
    ev={k:evidence(rows,k) for k in FIELDS}
    actual=[r['t'] for r in rows if day_a<=r['t']<day_b and r['values']]
    latest=max(actual,default=None)
    if a is None:
        a=day_a if latest is None else day_a+int((latest-day_a)//60)*60;b=a+60
        series=chart(ev,day_a,day_b)
        ev['nt']=evidence(rows,'nt')
        activity=chart(ev,day_a,day_b,('spot','nt','car'))
    else:series=None
    out=dict(version=1,date=day,day_start=day_a,day_end=day_b,latest=latest,roles=roles,
             corrupt_samples=bad,legacy_samples=sum(r['legacy'] for r in rows if day_a<=r['t']<day_b),
             summary=summarize(ev,roles,a,b),read_only=True)
    if archived:out['archived_plan']=archived
    if series is not None:out.update(series=series,activity=activity,fields=list(CORE),sample_count=sum(day_a<=r['t']<day_b for r in rows))
    return out
