"""Calendar presentation and durable calculation evidence; no actuator access."""
import datetime as dt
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
    intervals=(hdo or {}).get('calendar_intervals',[])
    result=[]
    for offset in range(2):
        date=day+dt.timedelta(days=offset)
        start=int(dt.datetime.combine(date,dt.time(),TZ).timestamp())
        end=int(dt.datetime.combine(date+dt.timedelta(days=1),dt.time(),TZ).timestamp())
        slots=[]
        for x in range(start,end,900):
            known=sum(max(0,min(x+900,w['end'])-max(x,w['start'])) for w in intervals)
            nt=sum(max(0,min(x+900,w['end'])-max(x,w['start'])) for w in intervals if w['tariff']=='NT')
            slots.append(dict(start=x,end=x+900,price=points.get(x),tariff=('NT' if nt==900 else 'VT' if nt==0 else 'mixed') if known==900 else None,nt_seconds=nt if known==900 else None))
        result.append(dict(date=date.isoformat(),start=start,end=end,slots=slots,complete=all(x['price'] is not None for x in slots)))
    return result

def new_id():
    return uuid.uuid4().hex

def own_timeline(cfg,hdo,plan,t,active=None):
    rows=[]
    def add(owner,action,start,end,status,power=None):
        if end is not None and end<=max(start,t):return
        rows.append(dict(owner=owner,action=action,start=max(start,t),end=end,status=status,power=power,condition='Podmíněno skutečnými vstupy a bezpečnostními branami'))
    enabled=cfg['enabled'];p=cfg['parameters']
    if enabled['manual_charge']:
        add('Baterie manuál','nabíjení',p['charge_from'],p['charge_to'],'povolené okno',p['charge_kw'])
    if enabled['manual_sale']:
        add('Prodej manuál','prodej',p['sale_from'] if p['sale_window'] else t,p['sale_to'] if p['sale_window'] else None,'podmíněný požadavek',p['sale_power']/1000)
    for w in plan.get('windows',[]):
        if w['mode'] in ('charge','sell'):
            add('Baterie AI','nabíjení' if w['mode']=='charge' else 'prodej',w['start'],w['end'],'podmíněný plán' if w.get('conditional') else 'návrh' if not enabled['battery_ai'] else 'plán',w.get('power'))
    for w in hdo.get('windows',[]):
        if enabled['auto_nt']:add('Auto NT','nabíjení',w['start'],w['end']-60*p['auto_nt_stop'],'povolené okno')
        if enabled['house_nt']:add('Domácnost NT','ochrana baterie',w['start'],w['end']-300,'povolené okno')
    for key,label in (('auto_fve','Auto FVE'),('auto_grid','Auto Grid')):
        if enabled[key]:add(label,'nabíjení',t,None,'podmíněný požadavek')
    return sorted(rows,key=lambda x:(x['start'],x['owner']))

def replay(record):
    """Pure offline replay from stored inputs. Never touches HA or controller."""
    import copy
    from .compare import calculate,inputs
    from .live import trusted_prices
    from .planning_runtime import initial_plan,candidate
    from .adaptive_runtime import propose
    r=copy.deepcopy(record)
    if r.get('trigger')=='candidate_tick':
        s=r['states'];t=r['now'];h=inputs(s,t)[1]
        return calculate(s,t,r['model'],h,trusted_prices(s,t))
    if r.get('trigger')=='activation_preview':
        return initial_plan(r['inputs'],r['now'],r['options'],r['mode_config'],r['settings'],r['model'])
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
    db.execute('INSERT INTO plan_runs(id,request_id,created,mode,trigger,revision_id,model_id,inputs_hash,old_hash,result_hash,status,completed,reason) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',
        (ident,r.get('request_id') or ident,t,r.get('mode','SIM'),r.get('trigger','adaptive'),revision,model_id,Storage.put(db,r),Storage.put(db,r['previous_plan']) if r.get('previous_plan') is not None else None,Storage.put(db,result) if result is not None else None,status,t,r.get('reason') or r.get('error')))
    for i,variant in enumerate(variants):
        db.execute('INSERT INTO plan_variants VALUES(?,?,?,?,?,?)',(ident,i,str(variant.get('variant',i)),'accepted' if variant.get('accepted') else 'evaluated',variant.get('reason'),Storage.put(db,variant)))
    return ident

def read_runs(db):
    from .storage import Storage
    for ident,request,revision,model,status,reason,payload in db.execute('SELECT id,request_id,revision_id,model_id,status,reason,inputs_hash FROM plan_runs ORDER BY created,id'):
        record=Storage.get(db,payload)
        record.update(run_id=ident,request_id=request,revision_id=revision,model_id=model,status=status,reason=reason)
        record['stored_variants']=[Storage.get(db,x[0]) for x in db.execute('SELECT payload_hash FROM plan_variants WHERE run_id=? ORDER BY ordinal',(ident,))]
        yield record
