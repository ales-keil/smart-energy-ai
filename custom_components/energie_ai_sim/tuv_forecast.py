"""Pure two-tank thermal and electrical budget, analysis only, no device I/O."""
import copy
import datetime as dt
import math
import time
from .tuv_config import active,validate,circulation_thresholds
from .fields import MAPPED
from .compare import POWER, measured,state,digest,n
from .engine import energy_forecast
from .engine.learning_quality import physical,coherent,number
from .engine.energy_coordination import planning_priority
from .setup_sources import parse_intervals

HEAT_CAPACITY=.001163 # kWh / litre / kelvin; lumped water estimate, not tank calibration
EPS=1e-8

def power(s,key,now,signed=False):
    row=s.get(key,{});unit=row.get('attributes',{}).get('unit_of_measurement')
    if unit not in ('W','kW'):return None
    scale=1000 if unit=='kW' else 1
    v=physical(s,key,now,(unit,),-100000/scale if signed else 0,100000/scale)
    return (v[0]*scale/1000,v[1]) if v is not None else None

def relay(s,key,now):
    row=s.get(MAPPED[key],{});stamp=number(row.get('reported'))
    if row.get('state') not in ('on','off') or stamp is None or not 0<=now-stamp<=180:return None
    return row['state']=='on',stamp

def device_power(s,key,sw,now,opts):
    if not opts.get('entities',{}).get(key):
        # Optional meter: zero *credit* in the measured budget even when ON.
        # Do not subtract a nominal load from the house or reclaim it from grid.
        return (0.,sw[1]) if sw is not None else None
    p=power(s,MAPPED[key],now)
    if p is None or sw is None or not coherent(p,sw):return None
    if sw[0]!=(p[0]>0):return None
    return p

def observe(s,now,o,cfg):
    """Current evidence must not infer curtailed PV or reclaim battery energy."""
    if not active(o):return dict(available=False,reason='Dvoubojlerový modul vypnutý')
    try:q=validate(o)
    except ValueError as exc:return dict(available=False,reason=str(exc))
    t1=physical(s,MAPPED['water'],now,('°C','C'),0,100)
    t2=physical(s,MAPPED['water2'],now,('°C','C'),0,100)
    b1,pump=relay(s,'heater_switch',now),relay(s,'pump_switch',now)
    hp=device_power(s,'heater',b1,now,o);pp=device_power(s,'pump_power',pump,now,o)
    pv=power(s,POWER['pv'],now);house=power(s,POWER['house'],now)
    grid=power(s,POWER['grid'],now,True);bat=power(s,POWER['battery'],now,True)
    car=power(s,POWER['car'],now) if o.get('wallbox') else (0.,now)
    rows=[t1,t2,b1,pump,hp,pp,pv,house,grid,bat,car]
    if any(v is None for v in rows) or not coherent(*[pv,house,grid,bat,hp,pp,car]):
        roles=('water','water2','heater_switch','pump_switch','heater','pump_power','pv','house','grid','battery','car')
        missing=[o.get('entities',{}).get(k) or k for k,v in zip(roles,rows) if v is None]
        detail=('Ověř stav, jednotku a čas hlášení – '+', '.join(missing)) if missing else 'Časy měření výkonů se příliš liší'
        return dict(available=False,reason=detail)
    if hp[0]+pp[0]+car[0]>house[0]+EPS:
        return dict(available=False,reason='Neslučitelná měřicí hranice domu, TUV a auta')
    if t1[0]>q['tuv_b1_max'] or t2[0]>q['tuv_b2_max']:
        return dict(available=False,reason='Naměřená teplota překračuje nastavené maximum',t1=t1[0],t2=t2[0])
    base=max(0.,house[0]-hp[0]-pp[0]-car[0])
    actual=max(0.,min(pv[0]-base-car[0],-grid[0]+hp[0]+pp[0])-q['margin_kw'])
    if grid[0]>EPS or bat[0]>EPS:actual=0.
    heater_measured=bool(o.get('entities',{}).get('heater'));pump_measured=bool(o.get('entities',{}).get('pump_power'))
    interlock=q['tuv_b2_type']=='element' or not pump[0] or b1[0]
    if not interlock:actual=0.
    return dict(available=True,reason='Platný okamžitý rozpočet, nikoli povel' if interlock else 'Cirkulace bez B1: nutné ukončit',at=now,t1=t1[0],t2=t2[0],
                heater_on=b1[0],pump_on=pump[0],heater_kw=hp[0] if heater_measured else None,pump_kw=pp[0] if pump_measured else None,
                heater_measured=heater_measured,pump_measured=pump_measured,
                heater_estimated_kw=q['heater_kw'] if b1[0] and not heater_measured else None,
                pump_estimated_kw=q['tuv_pump_w']/1000 if pump[0] and not pump_measured else None,
                interlock_ok=interlock,
                pv_kw=pv[0],base_house_kw=base,car_kw=car[0],grid_kw=grid[0],battery_kw=bat[0],
                available_kw=actual,car_pending=planning_priority({},s,now) or any(cfg.get('enabled',{}).get(k) for k in ('auto_nt','auto_fve','auto_grid')))

def allowed(q,stamp):
    spans=parse_intervals(q['tuv_windows'])
    if not spans:return True
    local=dt.datetime.fromtimestamp(stamp,n.TZ);minute=local.hour*60+local.minute
    return any(a<=minute<b if a<b else minute>=a or minute<b for a,b in spans)

def target_time(day,minute):
    return dt.datetime.combine(day,dt.time(int(minute)//60,int(minute)%60),n.TZ).timestamp()

def state_for_slot(baseline,stamp,initial_soc):
    ws=baseline.get('windows',[])
    earlier=[w for w in ws if w['end']<=stamp]
    before=earlier[-1].get('end_soc',initial_soc) if earlier else initial_soc
    w=next((x for x in ws if x['start']<=stamp<x['end']),{})
    end=w.get('end_soc',before)
    vals=[x for x in (before,end) if type(x) in (int,float) and math.isfinite(x)]
    return w,min(vals) if vals else None

def thermal(q,s,now,model,baseline,observation,stable_seconds=0):
    """Reserve each solar joule once; transfer only subtracts B1/adds B2.
    Forecast envelope may include historical TUV load, never subtract invented
    historical heat. Current verified loads are removed from aggregate once.
    """
    ob=observation
    if not ob.get('available'):return dict(complete=False,reason=ob['reason'],slots=[],forecast_only=True)
    if not baseline.get('windows') or not baseline.get('horizon_end',0)>now:
        return dict(complete=False,reason='Chybí platný společný cenový horizont',slots=[],forecast_only=True)
    cap1=q['tuv_b1_l']*HEAT_CAPACITY;cap2=q['tuv_b2_l']*HEAT_CAPACITY
    e1=ob['t1']*cap1;e2=ob['t2']*cap2
    opening=e1+e2
    max1=q['tuv_b1_max']*cap1;max2=q['tuv_b2_max']*cap2
    heat_kw=q['heater_kw'];pump_kw=q['tuv_pump_w']/1000
    pump_start,pump_stop=circulation_thresholds(q)
    run={k:dict(on=False,elapsed=0.,pause=q['tuv_'+k+'_pause_s']) for k in ('b1','pump')}
    # Existing device may be on; its past run length is not known. Analysis
    # starts at a hypothetical off boundary; no physical continuation assumed.
    first=int(now//900)*900;end=baseline['horizon_end']
    slots=[];overlay={};blocks=[];checks=[];loss=draw=thermal_in=transfer=ac=pump_ac=0.
    low1=ob['t1'];low2=ob['t2'];initial_soc=n.number(state(s,n.SOC))
    flags=set()
    if not ob.get('interlock_ok',True):flags.add('Pozor: skutečná cirkulace bez potvrzeného B1')
    if (ob.get('heater_on') and not ob.get('heater_measured')) or (ob.get('pump_on') and not ob.get('pump_measured')):
        flags.add('Chybí volitelné měření TUV: běžící příkon zůstává v rozpočtu domu, žádný odhad se neodečítá')
    def confirmed(k):
        seconds=stable_seconds.get(k,0.) if isinstance(stable_seconds,dict) else stable_seconds
        return seconds>=q['tuv_power_confirm_s']
    for stamp in range(first,int(end),900):
        a=max(now,stamp);b=min(stamp+900,end);seconds=b-a
        if seconds<=0:continue
        pred=energy_forecast.predict(model,s,stamp,now)
        # Historical house forecast is an upper envelope, not separate measured
        # TUV accounting. It may over-reserve house power, conservatively.
        if stamp==first:
            solar=ob['pv_kw'];base=ob['base_house_kw'];source='aktuální měření po odečtu TUV a auta'
        else:
            solar=max(0.,pred['pv_kw'])
            base=max(ob['base_house_kw'],pred['house_kw']) if pred.get('house_samples',0)>=3 else ob['base_house_kw']
            source='konzervativní obálka historie a aktuálního domu'
        car=ob['car_kw'];available=max(0.,solar-base-car-q['margin_kw'])
        if stamp==first:available=min(available,ob['available_kw'])
        # No physical reclaim of planned battery/EV reservation in the present.
        if stamp==first and not all(confirmed(k) for k in ('b1','pump','both')):flags.add('Čekání na potvrzení příslušného výkonu FVE')
        if ob['car_pending'] and stamp!=first:flags.add('Budoucí odběr auta je podmíněný; používá se aktuální příkon')
        row=dict(start=a,end=b,pv_kw=solar,house_kw=base,car_kw=car,available_kw=available,
                 heater_kwh=0.,pump_kwh=0.,transfer_kwh=0.,loss_kwh=0.,draw_kwh=0.,
                 thermal_in_kwh=0.,b1_seconds=0.,pump_seconds=0.,priority_seconds=0.,
                 t1_start=e1/cap1,t2_start=e2/cap2)
        w,soc=state_for_slot(baseline,a,initial_soc)
        cursor=a
        while cursor<b-EPS:
            day=dt.datetime.fromtimestamp(cursor,n.TZ).date()
            deadline=target_time(day,q['tuv_evening_minute'])
            # Assess exact deadline; a missing past observation is never called achieved.
            stop=min(b,cursor+60)
            if cursor<deadline<stop:stop=deadline
            secs=stop-cursor;h=secs/3600
            l1=min(e1,q['tuv_loss_b1_kw']*h);l2=min(e2,q['tuv_loss_b2_kw']*h)
            e1-=l1;e2-=l2
            d=min(e1,q['tuv_draw_kw']*h);e1-=d
            row['loss_kwh']+=l1+l2;row['draw_kwh']+=d
            t1=e1/cap1;t2=e2/cap2
            low1=min(low1,t1);low2=min(low2,t2)
            if abs(cursor-deadline)<EPS and not any(x['at']==deadline for x in checks):
                checks.append(dict(at=deadline,t1=t1,t2=t2,met=max(t1,t2)+EPS>=q['water_target']))
            remaining=max(0.,deadline-cursor)/3600
            lead=q['tuv_lead_min']/60
            target=q['water_target']
            # Maintain the evening OR with predicted losses/draw; no guarantee.
            safe1=target+(q['tuv_loss_b1_kw']+q['tuv_draw_kw'])*min(remaining,lead)/cap1
            safe2=target+q['tuv_loss_b2_kw']*min(remaining,lead)/cap2
            comfort_due=cursor<deadline and max(t1-safe1,t2-safe2)<0
            critical=t1<q['tuv_b1_min']+q['tuv_temp_hysteresis']
            priority=q['tuv_priority'] and (critical or comfort_due)
            manual=bool(w.get('manual')) or any(x.get('start',1e30)<stop and x.get('end',0)>cursor for x in baseline.get('manual_reservations',[]))
            ordinary=(w.get('mode') not in ('charge','sell') and
                      (q['tuv_priority_order']=='surplus_first' or soc is not None and soc>=q['summer_soc']))
            permitted=allowed(q,cursor) and not manual and (priority or ordinary)
            # If future car demand is unknown, only explicitly prioritised TUV
            # may compete with planned (not currently measured) car charging.
            if ob['car_pending'] and stamp!=first and not priority:permitted=False
            want_b2=q['tuv_b2_enabled'] and t2<q['tuv_b2_target']-EPS
            goal=min(q['tuv_b1_max'],max(q['tuv_b1_min']+q['tuv_temp_hysteresis'],
                     safe1 if cursor<deadline and t2<safe2 else q['tuv_b1_min']+q['tuv_temp_hysteresis']))
            if q.get('tuv_simple') or want_b2 and not critical and not comfort_due:
                goal=q['tuv_b1_max']
            def ready(k):
                r=run[k];return (r['elapsed']<q['tuv_'+k+'_max_run_s']-EPS if r['on'] else r['pause']>=q['tuv_'+k+'_pause_s'])
            def retain(k,want):
                r=run[k]
                return want or (r['on'] and r['elapsed']<q['tuv_'+k+'_min_run_s'])
            heat=heat_kw*q['tuv_efficiency']/100*h
            start_margin=q['tuv_power_hysteresis_w']/1000
            heater=permitted and ready('b1') and retain('b1',t1<goal-EPS) and e1+heat<=max1+EPS and available+EPS>=heat_kw+(0 if run['b1']['on'] else start_margin)
            if heater and (run['b1']['elapsed']+secs>q['tuv_b1_max_run_s']+EPS or stamp==first and not confirmed('b1')):heater=False
            after=e1+heat if heater else e1
            # Transfer is bounded by equalisation and both individual limits.
            # Preserve B1's evening OR if B2 does not already satisfy it.
            floor=pump_stop
            if cursor<deadline and t2<safe2 and after/cap1>=safe1:floor=max(floor,safe1)
            delta=after/cap1-t2
            required=q['tuv_delta_off'] if run['pump']['on'] else q['tuv_delta_on']
            amount=max(0.,min(q['tuv_transfer_kw']*h,
                              (delta-q['tuv_delta_off'])/(1/cap1+1/cap2),
                              after-floor*cap1,min(max2,q['tuv_b2_target']*cap2)-e2))
            threshold=pump_stop if run['pump']['on'] else pump_start
            pump=heater and permitted and want_b2 and ready('pump') and t1>=threshold and delta>=required and amount>EPS and available+EPS>=heat_kw+pump_kw+(0 if run['pump']['on'] else start_margin)
            # First reach at least one evening target. A colder B2 cannot
            # consume the only achievable comfort target while B1 is warming.
            if pump and (critical or comfort_due):pump=False
            independent=q.get('tuv_b2_type')=='element'
            if independent:
                # The second element draws its own AC energy. It takes no heat from B1.
                amount=pump_kw*h*q['tuv_efficiency']/100
                pump=(permitted and want_b2 and ready('pump') and (heater or t1>=goal-q['tuv_temp_hysteresis'])
                      and e2+amount<=min(max2,q['tuv_b2_target']*cap2)+EPS
                      and available+EPS>=(heat_kw if heater else 0)+pump_kw+(0 if run['pump']['on'] else start_margin))
            if pump and (run['pump']['elapsed']+secs>q['tuv_pump_max_run_s']+EPS or stamp==first and not confirmed('both')):pump=False
            if heater:e1+=heat;row['thermal_in_kwh']+=heat;row['heater_kwh']+=heat_kw*h;row['b1_seconds']+=secs
            if pump:
                if independent:row['thermal_in_kwh']+=amount
                else:e1-=amount;row['transfer_kwh']+=amount
                e2+=amount;row['pump_kwh']+=pump_kw*h;row['pump_seconds']+=secs
            for k,on in (('b1',heater),('pump',pump)):
                r=run[k]
                if on:r.update(on=True,elapsed=r['elapsed']+secs if r['on'] else secs,pause=0.)
                else:
                    if r['on'] and r['elapsed']<q['tuv_'+k+'_min_run_s']:flags.add('Ochrana má přednost před minimální dobou běhu')
                    r.update(on=False,elapsed=0.,pause=secs if r['on'] else r['pause']+secs)
            if priority and (heater or pump):row['priority_seconds']+=secs
            low1=min(low1,e1/cap1);low2=min(low2,e2/cap2)
            cursor=stop
            if abs(cursor-deadline)<EPS:checks.append(dict(at=deadline,t1=e1/cap1,t2=e2/cap2,met=max(e1/cap1,e2/cap2)+EPS>=target))
        used=row['heater_kwh']+row['pump_kwh']
        if used>available*seconds/3600+EPS:raise ValueError('TUV překročilo dostupnou FVE')
        row.update(t1_end=e1/cap1,t2_end=e2/cap2,fve_kwh=used,
                   residual_pv_kw=max(0.,solar-car-used*3600/seconds))
        # Reserve real simulated AC energy exactly once, preserve house load;
        # avoid modelling simultaneous forced sale / NT charge in a TUV quarter.
        overlay[str(stamp)]=dict(pv_kw=row['residual_pv_kw'],house_kw=base,house_source=source)
        if used>EPS:blocks.append((a,b))
        slots.append(row)
        loss+=row['loss_kwh'];draw+=row['draw_kwh'];thermal_in+=row['thermal_in_kwh']
        transfer+=row['transfer_kwh'];ac+=row['heater_kwh'];pump_ac+=row['pump_kwh']
    balance=opening+thermal_in-loss-draw-e1-e2
    if abs(balance)>1e-6:raise ValueError('Nesouhlasí tepelná bilance')
    return dict(complete=True,forecast_only=True,analysis_only=True,slots=slots,overlay=overlay,blocked_trade=blocks,
                heater_kwh=ac,pump_kwh=pump_ac,fve_kwh=ac+pump_ac,transfer_kwh=transfer,
                thermal_in_kwh=thermal_in,loss_kwh=loss,draw_kwh=draw,heat_balance_error_kwh=balance,
                min_b1=low1,min_b2=low2,end_b1=e1/cap1,end_b2=e2/cap2,targets=checks,
                b1_min_risk=low1<q['tuv_b1_min'],b2_min_risk=low2<q['tuv_b2_min'],
                nt_approval_needed=ob['t1']<q['tuv_b1_min'],nt_approved=False,grid_heat_kwh=0.,battery_heat_kwh=0.,
                thermal_model='Ruční výchozí parametry; kvalifikované učení TUV zatím nedostupné' if q['tuv_adaptive'] else 'Ruční parametry',
                pump_start_c=pump_start,pump_stop_c=pump_stop,
                flags=sorted(flags),reason='Modelový plán z FVE; termín není zaručen')

def joint(s,now,o,cfg,model,h,prices,baseline,observation,stable_seconds=0,control=None,learned=None):
    from .compare import calculate
    q=validate(o)
    if control is not None:
        if not control.get('b1_enabled'):return dict(complete=False,forecast_only=True,reason='B1 vypnut',slots=[])
        q=validate(dict(o,tuv_b2_enabled=control.get('b2_mode') in ('AI','Teploty')))
    from .tuv_learning import effective,context
    if learned and learned.get('context')!=context(o,q):learned=None
    q=effective(q,learned,(control or {}).get('b2_mode','AI' if q['tuv_adaptive'] else 'Teploty'))
    result=thermal(q,s,now,model,baseline,observation,stable_seconds)
    result['effective_thermal_parameters']={k:q[k] for k in ('tuv_transfer_kw','tuv_pump_start_below_max','tuv_pump_stop_below_max')}
    if learned and learned.get('enabled') and learned.get('transfer',{}).get('value') is not None and (control or {}).get('b2_mode')=='AI':result['thermal_model']='AI: odhad přenosu ze skutečných intervalů; ostatní parametry ruční'
    if not result.get('complete'):return result
    planning=copy.deepcopy(s)
    planning['__tuv_forecast__']=result.pop('overlay')
    planning['__tuv_blocked_trade__']=result.pop('blocked_trade')
    try:
        # Same planner and constraints as baseline; forecast overlay is local to
        # this invocation, never used for physical or learned measurements.
        p=calculate(planning,now,model,h,prices,deadline=time.monotonic()+8)
        if not p.get('windows') or p.get('horizon_end')!=baseline.get('horizon_end'):
            raise ValueError('Společný plán baterie nemá stejný horizont')
        if any(w.get('mode') in ('charge','sell') and any(w['start']<b and w['end']>a for a,b in planning['__tuv_blocked_trade__']) for w in p['windows']):
            raise ValueError('Společný plán obsahuje konflikt TUV a baterie')
        p['analysis_only']=True
        for w in p['windows']:w['analysis_only']=True
        result.update(battery_plan=p,joint_complete=True,baseline_economics=baseline.get('economic_projection'),
                      joint_economics=p.get('economic_projection'))
    except (ValueError,TimeoutError,KeyError,TypeError) as exc:
        result.update(joint_complete=False,complete=False,reason='Společný plán nepotvrzen: '+str(exc),battery_plan=None)
    return result

def refresh(j,db,s,now,o,cfg,model,h,prices,baseline):
    """Use existing journal transaction and bounded planning cadence.
    A cached future forecast is never presented as current actuator permission.
    """
    if not active(o) or j.runtime_mode!='LIVE':
        j.tuv_cache=None;j.tuv_stability=None
        return dict(enabled=active(o),available=False,reason='Plánování TUV je vypnuté')
    ob=observe(s,now,o,cfg)
    if not ob['available'] or not baseline.get('windows'):
        j.tuv_cache=None;j.tuv_stability=None
        return dict(enabled=True,available=False,reason=ob['reason'] if not ob['available'] else 'Chybí platný plán baterie',observation=ob)
    control=(getattr(j,'tuv_control_context',{}) or {}).get('control')
    q=validate(dict(o,tuv_b2_enabled=control.get('b2_mode') in ('AI','Teploty'))) if control is not None else validate(o)
    learned=getattr(j,'tuv_learning_cache',None)
    if control is not None and not control.get('b1_enabled'):
        j.tuv_cache=None;return dict(enabled=True,available=False,reason='B1 vypnut',observation=ob)
    prior=getattr(j,'tuv_stability',None) or {}
    margin=q['tuv_power_hysteresis_w']/1000
    thresholds=dict(b1=q['heater_kw']+margin,pump=q['tuv_pump_w']/1000+margin,
                    both=q['heater_kw']+q['tuv_pump_w']/1000+2*margin)
    tracking={};stable={}
    for k,threshold in thresholds.items():
        prev=prior.get(k)
        if ob['available_kw']+EPS<threshold:stable[k]=0.;continue
        start=prev['start'] if prev and 0<=now-prev['last']<=60 else now
        tracking[k]=dict(start=start,last=now);stable[k]=now-start
    j.tuv_stability=tracking
    ob['stable_seconds']=stable
    ht=q['tuv_temp_hysteresis'];pw=max(.001,q['tuv_power_hysteresis_w']/1000)
    evidence={k:learned.get(k) for k in ('enabled','context','transfer','cooling','revision')} if learned else None
    sig=digest([q,control,evidence,cfg,prices,baseline.get('horizon_end'),[(w['mode'],int(w['start']//900),int(w['end']//900),w.get('power'),w.get('manual'),w.get('end_soc')) for w in baseline['windows']],
                n.number(state(s,n.SOC)),int(ob['t1']/ht),int(ob['t2']/ht),int(ob['available_kw']/pw),int(ob['car_kw']/pw),
                int(ob['base_house_kw']/pw),int(ob['pv_kw']/pw),ob['heater_on'],ob['pump_on'],ob['car_pending'],{k:v>=q['tuv_power_confirm_s'] for k,v in stable.items()}])
    cached=getattr(j,'tuv_cache',None)
    if not cached or cached['signature']!=sig or not 0<=now-cached['created']<q['tuv_replan_min']*60:
        result=joint(s,now,o,cfg,model,h,prices,baseline,ob,stable,control,evidence)
        if j.storage is not None:
            from .planning_history import write_run,new_id
            from .runtime_audit import redact
            ident=new_id()
            write_run(db,redact(dict(calculation_id=ident,trigger='tuv_forecast',now=now,mode='LIVE',
                      config_revision=j.config_revision,states=s,options=o,mode_config=cfg,model=model,
                      previous_plan=baseline,observation=ob,stable_seconds=stable,tuv_control=control,tuv_learning=evidence,hdo=h,prices=prices,
                      result=result,status='candidate' if result.get('joint_complete') else 'rejected',reason=result['reason'])))
            result['run_id']=ident
        cached=dict(signature=sig,created=now,result=result)
        j.tuv_cache=cached
    return dict(enabled=True,available=True,created=cached['created'],observation=ob,**cached['result'])
