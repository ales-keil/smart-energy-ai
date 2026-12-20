"""Read-only bounded Recorder bootstrap, using mapped physical entities and recorded units.
Never writes to Recorder or guesses car consumption. Planning can start without historical data.
"""
import bisect, json, math, sqlite3, time
from contextlib import closing
from .engine.energy_forecast import record,source_change


def update_history(base, model, now, options):
    path=base/'home-assistant_v2.db'
    entities=options.get('entities',{})
    from .adapter import MAPPED
    mapped={k:entities.get(k) for k in ('pv','house')}
    # Find the configured wallbox key using the same canonical mapping as the adapter.
    car_key=next((k for k,v in MAPPED.items() if v=='sensor.myenergi_wallbox1_power_charging'),None)
    mapped['car']=entities.get(car_key) if options.get('wallbox') else None
    mapped['aggregate_house']=not options.get('wallbox',False)
    source_change(model,mapped)
    if 0<=now-model.get('mapped_history_checked',0)<86400:return
    model['mapped_history_checked']=now
    if not path.is_file() or not (mapped['pv'] or mapped['house']):
        model['history_status']='Recorder SQLite nebo mapování nenalezeno; živé učení';return
    try:
        with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True,timeout=1)) as db:
            deadline=time.monotonic()+3
            db.set_progress_handler(lambda:int(time.monotonic()>deadline),1000)
            since=max(now-14*86400,model.get('mapped_history_cursor',0)-1800)
            sql='''SELECT s.last_updated_ts,s.state,a.shared_attrs FROM states s JOIN states_meta m ON m.metadata_id=s.metadata_id LEFT JOIN state_attributes a ON a.attributes_id=s.attributes_id WHERE m.entity_id=? AND s.last_updated_ts>=? AND s.last_updated_ts<=? ORDER BY s.last_updated_ts LIMIT 150001'''
            def read(entity):
                if not entity:return []
                rows=db.execute(sql,(entity,since,now)).fetchall()
                if len(rows)>150000:raise ValueError('Recorder limit vzorků')
                out=[]
                for stamp,value,attrs in rows:
                    try:
                        unit=json.loads(attrs or '{}').get('unit_of_measurement')
                        v=float(value)*(1000 if unit=='kW' else 1)
                        if unit not in ('W','kW') or not math.isfinite(v) or not 0<=v<=100000:v=None
                    except (ValueError,TypeError,AttributeError):v=None
                    out.append((stamp,v))
                return out
            car=read(mapped['car']);ct=[x[0] for x in car]
            count=0
            for kind in ('pv','house'):
                rows=read(mapped[kind]);buckets={}
                for (a,value),(b,_) in zip(rows,rows[1:]):
                    if value is None or not 0<b-a<=180:continue
                    cursor=a
                    while cursor<b:
                        slot=int(cursor//1800);end=min(b,(slot+1)*1800);demand=value
                        if kind=='house' and not mapped['aggregate_house']:
                            i=bisect.bisect_right(ct,cursor)-1
                            next_report=ct[i+1] if i+1<len(ct) else b
                            end=min(end,next_report)
                            if i<0 or cursor>=ct[i]+180 or car[i][1] is None or car[i][1]>value:
                                cursor=end;continue
                            end=min(end,ct[i]+180);demand=value-car[i][1]
                        row=buckets.setdefault(slot,[0.,0.]);row[0]+=demand*(end-cursor);row[1]+=end-cursor;cursor=end
                for slot,(total,seconds) in sorted(buckets.items()):
                    if seconds>=600 and (slot+1)*1800<=now:
                        record(model,kind,slot*1800,total/seconds/1000,seconds,'recorder');count+=1
            model['mapped_history_cursor']=now
            model['history_status']=f'Recorder: {count} namapovaných půlhodinových úseků (W/kW), dům: '+('celkové UPS' if mapped['aggregate_house'] else 'bez měřeného auta')
    except (sqlite3.Error,OSError,ValueError,TypeError) as exc:
        model['history_status']='Recorder nedostupný; živé učení ('+type(exc).__name__+')'
