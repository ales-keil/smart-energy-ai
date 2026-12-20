"""Admin-only mapping editor. Suggestions never authorize physical writes."""
from copy import deepcopy
from .fields import FIELDS
from .device_profile import aliases, keys
from .setup_sources import register_candidates, selectable, duplicate_measurements
from .compare import digest
from .tuv_config import active, validate

GROUPS=('vehicle','wallbox','modules','summer')
DETAILS={'caractive','carstatus','carpower','carrange','carend','carprogram','wallstatus'}
THERMAL={'tuv_b1_max':65,'tuv_b2_target':55,'heater_kw':2,'tuv_pump_w':50,
         'tuv_b2_type':'pump','tuv_house_includes':False,'tuv_hydraulic_confirmed':False,
         'tuv_live_confirmed':False,'tuv_enabled':False}
DEFAULTS=dict(tuv_b1_min=43,tuv_b2_min=35,tuv_evening_minute=1080,tuv_b1_l=150,tuv_b2_l=150,
              tuv_delta_on=4,tuv_delta_off=2,tuv_transfer_reserve=1,tuv_temp_hysteresis=2,
              tuv_power_hysteresis_w=100,tuv_power_confirm_s=30,tuv_transient_s=10,
              tuv_b1_min_run_s=0,tuv_b1_pause_s=60,tuv_b1_max_run_s=7200,
              tuv_pump_min_run_s=0,tuv_pump_pause_s=60,tuv_pump_max_run_s=7200,
              tuv_nt_approval_min=30,tuv_nt_notice_min=10,tuv_manual_max_min=90,
              tuv_replan_min=15,tuv_lead_min=30,tuv_transfer_kw=2,tuv_loss_b1_kw=.05,
              tuv_loss_b2_kw=.05,tuv_draw_kw=0,tuv_efficiency=95)
def module_count(o):
    used=[int(k[4:]) for k in o.get('entities',{}) if k.startswith('cell') and k[4:].isdigit()]
    return int(o.get('module_count',max([1,*used])))

def thermal(o):
    q={k:o.get(k) if o.get(k) is not None else v for k,v in THERMAL.items()}
    for key,default in [('start',10),('stop',15)]:
        q[key]=q['tuv_b1_max']-o.get('tuv_pump_'+key+'_below_max',default)
    return q

def apply_thermal(o,q):
    if set(q)!=set(thermal(o)) or q['tuv_b2_type'] not in ('pump','element'):raise ValueError('Neplatná konfigurace B2')
    for k,v in THERMAL.items():
        if isinstance(v,bool) and type(q[k]) is not bool:raise ValueError('Neplatné potvrzení')
    o.update({k:q[k] for k in THERMAL})
    for k,v in DEFAULTS.items():
        if o.get(k) is None:o[k]=v
    top=o['tuv_b1_max']
    o.update(tuv_simple=True,tuv_b2_enabled=True,tuv_b2_max=max(o.get('tuv_b2_max') or 0,q['tuv_b2_target']),
             water_target=top,tuv_manual_target=top,tuv_nt_target=min(o.get('tuv_nt_target') or 50,top))
    if o['tuv_b2_type']=='pump':
        if q['stop']<o['tuv_b1_min']+o['tuv_transfer_reserve']:raise ValueError('Vypínání musí respektovat ochranné minimum B1.')
        o.update(tuv_pump_start_below_max=top-q['start'],tuv_pump_stop_below_max=top-q['stop'])

def catalog(hass,o):
    from homeassistant.helpers import entity_registry as er
    registry=er.async_get(hass)
    states=[s for s in hass.states.async_all() if not ((e:=registry.async_get(s.entity_id)) and e.platform=='energie_ai_sim')]
    rows=[]
    def add(group,key,label,help_text,chosen,valid,suffix):
        matches=[e for e in valid if e.endswith('_'+suffix) or e==suffix]
        rows.append(dict(group=group,key=key,label=label,help=help_text,chosen=chosen,
                         suggested=matches,choices=sorted(valid)))
    for group,items in FIELDS.items():
        for k,internal,label,help_text in items:
            if k=='cartarget' or o.get('hdo_source')=='manual' and k in ('schedule','duration','expiry'):continue
            suffix=internal.split('internal_')[-1].split('deye_stridac_')[-1].split('.')[-1]
            if k.startswith('cell'):suffix='battery_'+k[4:]+'_min_cell_temperature'
            suffix={'carsoc':'state_of_charge','plug':'plug_status','car':'power_charging','soc':'battery',
                    'wallstatus':'zappi_status','grid':'grid_power','house':'load_power','pv':'pv_power'}.get(k,suffix)
            valid=[s.entity_id for s in states if selectable(k,s.entity_id,s.attributes,s.state)]
            add(group,k,label,help_text,o.get('entities',{}).get(k,''),valid,suffix)
    for i,k in enumerate(keys()):
        zappi=k==keys()[-1]
        suffix='charge_mode' if zappi else k.split('deye_stridac_')[-1].split('.')[-1]
        add('wallbox' if zappi else 'registers','reg_'+str(i),'Zappi • režim' if zappi else suffix.replace('_',' '),
            'Ověř fyzické zařízení a funkci registru před uložením.',o.get('device_registers',{}).get(k,k if hass.states.get(k) else ''),register_candidates(k,states),suffix)
    notifications=['notify.'+key for key in hass.services.async_services().get('notify',{}) if key.startswith('mobile_app_')]
    return dict(rows=rows,revision=digest(o),notifications=notifications,phone=o.get('notify_service',''),groups={k:o.get(k,False) for k in GROUPS},count=module_count(o),
                thermal=thermal(o),solar=o.get('solar_entry_id',''),sources={e.entry_id:e.title for e in hass.config_entries.async_entries('forecast_solar')})

def proposed(old,form,body):
    if body.get('revision')!=form['revision']:raise ValueError('Napojení se změnilo. Načti formulář znovu.')
    o=deepcopy(old);ent=o.setdefault('entities',{});reg=o.setdefault('device_registers',{})
    changed=set()
    rows={r['key']:r for r in form['rows']}
    for k,v in body.get('changes',{}).items():
        if k not in rows or not isinstance(v,str):raise ValueError('Neznámé přiřazení')
        if v==rows[k]['chosen']:continue
        if v and v not in rows[k]['choices']:raise ValueError('Nesprávný typ entity: '+k)
        if k.startswith('reg_'):
            if not v:raise ValueError('U registru vyber konkrétní zařízení.')
            reg[keys()[int(k[4:])]]=v
        elif v:ent[k]=v
        elif k in ('soc','price','schedule'):raise ValueError('Povinný zdroj nelze odpojit')
        else:ent.pop(k,None)
        changed.add(k)
    for k,v in body.get('groups',{}).items():
        if k not in GROUPS or type(v) is not bool:raise ValueError('Neplatná skupina')
        if v!=old.get(k,False):o[k]=v;changed.add(k)
    count=body.get('count',module_count(o))
    if type(count) is not int or not 1<=count<=15:raise ValueError('Počet modulů musí být 1 až 15')
    if count!=module_count(old) or 'modules' in changed or any(k.startswith('cell') for k in changed):
        o['module_count']=count;changed.add('modules')
    if o.get('vehicle') and not ent.get('carsoc') and changed & {'vehicle','carsoc'}:raise ValueError('Vyber SOC vozidla')
    if duplicate_measurements(ent):raise ValueError('Stejná entita pro různé měřené veličiny')
    aliases(o)
    solar=body.get('solar',form['solar'])
    if solar!=form['solar']:
        if solar and solar not in form['sources']:raise ValueError('Neznámý Forecast.Solar')
        if solar:o['solar_entry_id']=solar
        else:o.pop('solar_entry_id',None)
        changed.add('solar')
    phone=body.get('phone',old.get('notify_service',''))
    if phone!=old.get('notify_service',''):
        if phone and phone not in form['notifications']:raise ValueError('Neznámá služba telefonu')
        o['notify_service']=phone;changed.add('notify_service')
    if 'thermal' in body and body['thermal']!=form['thermal']:
        apply_thermal(o,body['thermal']);changed.add('summer')
    if changed & ({'summer'}|{x[0] for x in FIELDS['summer']}|{'pv','house','battery','grid'}):validate(o)
    return o,changed

def guard(live,changed):
    from .mode_coordinator import LABELS
    d=live.data
    if live.closing or live.corrupt or live.backup_busy or live.maintenance_fault or live.restart_pending or live.co.configuration_pending:
        raise ValueError('Probíhá obnova nebo změna konfigurace.')
    sensitive=changed-DETAILS-{'solar','minutes','notify_service'}
    if not sensitive:return
    owners=set((d.get('action') or {}).get('owners',[]))
    car={'auto_nt','auto_grid','auto_fve'}
    blocked=set()
    for k in sensitive:
        if k in {'summer',*(x[0] for x in FIELDS['summer'])}:continue
        if k in ('vehicle','carsoc','wallbox','plug','car','reg_'+str(len(keys())-1)):blocked.update((owners)&car)
        elif k.startswith('cell') or k in ('modules','temp','tomorrow','price','amps','volts','maxamps'):blocked.update((owners)&{'battery_ai','manual_charge','manual_sale'})
        elif k in ('nt','schedule','duration','expiry') or k.startswith('hdo_'):blocked.update((owners)&{'house_nt','auto_nt','battery_ai'})
        else:blocked.update(owners)
    if blocked:raise ValueError('Nejdřív vypni: '+', '.join(LABELS[k] for k in sorted(blocked)))
    if d.get('tuv_owned') and sensitive & {'summer','pv','house','battery','grid','car','wallbox','soc',*(x[0] for x in FIELDS['summer'])}:
        raise ValueError('Vypni ohřev vody a počkej na potvrzení vypnutí.')
    if any(k.startswith('reg_') for k in sensitive) and (d.get('snapshot') or live.pending or d.get('native_cancelled_writes') or d.get('phase')=='restore'):
        raise ValueError('Probíhá transakce měniče. Vyčkej na dokončení obnovy registrů.')

def changes(old,o):
    result={k for k in set(old)|set(o) if k not in ('entities','device_registers') and old.get(k)!=o.get(k)}
    a=old.get('entities',{});b=o.get('entities',{})
    result.update(k for k in set(a)|set(b) if a.get(k)!=b.get(k))
    before=aliases(old);after=aliases(o)
    result.update('reg_'+str(i) for i,k in enumerate(keys()) if before[k]!=after[k])
    if 'solar_entry_id' in result:result.remove('solar_entry_id');result.add('solar')
    for k in list(result):
        if k.startswith('tuv_') or k in ('water_target','heater_kw','margin_kw','summer_soc'):
            result.discard(k);result.add('summer')
        elif k=='module_count':
            result.discard(k)
            if module_count(old)!=module_count(o):result.add('modules')
        elif k in ('paired','read_model','invert_grid','invert_battery',*GROUPS) and not old.get(k) and not o.get(k):
            result.discard(k)
    return result

async def save(co,body,*,wizard=None):
    from .adapter import mapping
    from .migration import config_backup
    from .tuv_control import memory
    live=co.live;hass=co.hass;j=co.journal
    async with co.gate,live.gate:
        entry=hass.config_entries.async_get_entry(co.entry_id)
        old=j.options
        if not entry or dict(entry.options)!=old:raise ValueError('Konfigurace se změnila.')
        if wizard is None:
            o,changed=proposed(old,catalog(hass,old),body)
        else:
            if body.get('revision')!=digest(old):raise ValueError('Nastavení se mezitím změnilo. Otevři průvodce znovu.')
            o=deepcopy(wizard);changed=changes(old,o)
            if active(o) and changed & {'summer','pv','house','battery','grid',*(x[0] for x in FIELDS['summer'])}:validate(o)
            if duplicate_measurements(o['entities']):raise ValueError('Duplicitní zdroj měření.')
            if o.get('vehicle') and not o['entities'].get('carsoc') and changed & {'carsoc','vehicle'}:raise ValueError('Vyber SOC vozidla.')
        if not changed:return
        guard(live,changed)
        if j.storage_fault:raise ValueError('Úložiště konfigurace není dostupné.')
        await hass.async_add_executor_job(config_backup,j.folder,dict(entry.data),old,entry.version,entry.minor_version)
        if dict(entry.options)!=old:raise ValueError('Konfigurace se změnila.')
        previous=deepcopy(live.data.get('device_registers'))
        if aliases(o)!=aliases(old):live.data['device_registers']=aliases(o)
        j.options=o;co.mapping=mapping(o)
        try:
            if not hass.config_entries.async_update_entry(entry,options=o):raise ValueError('HA změnu neuložil.')
        except Exception:
            j.options=old;co.mapping=mapping(old)
            if previous is None:live.data.pop('device_registers',None)
            else:live.data['device_registers']=previous
            raise
        co.unsubscribe_sources();co.unsubscribe_sources=co.listen()
        if 'solar' in changed:co.solar.reset()
        if changed & {'summer',*(x[0] for x in FIELDS['summer'])}:
            memory(live).clear();live._tuv_status={};j.tuv_cache=None;j.tuv_stability=None;j.tuv_learning_cache={}
            live.data.update(tuv_b1_enabled=False,tuv_b2_mode='Vypnuto')
        live.preview=None;live.generation+=1;j.force=True
        await live.persist()
        await live.event('mapping_changed',roles=sorted(changed))
    await co.async_refresh()
