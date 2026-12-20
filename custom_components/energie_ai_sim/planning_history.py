"""Calendar presentation and durable calculation evidence; no actuator access."""
import datetime as dt
import math
import uuid
from zoneinfo import ZoneInfo
TZ=ZoneInfo('Europe/Prague')

def calendar_days(t,prices,hdo=None):
    day=dt.datetime.fromtimestamp(t,TZ).date()
    points={}
    for key,value in prices.items():
        try:
            stamp=dt.datetime.fromisoformat(key)
            if stamp.tzinfo is not None:points[int(stamp.timestamp())]=value
        except (ValueError,TypeError):continue
    # HDO already rejects conflicting schedules. Keep exact boundaries,
    # including partial quarters and unknown gaps, for display only.
    raw=(hdo or {}).get('calendar_intervals',[])
    intervals=[]
    for w in raw:
        if not isinstance(w,dict) or w.get('tariff') not in ('NT','VT') or not all(type(w.get(k)) in (int,float) and math.isfinite(w[k]) for k in ('start','end')) or w['end']<=w['start']:
            intervals=[];break
        intervals.append(w)
    intervals.sort(key=lambda w:w['start'])
    if any(b['start']<a['end'] for a,b in zip(intervals,intervals[1:])) or (hdo or {}).get('conflict'):intervals=[]
    result=[]
    for offset in range(2):
        date=day+dt.timedelta(days=offset)
        start=int(dt.datetime.combine(date,dt.time(),TZ).timestamp())
        end=int(dt.datetime.combine(date+dt.timedelta(days=1),dt.time(),TZ).timestamp())
        segments=[];cursor=start
        for w in intervals:
            a,b=max(start,w['start']),min(end,w['end'])
            if b<=a:continue
            if a>cursor:segments.append(dict(start=cursor,end=a,tariff=None))
            segments.append(dict(start=a,end=b,tariff=w['tariff']));cursor=b
        if cursor<end:segments.append(dict(start=cursor,end=end,tariff=None))
        slots=[]
        for x in range(start,end,900):
            known=sum(max(0,min(x+900,w['end'])-max(x,w['start'])) for w in intervals)
            nt=sum(max(0,min(x+900,w['end'])-max(x,w['start'])) for w in intervals if w['tariff']=='NT')
            price=points.get(x)
            if type(price) not in (int,float) or not math.isfinite(price):price=None
            slots.append(dict(start=x,end=x+900,price=price,tariff=('NT' if nt==900 else 'VT' if nt==0 else 'mixed') if known==900 else None,nt_seconds=nt if known==900 else None,known_seconds=known,known_nt_seconds=nt))
        result.append(dict(date=date.isoformat(),start=start,end=end,slots=slots,tariff_segments=segments,complete=all(x['price'] is not None for x in slots)))
    return result

def new_id():
    return uuid.uuid4().hex

def own_timeline(cfg,hdo,plan,t,active=None):
    """Own mode settings and observed controller ownership, never legacy helpers.
    Future windows are conditional intentions, not physical confirmations.
    """
    from .priority_matrix import resolve
    rows=[];active=active or {}
    enabled=cfg['enabled'];p=cfg['parameters']
    labels={'manual_charge':'Baterie manuál','manual_sale':'Prodej manuál','battery_ai':'Baterie AI','auto_nt':'Auto NT','house_nt':'Domácnost NT','auto_fve':'Auto FVE','auto_grid':'Auto Grid'}
    def add(key,action,start,end,status,power=None):
        if end is not None and end<=max(start,t):return
        rows.append(dict(mode=key,owner=labels[key],action=action,start=max(start,t),end=end,status=status,power=power,condition='Podmíněno skutečnými vstupy a bezpečnostními branami'))
    if enabled['manual_charge']:
        add('manual_charge','nabíjení',p['charge_from'],p['charge_to'],'povolené okno',p['charge_kw'])
    if enabled['manual_sale']:
        from .export_guard import cap_w
        add('manual_sale','prodej',p['sale_from'] if p['sale_window'] else t,p['sale_to'] if p['sale_window'] else None,'podmíněný požadavek (limit ČEZ 4,6 kW)',cap_w(p['sale_power'])/1000)
    for w in plan.get('windows',[]):
        if w['mode'] in ('charge','sell'):
            add('battery_ai','nabíjení' if w['mode']=='charge' else 'prodej',w['start'],w['end'],'podmíněný plán' if w.get('conditional') else 'návrh' if not enabled['battery_ai'] or not active.get('approved') else 'schválený plán',w.get('power'))
    windows=list(hdo.get('windows',[]))
    if hdo.get('nt') and hdo.get('current_end') and not any(w['start']<=t<w['end'] for w in windows):
        windows.insert(0,dict(start=t,end=hdo['current_end']))
    for w in windows:
        if enabled['auto_nt']:add('auto_nt','nabíjení',w['start'],w['end']-60*p['auto_nt_stop'],'povolené okno')
        if enabled['house_nt']:add('house_nt','ochrana baterie',w['start'],w['end']-300,'povolené okno')
    for key in ('auto_fve','auto_grid'):
        if enabled[key]:add(key,'nabíjení',t,None,'podmíněný požadavek')
    owners=set(active.get('owners',[]))
    current=[r for r in rows if r['start']<=t and (r['end'] is None or t<r['end'])]
    requested={r['mode']:True for r in current if enabled[r['mode']]}
    rank=resolve(requested)
    for r in current:
        key=r['mode']
        if key in owners:
            phase=active.get('phase')
            r['status']='Zapnuto – řadič běží' if phase=='run' else 'Obnova' if phase=='restore' else 'Příprava / potvrzení'
        elif key in rank['deferred']:
            r['condition']='Při současném požadavku: '+rank['deferred'][key]
        if active.get('mode')=='STOP':
            r['status']='STOP – bez nového řízení'
    for r in rows:
        if r['mode']!='manual_sale' and any(x['mode']=='manual_sale' and x['end'] is not None and x['start']<(r['end'] if r['end'] is not None else float('inf')) and x['end']>r['start'] for x in rows):
            r['condition']+='; překryv s ručním prodejem – prodej má přednost'
    return sorted(rows,key=lambda x:(x['start'],x['owner']))


def slice_windows(windows,start,end):
    """Clipped forecast, never a measured value; no invented boundary SOC."""
    import copy
    out=[]
    for w in windows:
        a=max(start,w['start']);b=min(end,w['end'])
        if b<=a:continue
        row=copy.deepcopy(w);row.update(start=a,end=b)
        if b!=w['end']:row.pop('end_soc',None)
        if a!=w['start']:row.pop('start_soc',None)
        # Preserve source quantities without implying a clipped total is exact.
        if a!=w['start'] or b!=w['end']:
            row['clipped']=True
            for key in ('kwh','energy','cost','revenue','net','delta_soc','delta_kwh'):row.pop(key,None)
        out.append(row)
    return sorted(out,key=lambda w:w['start'])


def day_history(db,day,t,sources,measured_row):
    """Incremental per-civil-day presentation, independent of executable plans.
    The original revision never changes. Actuals are samples, not interpolation.
    """
    import copy
    from .monitoring import get,put
    key='plan_day:'+day['date'];a,b=day['start'],day['end']
    history=get(db,key,{'date':day['date'],'start':a,'end':b,'sources':{},'observations':{}})
    if history['start']!=a or history['end']!=b:raise ValueError('Calendar history boundary changed')
    for name,item in sources.items():
        plan=item.get('plan') or {};ident=item.get('id');available=bool(item.get('available'))
        state=history['sources'].get(name)
        windows=slice_windows(plan.get('windows',[]),a,b)
        if windows and ident and (state is None or state['latest']['id']!=ident):
            from .financial_view import plan_day
            revision=dict(id=ident,created=plan.get('created'),adopted_at=t,windows=windows,financial=plan_day(plan,day))
            if state is None:
                state={'original':copy.deepcopy(revision),'latest':revision,'elapsed':slice_windows(plan.get('elapsed_plan',[]),a,min(t,b))}
                history['sources'][name]=state
            else:
                last=state['latest']
                cutoff=min(t,b)
                start=max(a,last['adopted_at'],state['elapsed'][-1]['end'] if state['elapsed'] else a)
                if cutoff>start:
                    state['elapsed']+=slice_windows(last['windows'],start,cutoff)
                state['latest']=revision
        if state is not None:
            # A pre-1.3.6 revision can only be enriched from the identical
            # plan ID, never with today's tariff or a different plan.
            if ident and windows:
                for revision in (state['original'],state['latest']):
                    if revision['id']==ident and 'financial' not in revision:
                        from .financial_view import plan_day
                        revision['financial']=plan_day(plan,day)
            state['available']=available and bool(windows) and state['latest']['id']==ident
    if a<=t<b:
        sample={'at':t}
        for field in ('soc','battery','grid','house','pv','car'):
            age=measured_row.get('soc_age') if field=='soc' else measured_row.get('measured_ages',{}).get(field)
            sample[field]=measured_row.get(field) if age is not None and 0<=age<=300 else None
        slot=str(int(t//900)*900)
        old=history['observations'].get(slot)
        if old is None or t>=old['at']:
            history['observations'][slot]=sample
    put(db,key,history)
    result=copy.deepcopy(history)
    for state in result['sources'].values():
        latest=state['latest'];cutoff=max(a,min(b,latest['adopted_at']))
        state['display_windows']=state['elapsed']+slice_windows(latest['windows'],cutoff,b)
        state['stale']=not state['available']
    result['observations']=[history['observations'][k] for k in sorted(history['observations'],key=int)]
    return result

def replay(record):
    """Pure offline replay from stored inputs. Never touches HA or controller."""
    import copy
    from .compare import calculate,inputs
    from .live import trusted_prices
    from .planning_runtime import initial_plan,candidate
    from .adaptive_runtime import propose
    from .fields import archived_inputs
    r=copy.deepcopy(record)
    for key in ("inputs","states"):
        if isinstance(r.get(key),dict):archived_inputs(r[key])
    if r.get('trigger') in ('candidate_tick','manual_candidate'):
        if r.get('attempted') is False:raise ValueError('Výpočet nebyl proveden: '+str(r.get('reason','')))
        s=r['states'];t=r['now'];h=inputs(s,t)[1]
        return calculate(s,t,r['model'],h,trusted_prices(s,t))
    if r.get('trigger')=='activation_preview':
        return initial_plan(r['inputs'],r['now'],r['options'],r['mode_config'],r['settings'],r['model'])
    if r.get('trigger') in ('tuv_simulation','tuv_forecast'):
        from .tuv_forecast import joint
        return joint(r['states'],r['now'],r['options'],r['mode_config'],r['model'],r['hdo'],r['prices'],r['previous_plan'],r['observation'],r['stable_seconds'],r.get('tuv_control'),r.get('tuv_learning'))
    if r.get('trigger')=='variant_generation':
        from .preference_runtime import attach
        from .charge_preference import attach as attach_interval
        rec=next((x for x in r.get('stored_variants',[]) if x.get('recommended') and x.get('status')=='candidate'),None)
        if r.get('status')!='completed' or rec is None:raise ValueError('Sada bez dokončeného doporučení')
        return candidate(r['inputs'],r['now'],r['options'],r['mode_config'],r['settings'],
                         attach_interval(attach(r['model'],r.get('preference_evidence')),r.get('interval_preference')),
                         **(dict(variant_days=r['variant_days'],variant_reference=r.get('previous_plan')) if 'variant_days' in r else {}),
                         **rec.get('search',{}))[0]
    if r.get('trigger')=='variant_selection':
        if r.get('status')!='accepted' or not (r.get('stored_result') or {}).get('plan'):
            raise ValueError('Výběr nebyl přijat')
        return copy.deepcopy(r['stored_result']['plan'])
    if r.get('trigger')=='ui_preview':
        return candidate(r['inputs'],r['now'],r['options'],r['mode_config'],r['settings'],r['model'])[0]
    if r.get('event')=='plan_calculation':
        return propose(r['inputs'],r['at'],r['options'],r['mode_config'],r['settings'],r['previous_plan'],r['replay_context'],r['model'],r['active_action'],r['controller_phase'])[0]
    raise ValueError('Nepodporovaný typ výpočtu')

def write_run(db,record):
    """Use section 01's content-addressed schema, within caller transaction."""
    from .storage import Storage
    from .compare import encode
    import hashlib,json
    # HA attributes may contain datetime values; same conversion as existing exports.
    r=json.loads(encode(record))
    ident=r['calculation_id'];t=r['now'];model=r.get('model')
    model_id=None
    if isinstance(model,dict):
        from .engine.user_preferences import KEY
        if KEY in model:
            # The input copy includes separate user-choice evidence, but the
            # physical model must keep its original content-addressed FK.
            r['_planning_preference']=model.pop(KEY)
        from .charge_preference import MODEL_KEY
        if MODEL_KEY in model:r['_planning_interval']=model.pop(MODEL_KEY)
        from .storage import canonical
        model_hash=hashlib.sha256(canonical(model)).hexdigest()
        match=db.execute('SELECT id FROM model_revisions WHERE payload_hash=? ORDER BY id DESC LIMIT 1',(model_hash,)).fetchone()
        if match:model_id=match[0]
    revision=r.get('config_revision')
    if revision is not None and not db.execute('SELECT 1 FROM config_revisions WHERE id=?',(revision,)).fetchone():raise ValueError('Unknown configuration revision')
    result=r.get('result',r.get('plan'))
    plan=result.get('plan',result) if isinstance(result,dict) else {}
    variants=r.get('variants') or plan.get('evaluated_variants') or plan.get('diagnostic_variants') or []
    status=r.get('status') or ('accepted' if r.get('accepted') else 'rejected')
    # Reuse directly referenced objects, not a second embedded copy.
    # Older audit payloads retain their original format and remain readable.
    payload=dict(r)
    old_hash=Storage.put(db,r['previous_plan']) if r.get('previous_plan') is not None else None
    if model_id is not None:payload.pop('model',None);payload['_model_ref']=True
    if old_hash is not None:payload.pop('previous_plan',None);payload['_old_ref']=True
    if 'variants' in payload:payload.pop('variants');payload['_variants_ref']=True
    db.execute('INSERT INTO plan_runs(id,request_id,created,mode,trigger,revision_id,model_id,inputs_hash,old_hash,result_hash,status,completed,reason) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',
        (ident,r.get('request_id') or ident,t,r.get('mode','STOP'),r.get('trigger','adaptive'),revision,model_id,Storage.put(db,payload),old_hash,Storage.put(db,result) if result is not None else None,status,None if status in ('requested','proposed') else t,r.get('reason') or r.get('error')))
    for i,variant in enumerate(variants):
        db.execute('INSERT INTO plan_variants VALUES(?,?,?,?,?,?)',(ident,i,str(variant.get('variant',i)),variant.get('status') or ('accepted' if variant.get('accepted') is True else 'rejected' if variant.get('accepted') is False else 'evaluated'),variant.get('reason'),Storage.put(db,variant)))
    return ident

def finish_run(db,ident,status,at,reason,result=None):
    """Finalize a pending audit row; never claim adoption before persistence."""
    from .storage import Storage
    if status not in ('accepted','rejected','cancelled','failed','completed'):raise ValueError('Invalid terminal status')
    result_hash=Storage.put(db,result) if result is not None else None
    cursor=db.execute("UPDATE plan_runs SET status=?,completed=?,reason=?,result_hash=coalesce(?,result_hash) WHERE id=? AND status IN ('requested','proposed','deferred')",(status,at,reason,result_hash,ident))
    if cursor.rowcount!=1:raise ValueError('Missing or finalized calculation')

def finish_manual_requests(db,request_id,status,at,reason,result=None):
    if not request_id:return
    rows=db.execute("SELECT id FROM plan_runs WHERE trigger='manual_request' AND request_id=? AND status IN ('requested','deferred')",(request_id,)).fetchall()
    for ident, in rows:finish_run(db,ident,status,at,reason,result)

def read_runs(db,run_id=None):
    from .storage import Storage
    sql='SELECT id,request_id,revision_id,model_id,status,reason,inputs_hash,result_hash,completed,old_hash FROM plan_runs'
    for ident,request,revision,model,status,reason,payload,result_hash,completed,old_hash in db.execute(sql+(' WHERE id=?' if run_id is not None else ' ORDER BY created,id'),(run_id,) if run_id is not None else ()):
        record=Storage.get(db,payload)
        record.update(run_id=ident,request_id=request,revision_id=revision,model_id=model,status=status,reason=reason,completed=completed)
        record['adopted']=status=='accepted' and record.get('trigger') in ('adaptive','variant_selection')
        if result_hash is not None:record['stored_result']=Storage.get(db,result_hash)
        record['stored_variants']=[Storage.get(db,x[0]) for x in db.execute('SELECT payload_hash FROM plan_variants WHERE run_id=? ORDER BY ordinal',(ident,))]
        if record.pop('_model_ref',False):
            model_hash=db.execute('SELECT payload_hash FROM model_revisions WHERE id=?',(model,)).fetchone()[0]
            record['model']=Storage.get(db,model_hash)
        if '_planning_preference' in record:
            from .preference_runtime import attach
            record['model']=attach(record.get('model') or {},record.pop('_planning_preference'))
        if '_planning_interval' in record:
            from .charge_preference import attach as attach_interval
            record['model']=attach_interval(record.get('model') or {},{'preference':record.pop('_planning_interval')})
        if record.pop('_old_ref',False):record['previous_plan']=Storage.get(db,old_hash)
        if record.pop('_variants_ref',False):record['variants']=record['stored_variants']
        yield record
