"""Read-only configured source inventory; no service calls or LIVE authorization."""
from collections.abc import Mapping
from math import isfinite
from .fields import FIELDS
from .config_check import missing_settings
from .setup_sources import selectable
from .const import CONTROL_MAX_AGE, PRICE_MAX_AGE, TOMORROW_PRICE_MAX_AGE

GROUP_LABELS={'core':'Základní zdroje','bms':'BMS a teploty','meters':'Výkony','tariffs':'Tarif a ceny','modules':'Bateriové moduly','wallbox':'Wallbox','vehicle':'Vozidlo','summer':'Letní režim'}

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

def mapping_status(opts,get_state,now,has_service=None,mode_config=None):
    from .live import CONTROLS,GRID_AMPS,MAX_AMPS,ALARMS,ZAPPI,control_ok,fresh,POWERS,SOCS,LOW,EXPORT
    from .device_profile import aliases
    from .runtime_audit import source_checks
    selected=opts.get('entities',{})
    if not isinstance(selected,Mapping):selected={}
    missing=set(missing_settings(opts,get_state))
    enabled_modes=(mode_config or {}).get('enabled',{})
    wants_car=any(enabled_modes.get(k) for k in ('auto_nt','auto_fve','auto_grid'))
    from .tuv_config import active as tuv_active,REQUIRED_MAP
    tuv=tuv_active(opts)
    # Display requirements from the existing controller contracts; do not
    # grant authorization or modify the configuration based on this report.
    live_required=set(('soc','nt','duration','schedule','expiry','battery','grid','house')) if not opts.get('paired',True) and any(enabled_modes.values()) else set()
    required_keys=missing|{'soc','price','amps','volts'}|set(REQUIRED_MAP if tuv else ())
    if opts.get('vehicle'):required_keys.add('carsoc')
    if wants_car:required_keys.update(('car','plug','carsoc'))
    manual=opts.get('hdo_source')=='manual'
    soc_id=selected.get('soc')
    _,_,soc_age,soc_attrs=_sample(get_state,soc_id,now)
    groups=[]
    schedule_id=selected.get('schedule')
    schedule_value,_,_,schedule_attrs=_sample(get_state,schedule_id,now)
    derived_hdo=bool(schedule_id and schedule_value not in (None,'unknown','unavailable') and selectable('schedule',schedule_id,schedule_attrs,schedule_value))
    for group,fields in FIELDS.items():
        enabled=opts.get(group,False) if group in ('modules','wallbox','vehicle','summer') else True
        rows=[]
        for key,_,label,help_text in fields:
            if group=='modules' and int(key[4:])>int(opts.get('module_count',15)):continue
            entity=selected.get(key)
            required=key in required_keys or key in live_required and not manual or key=='schedule' and not manual
            assignment='assigned' if entity else 'missing'
            value,unit,age,attrs=_sample(get_state,entity,now)
            max_age=PRICE_MAX_AGE if key=='price' else TOMORROW_PRICE_MAX_AGE if key=='tomorrow' else 180 if key in ('nt','duration','water','water2','heater','heater_switch','pump_switch','pump_power','plug') else CONTROL_MAX_AGE if key in ('soc','battery','grid','house','pv','car','amps','volts','maxamps','carsoc','temp') or key.startswith('cell') else None
            if not enabled:status,detail='NEPOUŽITO','Volitelná skupina je vypnutá.';assignment='disabled'
            elif manual and (key in ('schedule','expiry','duration') or key=='nt' and not entity):
                status,detail=('ERROR' if missing & {'hdo_workdays','hdo_weekend'} else 'ODVOZENO'),'Ruční rozvrh nepotvrzuje LIVE tarif.'
                assignment='derived';entity=value=unit=age=None
            elif not entity and key in ('nt','expiry','duration') and derived_hdo and key not in live_required:
                status,detail='ODVOZENO','Odvození z rozvrhu HDO; fyzické potvrzení LIVE vyžaduje skutečnou entitu.'
                assignment='derived'
            elif not entity and key in ('amps','volts','maxamps'):
                attr={'amps':'BMS Charging Current','volts':'BMS Voltage','maxamps':'BMS Max Charging Current'}[key]
                if attr in soc_attrs:
                    assignment='derived';entity=soc_id;value=soc_attrs[attr];unit='V' if key=='volts' else 'A';age=soc_age
                    valid=_finite(value) and (30<=float(value)<=70 if key=='volts' else float(value)>=0)
                    status='ODVOZENO' if valid and age is not None and 0<=age<=CONTROL_MAX_AGE else 'WARNING'
                    detail='Atribut SOC: '+attr
                else:status,detail=('ERROR' if required else 'NEPŘIŘAZENO'),'Atribut BMS není k dispozici.'
            elif not entity:status,detail=('ERROR' if required else 'NEPŘIŘAZENO'),'Doplň konfiguraci; volitelné zdroje mohou být nutné pro konkrétní funkce.'
            elif value in (None,'unknown','unavailable'):status,detail='ČEKÁ','Entita je nedostupná.'
            else:
                valid=selectable(key,entity,attrs,value)
                if key in ('battery','grid','grid_l1','grid_l2','grid_l3','pv','house','car','heater','pump_power','water','water2','temp','amps','volts','maxamps','cartarget') or key.startswith('cell'):valid=valid and _finite(value)
                if key in ('nt','stop','heater_switch','pump_switch'):valid=valid and value in ('on','off')
                if key in ('amps','maxamps') and _finite(value):valid=valid and float(value)>=0
                if key in ('water','water2','temp') and _finite(value):valid=valid and -40<=float(value)<=125
                if key in ('battery','grid','house','car') and key in live_required|({'car'} if wants_car else set()):valid=valid and unit=='W'
                if not valid:status,detail='WARNING','Nesouhlasí typ, jednotka nebo hodnota.'
                elif max_age is not None and (age is None or not 0<=age<=max_age):status,detail='WARNING','Stará nebo časově neplatná hodnota.'
                else:status,detail='OK','Přiřazení a aktuální čtení v pořádku.'
            if key in live_required and not manual:detail+=' Požadováno pro samostatné LIVE.'
            rows.append(dict(key=key,label=label,help=help_text,entity=entity,value=value,unit=unit,age=round(age,1) if age is not None else None,status=status,assignment=assignment,required=bool(enabled and required and not (manual and assignment=='derived')),detail=detail))
        groups.append(dict(key=group,label=GROUP_LABELS[group],rows=rows))
    if manual:
        groups.append(dict(key='manual_hdo',label='Ruční HDO',rows=[dict(key=k,label=label,value=opts.get(k),status='ERROR' if k in missing else 'ODVOZENO',assignment='missing' if k in missing and not opts.get(k) else 'assigned',required=True,detail='Týdenní rozvrh, nikoli fyzické potvrzení.',help='Časové intervaly platí pro místní čas HA.') for k,label in [('hdo_workdays','Pracovní dny'),('hdo_weekend','Víkend')]]))
    rows=[]
    try:
        from .device_profile import keys as register_keys
        registers={k:k for k in register_keys()} if opts.get('paired',True) else aliases(opts)
        raw={}
        for key,entity in registers.items():
            value,unit,age,attrs=_sample(get_state,entity,now)
            raw[key]={'state':value,'attributes':attrs,'reported':now-age if age is not None else None}
            if key==ZAPPI and not (opts.get('wallbox') or wants_car):status,detail='NEPOUŽITO','Wallbox je vypnutý.'
            elif value in (None,'unknown','unavailable'):status,detail='ČEKÁ','Registr není dostupný.'
            else:
                valid=control_ok(raw,key,value,now) if key in CONTROLS or key in (GRID_AMPS,MAX_AMPS) else fresh(raw,key,now,180 if key==ZAPPI else 300) and (value in ('Stopped','Fast') if key==ZAPPI else value=='off' if key in ALARMS else value in ('on','off'))
                if entity!=key and key in POWERS+[EXPORT]:valid=valid and unit=='W'
                if entity!=key and key in SOCS+[LOW]:valid=valid and unit=='%'
                if key==ZAPPI:valid=valid and {'Stopped','Fast'}<=set(attrs.get('options',[]))
                status,detail=('OK','Pouze potvrzené čtení.') if valid else ('WARNING','Ověř stav, jednotku, rozsah nebo stáří registru.')
            rows.append(dict(key=key,label=key,entity=entity,value=value,unit=unit,age=round(age,1) if age is not None else None,status=status,assignment='disabled' if status=='NEPOUŽITO' else 'assigned',required=key not in (GRID_AMPS,MAX_AMPS) and (key!=ZAPPI or bool(opts.get('wallbox') or wants_car)),detail=detail,help='Fyzický registr. Před změnou zastav dotčený režim a počkej na obnovu.'))
    except (TypeError,ValueError,KeyError) as exc:rows.append(dict(key='registers',label='Mapování registrů',status='ERROR',assignment='assigned',required=True,detail=str(exc),help='Oprav konfiguraci registrů.'))
    groups.append(dict(key='registers',label='Ovládací registry Deye a Zappi',rows=rows))
    notify=opts.get('notify_service')
    exists=bool(notify and has_service and has_service(*notify.split('.',1))) if isinstance(notify,str) and '.' in notify else False
    groups.append(dict(key='notifications',label='Notifikace',rows=[dict(key='notify_service',label='Služba telefonu',entity=notify,status='OK' if exists else 'ČEKÁ' if notify else 'NEPŘIŘAZENO',assignment='assigned' if notify else 'missing',required=False,detail='Dostupnost služby; zpráva se neodesílá.',help='Volitelná služba notify.mobile_app_…')]))
    # Query the service registry only. No turn_on/set_value/select_option or
    # notification call is issued by the mapping test in any operating mode.
    services=[('number','set_value'),('time','set_value'),('select','select_option'),('switch','turn_on'),('switch','turn_off')]
    service_rows=[]
    for domain,service in services:
        ok=has_service(domain,service) if has_service is not None else None
        service_rows.append(dict(key=domain+'.'+service,label=domain+'.'+service,entity=domain+'.'+service,
            assignment='assigned',status='OK' if ok else 'WARNING' if ok is False else 'ČEKÁ',required=True,
            detail='Registrovaná služba; žádný povel nebyl odeslán.' if ok else 'Registrace služby nepotvrzena; žádný povel nebyl odeslán.'))
    groups.append(dict(key='services',label='Dostupnost ovládacích služeb HA',rows=service_rows))
    if opts.get('vehicle'):required_keys.add('carsoc')
    if wants_car:
        groups.append(dict(key='car_profile',label='Požadavky aktivního režimu auta',rows=[
            dict(key=k,label=label,assignment='assigned' if opts.get(k) else 'missing',required=True,
                 status='OK' if opts.get(k) else 'ERROR',detail='Povolený režim auta vyžaduje tento profil.')
            for k,label in (('wallbox','Profil wallboxu'),('vehicle','Profil vozidla'))]))
    rows=[r for g in groups for r in g['rows']]
    summary=dict(total=len(rows),ok=sum(r['status'] in ('OK','ODVOZENO') for r in rows),
                 missing=sum(r.get('assignment')=='missing' for r in rows),
                 required_missing=sum(r.get('assignment')=='missing' and r['required'] for r in rows),
                 faulty=sum(r.get('assignment')!='missing' and r['status'] in ('ERROR','WARNING','ČEKÁ') for r in rows),
                 disabled=sum(r['status']=='NEPOUŽITO' for r in rows))
    return dict(checked_at=now,groups=groups,summary=summary,checks=source_checks(opts,get_state,now),hdo_source='manual' if manual else 'entity',timezone=opts.get('hdo_timezone'),invert_grid=bool(opts.get('invert_grid')),invert_battery=bool(opts.get('invert_battery')),read_only=True)
