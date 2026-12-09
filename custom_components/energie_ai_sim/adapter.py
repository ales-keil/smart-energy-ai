"""Normalize HA measurements on a private copy. No actuator interface."""
import datetime as dt
from .compare import *
from .fields import MAPPED,PARAMS,FIELDS
from .profile import KEYS
from .setup_sources import manual_schedule

def mapping(opts):
    selected=opts.get('entities',{})
    result={}
    if opts.get('paired',True):
        for k in KEYS:
            if k in MAPPED.values() or k.startswith(('update.','time.')):continue
            if not opts.get('wallbox') and ('zappi' in k or 'auto_rizeni' in k or 'nabijeni_auta' in k):continue
            if not opts.get('modules') and ('_battery_' in k and any('_'+str(i)+'_' in k for i in range(1,11))):continue
            if k in (n.HDO_START,n.HDO_END) and (opts.get('hdo_source')=='manual' or selected.get('schedule')!=n.HDO_SCHEDULE):continue
            result[k]=k
    disabled={key for group in ('legacy','wallbox','vehicle','modules','summer')
              if not opts.get('paired' if group=='legacy' else group, True)
              for key, *_ in FIELDS.get(group,())}
    result.update({MAPPED[k]:v for k,v in selected.items() if k in MAPPED and k not in disabled
                   and not (opts.get('hdo_source')=='manual' and k in ('schedule','duration','expiry'))})
    return result

def prepare(s,t,o):
    notes=[]
    # Explicitly disabled wallbox: use aggregate UPS load, not a fictional zero-power EV.
    if not o.get('wallbox',False):s['__house_aggregate__']={'state':'on'}
    def inject(k,v,unit=None):
        s[k]=dict(state=str(v),reported=t,attributes={'unit_of_measurement':unit} if unit else {})
    def attrs(k):return s.setdefault(k,{'state':'unknown','reported':0}).setdefault('attributes',{})
    if not o.get('paired',True):
        for key,(default,*_) in PARAMS.items():inject('input_number.nt_baterie_'+key,o.get(key,default))
        inject(policy.ECON,policy.OPT)
        inject('input_select.nt_baterie_vykon_rezim','Aktuální BMS')
        inject('input_boolean.nt_baterie_bms_plan','on')
        inject(STOP,'off')
        notes.append('Samostatný profil bez řízení 2.x. Použity místní parametry.')
    missing_limit=False
    for key,attr,unit in [('amps','BMS Charging Current','A'),('volts','BMS Voltage','V'),('maxamps','BMS Max Charging Current','A')]:
        e=MAPPED[key]
        if key not in o.get('entities',{}):continue
        v=measured(s,e,t)
        if v is None or v<0 or attrs(e).get('unit_of_measurement')!=unit:
            attrs(n.SOC).pop(attr,None)
            missing_limit=True
            notes.append('Neplatný vstup '+attr+' ('+unit+')')
        else:
            original=n.number(attrs(n.SOC).get(attr))
            attrs(n.SOC)[attr]=min(original,v) if unit=='A' and original is not None else v
    if missing_limit:attrs(n.SOC).pop('BMS Charging Current',None)
    for key,name in [('grid','invert_grid'),('battery','invert_battery')]:
        e=POWER[key]
        if o.get(name) and n.number(state(s,e)) is not None:s[e]['state']=str(-float(state(s,e)))
    for k in [PRICE,MAPPED['tomorrow']]:
        if k not in s:continue
        a=attrs(k);unit=a.get('unit_of_measurement')
        if unit not in ('Kč/MWh','CZK/MWh','Kč/kWh','CZK/kWh',None):continue
        scale=1000 if unit in ('Kč/kWh','CZK/kWh') else 1
        if unit is not None:a['unit_of_measurement']='Kč/MWh'
        for key,x in list(a.items()):
            if n.timestamp(key) is None:continue
            v=n.number(x[1] if isinstance(x,list) and len(x)>1 else x)
            if v is not None:a[key]=[0,v*scale] if k!=PRICE else v*scale
        if scale==1000 and n.number(state(s,k)) is not None:s[k]['state']=str(float(state(s,k))*scale)
    if o.get('hdo_source')=='manual':
        s['__hdo_inferred__']={'state':'on'}
        schedule=manual_schedule(o.get('hdo_workdays',''),o.get('hdo_weekend',''),t,o.get('hdo_timezone','Europe/Prague'))
        inject(n.HDO_SCHEDULE,'manual')
        attrs(n.HDO_SCHEDULE).update(schedule=schedule,source='manual')
        notes.append('HDO: ruční rozvrh, nikoli fyzické potvrzení tarifu.')
    raw=s.get(n.HDO_SCHEDULE,{}).get('attributes',{}).get('schedule') or []
    intervals=[(n.timestamp(x.get('start')),n.timestamp(x.get('end')),x.get('tariff')) for x in raw if isinstance(x,dict)] if isinstance(raw,list) else []
    live=next(((end,tariff) for start,end,tariff in intervals if start and end and start<=t<end),None)
    selected=o.get('entities',{})
    if ('expiry' not in selected or o.get('hdo_source')=='manual') and intervals:
        end=max((b or 0) for _,b,_ in intervals)
        s['__hdo_inferred__']={'state':'on'}
        inject(n.HDO_VALID,dt.datetime.fromtimestamp(end,n.TZ).isoformat())
        notes.append('Platnost HDO odvozena z rozvrhu.')
    if live:
        end,tariff=live
        if 'nt' not in selected:
            s['__hdo_inferred__']={'state':'on'}
            inject(n.NT,'on' if tariff=='NT' else 'off')
            notes.append('Aktuální tarif odvozen z rozvrhu.')
        if 'duration' not in selected or o.get('hdo_source')=='manual':
            s['__hdo_inferred__']={'state':'on'}
            inject(n.DUR,max(0,end-t) if tariff=='NT' else 0,'s')
    for key,e in MAPPED.items():
        if (key.startswith('cell') or key in ('temp','water','water2')) and e in s and attrs(e).get('unit_of_measurement') not in ('°C','C'):
            if key not in ('water','water2') and attrs(e).get('unit_of_measurement') is None and o.get('entities',{}).get(key)==e:
                if 'Původní profil Deye bez jednotky teploty, předpokládám °C.' not in notes:notes.append('Původní profil Deye bez jednotky teploty, předpokládám °C.')
                continue
            s.pop(e)
            notes.append('Vynechána teplota bez jednotky °C: '+key)
    return notes

def summer(s,t,o,r):
    if not o.get('summer'):return {'summer':'Vypnuto'}
    water=measured(s,MAPPED['water'],t)
    heating=measured(s,MAPPED['heater'],t)
    unit=s.get(MAPPED['heater'],{}).get('attributes',{}).get('unit_of_measurement')
    kw=heating/(1000 if unit=='W' else 1) if unit in ('W','kW') and heating is not None else None
    grid,battery,pv,soc=(r[k] for k in ('grid','battery','pv','soc'))
    available=None if None in (grid,battery,pv) else max(0,min(pv,-grid-max(0,battery))-o['margin_kw'])
    if r['status']!='SIMULACE':reason='Pozastaveno'
    elif available is None or soc is None:reason='Chybí aktuální síť, výkon baterie, FVE nebo SOC'
    elif r['sim']=='Prodej' or r['legacy']=='Prodej' or state(s,'input_boolean.fve_prodej_zapnuto')=='on':reason='Přednost má prodej'
    elif water is None or not 0<=water<=100:reason='Pouze přebytek, chybí platná teplota vody'
    elif water>=o['water_target']:reason='Voda dosáhla cíle'
    elif kw is not None and kw>0.05:reason='Ohřev již odebírá výkon'
    elif soc<o['summer_soc']:reason='Přednost má baterie'
    elif battery>0.1:reason='Baterie se vybíjí'
    elif available<o['heater_kw']:reason='Nedostatečný přebytek'
    else:reason='Možný ohřev z přebytku' + (' (příkon neměřen)' if kw is None else '')
    return dict(summer=reason,water=water,heater_kw=kw,surplus_kw=available)
