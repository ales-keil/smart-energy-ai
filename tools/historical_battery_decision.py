"""Pure battery decision engine; no device I/O, no CLI or shell.
Archived algorithm for offline historical replay only. Never imported by the integration.
"""
import datetime as dt, json, math
from zoneinfo import ZoneInfo
from energie_ai_sim.engine import energy_charge, energy_adaptive, ai_engine, energy_accounts, energy_forecast, energy_timeline, energy_coordination, energy_plan_policy as policy
from energie_ai_sim.engine import energy_preferences as pref
TZ=ZoneInfo('Europe/Prague')
_TRACE=None
PREFIX='deye_stridac_'
SOC='sensor.'+PREFIX+'battery'
BP='sensor.'+PREFIX+'battery_power'
NT='binary_sensor.cez_hdo_lowtariffactive_2850_601d25h2190000000001_1'
DUR='sensor.cez_hdo_lowtariffduration_2850_601d25h2190000000001_1'
TOU='select.'+PREFIX+'time_of_use'
GRID='switch.'+PREFIX+'battery_grid_charging'
SALE='input_text.fve_prodej_zurnal'
MARK='input_text.nt_baterie_prodej'
ENABLE='input_boolean.nt_baterie_zapnuto'
EXPORT='number.'+PREFIX+'export_surplus_power'
def prog(i,field):
    domain='select' if field=='charging' else 'time' if field=='time' else 'number'
    return f'{domain}.{PREFIX}program_{i}_{field}'
CONTROLS=[prog(i,f) for i in range(1,7) for f in ('power','soc','charging')]+[TOU,GRID]
TIMES=[prog(i,'time') for i in range(1,7)]
def number(x,default=None):
    try:
        v=float(x)
        return v if math.isfinite(v) else default
    except (ValueError,TypeError):return default
def journal(x):
    try:
        r=json.loads(x[3:] if x.startswith('v1:') else x)
        return r if isinstance(r,dict) else {}
    except (ValueError,TypeError,AttributeError):return {}
def equal(a,b):
    x,y=number(a),number(b)
    return abs(x-y)<0.01 if x is not None and y is not None else str(a)==str(b)
def blocks(attrs,now):
    """Requires complete half-day, strict 900s timestamps, timezone/date separation."""
    points={}
    for key,value in attrs.items():
        try:
            t=dt.datetime.fromisoformat(key)
            if t.tzinfo is None:continue
            v=number(value)
            if v is not None:points[int(t.timestamp())]=v/1000
        except (ValueError,TypeError):continue
    out=[]
    today=dt.datetime.fromtimestamp(now,TZ).date()
    for day in (today,today+dt.timedelta(days=1)):
        for hour in (0,12):
            start=dt.datetime.combine(day,dt.time(hour),TZ).timestamp()
            end=(dt.datetime.combine(day+dt.timedelta(days=1),dt.time(),TZ) if hour==12 else dt.datetime.combine(day,dt.time(12),TZ)).timestamp()
            slots=list(range(int(start),int(end),900))
            if not all(t in points for t in slots):continue
            candidates=[(sum(points[t] for t in slots[i:i+12])/12,slots[i]) for i in range(len(slots)-11)]
            avg,s=max(candidates,key=lambda x:(x[0],-x[1]))
            out.append(dict(start=s,end=s+10800,avg=round(avg,6),key=f'{day}-{hour}'))
    return out

HDO_SCHEDULE='sensor.cez_hdo_schedule_2850_601d25h2190000000001_1'
HDO_VALID='sensor.cez_hdo_data_valid_until_2850_601d25h2190000000001_1'
HDO_START='sensor.cez_hdo_lowtariffstart_2850_601d25h2190000000001_1'
HDO_END='sensor.cez_hdo_lowtariffend_2850_601d25h2190000000001_1'
def timestamp(value):
    try:
        d=dt.datetime.fromisoformat(str(value))
        return d.timestamp() if d.tzinfo is not None else None
    except (ValueError,TypeError):return None

def price_data(states):
    """One validated price feed for optimization, runtime and visualization."""
    result={}
    for entity,ordered in [('sensor.tomorrow_sell_electricity_15min_order',True),('sensor.current_sell_electricity_price_15min',False)]:
        entry=states.get(entity,{})
        if entry.get('state')=='unavailable' or (not ordered and entry.get('state')=='unknown'):continue
        attrs=entry.get('attributes',{})
        if attrs.get('unit_of_measurement') not in (('Kč/MWh',None) if ordered else ('Kč/MWh',)):continue
        for key,value in attrs.items():
            stamp=timestamp(key)
            if stamp is None or stamp%900:continue
            if ordered:
                if not isinstance(value,list) or len(value)<2:continue
                value=value[1]
            v=number(value)
            if v is not None:result[dt.datetime.fromtimestamp(stamp,TZ).isoformat()]=v
    return result

def sale_days(prices,ai,now,owned=None):
    """Display current forecast, not invented history. DST days have 23/25 hours."""
    points={timestamp(k) for k in prices};today=dt.datetime.fromtimestamp(now,TZ).date()
    plan=ai.get('windows',[]);sales=[w for w in plan if w['mode']=='sell']
    if owned and owned.get('end',0)>now:
        sales=[w for w in sales if w['start']>=owned['end']]+[owned]
    result=[]
    for day in (today,today+dt.timedelta(days=1)):
        start=int(dt.datetime.combine(day,dt.time(),TZ).timestamp());end=int(dt.datetime.combine(day+dt.timedelta(days=1),dt.time(),TZ).timestamp())
        hours=[];count=0
        for t in range(start,end,3600):
            cells=[]
            for q in range(t,t+3600,900):
                count+=q in points
                if any(w['start']<q+900 and w['end']>max(q,now) for w in sales):cells.append('🟩')
                elif q in points and any(w['start']<q+900 and w['end']>max(q,now) for w in plan):cells.append('⬛')
                else:cells.append('⬜')
            local=dt.datetime.fromtimestamp(t,TZ)
            label=local.strftime('%H:%M')+((' '+local.strftime('%z')) if end-start!=86400 else '')
            hours.append(dict(label=label,cells=''.join(cells)))
        windows=[dict(start=max(w['start'],start,now),end=min(w['end'],end),avg=w['avg']) for w in sales if w['start']<end and w['end']>max(start,now)]
        result.append(dict(date=day.isoformat(),available=count>0 or bool(windows),partial=count<(end-start)//900,end=end,hours=hours,windows=sorted(windows,key=lambda w:w['start'])))
    return result

def duration(value,unit=None):
    n=number(value)
    if n is not None:
        scale={'s':1/60,'min':1,'h':60}.get(unit)
        return n*scale if scale is not None and n>=0 else None
    try:
        parts=str(value).split(':')
        if len(parts) not in (2,3) or int(parts[0])<0 or not 0<=int(parts[1])<60:return None
        seconds=int(parts[2]) if len(parts)==3 else 0
        if not 0<=seconds<60:return None
        return int(parts[0])*60+int(parts[1])+seconds/60
    except (ValueError,TypeError):return None

def hdo_info(states,now):
    get=lambda e:states.get(e,{}).get('state','unknown')
    expiry=timestamp(get(HDO_VALID))
    raw=states.get(HDO_SCHEDULE,{}).get('attributes',{}).get('schedule')
    valid=expiry is not None and expiry>now and isinstance(raw,list) and bool(raw)
    intervals=[]; malformed=False
    for item in raw if isinstance(raw,list) else []:
        if not isinstance(item,dict):malformed=True;continue
        a=timestamp(item.get('start'));b=timestamp(item.get('end'))
        if a is None or b is None or b<=a or item.get('tariff') not in ('NT','VT'):
            malformed=True;continue
        intervals.append(dict(start=a,end=b,tariff=item['tariff']))
    intervals.sort(key=lambda i:i['start'])
    if any(b['start']<a['end'] for a,b in zip(intervals,intervals[1:])):malformed=True
    valid=valid and not malformed and bool(intervals)
    remaining=duration(get(DUR),states.get(DUR,{}).get("attributes",{}).get("unit_of_measurement"))
    live_fresh=energy_coordination.fresh(states,NT,now,180) and energy_coordination.fresh(states,DUR,now,180)
    nt=get(NT)=='on'
    current_end=now+remaining*60 if nt and remaining is not None else None
    # HH:MM are corroborating values; countdown/active sensors remain authoritative.
    clock_end=None;clock_start=None
    local=dt.datetime.fromtimestamp(now,TZ)
    try:
        hs,ms=map(int,get(HDO_START).split(':'));he,me=map(int,get(HDO_END).split(':'))
        cs=local.replace(hour=hs,minute=ms,second=0,microsecond=0)
        ce=local.replace(hour=he,minute=me,second=0,microsecond=0)
        if nt:
            if cs.timestamp()>now:cs-=dt.timedelta(days=1)
            if ce.timestamp()<=cs.timestamp():ce+=dt.timedelta(days=1)
        else:
            if cs.timestamp()<now:cs+=dt.timedelta(days=1)
            if ce.timestamp()<=cs.timestamp():ce+=dt.timedelta(days=1)
        clock_start=cs.timestamp();clock_end=ce.timestamp()
    except (ValueError,TypeError):pass
    conflict=False
    current=next((i for i in intervals if i['start']<=now<i['end']),None)
    if valid and current and get(NT) in ('on','off'):
        conflict=(current['tariff']=='NT')!=nt
        if nt and current_end is not None and abs(current['end']-current_end)>120:conflict=True
    if nt and current_end is not None and clock_end is not None and abs(clock_end-current_end)>120:conflict=True
    # Never use an expired/conflicting forecast to assert a live tariff. Live sensors still work.
    windows=[dict(start=max(i['start'],now),end=min(i['end'],expiry)) for i in intervals if valid and not conflict and i['tariff']=='NT' and i['end']>now and i['start']<expiry]
    windows=[w for w in windows if w['end']>w['start']]
    source='rozvrh + aktuální senzory' if valid and not conflict else 'pouze aktuální senzory NT'
    # Display the published NT schedule, including earlier periods today, without using it to override live control.
    days=[]
    if valid and not conflict:
        for offset in range(6):
            day=local.date()+dt.timedelta(days=offset)
            a=dt.datetime.combine(day,dt.time(),TZ).timestamp();b=dt.datetime.combine(day+dt.timedelta(days=1),dt.time(),TZ).timestamp()
            known=[v for v in intervals if v['start']<b and v['end']>a and v['start']<expiry]
            if not known:continue
            spans=[];total=0
            for v in known:
                x=max(a,v['start']);y=min(b,v['end'],expiry)
                if v['tariff']!='NT' or y<=x:continue
                start_label=dt.datetime.fromtimestamp(x,TZ).strftime('%H:%M');end_label='24:00' if y==b else dt.datetime.fromtimestamp(y,TZ).strftime('%H:%M')
                spans.append(start_label+'–'+end_label);total+=y-x
            days.append(dict(date=day.strftime('%d.%m.%Y'),intervals=', '.join(spans) or 'Bez NT v dostupných datech',hours=round(total/3600,2)))
    return dict(valid=bool(valid),conflict=conflict,expiry=expiry,remaining=remaining if live_fresh else None,nt=nt and live_fresh,live_fresh=live_fresh,current_end=current_end if live_fresh else None,
        clock_start=clock_start,clock_end=clock_end,windows=windows,source=source,days=days,
        last_update=states.get(HDO_SCHEDULE,{}).get('attributes',{}).get('last_update'))

def charging_windows(info,now,deadline,margin,excluded):
    # Use schedule for future intervals; live sensors override current interval and its end.
    raw=[]
    for w in info['windows']:
        if w['start']<=now+1:
            if info['nt'] and info['current_end'] is not None:
                raw.append(dict(start=now,end=info['current_end']-margin*60))
        else:raw.append(dict(start=w['start'],end=w['end']-margin*60))
    if info['nt'] and info['current_end'] is not None:
        raw.append(dict(start=now,end=info['current_end']-margin*60))
    merged=[]
    for w in sorted(raw,key=lambda v:v['start']):
        a=max(now,w['start']);b=min(deadline,w['end'])
        if b<=a:continue
        if merged and a<=merged[-1]['end']:merged[-1]['end']=max(b,merged[-1]['end'])
        else:merged.append(dict(start=a,end=b))
    for block in excluded:
        pieces=[]
        for w in merged:
            if block['end']<=w['start'] or block['start']>=w['end']:pieces.append(w);continue
            if w['start']<block['start']:pieces.append(dict(start=w['start'],end=block['start']))
            if block['end']<w['end']:pieces.append(dict(start=block['end'],end=w['end']))
        merged=pieces
    return merged

def execution_plan(states,hdo,prices,model,now,db,command='tick'):
    owned=db.get('sale')
    if states.get('input_boolean.energie_centralni_stop',{}).get('state')=='on' or command=='central_stop':
        return dict(windows=[],target=99,created=now,reason='Centrální STOP – automatické plánování a starty blokovány')
    if not owned:
        planning_states=dict(states)
        if _TRACE is not None:planning_states['__trace__']=_TRACE
        planning_states['binary_sensor.energie_auto_rezerva']={'state':'on' if energy_coordination.planning_priority(db,states,now,command) else 'off'}
        return policy.commercial_plan(planning_states,hdo,prices,model,now)
    minimum=ai_engine.sale_floor(states);soc=ai_engine.val(states,SOC)
    phase=journal(states.get(SALE,{}).get('state','')).get('p','idle')
    enabled=states.get(ENABLE,{}).get('state')=='on'
    ending=(not enabled or phase=='stop' or command in ('sale_stop','batt_stop','stop_home','sale_start') or
            db.get('manual_pending') or now>=owned['end'] or soc is None or soc<=minimum or
            (states.get('input_boolean.nt_baterie_plan_zapnuto',{}).get('state')=='on' and
             (energy_timeline.epoch(states,'input_datetime.nt_baterie_od') or float('inf'))<=now<
             (energy_timeline.epoch(states,'input_datetime.nt_baterie_do') or 0)))
    cap=ai_engine.usable_capacity(states,model);power=min(owned['power']/1000,ai_engine.cfg(states,'prodej_kw',4.8))
    eta=math.sqrt(model.get('efficiency_cycle',ai_engine.cfg(states,'ucinnost_cyklu',85))/100)
    forecast=energy_forecast.predict(model,states,now,now)
    load=max(0,forecast['house_kw']-forecast['pv_kw'])
    available=max(0,((soc or 0)-minimum)*cap/100)*eta
    end=min(owned['end'],now+available/max(.001,power+load)*3600)
    windows=[] if ending or end<=now else [dict(mode='sell',start=now,end=end,power=power,
        end_soc=round(max(minimum,soc-(power+load)*(end-now)/3600/eta/cap*100),1),avg=owned['avg'],committed=True)]
    result=dict(windows=windows,target=99,created=now,sale_floor=minimum,capacity_kwh=cap,committed_sale=True,
        reason=('Ukončuji prodej / obnovuji nastavení; další plán po dokončení' if ending else
                'Probíhá závazný prodej; pokračování je podmíněný odhad, po skončení přepočet ze skutečného SOC.'),
        horizon_end=end if windows else now,confidence='běžící prodej',sell_kw=power,charge_kw=ai_engine.cfg(states,'nabijeni_kw',3),
        efficiency_cycle=eta*eta*100,forecast=forecast,pv_forecast_kwh=0)
    if windows:
        # Only the owned sale is executable until its journal is fully restored.
        # Project a conservative reserve-level SOC and show later prices as a
        # conditional forecast. Never hand off forecast actions to hardware.
        projected=dict(states);projected[SOC]=dict(states[SOC],state=str(minimum))
        projected['input_boolean.fve_prodej_zapnuto']={'state':'off'}
        projected[SALE]={'state':'v1:{"p":"idle"}'};projected[MARK]={'state':'{}'}
        projected['binary_sensor.energie_auto_rezerva']={'state':'on' if energy_coordination.planning_priority(db,states,now,command) else 'off'}
        future_hdo=dict(hdo);future_hdo['windows']=[dict(start=max(end,w['start']),end=w['end']) for w in hdo['windows'] if w['end']>end]
        if hdo['nt'] and hdo['current_end'] and hdo['current_end']>end:
            future_hdo['windows'].append(dict(start=end,end=hdo['current_end']))
        live=next((w for w in future_hdo['windows'] if w['start']<=end<w['end']),None)
        future_hdo.update(nt=bool(live),current_end=live['end'] if live else None)
        if _TRACE is not None:projected['__trace__']=_TRACE
        future=policy.commercial_plan(projected,future_hdo,prices,model,end)
        if future.get('windows'):
            result['windows']=windows+[dict(w,conditional=True) for w in future['windows']]
            for k in ('horizon_end','nt_notes','night_priority','night_target_soc','boost_nt','replan_after_manual','manual_reservations','pv_forecast_kwh'):
                if k in future:result[k]=future[k]
    return result

def plan(req,db):
    s=req['states']; now=float(req['now']); cmd=req.get('command','tick')
    central=s.get('input_boolean.energie_centralni_stop',{}).get('state')=='on' or cmd=='central_stop'
    if central:
        cmd='stop_home';db.pop('manual_pending',None);db.pop('pending_car_command',None)
    cmd=energy_coordination.command(db,cmd)
    guard=energy_coordination.prepare(db,s,now,cmd)
    get=lambda e,d='unknown':s.get(e,{}).get('state',d)
    attr=lambda e:s.get(e,{}).get('attributes',{})
    num=lambda e,d=None:number(get(e),d)
    cfg=lambda k,d:num('input_number.nt_baterie_'+k,d)
    fresh=lambda e,age=180:0<=now-number(s.get(e,{}).get('reported'),0)<=age
    auto_enabled=get(ENABLE)=='on'
    schedule_enabled=get('input_boolean.nt_baterie_plan_zapnuto')=='on'
    enabled=auto_enabled or schedule_enabled
    def epoch(e):
        try:return dt.datetime.fromisoformat(get(e)).replace(tzinfo=TZ).timestamp()
        except (ValueError,TypeError):return 0
    scheduled_start=epoch('input_datetime.nt_baterie_od');scheduled_end=epoch('input_datetime.nt_baterie_do')
    manual_window=schedule_enabled and scheduled_start<=now<scheduled_end and scheduled_start>0
    ai=None if central else req.get('ai')
    effective_min=max(ai_engine.sale_floor(s),number(ai.get('sale_floor'),0)) if ai else cfg('min_soc',30)
    block=req.get('ai_block','')
    target=cfg('plan_soc',99) if manual_window else ai.get('target',99) if ai else 99
    if ai and not manual_window:
        active_charge=next((w for w in ai.get('windows',[]) if w['mode']=='charge' and w['start']<=now<w['end']),None)
        if active_charge and 'end_soc' in active_charge:target=min(99,math.ceil(active_charge['end_soc']))
    manual_key=f'{scheduled_start}:{scheduled_end}:{target}'
    r=dict(actions=[],command=cmd,status='',alerts=[],blocks=[],metrics={},runtime_floor=effective_min)
    hdo=hdo_info(s,now)
    margin=max(0,cfg('pred_koncem_nt',5))
    r['hdo']=hdo
    def put(e,v,reason):
        if not equal(get(e),v):r['actions'].append(dict(entity=e,value=v,reason=reason))
    def alert(key,msg):
        if key=='hdo_validity' and not 10<=dt.datetime.fromtimestamp(now,TZ).hour<22:return
        previous=db.setdefault('alerts',{}).get(key,0)
        if now-previous>=3600:
            r['alerts'].append(msg);db['alerts'][key]=now
    def finish(msg):
        r['status']=msg
        r['phase']=db.get('phase','idle')
        r['charge_owner']=db.get('charge_owner','') if r['phase']!='idle' else ''
        r['sale_owned']=bool(db.get('sale'))
        if db.get('phase','idle') in ('restore_disable','restore_values') and (get('input_boolean.fve_prodej_zapnuto')=='on' or cmd=='sale_start'):
            r['hold']=True
        energy_coordination.finish(db,s,now,cmd,r,guard)
        db['last_status']=r['status']
        return r
    def targets(values,reason):
        for e,v in values.items():put(e,v,reason)
        return not r['actions']
    def restore_charge(phase):
        snap=db.get('snapshot')
        if not isinstance(snap,dict) or set(snap) not in (set(CONTROLS),set(CONTROLS+TIMES)):
            alert('snapshot','Chybí platná záloha programů. Automatika je blokována; ověřte střídač.')
            return finish('CHYBA zálohy: nelze automaticky obnovit programy')
        if phase=='restore_disable':
            for i in range(1,7):put(prog(i,'charging'),'Disabled','Ukončení nabíjení – nejprve zákaz Grid ve všech programech')
            if r['actions']:
                # Manual sale must wait until grid charge is disabled and restore complete.
                if cmd=='sale_start':db['manual_pending']=True
                r['command']='tick' if cmd=='sale_start' else r['command']
                return finish('Ukončuji nabíjení – čekám na zákaz Grid ve všech programech')
            db['phase']='restore_values';phase='restore_values'
        if phase=='restore_values':
            if targets({e:v for e,v in snap.items() if not e.endswith('_charging') or e==GRID},'Obnova původních hodnot ze zálohy'):
                # Snapshot permits only Disabled charging, so no accidental outside-NT restore charge.
                db['phase']='idle';db['snapshot_active']=False;db.pop('timer_window',None)
                if db.pop('manual_pending',False):r['command']='sale_start'
                return finish('Původní programy obnoveny; čekám na další vyhodnocení')
            if cmd=='sale_start':db['manual_pending']=True;r['command']='tick'
            return finish('Obnovuji původní programy a čekám na potvrzení')
    if (not hdo['valid'] or hdo['expiry']-now<=5*3600):
        alert('hdo_validity','ČEZ HDO: rozvrh chybí, je neplatný nebo jeho platnost skončí do 5 hodin. Načtěte nová data. Platné aktuální senzory NT mohou dál řídit nabíjení.')
    if enabled and hdo['conflict']:alert('hdo_conflict','ČEZ HDO: rozvrh nebo časy nesouhlasí s aktuálními senzory. Nabíjení se řídí stavem NT a zbývajícím časem; budoucí plán je omezen.')
    sale=journal(get(SALE)); salephase=sale.get('p','idle' if get(SALE) in ('','unknown') else 'error')
    phase=db.setdefault('phase','idle')
    prices={} if central else price_data(s)
    allblocks=([dict(start=w['start'],end=w['end'],avg=w['avg'],key=str(int(w['start']))+'-'+str(int(w['end']))) for w in ai['windows'] if w['mode']=='sell'] if ai else blocks(prices,now));r['blocks']=allblocks
    r['ai']=ai or {}
    future=[b for b in allblocks if b['end']>now]
    qualifying=[b for b in future if b['avg']>=cfg('min_cena',7) and b['key'] not in db.get('done',{})]
    qualifying.sort(key=lambda b:b['start'])
    chosen=qualifying[0] if qualifying else None
    hysteresis=max(1,cfg('hystereze_prodeje',10))
    resume_soc=effective_min+(0 if ai else hysteresis)
    owned=db.get('sale')
    if central:
        for e in ('input_boolean.domacnost_nizky_tarif','input_boolean.fve_prodej_zapnuto','input_boolean.fve_prodej_plan','input_boolean.nabijeni_auta_nizky_tarif'):
            put(e,'off','Centrální STOP – zákaz nových režimů')
    if cmd in ('batt_stop','stop_home'):
        put(ENABLE,'off','Ruční STOP baterie');enabled=False;auto_enabled=False;schedule_enabled=False;manual_window=False
        put('input_boolean.nt_baterie_plan_zapnuto','off','Ruční STOP baterie')
        if cmd=='batt_stop':r['command']='tick'
    if cmd=='sale_start' and owned:
        db['manual_pending']=True;r['command']='sale_stop'
    if owned:
        r['blocks']=allblocks if any(b['key']==owned['key'] for b in allblocks) else allblocks+[owned]
        battery_soc=num(SOC)
        if not central:
            reserve=effective_min;eff=cfg('ucinnost',90)/100
            usable=max((battery_soc-reserve)*cfg('kapacita',50)/100,0)*eff if battery_soc is not None else None
            load=max(num('sensor.deye_stridac_load_ups_power',0),0)/1000
            r['metrics']=dict(next_block=owned,sale_kwh=round(usable,2) if usable is not None else None,sale_minutes=round(min(max(owned['end']-now,0)/60,usable/(cfg('prodej_kw',4.8)+load)*60)) if usable is not None else None)
            charge_target=next((b for b in qualifying if b['start']>=owned['end']),None)
            windows=charging_windows(hdo,now,charge_target['start'],margin,[owned]+[b for b in allblocks if b['avg']>=cfg('min_cena',7)]) if charge_target else []
            r['metrics'].update(charge_windows=windows,charge_for_block=charge_target,plan_source=hdo['source'],margin_minutes=margin,target_soc=99,requested_kw=cfg('nabijeni_kw',3),manual_windows=[dict(start=max(now,scheduled_start),end=scheduled_end)] if schedule_enabled and scheduled_end>max(now,scheduled_start)>0 else [])
            active_sale=policy.active(ai or {},now)
            desired=int(min(cfg('prodej_kw',4.8),active_sale.get('power',owned['power']/1000))*1000)
            if salephase=='run' and not block and cmd not in ('sale_stop','batt_stop','stop_home','sale_start') and auto_enabled and not manual_window and now<owned['end'] and desired!=owned['power']:
                put(EXPORT,desired,'Změna uživatelského limitu prodeje v aktivním bloku')
                if equal(get(EXPORT),desired):owned['power']=desired
        # Ownership survives HA restart; complete restore in original sale engine first.
        put(MARK,json.dumps(owned,separators=(',',':')),'Obnova vlastnictví prodeje')
        if salephase!='idle':db['sale_seen']=True
        should_stop=(bool(block) or not auto_enabled or manual_window or cmd in ('sale_stop','stop_home','batt_stop') or db.get('manual_pending') or now>=owned['end'] or (ai and effective_min>owned.get('min',0) and battery_soc is not None and battery_soc<=effective_min))
        if should_stop:r['command']='sale_stop'
        elif salephase=='idle' and not db.get('sale_seen'):r['command']='sale_start'
        if salephase=='idle' and (db.get('sale_seen') or should_stop):
            if not should_stop and get('input_text.fve_prodej_duvod').strip()=='Dosaženo minimální SOC' and now<owned['end']:
                db.setdefault('recharge',{})[owned['key']]=owned['end']
            else:
                db.setdefault('done',{})[owned['key']]=now
                db.setdefault('recharge',{}).pop(owned['key'],None)
            db.pop('sale',None);db.pop('sale_seen',None)
            # Replace pending marker restoration with clear.
            r['actions']=[a for a in r['actions'] if a['entity']!=MARK]
            put(MARK,'{}','Prodej ukončen a původní řadič obnovil SOC')
            if db.pop('manual_pending',False):r['command']='sale_start'
            else:r['command']='stop_home' if cmd=='stop_home' else 'tick'
            return finish('Prodej bloku ukončen – původní řadič obnovil nastavení')
        if get('sensor.current_sell_electricity_price_15min') in ('unknown','unavailable'):alert('price','Chybí aktuální výkupní cena. Běžící prodej dokončí dříve vybraný blok podle uloženého průměru a limitu SOC.')
        if get(NT) not in ('on','off'):alert('nt','Nedostupná data NT. Nové nabíjení je blokováno.')
        return finish('Prodej drahého bloku – '+('ukončuji a obnovuji nastavení' if should_stop else 'hlídám konec bloku a minimální SOC'))
    # Stale ownership marker is unsafe: do not infer a new owner or clear live sale.
    if journal(get(MARK)):
        alert('ownership','Nesoulad žurnálu baterie a prodeje; automatika baterie čeká na kontrolu.')
        return finish('CHYBA: nesoulad uloženého vlastnictví prodeje')
    if central:
        if phase in ('prepare','charge','adjust'):db['phase']=phase='restore_disable'
        if phase.startswith('restore'):return restore_charge(phase)
        return finish('Centrální STOP – všechny nové starty blokovány; ověřuji ukončení')
    if auto_enabled and not manual_window and not future and (not ai or not ai.get('windows')):alert('price','Chybí souvislá aktuální cenová data. Nové automatické nabíjení/prodej čeká.')
    if enabled and get(NT) not in ('on','off'):alert('nt','Chybí stav NT. Automatické nabíjení je blokováno; ruční časový plán může pokračovat bez znalosti tarifu.')
    soc=num(SOC)
    nt=hdo['nt']
    if not hdo['live_fresh'] and auto_enabled and not manual_window:alert('nt_stale','HDO: neaktuální tarif nebo zbývající čas; automatické nabíjení blokováno.')
    if manual_window and not nt:alert('manual_tariff','Ruční plán nabíjí mimo potvrzený nízký tarif (VT nebo neznámý tarif). Nabíjení podle vašeho nastavení pokračuje.')
    remaining=hdo['remaining'] if hdo['remaining'] is not None else -1
    if auto_enabled and not manual_window and nt and remaining<0:alert('duration','Chybí zbývající čas NT. Automatické nabíjení čeká; ruční plán zůstává nezávislý.')
    carj=journal(get('input_text.auto_rizeni_zurnal'))
    car_requested=(guard['car_present'] or cmd in ('NT','Grid','FVE'))
    # Reserve conservatively whenever car is enabled; also before command and for physical charging.
    car_priority=(car_requested or carj.get('m') in ('NT','Grid','FVE') or num('sensor.myenergi_wallbox1_power_charging',0)>100 or get('sensor.myenergi_zappi_24038085_plug_status')=='Charging')
    kw=min(cfg('plan_kw',3) if manual_window else cfg('nabijeni_kw',3),3 if car_priority else 15)
    if ai and not manual_window:
        planned_charge=next((w for w in ai.get('windows',[]) if w['mode']=='charge' and w['start']<=now<w['end']),None)
        if planned_charge is not None and not (pref.dynamic(s) or (pref.state(s,pref.POWER)==pref.LEGACY and pref.state(s,pref.CHARGE)==pref.MAX_SALE)):kw=min(kw,max(0,number(planned_charge.get('power'),kw)))
    power=int(kw*1000)
    # Round down to the actual entity step. Never round a cap upward.
    def rounded(e,v):
        a=attr(e);step=number(a.get('step'),1)
        return math.floor(v/step)*step if step>0 else v
    values={prog(i,'power'):rounded(prog(i,'power'),power) for i in range(1,7)}
    values.update({prog(i,'soc'):target for i in range(1,7)})
    values[TOU]='Week';values[GRID]='on'
    values.update({prog(i,'charging'):'Grid' for i in range(1,7)})
    timer=energy_charge.enabled(s,energy_charge.TIMER)
    timer_error=False
    active_window=next((w for w in (ai or {}).get('windows',[]) if w['mode']=='charge' and w['start']<=now<w['end']),None)
    if timer:
        start=scheduled_start if manual_window else active_window['start'] if active_window else now
        end=scheduled_end if manual_window else min(active_window['end'] if active_window else float('inf'),(hdo['current_end'] or now)-margin*60)
        # Freeze the start of the active interval; never extend its expiry silently.
        if phase in ('prepare','adjust','charge') and db.get('timer_window'):
            start=db['timer_window'][0];end=min(end,db['timer_window'][1]);db['timer_window'][1]=end
        layout=energy_charge.time_layout(start,end,now)
        if layout is None:timer_error=True
        else:
            for i,(t,charging) in enumerate(layout,1):
                values[prog(i,'time')]=t;values[prog(i,'charging')]=charging
                values[prog(i,'soc')]=99 if charging=='Grid' else number(db.get('snapshot',{}).get(prog(i,'soc'),get(prog(i,'soc'))),target)
            if not any(v=='Grid' for _,v in layout):timer_error=True
    signature=json.dumps(values,sort_keys=True)
    valid_soc=soc is not None and 0<=soc<=100 and fresh(SOC,300)
    manual_sale=(get('input_boolean.fve_prodej_zapnuto')=='on' or salephase!='idle' or cmd=='sale_start')
    active=chosen and chosen['start']<=now<chosen['end']
    recycle=bool(active and chosen['key'] in db.get('recharge',{}))
    if active and valid_soc and soc<=effective_min:
        db.setdefault('recharge',{})[chosen['key']]=chosen['end'];recycle=True
    sale_ready=bool(active and valid_soc and soc>effective_min and (not recycle or soc>=resume_soc))
    in_sale_window=any(b['start']<=now<b['end'] and b['avg']>=cfg('min_cena',7) for b in allblocks)
    if manual_window and valid_soc and soc>=target:db['manual_done']=manual_key
    want_charge=not (manual_window and db.get('manual_done')==manual_key) and enabled and (manual_window or (nt and remaining>margin)) and valid_soc and soc<target and (manual_window or (auto_enabled and chosen is not None and (not in_sale_window or (recycle and not sale_ready)))) and not manual_sale
    if ai and not manual_window:
        planned=next((w for w in ai['windows'] if w['start']<=now<w['end']),{})
        want_charge=auto_enabled and planned.get('mode')=='charge' and nt and remaining>margin and valid_soc and soc<target and not manual_sale
    if timer and active_window and not manual_window and valid_soc:
        charge_key=str(active_window['start'])+':'+str(active_window['end'])+':'+str(target)
        if soc>=target:db['charge_done']=charge_key
        if db.get('charge_done')==charge_key:want_charge=False
    if guard['pause_battery'] or timer_error or (phase in ('prepare','charge','adjust') and bool(db.get('timer_window'))!=timer):
        want_charge=False
    if block and not manual_window:
        want_charge=False
        sale_ready=False
    # Forecast uses known valid NT windows; current recharge is allowed inside the sale block.
    eff=cfg('ucinnost',90)/100; cap=cfg('kapacita',50); min_soc=effective_min
    charge_target=next((b for b in qualifying if b['start']>now),None)
    if recycle and not sale_ready:charge_target=chosen
    deadline=scheduled_end if manual_window else charge_target['end'] if recycle and not sale_ready else charge_target['start'] if charge_target else now
    excluded=[b for b in allblocks if b['avg']>=cfg('min_cena',7) and not (recycle and not sale_ready and b['key']==chosen['key'])]
    windows=charging_windows(hdo,now,deadline,margin,excluded) if charge_target else []
    if schedule_enabled and scheduled_end>now and scheduled_end>scheduled_start>0:
        display_manual=[dict(start=max(now,scheduled_start),end=scheduled_end)]
    else:display_manual=[]
    if manual_window:windows=display_manual
    estimate_target=min(target,resume_soc) if recycle and not manual_window else target
    if recycle and resume_soc>99:alert('hysteresis','Minimum SOC + hystereze přesahuje 99 %. Automatické nabíjení nemůže dosáhnout prahu obnovení prodeje; upravte parametry.')
    hours=sum((w['end']-w['start'])/3600 for w in windows)
    available=energy_charge.estimate(s,req.get('charge_model',{}),now,kw,hdo=hdo)
    available_kw=available['available_kw']
    if available.get('bms_kw')==0:want_charge=False
    if active_window and active_window.get('weekly_charge') and active_window.get('reserve_charge') and get('input_boolean.nt_baterie_nt_do99')!='on' and not manual_window:
        if not available['weekly_due'] or (valid_soc and soc>=available['weekly']['target']):want_charge=False
    add=min(max(estimate_target-(soc or 0),0)*cap/100,available_kw*hours*eff) if valid_soc else None
    usable=max(((soc or 0)-min_soc)*cap/100+(add or 0),0)*eff if valid_soc else None
    load=max(num('sensor.deye_stridac_load_ups_power',0),0)/1000
    sell_kw=cfg('prodej_kw',4.8)
    if ai and active:
        w=next((w for w in ai.get('windows',[]) if w['mode']=='sell' and w['start']<=now<w['end']),None)
        if w is not None:sell_kw=min(sell_kw,max(0,number(w.get('power'),sell_kw)))
    r['metrics']=dict(charge_kwh=round(add,2) if add is not None else None,
        soc_at_sale=round(min(estimate_target,(soc or 0)+(add or 0)/cap*100),1) if valid_soc else None,
        sale_kwh=round(usable,2) if usable is not None else None,
        sale_minutes=round(min(180,usable/(sell_kw+load)*60)) if usable is not None and sell_kw+load>0 else None,
        requested_kw=kw,charge_availability=available,available_kw=available_kw,car_priority=car_priority,next_block=chosen,charge_for_block=charge_target,charge_windows=windows,manual_windows=display_manual,
        target_soc=estimate_target,margin_minutes=margin,plan_source=hdo['source'],resume_soc=resume_soc,recharging_for_sale=recycle and not sale_ready,
        can_reach_target=(soc+available_kw*hours*eff/cap*100>=estimate_target) if valid_soc else None,
        blocked_by_manual_sale=manual_sale,
        estimated_charge_end=(windows[0]['start']+max(estimate_target-soc,0)*cap/100/(available_kw*eff)*3600) if valid_soc and len(windows)==1 and available_kw>0 and eff>0 and max(estimate_target-soc,0)*cap/100<=available_kw*hours*eff else None,
        estimated_profit_per_kwh=round(chosen['avg']-cfg('nakup_cena',3.5)/(eff*eff),2) if chosen else None)
    if phase in ('prepare','charge','adjust') and want_charge:
        db['charge_owner']='manual' if manual_window else 'ai'
    if phase in ('prepare','charge','adjust') and not want_charge:
        db['phase']='restore_disable';phase='restore_disable'
        if cmd=='sale_start':db['manual_pending']=True
    if phase.startswith('restore'):return restore_charge(phase)
    if phase=='idle' and want_charge:
        # Reject unsupported or unavailable controls before capturing or changing anything.
        for e in CONTROLS+(TIMES if timer else []):
            a=attr(e);value=get(e)
            if value in ('unknown','unavailable',''):
                alert('controls','Nedostupné ovládání '+e);return finish('Čekám na '+e)
            if e in TIMES:
                try:dt.time.fromisoformat(value)
                except (TypeError,ValueError):return finish('CHYBA časového programu '+e)
            if e.startswith('number.') and (num(e) is None or not number(a.get('min'),-1e9)<=values[e]<=number(a.get('max'),1e9)):
                return finish('CHYBA rozsahu '+e)
            if e.startswith('select.') and values[e] not in a.get('options',[]):
                return finish('CHYBA dostupných voleb '+e)
        if any(get(prog(i,'charging'))!='Disabled' for i in range(1,7)):
            alert('baseline','Před převzetím řízení musí být původní Program 1–6 Charging Disabled. Jiný plán nabíjení nelze bezpečně převzít.')
            return finish('Čekám: jiný program má povoleno Grid/Generator nabíjení')
        db['charge_owner']='manual' if manual_window else 'ai'
        db['snapshot']={e:get(e) for e in CONTROLS+(TIMES if timer else [])};
        if timer:db['timer_window']=[start,end]
        db['snapshot_time']=now;db['snapshot_active']=True
        db['phase']='prepare';db['started']=now;db.pop('last_charge',None);db['signature']=signature;phase='prepare'
        # Saved atomically by main() BEFORE HA gets the first write instruction.
    if phase in ('prepare','adjust'):
        if timer and any(get(prog(i,'charging')) not in ('Disabled',values[prog(i,'charging')]) for i in range(1,7)):
            db['phase']='restore_disable';return finish('CHYBA časového programu – neočekávaný režim')
        # Configuration first; Grid allowed only on a subsequent confirmed tick.
        base={e:v for e,v in values.items() if e not in [prog(i,'charging') for i in range(1,7)]}
        if timer and any(not equal(get(e),v) for e,v in base.items()) and any(get(prog(i,'charging'))!='Disabled' for i in range(1,7)):
            for i in range(1,7):put(prog(i,'charging'),'Disabled','Před změnou časů nebo výkonu zakázat Grid')
            return finish('Čekám na vypnutí Grid před změnou nastavení')
        if targets(base,'Příprava nabíjení / priorita auta'):
            if targets({prog(i,'charging'):values[prog(i,'charging')] for i in range(1,7)},'Povolení nabíjení po potvrzení výkonu, SOC a času'):
                db['phase']='charge';db['signature']=signature;db['started']=now
        if now-db.get('started',now)>300:
            alert('prepare','Nabíjení baterie: nastavení nebylo potvrzeno do 5 minut. Ukončuji a obnovuji programy.')
            db['phase']='restore_disable';put(ENABLE,'off','Chyba přípravy');put('input_boolean.nt_baterie_plan_zapnuto','off','Chyba přípravy')
        return finish('Připravuji nabíjení – čekám na potvrzení nastavení střídače')
    if phase=='charge':
        if db.get('signature')!=signature:
            db['phase']='adjust';db['started']=now
            if timer:
                for i in range(1,7):put(prog(i,'charging'),'Disabled','Časová pojistka – nejprve zakázat Grid')
                return finish('Měním nabíjecí nastavení – Grid nejprve vypnut')
            # Apply cap before returning control to car core in THIS invocation.
            targets({prog(i,'power'):values[prog(i,'power')] for i in range(1,7)},'Změna výkonu / přednost auta')
            return finish('Upravuji výkon před spuštěním auta / změnou nastavení')
        if timer and any(not equal(get(e),v) for e,v in values.items()):
            db['phase']='restore_disable'
            put(ENABLE,'off','Časová pojistka – nesoulad nastavení');put('input_boolean.nt_baterie_plan_zapnuto','off','Časová pojistka – nesoulad nastavení')
            for i in range(1,7):put(prog(i,'charging'),'Disabled','Nesoulad časové pojistky – ukončit nabíjení')
            return finish('CHYBA časové pojistky – nastavení se změnilo')
        measured=num(BP)
        confirmed=measured is not None and measured<-100 and fresh(BP)
        if confirmed:db['last_charge']=now
        if now-db.get('last_charge',db.get('started',now))>300:
            alert('nocharge','Nabíjení není potvrzeno záporným Battery Power déle než 5 minut. Ukončuji a obnovuji programy.')
            db['phase']='restore_disable';put(ENABLE,'off','Nabíjení nepotvrzeno');put('input_boolean.nt_baterie_plan_zapnuto','off','Nabíjení nepotvrzeno')
        if confirmed and -measured>power+500:
            alert('excess','Battery Power překračuje požadovaný výkon o více než 500 W. Program Power zřejmě neomezuje nabíjení; ověřte střídač. Automatika nemění limit 280 A.')
        return finish((f'Dobíjím pro obnovení prodeje při {resume_soc:g} % SOC – ' if recycle and not manual_window else 'Ruční plán – ' if manual_window else '')+('Nabíjení potvrzeno' if confirmed else 'Čekám na skutečné nabíjení')+(' – rezerva pro auto, požadavek nejvýše 3 kW' if car_priority else ''))
    if not enabled:return finish('Centrální STOP – všechny nové starty blokovány; ověřuji ukončení' if central else 'Vypnuto – původní režimy auta/domácnosti/prodeje fungují dál')
    if guard['pause_battery']:return finish('Nabíjení baterie pozastaveno – přednost auta, omezení výkonu nebylo potvrzeno')
    if manual_sale:return finish('Čekám – přednost má původní FVE Prodej')
    if timer_error and enabled and (manual_window or active_window):return finish('Čekám: nelze bezpečně vytvořit časový program Deye')
    if not valid_soc:return finish('Čekám na dostupné a aktuální SOC baterie')
    if auto_enabled and not manual_window and sale_ready:
        if get('switch.deye_stridac_export_surplus')!='on':
            alert('export','Export Surplus není zapnutý. Prodej bloku se nespustí.');return finish('Čekám na povolený Export Surplus')
        ex=num(EXPORT)
        if ex is None:return finish('Čekám na aktuální exportní limit pro jeho zálohu')
        # Original sale engine owns SOC and export; no second writer.
        owned=dict(end=chosen['end'],start=chosen['start'],avg=chosen['avg'],key=chosen['key'],min=min_soc,power=int(sell_kw*1000),restore=ex)
        db['sale']=owned;db['sale_seen']=False
        put(MARK,json.dumps(owned,separators=(',',':')),'Převzetí prodeje bloku existujícím řadičem')
        r['command']='sale_start'
        return finish('Zahajuji drahý blok přes společný řadič; nejprve ukončení auta/domácnosti')
    if auto_enabled and not manual_window and block:return finish(block)
    if auto_enabled and not manual_window and recycle:return finish(f'Čekám na SOC {resume_soc:g} % pro obnovení prodeje; dobíjení jen při NT s dostatkem času')
    if manual_window:
        if db.get('manual_done')==manual_key:return finish(f'Ruční plán – dosažen cíl {target:g} %, čekám do konce plánu')
        if not nt:return finish('Ruční plán – mimo NT, upozornění odesláno')
        return finish('Ruční plán – čekám na zbývající čas NT / platná data')
    if schedule_enabled and not auto_enabled:return finish('Ruční plán – čekám na začátek' if now<scheduled_start else 'Ruční plán skončil / zkontrolujte začátek a konec')
    if in_sale_window:return finish('Prodejní blok – nabíjení baterie pozastaveno do jeho konce')
    if ai:return finish(ai.get('reason','Čekám podle plánu')+' – '+('nabíjení později' if any(w['mode']=='charge' and w['start']>now for w in ai['windows']) else 'energii rezervuji / čekám na výhodný úsek'))
    if not chosen:return finish('Čekám na úplný budoucí 3h blok s průměrem nad limitem')
    if soc>=99:return finish('Baterie nabita na 99 % – čekám na prodejní blok')
    if not nt:return finish('Čekám na nízký tarif; budoucí prodejní blok je vybraný')
    return finish('Čekám na dostatek zbývajícího NT / platná data')
