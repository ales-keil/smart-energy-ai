"""Read-only configured source inventory; no service calls or LIVE authorization."""
from collections.abc import Mapping
from math import isfinite
from .fields import FIELDS
from .config_check import missing_settings
from .setup_sources import selectable
from .const import CONTROL_MAX_AGE, PRICE_MAX_AGE, TOMORROW_PRICE_MAX_AGE

GROUP_LABELS={'core':'Základní zdroje','bms':'BMS a teploty','meters':'Výkony','tariffs':'Tarif a ceny','legacy':'Původní řadič 2.x','modules':'Bateriové moduly','wallbox':'Wallbox','vehicle':'Vozidlo','summer':'Letní režim'}

def _sample(get_state,entity,now):
    st=get_state(entity) if entity else None
    if st is None:return None,None,None,{}
    attrs=dict(st.attributes)
    stamp=getattr(st,'last_reported',getattr(st,'last_updated',None))
    age=now-stamp.timestamp() if stamp is not None else None
    return str(st.state),attrs.get('unit_of_measurement'),age if age is not None and isfinite(age) else None,attrs

def _finite(value):
    try:return isfinite(float(value))
    except (ValueError,TypeError,OverflowError):return False

def mapping_status(opts,get_state,now,has_service=None):
    from .live import CONTROLS,ALARMS,ZAPPI,control_ok,fresh,POWERS,SOCS,LOW,EXPORT
    from .device_profile import aliases
    from .runtime_audit import source_checks
    selected=opts.get('entities',{})
    if not isinstance(selected,Mapping):selected={}
    missing=set(missing_settings(opts,get_state))
    manual=opts.get('hdo_source')=='manual'
    soc_id=selected.get('soc')
    _,_,soc_age,soc_attrs=_sample(get_state,soc_id,now)
    groups=[]
    for group,fields in FIELDS.items():
        enabled=opts.get('paired',True) if group=='legacy' else opts.get(group,False) if group in ('modules','wallbox','vehicle','summer') else True
        rows=[]
        for key,_,label,help_text in fields:
            entity=selected.get(key)
            required=key in ('soc','price') or key=='schedule' and not manual or key=='stop' and opts.get('paired',True) or key in missing
            value,unit,age,attrs=_sample(get_state,entity,now)
            max_age=PRICE_MAX_AGE if key=='price' else TOMORROW_PRICE_MAX_AGE if key=='tomorrow' else 180 if key in ('nt','duration') else CONTROL_MAX_AGE if key in ('soc','battery','grid','house','pv','car','amps','volts','maxamps','carsoc','temp') or key.startswith('cell') else None
            if not enabled:status,detail='NEPOUŽITO','Volitelná skupina je vypnutá.'
            elif manual and key in ('schedule','expiry','duration'):
                status,detail=('ERROR' if missing & {'hdo_workdays','hdo_weekend'} else 'ODVOZENO'),'Ruční rozvrh nepotvrzuje LIVE tarif.'
                entity=value=unit=age=None
            elif not entity and key in ('amps','volts','maxamps'):
                attr={'amps':'BMS Charging Current','volts':'BMS Voltage','maxamps':'BMS Max Charging Current'}[key]
                if attr in soc_attrs:
                    entity=soc_id;value=soc_attrs[attr];unit='V' if key=='volts' else 'A';age=soc_age
                    valid=_finite(value) and (30<=float(value)<=70 if key=='volts' else float(value)>=0)
                    status='ODVOZENO' if valid and age is not None and 0<=age<=CONTROL_MAX_AGE else 'WARNING'
                    detail='Atribut SOC: '+attr
                else:status,detail=('ERROR' if required else 'NEPŘIŘAZENO'),'Atribut BMS není k dispozici.'
            elif not entity:status,detail=('ERROR' if required else 'NEPŘIŘAZENO'),'Doplň konfiguraci; volitelné zdroje mohou být nutné pro konkrétní funkce.'
            elif value in (None,'unknown','unavailable'):status,detail='ČEKÁ','Entita je nedostupná.'
            else:
                valid=selectable(key,entity,attrs,value)
                if key in ('battery','grid','pv','house','car','heater','temp','amps','volts','maxamps') or key.startswith('cell'):valid=valid and _finite(value)
                if not valid:status,detail='WARNING','Nesouhlasí typ, jednotka nebo hodnota.'
                elif max_age is not None and (age is None or not 0<=age<=max_age):status,detail='WARNING','Stará nebo časově neplatná hodnota.'
                else:status,detail='OK','Přiřazení a aktuální čtení v pořádku.'
            rows.append(dict(key=key,label=label,help=help_text,entity=entity,value=value,unit=unit,age=round(age,1) if age is not None else None,status=status,required=bool(enabled and required),detail=detail))
        groups.append(dict(key=group,label=GROUP_LABELS[group],rows=rows))
    if manual:
        groups.append(dict(key='manual_hdo',label='Ruční HDO',rows=[dict(key=k,label=label,value=opts.get(k),status='ERROR' if k in missing else 'ODVOZENO',required=True,detail='Týdenní rozvrh, nikoli fyzické potvrzení.',help='Časové intervaly platí pro místní čas HA.') for k,label in [('hdo_workdays','Pracovní dny'),('hdo_weekend','Víkend')]]))
    rows=[]
    try:
        registers=aliases(opts)
        raw={}
        for key,entity in registers.items():
            value,unit,age,attrs=_sample(get_state,entity,now)
            raw[key]={'state':value,'attributes':attrs,'reported':now-age if age is not None else None}
            if key==ZAPPI and not opts.get('wallbox'):status,detail='NEPOUŽITO','Wallbox je vypnutý.'
            elif value in (None,'unknown','unavailable'):status,detail='ČEKÁ','Registr není dostupný.'
            else:
                valid=control_ok(raw,key,value,now) if key in CONTROLS else fresh(raw,key,now,180 if key==ZAPPI else 300) and (value in ('Stopped','Fast') if key==ZAPPI else value=='off' if key in ALARMS else value in ('on','off'))
                if entity!=key and key in POWERS+[EXPORT]:valid=valid and unit=='W'
                if entity!=key and key in SOCS+[LOW]:valid=valid and unit=='%'
                status,detail=('OK','Pouze potvrzené čtení.') if valid else ('WARNING','Ověř stav, jednotku, rozsah nebo stáří registru.')
            rows.append(dict(key=key,label=key,entity=entity,value=value,unit=unit,age=round(age,1) if age is not None else None,status=status,required=key!=ZAPPI or bool(opts.get('wallbox')),detail=detail,help='Fyzický registr. Mapování měň při bezpečném STOP a po obnově.'))
    except (TypeError,ValueError,KeyError) as exc:rows.append(dict(key='registers',label='Mapování registrů',status='ERROR',required=True,detail=str(exc),help='Oprav konfiguraci registrů.'))
    groups.append(dict(key='registers',label='Ovládací registry Deye a Zappi',rows=rows))
    notify=opts.get('notify_service')
    exists=bool(notify and has_service and has_service(*notify.split('.',1))) if isinstance(notify,str) and '.' in notify else False
    groups.append(dict(key='notifications',label='Notifikace',rows=[dict(key='notify_service',label='Služba telefonu',entity=notify,status='OK' if exists else 'ČEKÁ' if notify else 'NEPŘIŘAZENO',required=False,detail='Dostupnost služby; zpráva se neodesílá.',help='Volitelná služba notify.mobile_app_…')]))
    return dict(checked_at=now,groups=groups,checks=source_checks(opts,get_state,now),hdo_source='manual' if manual else 'entity',timezone=opts.get('hdo_timezone'),invert_grid=bool(opts.get('invert_grid')),invert_battery=bool(opts.get('invert_battery')),read_only=True)
