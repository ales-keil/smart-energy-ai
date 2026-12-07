"""Read-only observation of plan transitions and measured execution."""
import datetime as dt
import json
from .compare import REF, STOP, state, age, n, policy, digest, LABEL

def clock(t):
    return dt.datetime.fromtimestamp(t,n.TZ).strftime('%d.%m. %H:%M:%S')

def compact(plan):
    return {'created':plan.get('created'),'windows':[
        {k:w.get(k) for k in ('mode','start','end','power','end_soc')}
        for w in plan.get('windows',[]) if isinstance(w,dict) and
        all(isinstance(w.get(k),(int,float)) for k in ('start','end'))]}

def removed(before,after,t):
    """Only flag an uncovered future interval. Normal expiry and equivalent splits are harmless."""
    lost=[]
    for w in before.get('windows',[]):
        if w['mode'] not in ('charge','sell') or w['end']<=t:continue
        cursor=max(t,w['start'])
        for x in sorted(after.get('windows',[]),key=lambda a:a['start']):
            if x['mode']==w['mode'] and x['start']<=cursor+1:
                cursor=max(cursor,x['end'])
        if cursor<w['end']-1:
            lost.append(LABEL[w['mode']]+' '+clock(w['start'])+' až '+clock(w['end']))
    return lost

def validity(s,t,h,prices):
    issues=[]
    if not -2<=age(s,n.NT,t)<=300:issues.append('Živý tarif nebyl potvrzen déle než 5 minut nebo chybí čas hlášení')
    raw=s.get(n.HDO_SCHEDULE,{}).get('attributes',{}).get('schedule')
    periods=[]
    for x in raw if isinstance(raw,list) else []:
        if isinstance(x,dict):
            a,b=n.timestamp(x.get('start')),n.timestamp(x.get('end'))
            if a is not None and b is not None:
                # ČEZ publishes the final second of a civil day inclusively.
                midnight=dt.datetime.fromtimestamp(b,n.TZ).strftime('%H:%M:%S')=='23:59:59'
                periods.append((a,b+int(midnight)))
    end=t
    for a,b in sorted(periods):
        if a<=end<b:end=b
    if end==t:issues.append('Rozvrh HDO nepokrývá aktuální čas')
    slots=sorted(int(n.timestamp(k)) for k in prices if n.timestamp(k) is not None and n.timestamp(k)>=int(t//900)*900)
    if any(b-a!=900 for a,b in zip(slots,slots[1:])):issues.append('Mezera v cenách, čekám na souvislou řadu')
    if slots and min(end,h.get('expiry') or 0)<slots[-1]+900:issues.append('HDO nepokrývá celý cenový horizont')
    return issues

def feasibility(r,w,errors):
    if errors:return 'Výpočet pozastaven'
    if r['guard']:return r['guard']
    if not w:return 'Bez platného okna'
    mode=w.get('mode')
    if r['manual_active']:return 'Aktivní ruční režim, výsledek závisí na řadiči 2.x'
    if mode=='charge':
        if r['tariff']!='NT':return 'Čeká na potvrzení NT'
        if not r['bms']:return 'BMS nepovoluje nabíjení'
        if r['soc']>=99:return 'Dosažen horní limit SOC'
        if (r['sim_kw'] or 0)>r['bms']+0.001:return 'Návrh omezuje aktuální BMS'
    if mode=='sell' and r['soc']<=r['floor']:return 'Rezerva SOC brání prodeji'
    if mode not in ('charge','sell'):return 'Bez obchodní akce'
    return 'Návrh plánovače, povolení řadičem neověřeno'

def execution(r,w,paired):
    if not paired:return 'solo','Bez porovnání 2.x'
    if r['stop']!='off':return 'stop','CENTRÁLNÍ STOP nebo neznámý stav'
    if r['legacy_enabled']!='on':return 'disabled','AI 2.x vypnutá nebo nedostupná'
    if not w:return 'no_window','Chybí platné okno 2.x'
    mode=w.get('mode')
    if mode not in ('charge','sell'):return 'idle','2.x neplánuje obchod'
    if mode=='charge' and r['tariff']!='NT':return 'tariff','Čeká na potvrzení NT'
    if mode=='charge' and r['bms']==0:return 'blocked','BMS nepovoluje nabíjení'
    b,g=r['battery'],r['grid']
    if b is None or (mode=='sell' and g is None):return 'unknown','Chybí aktuální měření toku'
    if mode=='charge' and b<-.1:return 'flow','Baterie se nabíjí, původ energie neověřen'
    if mode=='sell' and b>.1 and g<-.1:return 'flow','Vybíjení při přetoku, podíl FVE neověřen'
    if r['phase'] in ('prepare','restore_disable','restore_values'):return 'waiting','Probíhá příprava nebo obnova Deye'
    return 'missing','Plánovaný tok zatím neměřím'

def get(c,key,default=None):
    x=c.execute('SELECT value FROM monitor WHERE key=?',(key,)).fetchone()
    return json.loads(x[0]) if x else default

def put(c,key,value):
    c.execute('INSERT OR REPLACE INTO monitor VALUES(?,?)',(key,json.dumps(value,ensure_ascii=False)))

def incident(c,t,kind,identity,message):
    ident=digest([kind,identity])
    c.execute('INSERT OR IGNORE INTO incidents VALUES(?,?,?,?,0)',(ident,t,kind,message))

def transition(c,t,before,after,enabled):
    if not before or not after or not enabled:return
    lost=removed(before,after,t)
    if lost:
        incident(c,t,'plan',[before,after],'Plán 2.x zrušil, zkrátil nebo přesunul okna: '+'; '.join(lost))

def record_events(c,events,enabled):
    for event in events:
        t=event['ts']
        c.execute('INSERT OR IGNORE INTO changes VALUES(?,?,?)',(digest(event),t,json.dumps(event,ensure_ascii=False)))
        if event['key']==REF:
            transition(c,t,event['before'].get('plan'),event['after'].get('plan'),enabled and not event.get('stopped'))

def evaluate(c,s,t,r,p,ref,opts,errors):
    paired=opts.get('paired',True)
    enabled=paired and not opts.get('paused') and r['stop']=='off'
    a=s.get(REF,{}).get('attributes',{})
    dev=a.get('odchylka') or {}
    r.update(phase=a.get('faze'),legacy_reason=dev.get('reason') if isinstance(dev,dict) else None,
             floor=n.number(p.get('sale_floor'),0),nt_age=age(s,n.NT,t),duration=state(s,n.DUR))
    from .engine.energy_timeline import epoch
    start=epoch(s,'input_datetime.nt_baterie_od')
    end=epoch(s,'input_datetime.nt_baterie_do')
    r['manual_active']=bool((state(s,'input_boolean.nt_baterie_plan_zapnuto')=='on' and start and end and start<=t<end) or
                            (state(s,'input_boolean.fve_prodej_zapnuto')=='on' and not n.journal(state(s,'input_text.nt_baterie_prodej') or '')))
    r['priority_note']='Ruční režim' if r['manual_active'] else 'Priorita auta podle plánovače' if r['car_priority'] else 'Aktivní domácnost NT' if state(s,'input_boolean.domacnost_nizky_tarif')=='on' and r['tariff']=='NT' else 'Bez zjištěné rezervace'
    r['feasibility']=feasibility(r,policy.active(p,t),errors)
    if paired and opts.get('entities',{}).get('ref') and not ref and enabled:
        missing=get(c,'missing_ref')
        if not missing or t-missing['last']>100:missing={'start':t}
        missing['last']=t
        put(c,'missing_ref',missing)
        if t-missing['start']>=120:incident(c,t,'reference',missing['start'],'Uložený plán 2.x je déle než 2 minuty nedostupný. Zrušení oken nelze potvrdit.')
    else:put(c,'missing_ref',None)
    if ref:
        current=compact(ref)
        last=get(c,'reference')
        transition(c,t,last,current,enabled)
        if current!=last:
            for w in current['windows']:
                if w['end']>t and n.number(w.get('end_soc')) is not None:
                    c.execute('INSERT OR IGNORE INTO reference_soc VALUES(?,?,?,NULL,NULL)',(w['end'],current.get('created') or t,w['end_soc']))
        put(c,'reference',current)
    elif not enabled:put(c,'reference',None)
    w=policy.active(ref,t)
    code,msg=execution(r,w,paired)
    previous=get(c,'run',{})
    key=[w.get('mode'),w.get('start'),w.get('end')]
    continuous=previous.get('key')==key and 0<=t-previous.get('ts',0)<=100
    bad=code in ('missing','waiting','tariff','blocked','unknown')
    # Integrate only short, covered intervals inside the same reference window.
    covered=previous.get('covered',0) if previous.get('key')==key else 0
    energy=previous.get('energy',0) if previous.get('key')==key else 0
    mode=w.get('mode')
    b=r['battery']
    power=None if b is None or mode not in ('charge','sell') else max(0,-b if mode=='charge' else b)
    if continuous and power is not None and previous.get('power') is not None:
        seconds=max(0,t-previous['ts'])
        covered+=seconds
        energy+=seconds*(power+previous['power'])/7200
    r['direction_kwh']=round(energy,4) if covered else None
    r['covered_seconds']=round(covered)

    since=previous.get('since') if continuous and bad else None
    if bad and since is None:since=t
    first=previous.get('first') if continuous else None
    if code=='flow' and first is None:first=t
    r.update(execution_code=code,execution=msg,missing_seconds=round(t-since) if bad else None,
             first_flow_delay_s=round(first-w['start']) if first is not None else None)
    if bad and t-since>=120 and enabled:
        incident(c,t,'flow',key,msg+' déle než 2 minuty. '+str(r['legacy'])+' od '+clock(w['start'])+'. '+(r['legacy_reason'] or 'Zkontroluj původní řadič.'))
        r['execution']='Odchylka · '+msg
    put(c,'run',dict(key=key,ts=t,since=since,first=first,power=power,covered=covered,energy=energy))
    if r['soc'] is not None and 0<=r['soc']<=100:
        stamp=r['soc_reported']
        c.execute('UPDATE reference_soc SET observed=?,actual=? WHERE observed IS NULL AND until BETWEEN ? AND ? AND created<?',(stamp,r['soc'],stamp-90,stamp,stamp))
    original=c.execute('SELECT created,until,soc,observed,actual FROM reference_soc WHERE observed>=? ORDER BY until DESC LIMIT 1',(t-86400,)).fetchone()
    r['original_forecast']=original
    r['original_error']=round(original[4]-original[2],2) if original else None
    r['input_age_warning']=bool(errors)
    return enabled
