"""Pure source validation and civil-time NT schedule (no device I/O)."""
from datetime import datetime, timedelta, time, timezone
from zoneinfo import ZoneInfo
import re, math

TIME = re.compile(r'^(?:[01]\d|2[0-3]):[0-5]\d$')
PRICE_UNITS={'Kč/MWh','CZK/MWh','Kč/kWh','CZK/kWh'}

def parse_intervals(text):
    if not isinstance(text,str): raise ValueError('Použij HH:MM-HH:MM')
    result=[]
    for item in text.split(','):
        item=item.strip()
        if not item: continue
        parts=[p.strip() for p in item.replace('–','-').split('-')]
        if len(parts)!=2 or not all(TIME.fullmatch(p) or (i==1 and p=='24:00') for i,p in enumerate(parts)) or parts[0]==parts[1]:
            raise ValueError('Neplatný interval: '+item)
        a,b=[int(x[:2])*60+int(x[3:]) for x in parts]
        if a==b: raise ValueError('Prázdný interval')
        result.append((a,b))
    if len(result)>24: raise ValueError('Nejvýše 24 intervalů za den')
    return result

def weekly_schedule(workdays,weekend):
    groups=[parse_intervals(workdays),parse_intervals(weekend)]
    week=[groups[0] if d<5 else groups[1] for d in range(7)]
    spans=[]
    for d,items in enumerate(week):
        for a,b in items:
            x=d*1440+a;y=d*1440+b+(1440 if b<a else 0)
            spans.append((x,y))
    # Include previous/next week to catch Sunday-to-Monday collisions.
    expanded=sorted((a+shift,b+shift) for a,b in spans for shift in (-10080,0,10080))
    if any(b[0]<a[1] for a,b in zip(expanded,expanded[1:])): raise ValueError('Intervaly NT se překrývají')
    return week

def manual_schedule(workdays,weekend,now,zone='Europe/Prague'):
    """Map real instants to local wall-clock minute; DST repeats both folds, skips absent minutes."""
    week=weekly_schedule(workdays,weekend);tz=ZoneInfo(zone)
    day=datetime.fromtimestamp(now,tz).date()
    begin=datetime.combine(day,time(),tz).timestamp();end=datetime.combine(day+timedelta(days=7),time(),tz).timestamp()
    spans=[]
    for d,items in enumerate(week):
        for a,b in items:
            spans.append((d*1440+a,d*1440+b+(1440 if b<a else 0)))
    spans += [(a-10080,b-10080) for a,b in spans]
    result=[];prev=None;start=begin
    for instant in range(int(begin),int(end),60):
        local=datetime.fromtimestamp(instant,tz); minute=local.weekday()*1440+local.hour*60+local.minute
        tariff='NT' if any(a<=minute<b for a,b in spans) else 'VT'
        if prev is not None and tariff!=prev:
            result.append((start,instant,prev));start=instant
        prev=tariff
    result.append((start,end,prev))
    return [{'start':datetime.fromtimestamp(a,tz).isoformat(),'end':datetime.fromtimestamp(b,tz).isoformat(),'tariff':v} for a,b,v in result]

def compatible(key,entity_id,attrs,state=None):
    """Filter by semantic role, unit and domain; never suggest measured current as a limit."""
    domain=entity_id.partition('.')[0];unit=attrs.get('unit_of_measurement');dc=attrs.get('device_class');name=(entity_id+' '+str(attrs.get('friendly_name',''))).lower()
    if key in ('heater_switch','pump_switch'):return domain=='switch'
    if key=='caractive':return domain=='binary_sensor'
    if key=='carpower':return domain=='sensor' and unit in ('W','kW')
    if key=='carrange':return domain=='sensor' and unit in ('km','mi')
    if key=='carend':return domain=='sensor' and unit in (None,'','min','s','h')
    if key in ('carprogram','carstatus','plug','wallstatus'):return domain=='sensor' and not unit
    if key=='pump_power':return domain=='sensor' and unit in ('W','kW')
    if key in ('nt','stop'):return domain in ('binary_sensor','input_boolean')
    if key in ('price','tomorrow'):
        if domain!='sensor' or unit not in PRICE_UNITS and not (key=='tomorrow' and unit is None):return False
        for k,v in attrs.items():
            try:
                ts=datetime.fromisoformat(k);p=v[1] if isinstance(v,(list,tuple)) and len(v)>1 else v
                if ts.tzinfo and ts.timestamp()%900==0 and math.isfinite(float(p)):return True
            except (TypeError,ValueError,IndexError):pass
        return False
    if key=='schedule':return domain=='sensor' and isinstance(attrs.get('schedule'),list) and bool(attrs['schedule']) and all(isinstance(x,dict) and {'start','end','tariff'}<=x.keys() for x in attrs['schedule'])
    if key=='expiry':return domain in ('sensor','input_datetime') and (dc=='timestamp' or any(x in name for x in ('valid_until','platnost','expiry','expiration')) or domain=='input_datetime')
    if key=='duration':return domain=='sensor' and (dc=='duration' or unit in ('s','min','h') or 'duration' in name)
    if key in ('amps','maxamps'):
        return domain in ('sensor','number','input_number') and unit=='A' and any(x in name for x in ('limit','max','allowed','povolen','bms_charging','bms charging')) and 'discharg' not in name
    if key=='volts':return domain=='sensor' and unit=='V' and any(x in name for x in ('battery','bms','bateri'))
    if key in ('soc','carsoc','cartarget'):return domain in (('sensor','number','input_number') if key=='cartarget' else ('sensor',)) and unit=='%' and (key=='cartarget' or dc=='battery' or any(x in name for x in ('soc','state_of_charge','battery','nabit')))
    if key in ('grid_l1','grid_l2','grid_l3'):
        return (domain=='sensor' and unit in ('W','kW') and key[-2:] in name
                and any(x in name for x in ('external','grid','meter','síť')))
    if key in ('battery','grid','pv','house','car','heater'):
        hints={'battery':('battery','bateri'),'grid':('grid','external','síť','sit','meter'),'pv':('pv','solar','fve'),'house':('load','ups','house','home','dům','dum','consum'),'car':('wallbox','zappi','charg','evse','auto'),'heater':('heater','boiler','bojler','water')}
        return domain=='sensor' and unit in ('W','kW') and any(x in name for x in hints[key])
    if key.startswith('cell') or key in ('temp','water','water2'):return domain=='sensor' and unit in ('°C','C')
    return domain=='sensor'

def candidates(key,states,preferred=None):
    found=[s.entity_id for s in states if compatible(key,s.entity_id,s.attributes,s.state)]
    return sorted(found,key=lambda e:(e!=preferred,e))


def source_domains(key):
    """Match the selector domain to the same contract used for validation."""
    if key=='caractive':return ['binary_sensor']
    if key in ('heater_switch','pump_switch'):return ['switch']
    if key in ('nt','stop'):return ['binary_sensor','input_boolean']
    if key in ('amps','maxamps','cartarget'):return ['sensor','number','input_number']
    if key=='expiry':return ['sensor','input_datetime']
    return ['sensor']


def selectable(key,entity_id,attrs,state=None):
    """Manual choices may have generic names; automatic suggestions stay conservative.
    BMS current limits, prices and HDO retain their stricter semantic contracts.
    """
    if entity_id.partition('.')[0] not in source_domains(key):return False
    if key in ('soc','carsoc','volts'):
        unit=attrs.get('unit_of_measurement')
        if unit!=('V' if key=='volts' else '%'):return False
        dc=attrs.get('device_class')
        if dc not in (None,'voltage' if key=='volts' else 'battery'):return False
        name=(entity_id+' '+str(attrs.get('friendly_name',''))).lower()
        if key=='volts' and any(x in name for x in ('grid','phase','mains','ac_voltage')):return False
        if key!='volts' and any(x in name for x in ('humidity','moisture','target','cilove','cílové')):return False
        if state not in (None,'unknown','unavailable'):
            try:value=float(state)
            except (TypeError,ValueError):return False
            if not math.isfinite(value) or not ((30<=value<=70) if key=='volts' else (0<=value<=100)):return False
        return True
    if key in ('battery','grid','grid_l1','grid_l2','grid_l3','pv','house','car','heater'):
        return attrs.get('unit_of_measurement') in ('W','kW') and attrs.get('device_class') in (None,'power')
    return compatible(key,entity_id,attrs,state)


def selection_candidates(key,states,preferred=None):
    found=[s.entity_id for s in states if selectable(key,s.entity_id,s.attributes,s.state)]
    return sorted(found,key=lambda e:(e!=preferred,e))


def merge_selected(previous,submitted,keys,clearable=()):
    """Omission preserves an existing mapping; removal is an explicit action."""
    result=dict(previous)
    for key in keys:
        if key in clearable and submitted.get('clear_'+key) is True:
            result.pop(key,None)
        elif submitted.get(key):
            result[key]=submitted[key]
    return result


def selection_valid(key,selected,previous,get_state):
    if not selected:return True
    st=get_state(selected)
    if st is None or st.state in ('unknown','unavailable'):
        return selected==previous
    return selectable(key,selected,st.attributes,st.state)


def duplicate_measurements(entities):
    """Independent measurements must not be aliases of the very same source."""
    roles=('soc','carsoc','battery','grid','grid_l1','grid_l2','grid_l3','pv','house','car','heater','pump_power','water','water2','heater_switch','pump_switch')
    values=[entities[k] for k in roles if entities.get(k)]
    return len(values)!=len(set(values))


def hdo_form_values(options):
    """Two visible From/To pairs per group, additional intervals in one field.
    Stored text remains backwards-compatible; 24:00 is a legal end only.
    """
    result={}
    for group in ('workdays','weekend'):
        text=options.get('hdo_'+group,'') or ''
        try:items=[x.strip() for x in text.split(',') if x.strip()];parse_intervals(text)
        except (ValueError,AttributeError):items=[]
        for idx in range(2):
            parts=items[idx].replace('–','-').split('-') if idx<len(items) else ['','']
            result[f'{group}_{idx+1}_from']=parts[0].strip()
            result[f'{group}_{idx+1}_to']=parts[1].strip()
        result[group+'_extra']=','.join(items[2:])
    return result


def hdo_from_form(data):
    result={}
    for group in ('workdays','weekend'):
        spans=[]
        for idx in (1,2):
            a=data.get(f'{group}_{idx}_from','').strip();b=data.get(f'{group}_{idx}_to','').strip()
            if bool(a)!=bool(b):raise ValueError('Vyplň začátek i konec NT')
            if a:spans.append(a+'-'+b)
        extra=data.get(group+'_extra','').strip()
        if extra:spans.append(extra)
        result['hdo_'+group]=','.join(spans)
    weekly_schedule(result['hdo_workdays'],result['hdo_weekend'])
    return result


def register_candidates(key,states):
    """Domain and physical unit screening, not proof of correct actuator semantics."""
    domain=key.split('.')[0]
    from .live import POWERS,SOCS,LOW,EXPORT,GRID_AMPS,MAX_AMPS
    unit='A' if key in (GRID_AMPS,MAX_AMPS) else 'W' if key in POWERS+[EXPORT] else '%' if key in SOCS+[LOW] else None
    result=[]
    for s in states:
        if s.entity_id.split('.')[0]!=domain:continue
        if unit and s.attributes.get('unit_of_measurement')!=unit:continue
        if key.startswith('select.'):
            # Compare the advertised enum for Zappi; Deye program values are checked at LIVE.
            from .live import ZAPPI
            if key==ZAPPI and not {'Stopped','Fast'}<=set(s.attributes.get('options') or []):continue
        result.append(s.entity_id)
    return sorted(result,key=lambda x:(x!=key,x))
