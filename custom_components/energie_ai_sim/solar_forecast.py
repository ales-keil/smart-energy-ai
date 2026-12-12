"""Optional native Forecast.Solar time series, not a sensor or actuator.
Only validated forecast energy and source identity enter snapshots.
No address, coordinates, weather payload, API key or native config is copied.
"""
import asyncio
import datetime as dt
import math
from collections.abc import Mapping

KEY='__solar_forecast__'
MAX_AGE=7200
RETRY_SECONDS=60
MAX_KW=100.
SOURCE='Forecast.Solar'

def finite(v):
    return type(v) in (float,int) and math.isfinite(v)

def timestamp(value):
    if not isinstance(value,str):raise ValueError('Neplatný čas předpovědi')
    t=dt.datetime.fromisoformat(value)
    if t.utcoffset() is None:raise ValueError('Chybí časové pásmo předpovědi')
    ts=t.timestamp()
    if not math.isfinite(ts) or ts%1:raise ValueError('Neplatná hranice předpovědi')
    return int(ts)

def series(payload):
    """Native wh_period is energy Wh keyed by period START.
    Successive watts timestamps delimit periods; no extrapolation over gaps.
    Epoch keys distinguish the two DST folds.
    """
    if not isinstance(payload,Mapping):raise ValueError('Neplatná odpověď Forecast.Solar')
    watts=payload.get('watts');wh=payload.get('wh_period')
    if not isinstance(watts,Mapping) or not isinstance(wh,Mapping) or not 2<=len(watts)<=1000 or len(wh)>1000:
        raise ValueError('Chybí časová řada Forecast.Solar')
    points={timestamp(k):v for k,v in watts.items()}
    energy={timestamp(k):v for k,v in wh.items()}
    if len(points)!=len(watts) or len(energy)!=len(wh) or any(not finite(v) or not 0<=v<=MAX_KW*1000 for v in points.values()) or any(not finite(v) or v<0 for v in energy.values()):
        raise ValueError('Neplatná energie nebo duplicitní čas')
    keys=sorted(points);buckets={}
    # Real free forecasts include off-grid sunrise/sunset (e.g. 05:20).
    # At those edges accept a shorter interval only if an endpoint is zero.
    durations=[b-a for a,b in zip(keys,keys[1:])]
    nominal=900 if durations.count(900)>durations.count(3600) else 3600
    for a,b in zip(keys,keys[1:]):
        d=b-a
        if a not in energy or not (d==nominal or 0<d<nominal and (points[a]==0 or points[b]==0)):continue
        kw=energy[a]*3.6/d
        if not 0<=kw<=MAX_KW:raise ValueError('Neplatný průměrný výkon předpovědi')
        cursor=a
        while cursor<b:
            q=int(cursor//900)*900;end=min(b,q+900)
            row=buckets.setdefault(str(q),[0.,0])
            row[0]+=kw*(end-cursor);row[1]+=end-cursor;cursor=end
    # Incompletely covered quarters fall back; never invent their missing seconds.
    out={q:round(v[0]/900,6) for q,v in buckets.items() if v[1]==900}
    if not out:raise ValueError('Žádný úplný interval předpovědi')
    return out

def make_row(payload,issued,source_id):
    return dict(state='ok',reported=issued,attributes=dict(source=SOURCE,source_id=source_id,unit_of_measurement='kW',slots=series(payload)))

def valid_row(s,now):
    row=s.get(KEY,{})
    if not isinstance(row,dict):return None
    a=row.get('attributes',{});issued=row.get('reported')
    if not isinstance(a,dict) or row.get('state')!='ok' or not finite(issued) or not 0<=now-issued<=MAX_AGE or a.get('source')!=SOURCE or a.get('unit_of_measurement')!='kW' or not isinstance(a.get('slots'),dict) or not isinstance(a.get('source_id'),str):return None
    return row

def raw_kw(s,stamp,now):
    row=valid_row(s,now)
    if row is None:return None
    a=row['attributes'];v=a['slots'].get(str(int(stamp//900)*900))
    if not finite(v) or not 0<=v<=MAX_KW:return None
    return dict(kw=v,issued=row['reported'],source_id=a['source_id'])

def signature(s,t,horizon=None):
    row=valid_row(s,t)
    if row is None:return {}
    return {k:v for k,v in row['attributes']['slots'].items()
            if isinstance(k,str) and k.isdigit() and int(t//900)*900<=int(k) and (horizon is None or int(k)<horizon) and finite(v) and 0<=v<=MAX_KW}

def status(s,now):
    row=s.get(KEY)
    if not isinstance(row,dict):return 'Historie – externí předpověď není nastavena'
    if valid_row(s,now):return 'Forecast.Solar – platná časová řada'
    if row.get('state')=='ok':return 'Historie – externí předpověď je stará nebo neplatná'
    a=row.get('attributes')
    return 'Historie – '+str(a.get('reason','externí předpověď nedostupná') if isinstance(a,dict) else 'externí předpověď nedostupná')

def calibrated(m,v):
    c=m.get('solar_calibration',{}).get(v['source_id'],{})
    n=c.get('n',0);expected=c.get('expected',0);actual=c.get('actual',0)
    factor=max(.2,min(1.,actual/expected)) if n>=5 and finite(expected) and expected>0 and finite(actual) else .8
    return dict(pv_kw=round(v['kw']*factor,3),pv_source=SOURCE,external_raw_kw=v['kw'],external_issued=v['issued'],external_source_id=v['source_id'],external_factor=round(factor,4),external_samples=n,confidence='kalibrovaná předpověď (konzervativní)' if n>=5 else 'konzervativní předpověď – bez dostatku kalibrace')

def observe(m,source,predicted,actual):
    if not isinstance(source,str) or not finite(predicted) or not finite(actual) or predicted<.2 or not 0<=actual<=MAX_KW:return
    c=m.setdefault('solar_calibration',{}).setdefault(source,dict(n=0,expected=0.,actual=0.))
    if c['n']>=96:
        c['n']=48;c['expected']*=.5;c['actual']*=.5
    c['n']+=1;c['expected']+=predicted;c['actual']+=min(actual,predicted*2)

class NativeSolar:
    """Observe successful native refreshes. Retry reading the SAME estimate
    after a transient local service failure without changing its original age.
    The local service does not make an additional Forecast.Solar HTTP request."""
    def __init__(self):
        self.entry_id=None;self.coordinator=None;self.revision=None
        self.seen=None;self.issued=None;self.retry_at=0;self.row=None
    def unavailable(self,reason):
        self.row=dict(state='unavailable',reported=self.issued,attributes=dict(source=SOURCE,reason=reason))
    def reset(self):
        self.coordinator=None;self.revision=None;self.seen=None;self.issued=None;self.retry_at=0;self.row=None
    async def refresh(self,hass,entry_id,t):
        if entry_id!=self.entry_id:
            self.reset();self.entry_id=entry_id
        if not entry_id:return
        entry=hass.config_entries.async_get_entry(entry_id)
        co=getattr(entry,'runtime_data',None) if entry is not None and entry.domain=='forecast_solar' and getattr(entry.state,'value',None)=='loaded' else None
        if co is None:
            self.reset();self.unavailable('nativní Forecast.Solar nedostupný – zkontroluj Zařízení a služby');return
        revision=getattr(entry,'modified_at',None)
        data=getattr(co,'data',None)
        if self.coordinator is not co or self.revision!=revision:
            self.reset();self.coordinator=co;self.revision=revision;self.seen=data
            self.unavailable('čekám na první doloženou aktualizaci Forecast.Solar');return
        if data is None or getattr(co,'last_update_success',False) is not True:
            self.unavailable('aktualizace Forecast.Solar selhala');return
        if self.seen is not data:
            # This is the first observation of a changed successful native
            # estimate, not the later time the service eventually responds.
            self.seen=data;self.issued=t;self.retry_at=0;self.row=None
        if self.issued is None:
            self.unavailable('čekám na první doloženou aktualizaci Forecast.Solar');return
        if not 0<=t-self.issued<=MAX_AGE:
            self.unavailable('externí předpověď je stará; čekám na novou aktualizaci');return
        if self.row and self.row.get('state')=='ok':return
        if t<self.retry_at:return
        self.retry_at=t+RETRY_SECONDS
        if not hass.services.has_service('forecast_solar','get_forecast'):
            self.unavailable('nativní služba Forecast.Solar není dostupná');return
        try:
            result=await asyncio.wait_for(hass.services.async_call('forecast_solar','get_forecast',{'config_entry':entry_id,'resolution':'raw'},blocking=True,return_response=True),timeout=10)
            current=hass.config_entries.async_get_entry(entry_id)
            if (current is not entry or getattr(entry,'runtime_data',None) is not co
                or getattr(entry,'modified_at',None)!=revision or co.data is not data
                or not co.last_update_success):raise ValueError('Předpověď se změnila')
            source_id=entry_id+(':'+revision.isoformat() if isinstance(revision,dt.datetime) else '')
            self.row=make_row(result,self.issued,source_id)
        except asyncio.CancelledError:raise
        except Exception:
            self.unavailable('časová řada Forecast.Solar nedostupná nebo neplatná; místní čtení se zopakuje')
