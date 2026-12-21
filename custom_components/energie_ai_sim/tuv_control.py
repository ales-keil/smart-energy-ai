"""TUV decision and narrow, journalled switch transport."""
import asyncio
import copy
import math
import time
from .compare import n,POWER,state,digest
from .fields import MAPPED
from .tuv_config import active,validate,circulation_thresholds
from .tuv_forecast import observe,allowed
from .engine.learning_quality import number
from .engine.energy_coordination import planning_priority

MODES=('Vypnuto','AI','Teploty','Manuál')
ROLES={'b1':'heater_switch','pump':'pump_switch'}
ACK='tuv_live_confirmed'
TIMEOUT=20

def settings(o,data):
    if o.get('tuv_simple'):
        mode=data.get('tuv_b2_mode','Vypnuto') if data.get('tuv_b1_enabled') else 'Vypnuto'
        return dict(b1_enabled=mode!='Vypnuto',b2_mode='Teploty' if mode=='Manuál' else mode)
    default='AI' if o.get('tuv_adaptive') else 'Teploty'
    mode=data.get('tuv_b2_mode',default if o.get('tuv_b2_enabled') else 'Vypnuto')
    return dict(b1_enabled=data.get('tuv_b1_enabled',True) is True,
                b2_mode=mode if mode in MODES else 'Vypnuto')

def control_config(o,data,mode=None):
    value=settings(o,data)['b2_mode'] if mode is None else mode
    return validate(dict(o,tuv_b2_enabled=value!='Vypnuto'))

def recovery(data):
    rows=data.get('tuv_owned',{})
    if not isinstance(rows,dict) or set(rows)-set(ROLES):raise ValueError('Neplatný TUV recovery')
    for role,row in rows.items():
        if not isinstance(row,dict) or not isinstance(row.get('entity'),str) or not row['entity'].startswith('switch.') or not row['entity'][7:] or not all(c.isalnum() or c in '._' for c in row['entity']):
            raise ValueError('Neplatná identita TUV recovery')
        if row.get('want') not in ('on','off') or any(number(row.get(k)) is None for k in ('started','sent')):
            raise ValueError('Neplatný stav TUV recovery')
    if len({x['entity'] for x in rows.values()})!=len(rows):raise ValueError('Duplicitní TUV recovery')
    return rows

def hdo(raw,t,o):
    h=n.hdo_info(raw,t)
    if o.get('hdo_source')=='manual' or not h.get('valid') or h.get('conflict') or state(raw,n.NT) not in ('on','off'):
        return None
    if not all(0<=t-(number(raw.get(k,{}).get('reported')) or -1e20)<=180 for k in (n.NT,n.DUR)):
        return None
    return h

def tariff(raw,t,o):
    h=hdo(raw,t,o)
    if not h or state(raw,n.NT)!='on' or not h.get('nt') or not (h.get('current_end') or 0)>t:return None
    return next((w['end'] for w in h['calendar_intervals'] if w['tariff']=='NT' and w['start']<=t<w['end']),None)

def offer(q,ob,raw,t,o,revision,buy):
    h=hdo(raw,t,o)
    if not h or not ob.get('available') or ob['t1']>=q['tuv_b1_min']:return None
    if ob.get('available_kw',0)>=q['heater_kw']:return None
    window=next((w for w in h['calendar_intervals'] if w['tariff']=='NT' and w['end']>t and w['start']<=t+q['tuv_nt_notice_min']*60),None)
    if not window:return None
    begin,end=window['start'],window['end']
    cap=min(end-max(begin,t),q['tuv_nt_approval_min']*60,q['tuv_b1_max_run_s'])
    if begin<=t:
        if tariff(raw,t,o)!=end:return None
        cap=min(cap,h['current_end']-t)
    if cap<=0:return None
    start,_=circulation_thresholds(q)
    can_pump=q['tuv_nt_target']>start and ob['t2']<q['tuv_b2_target']
    return dict(id=digest(['tuv_nt',begin,end,revision]),nt_start=begin,nt_end=end,max_seconds=cap,
                target=q['tuv_nt_target'],circulation_possible=can_pump,
                max_b1_kwh=q['heater_kw']*cap/3600,
                max_with_pump_kwh=(q['heater_kw']+q['tuv_pump_w']/1000)*cap/3600,
                buy_kc=buy)

def quick_heat(q,ob,mem,t):
    # Explicit, temporary heat. A circulation request includes B1 until B2 reaches its target.
    def ready(role,on):
        clock=mem.get('timers',{}).get(role,{})
        if on:return t-clock.get('on',t)<q['tuv_'+role+'_max_run_s']
        return t-clock.get('off',-1e20)>=q['tuv_'+role+'_pause_s']
    first=mem.get('quick_b1',0)>t
    second=mem.get('quick_b2',0)>t and ob['t2']<q['tuv_b2_target']
    pump=q['tuv_b2_type']=='pump'
    b1=(first or second and pump) and ob['t1']<q['tuv_b1_max'] and ready('b1',ob['heater_on'])
    b2=second and ready('pump',ob['pump_on'])
    if pump:
        start,floor=circulation_thresholds(q)
        delta=q['tuv_delta_off'] if ob['pump_on'] else q['tuv_delta_on']
        hot=ob['t1']>floor if ob['pump_on'] else ob['t1']>=start
        b2=b2 and b1 and ob['heater_on'] and hot and ob['t1']-ob['t2']>delta
    return dict(b1=b1,pump=b2,source='Manuál' if b1 or b2 else None,
                reason='Ruční dohřev · předehřev B1' if pump and second and b1 and not b2 else 'Ruční dohřev' if b1 or b2 else 'Ruční dohřev – dosažen cíl nebo ochranná pauza')

def decide(q,ob,control,memory,t,nt_end=None,blocked=False):
    """Common pure decision for production, no service call or fake sensor.
    OFF is immediate; minimum runtime is subordinate to all safety limits.
    """
    result=dict(b1=False,pump=False,source=None,reason='Čekám na podmínky')
    def stop(why):return dict(result,reason=why)
    if blocked or not ob.get('available'):return stop(ob.get('reason') if not ob.get('available') else 'STOP / souběh jiného řadiče')
    quick=bool(memory.get('quick_b1') or memory.get('quick_b2'))
    if not quick and not control['b1_enabled']:return stop('B1 vypnut')
    if ob.get('interlock_ok') is False:return stop('Cirkulace bez B1')
    t1,t2=ob['t1'],ob['t2'];start,floor=circulation_thresholds(q)
    if t1>q['tuv_b1_max'] or t1==q['tuv_b1_max'] and q.get('tuv_b2_type')!='element' or t2>q['tuv_b2_max']:return stop('Teplotní ochrana')
    if not allowed(q,t):return stop('Mimo povolené časové okno')
    req=memory.get('manual_b1');p_req=memory.get('manual_pump');approval=memory.get('approval')
    manual=bool(req and t<req['end'] and t1<q['tuv_manual_target'])
    nt=bool(approval and t<approval['end'] and nt_end and t<nt_end and nt_end==approval['nt_end']
            and t1<q['tuv_nt_target'])
    # Never use battery discharge to heat; physical confirmed NT required.
    if ob['battery_kw']>1e-8:return stop('Vybíjení baterie')
    if quick:return quick_heat(q,ob,memory,t)
    if nt:
        source='NT';target=q['tuv_nt_target'];budget=float('inf')
    else:
        source='FVE';target=q['tuv_manual_target'] if manual else max(q['tuv_b1_min']+q['tuv_temp_hysteresis'],q['water_target'] if t2<q['water_target'] else q['tuv_b1_min'])
        budget=ob['available_kw']
    mode=control['b2_mode']
    want_pump=(mode in ('AI','Teploty') or mode=='Manuál' and p_req and t<p_req['end']) and t2<q['tuv_b2_target']
    if manual and not (mode=='Manuál' and p_req and t<p_req['end']):want_pump=False
    if nt:want_pump=approval['circulation'] and mode!='Vypnuto' and t2<q['tuv_b2_target']
    if q.get('tuv_ai_pump_blocked'):want_pump=False
    if want_pump and not nt and not manual:target=q['tuv_b1_max']
    # No automatic resumption of a finished/expired manual B1 request this cycle.
    if req and not manual and not nt:return stop('Ruční B1 dokončen')
    if approval and t>=approval.get('start',-1e20) and not nt and not manual:return stop('Kritický NT ukončen')
    on=ob.get('heater_on',False);pump_on=ob.get('pump_on',False)
    if q.get('tuv_simple') and source=='FVE':target=q['tuv_b1_max']
    if q.get('tuv_b2_type')=='element':
        if source=='FVE':return elements(q,ob,control,memory,t)
        want_pump=False
    if t1>=target or (not on and not manual and not nt and t1>=target-q['tuv_temp_hysteresis']):return stop('Cíl B1 dosažen / hystereze')
    margin=q['tuv_power_hysteresis_w']/1000
    def stable(k):
        return memory.get('stable',{}).get(k,0)>=q['tuv_power_confirm_s']
    # The current unmetered ON load remains in aggregate house power; never
    # demand the same load a second time, never credit it as measured energy.
    need_b1=0. if on and not ob.get('heater_measured') else q['heater_kw']
    need_pump=0. if pump_on and not ob.get('pump_measured') else q['tuv_pump_w']/1000
    if source=='FVE' and (ob.get('grid_kw',0)>1e-8 or budget+1e-8<need_b1+(0 if on else margin) or not on and not stable('b1')):
        return stop('Nedostatečný potvrzený přebytek FVE pro B1')
    timers=memory.get('timers',{})
    def ready(k,already):
        stamp=timers.get(k,{})
        return t-stamp.get('on',t)<q['tuv_'+k+'_max_run_s'] if already else t-stamp.get('off',-1e20)>=q['tuv_'+k+'_pause_s']
    if not ready('b1',on):return stop('Časová ochrana B1')
    result.update(b1=True,source=source,reason='Ohřev B1 '+source)
    # Pump requires physically confirmed B1, not merely this proposed ON.
    delta=q['tuv_delta_off'] if pump_on else q['tuv_delta_on']
    if (want_pump and on and t1>=(floor if pump_on else start) and t1>floor and t1-t2>=delta and
            t2<q['tuv_b2_max']-q['tuv_temp_hysteresis'] and ready('pump',pump_on)
            and (source=='NT' or budget+1e-8>=need_b1+need_pump+(0 if pump_on else margin) and (pump_on or stable('both')))):
        result.update(pump=True,reason='B1 + cirkulace '+source)
    return result

def memory(live):
    if not hasattr(live,'_tuv_memory'):live._tuv_memory={}
    return live._tuv_memory

def status(live):
    o=live.co.journal.options;d=live.data
    out=copy.deepcopy(getattr(live,'_tuv_status',{}))
    out.update(enabled=active(o),mode=d['mode'],control=settings(o,d),quick_b1=memory(live).get('quick_b1'),quick_b2=memory(live).get('quick_b2'),
               hardware_confirmed=o.get(ACK) is True,recovery_pending=bool(d.get('tuv_owned')),
               learning=copy.deepcopy(getattr(live.co.journal,'tuv_learning_cache',{})),
               revision=getattr(live.co.journal,'config_revision',None))
    if not active(o):return out
    try:
        from .tuv_config import PANEL_NUM
        q=control_config(o,d)
        out['config']=q
        out['schema']=dict(PANEL_NUM)
        out['effective_config']=effective(live,q,out['control'])
    except ValueError as exc:out.update(available=False,reason=str(exc))
    if d['mode']=='STOP':
        out.update(reason='Centrální STOP',desired={'b1':False,'pump':False},offer=None,approval=None,manual_b1=None,manual_pump=None)
    return out

def update_stable(mem,q,ob,t):
    old=mem.get('tracking',{});tracking={};stable={}
    margin=q['tuv_power_hysteresis_w']/1000
    for k,kw in [('b2',q['tuv_pump_w']/1000+margin),('b1',q['heater_kw']+margin),('both',q['heater_kw']+q['tuv_pump_w']/1000+2*margin)]:
        if ob.get('available_kw',0)+1e-8<kw:stable[k]=0.;continue
        row=old.get(k);start=row['start'] if row and 0<=t-row['last']<=15 else t
        tracking[k]=dict(start=start,last=t);stable[k]=t-start
    mem.update(tracking=tracking,stable=stable)

def readback(live,role,row,t):
    # Check the exact saved identity, not a possibly changed alias.
    st=live.hass.states.get(row['entity'])
    if st is None:return None
    stamp=getattr(st,'last_reported',st.last_updated).timestamp()
    return (st.state,stamp) if 0<=t-stamp<=180 and st.state in ('on','off') else None

async def switch(live,role,want,t):
    """Record ownership/recovery before ON. OFF only for a journalled entity."""
    d=live.data;rows=recovery(d);old=rows.get(role)
    if want=='on':
        if getattr(live,'stop_requested',False):return
        o=live.co.journal.options
        if d['mode']!='LIVE' or not d.get('native') or not o.get(ACK) or live.closing or live.error or live.health_errors() or d.get('snapshot') or live.pending or live.backup_busy:
            raise ValueError('TUV LIVE není bezpečně povolen')
        entity=o['entities'][ROLES[role]]
        if old is not None:raise ValueError('TUV už vlastní relé')
        if role=='pump' and o.get('tuv_b2_type')!='element':
            b=rows.get('b1');rb=readback(live,'b1',b,t) if b else None
            if not rb or rb[0]!='on' or rb[1]<b['sent']:raise ValueError('B1 nepotvrzen')
        # Last-moment read of physical state, never start an externally ON relay.
        row=dict(entity=entity,started=t,sent=t,want='on')
        rb=readback(live,role,row,t)
        if not rb or rb[0]!='off':raise ValueError('Relé není potvrzeně vypnuté')
    else:
        if not old:return
        row=dict(old,want='off',sent=t,off_since=old.get('off_since',t))
    rows[role]=row;d['tuv_owned']=rows
    if want=='on':
        await live.persist()
        if not await live.event('tuv_command_intent',role=role,entity=row['entity'],value=want):raise ValueError('TUV audit nedostupný')
        if d['mode']!='LIVE' or live.health_errors() or live.error:raise ValueError('TUV start zrušen')
        raw=live.raw();now=time.time()
        from . import native_runtime as native
        if not live.owns_device(raw) or native.errors(raw,now,live.co.journal.options,live.mode_config()):
            raise ValueError('TUV ztratil výhradní řízení')
        # Re-evaluate the exact physical budget and temperatures after the
        # durable intent, immediately before submitting ON.
        q=control_config(live.co.journal.options,d);ob=observe(raw,now,live.co.journal.options,live.mode_config())
        ctl=settings(live.co.journal.options,d)
        q=effective(live,q,ctl)
        permitted=decide(q,ob,ctl,memory(live),now,tariff(raw,now,live.co.journal.options),blocked=blocked_now(live,raw,q,ob,memory(live),now))
        if not permitted[role]:raise ValueError('Podmínky TUV se změnily před startem')
        rb=readback(live,role,row,now)
        if not rb or rb[0]!='off':raise ValueError('Cílové relé se mezitím změnilo')
    else:
        # A failed database write must never block emergency OFF.
        try:await live.persist()
        except Exception:pass
    async def transport():
        if want=='on' and (getattr(live,'stop_requested',False) or d['mode']!='LIVE'):return False
        await live.hass.services.async_call('switch','turn_'+want,{'entity_id':row['entity']},blocking=True)
        return True
    if not await asyncio.wait_for(transport(),timeout=10):return
    await live.event('tuv_command_sent',role=role,value=want,physical_confirmed=False)

async def stop_owned(live,t):
    rows=recovery(live.data)
    for role in ('pump','b1'):
        row=rows.get(role)
        if row is None:continue
        rb=readback(live,role,row,t)
        if row['want']=='off' and rb and rb[0]=='off' and rb[1]>=row['sent']:
            rows.pop(role);live.data['tuv_owned']=rows
            memory(live).setdefault('timers',{}).setdefault(role,{})['off']=t
            await live.persist();await live.event('tuv_off_confirmed',role=role)
            continue
        if role=='pump' and row.get('off_since') is not None and t-row['off_since']>=TIMEOUT and rows.get('b1',{}).get('want')!='off' and 'b1' in rows:
            # Unconfirmed pump OFF is a fault, not permission to heat forever.
            # The independent physical interlock is required for this failure.
            live.data['mode']='STOP';live.error='TUV: nepotvrzené vypnutí čerpadla'
            await live.event('tuv_pump_off_unconfirmed',reason='Čerpadlo nepotvrzeno; nouzové vypnutí B1')
            await live.notify_phone('TUV – porucha cirkulace','Vypnutí čerpadla nepotvrzeno. Nouzové vypnutí B1; ověř skutečný stav a místní interlock.')
            try:await switch(live,'b1','off',t)
            except Exception as exc:await live.event('tuv_off_retry',role='b1',reason=str(exc))
        elif role=='pump' and row.get('off_since') is not None and t-row['off_since']>=TIMEOUT and rows.get('b1',{}).get('want')=='off':
            b=rows['b1'];br=readback(live,'b1',b,t)
            if br and br[0]=='off' and br[1]>=b['sent']:
                rows.pop('b1');await live.persist()
            elif t-b['sent']>=10:
                try:await switch(live,'b1','off',t)
                except Exception as exc:await live.event('tuv_off_retry',role='b1',reason=str(exc))
        if row['want']!='off' or t-row['sent']>=10:
            try:await switch(live,role,'off',t)
            except Exception as exc:await live.event('tuv_off_retry',role=role,reason=str(exc))
        return True
    return False

def effective(live,q,ctl):
    from .tuv_learning import effective as learned_effective,context
    learned=getattr(live.co.journal,'tuv_learning_cache',{}) or {}
    return learned_effective(q,learned,ctl['b2_mode']) if learned.get('context')==context(live.co.journal.options,q) else q

def blocked_now(live,raw,q,ob,mem,t):
    from .compare import policy
    d=live.data
    if d.get('snapshot') or live.pending or planning_priority({},raw,t):return True
    # Protect requested manual operations and the same native intent sources,
    # including a car waiting for its 30 s physical start guard. No new transport.
    cfg=live.mode_config();p=cfg['parameters'];enabled=cfg['enabled']
    if enabled['manual_charge'] and p['charge_from']<=t<p['charge_to']:return True
    from .mode_coordinator import inject,intents
    from .live import own_states
    from .engine import nt_baterie as ref
    controller=live
    native_memory=copy.deepcopy((controller.data if controller is not None else {}).get('native_memory',{}))
    normalized=inject(own_states(raw,t,live.co.journal.options,live.settings()),t,cfg)
    requested=intents(normalized,t,ref.live_hdo_info(normalized,t),cfg,native_memory)
    if requested['manual_sale'].requested:return True
    # Reserve existing approved trade before normal TUV. Explicit priority
    # may claim idle resources, never interrupt a transaction already running.
    critical=ob.get('t1',100)<q['tuv_b1_min']+q['tuv_temp_hysteresis']
    comfort=ob.get('t1',100)<q['water_target'] and ob.get('t2',100)<q['water_target']
    explicit=bool(mem.get('manual_b1') or mem.get('manual_pump') or mem.get('approval'))
    priority=q['tuv_priority'] and (critical or comfort)
    if mem.get('quick_b1') or mem.get('quick_b2') or q.get('tuv_simple') or d.get('water_mode_selected'):
        if settings(live.co.journal.options,d)['b2_mode']=='AI' and not mem.get('approval'):
            soc=n.number(state(raw,n.SOC))
            reserve=protected_soc(live.settings(),q,d.get('plan') if enabled['battery_ai'] else None,t)
            if soc is None or soc<reserve:return True
        return any(requested[k].requested for k in ('auto_nt','auto_grid','auto_fve','house_nt')) or policy.active(d.get('plan') or {},t).get('mode') in ('charge','sell')
    if explicit or priority:return False
    if any(requested[k].requested for k in ('auto_nt','auto_grid','auto_fve','house_nt')):return True
    plan=d.get('plan',{}) if d['mode']=='LIVE' else {}
    w=policy.active(plan,t)
    if w.get('mode') in ('charge','sell'):return True
    soc=n.number(state(raw,n.SOC))
    return q['tuv_priority_order']=='battery_first' and (soc is None or soc<q['summer_soc'])

async def cycle(live):
    """Under existing Live.gate. Return True only while TUV owns transport."""
    o=live.co.journal.options;d=live.data;t=time.time();mem=memory(live);rows=recovery(d)
    if getattr(live,'hypothetical',False):return False
    live.co.journal.tuv_control_context={'control':settings(o,d)} if active(o) else {}
    if not active(o) or d['mode']!='LIVE' or live.error or live.corrupt or live.closing or live.backup_busy or live.health_errors() or getattr(live.co,'configuration_pending',False):
        mem.clear();live._tuv_status=dict(enabled=active(o),reason='STOP / TUV nedostupná',recovery_pending=bool(rows),control=settings(o,d))
        return await stop_owned(live,t) if rows else False
    mode=d['mode']
    if rows and mode!='LIVE':
        d['mode']='STOP';await live.persist()
        return await stop_owned(live,t)
    previous=mem.get('last');mem['last']=t
    if previous is not None and not 0<=t-previous<=60:
        mem.clear()
        if rows:
            d['mode']='STOP';await live.persist()
            return await stop_owned(live,t)
    try:q=control_config(o,d)
    except ValueError as exc:
        live._tuv_status=dict(enabled=True,reason=str(exc),control=settings(o,d))
        return await stop_owned(live,t) if rows else False
    raw=live.raw();ob=observe(raw,t,o,live.mode_config());ctl=settings(o,d)
    nt_end=tariff(raw,t,o)
    update_stable(mem,q,ob,t)
    proposal=offer(q,ob,raw,t,o,getattr(live.co.journal,'config_revision',None),live.settings().get('nakup_cena',3.5))
    if proposal and proposal['id'] not in mem.get('resolved',[]):
        mem['offer']=proposal
        if mem.get('notified')!=proposal['id']:
            mem['notified']=proposal['id']
            if mode=='LIVE':await live.notify_phone('Kritická teplota B1','TUV vyžaduje individuální schválení NT v panelu')
            await live.event('tuv_nt_offer',offer=proposal)
    else:mem.pop('offer',None)
    # A completed one-shot request must first finish OFF recovery, but cannot
    # permanently disable the separately enabled ordinary FVE automation.
    if mem.get('hold_b1') and not rows:mem.pop('hold_b1',None)
    if mem.get('manual_b1') and (t>=mem['manual_b1']['end'] or ob.get('t1',-1)>=q['tuv_manual_target']):
        mem.pop('manual_b1');mem['hold_b1']=True
    if mem.get('manual_pump') and (t>=mem['manual_pump']['end'] or ob.get('t2',-1)>=q['tuv_b2_target']):mem.pop('manual_pump')
    if mem.get('approval') and (t>=mem['approval']['end'] or t>=mem['approval'].get('start',-1e20) and nt_end!=mem['approval']['nt_end'] or ob.get('t1',-1)>=q['tuv_nt_target']):
        mem.pop('approval');mem['hold_b1']=True
    if mem.get('hold_b1') and not mem.get('manual_b1') and not mem.get('approval'):
        ctl=dict(ctl,b1_enabled=False)
    from . import native_runtime as native
    blocked=blocked_now(live,raw,q,ob,mem,t)
    if mode=='LIVE':
        blocked=blocked or not d.get('native') or not o.get(ACK) or not live.owns_device(raw) or bool(native.errors(raw,t,o,live.mode_config()))
        if any(ob.get(k) and role not in rows for role,k in [('b1','heater_on'),('pump','pump_on')]):blocked=True
    for role,row in rows.items():mem.setdefault('timers',{}).setdefault(role,{})['on']=row['started']
    configured=q
    q=effective(live,q,ctl)
    for key in ('quick_b1','quick_b2'):
        if key not in mem:continue
        done=blocked or not ob.get('available') or t>=mem[key] or ob.get('battery_kw',0)>1e-8
        if not done:
            done=(key=='quick_b2' and ob['t2']>=q['tuv_b2_target'] or
                  (key=='quick_b1' or q['tuv_b2_type']=='pump') and ob['t1']>=q['tuv_b1_max'])
        if done:
            mem.pop(key)
            ctl=dict(ctl,b1_enabled=False)
    desired=decide(q,ob,ctl,mem,t,nt_end,blocked)
    live._tuv_status=dict(enabled=True,available=ob.get('available'),mode=mode,control=settings(o,d),observation=ob,
                           desired=desired,reason=desired['reason'],offer=mem.get('offer'),approval=mem.get('approval'),
                           manual_b1=mem.get('manual_b1'),manual_pump=mem.get('manual_pump'),recovery_pending=bool(rows),
                           hardware_confirmed=o.get(ACK) is True,config=configured,effective_config=q,hypothetical=mode!='LIVE')
    from .tuv_config import PANEL_NUM
    live._tuv_status['schema']=dict(PANEL_NUM)
    live._tuv_status['revision']=getattr(live.co.journal,'config_revision',None)
    live._tuv_status['learning']=copy.deepcopy(getattr(live.co.journal,'tuv_learning_cache',{}))
    confirmed={}
    if mode=='LIVE' and desired['source']:
        for role,row in rows.items():
            rb=readback(live,role,row,t)
            if row['want']=='on' and rb and rb[0]=='on' and rb[1]>=row['sent']:
                confirmed[role]=digest([row['entity'],row['started']])
    live.co.journal.tuv_control_context=dict(at=t,mode=mode,control=settings(o,d),confirmed=confirmed,source=desired['source'],manual=bool(mem.get('manual_b1') or mem.get('manual_pump') or mem.get('quick_b1') or mem.get('quick_b2')))
    if mode!='LIVE':return False
    if rows and (not desired['b1'] and not desired['pump'] or rows.get('b1',{}).get('want')=='off' and not desired['pump']):
        return await stop_owned(live,t)
    for role,row in list(rows.items()):
        rb=readback(live,role,row,t)
        if row['want']=='off':
            if rb and rb[0]=='off' and rb[1]>=row['sent']:
                rows.pop(role);d['tuv_owned']=rows;mem.setdefault('timers',{}).setdefault(role,{})['off']=t
                await live.persist();await live.event('tuv_off_confirmed',role=role)
                return True
            if role=='pump' and t-row.get('off_since',row['sent'])>=TIMEOUT:
                # Also fault when B1 would otherwise continue normally.
                return await stop_owned(live,t)
            if t-row['sent']>=10:await switch(live,role,'off',t)
            return True
        if not desired[role]:
            await switch(live,role,'off',t);return True
        if not rb or rb[0]!='on' or rb[1]<row['sent']:
            if t-row['sent']>=TIMEOUT:return await stop_owned(live,t)
            return True
        if not row.get('confirmed'):
            row['confirmed']=True
            await live.persist();await live.event('tuv_on_confirmed',role=role,reported=rb[1],physical_confirmed=True)
    if desired['b1'] and 'b1' not in rows:
        await switch(live,'b1','on',t);return True
    if desired['pump'] and 'pump' not in rows:
        await switch(live,'pump','on',t);return True
    return bool(rows)

async def command(live,body):
    """Admin API, under the same controller gate. Requests never call ON."""
    async with live.gate:
        o=live.co.journal.options;d=live.data;t=time.time();mem=memory(live)
        if not active(o) or live.closing or live.corrupt or live.backup_busy or live.maintenance_fault or getattr(live.co,'configuration_pending',False):raise ValueError('TUV není dostupná')
        cmd=body.get('action')
        disabling=cmd=='water_mode' and body.get('value')=='Vypnuto' or cmd in ('stop_b1','stop_pump') or cmd=='b1_enabled' and body.get('value') is False or cmd=='b2_mode' and body.get('value')=='Vypnuto'
        q=None if disabling else control_config(o,d,body.get('value') if cmd=='b2_mode' else None)
        if o.get('tuv_simple') and cmd in ('manual_b1','manual_pump','b1_enabled','b2_mode'):
            raise ValueError('Použij režim bojlerů')
        if cmd in ('quick_b1','quick_b2'):
            if type(body.get('value')) is not bool:raise ValueError('Vyber zapnutí nebo vypnutí dohřevu.')
            if not body['value']:
                mem.pop(cmd,None)
                mem['hold_b1']=True
                if recovery(d) and not (mem.get('quick_b1') or mem.get('quick_b2')):await stop_owned(live,t)
            elif cmd not in mem:
                if d['mode']!='LIVE' or not d.get('native') or live.error or live.stop_requested or not o.get(ACK):
                    raise ValueError('Zapni řízení a ověř zapojení bojlerů.')
                if mem.get('approval') or mem.get('manual_b1') or mem.get('manual_pump'):raise ValueError('Probíhá jiný ruční dohřev.')
                if cmd=='quick_b2':q=control_config(o,d,'Teploty')
                raw=live.raw();ob=observe(raw,t,o,live.mode_config())
                if not ob.get('available'):raise ValueError(ob['reason'])
                if blocked_now(live,raw,q,ob,dict(mem,**{cmd:t+1}),t):raise ValueError('Dohřev blokuje souběh řízení nebo rezerva baterie.')
                if ob['battery_kw']>1e-8 or not allowed(q,t):raise ValueError('Baterie se vybíjí nebo je mimo povolené okno.')
                if cmd=='quick_b2' and ob['t2']>=q['tuv_b2_target'] or (cmd=='quick_b1' or q['tuv_b2_type']=='pump') and ob['t1']>=q['tuv_b1_max']:
                    raise ValueError('Cílová teplota je už dosažena.')
                limits=[q['tuv_manual_max_min']*60,q['tuv_b1_max_run_s'] if cmd=='quick_b1' else q['tuv_pump_max_run_s']]
                if cmd=='quick_b2' and q['tuv_b2_type']=='pump':limits.append(q['tuv_b1_max_run_s'])
                mem[cmd]=t+min(limits)
            await live.event('tuv_manual_request',role=cmd,value=body['value'])
        elif cmd in ('learning_enabled','learning_reset'):
            from .tuv_learning import configure
            learned=await live.hass.async_add_executor_job(configure,live.co.journal,body,t,d['mode'])
            live.co.journal.tuv_learning_cache=learned;live.generation+=1;live.preview=None
            return dict(status(live),learning=learned,control=settings(o,d))
        elif cmd=='water_mode':
            if body.get('value')!='Vypnuto':control_config(o,d,'Teploty')
            value=body.get('value')
            if value not in ('Vypnuto','Manuál','AI') or value!='Vypnuto' and (d['mode']!='LIVE' or live.error or not o.get(ACK)):
                raise ValueError('Nejdřív zapni řízení a ověř zapojení bojlerů.')
            d.update(water_mode_selected=True,tuv_b1_enabled=value!='Vypnuto',tuv_b2_mode='Teploty' if value=='Manuál' else value)
            mem.clear();await live.persist()
            if value=='Vypnuto' and recovery(d):await stop_owned(live,t)
        elif cmd=='b1_enabled':
            if type(body.get('value')) is not bool:raise ValueError('Neplatná volba B1')
            if body['value'] and d['mode']=='STOP':raise ValueError('Nejprve odblokuj centrální STOP')
            d['tuv_b1_enabled']=body['value'];mem.pop('hold_b1',None)
            if not body['value']:mem.clear()
            await live.persist()
            if not body['value'] and recovery(d):await stop_owned(live,t)
        elif cmd=='b2_mode':
            value=body.get('value')
            if value not in MODES or d['mode']!='LIVE' and value!='Vypnuto':raise ValueError('Neplatný režim B2 nebo STOP')
            d['tuv_b2_mode']=value;mem.pop('manual_pump',None);await live.persist()
            if value=='Vypnuto' and recovery(d).get('pump'):await switch(live,'pump','off',t)
        elif cmd in ('manual_b1','manual_pump'):
            if d['mode']=='STOP' or live.error:raise ValueError('STOP')
            if not settings(o,d)['b1_enabled']:raise ValueError('B1 vypnut')
            if cmd=='manual_pump' and settings(o,d)['b2_mode']!='Manuál':raise ValueError('Zvol Manuál')
            if mem.get('approval'):raise ValueError('Probíhá schválený NT dohřev')
            if cmd=='manual_b1' and mem.get('manual_b1') or cmd=='manual_pump' and mem.get('manual_pump'):raise ValueError('Ruční požadavek již běží')
            mem.pop('hold_b1',None)
            mem[cmd]=dict(start=t,end=t+min(q['tuv_manual_max_min']*60,q['tuv_'+('b1' if cmd=='manual_b1' else 'pump')+'_max_run_s']))
        elif cmd=='stop_b1':
            mem.clear();d['tuv_b1_enabled']=False;await live.persist()
            if recovery(d):await stop_owned(live,t)
        elif cmd=='stop_pump':
            mem.pop('manual_pump',None);d['tuv_b2_mode']='Vypnuto';await live.persist()
            if recovery(d).get('pump'):await switch(live,'pump','off',t)
        elif cmd in ('nt_approve','nt_reject'):
            offer_now=mem.get('offer')
            if d['mode']=='STOP' or not offer_now or body.get('id')!=offer_now['id'] or offer_now['id'] in mem.get('resolved',[]):raise ValueError('Nabídka NT již neplatí')
            raw=live.raw();ob=observe(raw,t,o,live.mode_config())
            current=offer(q,ob,raw,t,o,getattr(live.co.journal,'config_revision',None),live.settings().get('nakup_cena',3.5))
            if not current or current['id']!=offer_now['id']:raise ValueError('Podmínky NT se změnily')
            if cmd=='nt_approve':
                if not settings(o,d)['b1_enabled']:raise ValueError('B1 vypnut')
                scope=body.get('scope')
                if scope not in ('b1','both') or scope=='both' and (q.get('tuv_b2_type')=='element' or not current['circulation_possible'] or settings(o,d)['b2_mode']=='Vypnuto'):raise ValueError('Nepřípustný rozsah NT')
                if body.get('confirm')!='TUV NT':raise ValueError('Výslovně schval NT')
                mem.pop('hold_b1',None);mem.pop('manual_b1',None);mem.pop('manual_pump',None)
                begin=max(t,current['nt_start'])
                # Bind to the displayed offer, never approve a larger budget.
                cap=min(current['max_seconds'],offer_now['max_seconds'])
                mem['approval']=dict(id=current['id'],start=begin,end=begin+cap,nt_end=current['nt_end'],circulation=scope=='both')
            mem.setdefault('resolved',[]).append(current['id']);mem['resolved']=mem['resolved'][-16:];mem.pop('offer',None)
        else:raise ValueError('Neznámý TUV příkaz')
        live.generation+=1;live.preview=None
        await live.event('tuv_request',action=cmd,scope=body.get('scope'))
        # Do not call cycle here: only the regular controller loop may start ON.
        return dict(status(live),control=settings(o,d),offer=mem.get('offer'),approval=mem.get('approval'),manual_b1=mem.get('manual_b1'),manual_pump=mem.get('manual_pump'))

def elements(q,ob,ctl,mem,t):
    """Two independent electric elements, using only confirmed PV headroom."""
    result=dict(b1=False,pump=False,source=None,reason='Čekám na přebytek FVE')
    if ob.get('grid_kw',0)>1e-8 or ob.get('battery_kw',0)>1e-8:return result
    budget=ob['available_kw']
    margin=q['tuv_power_hysteresis_w']/1000
    on=ob.get('heater_on');second=ob.get('pump_on')
    first=ob['t1']<q['tuv_b1_max']-(0 if on else q['tuv_temp_hysteresis'])
    def ready(role,running,kind):
        clock=mem.get('timers',{}).get(role,{})
        if running:return t-clock.get('on',t)<q['tuv_'+role+'_max_run_s']
        return t-clock.get('off',-1e20)>=q['tuv_'+role+'_pause_s'] and mem.get('stable',{}).get(kind,0)>=q['tuv_power_confirm_s']
    if first:
        cost=0 if on and not ob.get('heater_measured') else q['heater_kw']
        if not ready('b1',on,'b1') or budget<cost+(0 if on else margin):return result
        budget-=cost+(0 if on else margin)
        result.update(b1=True,source='FVE',reason='Přednost má B1')
        if not on:return result
    cost2=0 if second and not ob.get('pump_measured') else q['tuv_pump_w']/1000
    stable='both' if first and ob.get('heater_measured') else 'b2'
    if (ctl['b2_mode']!='Vypnuto' and ob['t2']<q['tuv_b2_target']-(0 if second else q['tuv_temp_hysteresis'])
            and ready('pump',second,stable) and budget>=cost2+(0 if second else margin)):
        result.update(pump=True,source='FVE',reason='Obě spirály z FVE' if first else 'B1 nahřátý, ohřev B2')
    return result


def protected_soc(settings,q,plan,t):
    """Cover remaining planned sales in addition to the household floor."""
    floor=settings.get('min_soc',0)
    kwh=0.
    for window in (plan or {}).get('windows',[]):
        if window.get('mode')!='sell' or window.get('end',0)<=t:continue
        kw=n.number(window.get('power'))
        if kw is None or kw<=0:return 100.
        kwh+=kw*(window['end']-max(t,window['start']))/3600
    capacity=settings.get('kapacita',0)
    eff=settings.get('ucinnost_cyklu',85)/100
    sale=100*kwh/(capacity*eff) if capacity>0 and eff>0 else 100 if kwh else 0
    return min(100,max(q['summer_soc'],floor+sale))
