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
    if not -2<=age(s,n.NT,t)<=180:issues.append('Živý tarif nebyl potvrzen déle než 3 minuty nebo chybí čas hlášení')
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
    if r['manual_active']:return 'Aktivní ruční režim, výsledek závisí na řadiči'
    if mode=='charge':
        if r['tariff']!='NT':return 'Čeká na potvrzení NT'
        if not r['bms']:return 'BMS nepovoluje nabíjení'
        if r['soc']>=99:return 'Dosažen horní limit SOC'
        if (r['candidate_kw'] or 0)>r['bms']+0.001:return 'Návrh omezuje aktuální BMS'
    if mode=='sell' and r['soc']<=r['floor']:return 'Rezerva SOC brání prodeji'
    if mode not in ('charge','sell'):return 'Bez obchodní akce'
    return 'Návrh plánovače, povolení řadičem neověřeno'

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
        incident(c,t,'plan',[before,after],'Plán zrušil, zkrátil nebo přesunul okna: '+'; '.join(lost))

def record_events(c,events):
    for event in events:
        t=event['ts']
        c.execute('INSERT OR IGNORE INTO changes VALUES(?,?,?)',(digest(event),t,json.dumps(event,ensure_ascii=False)))

def evaluate(s,t,r,p,live,errors):
    """Report the actual controller, separately from its unapproved candidate."""
    owners=live.get('owners') or []
    r.update(phase=live.get('phase','idle'),floor=n.number(p.get('sale_floor'),0),
             nt_age=age(s,n.NT,t),duration=state(s,n.DUR),
             manual_active=any(k in owners for k in ('manual_charge','manual_sale')),
             priority_note=', '.join(owners) if owners else 'Bez aktivního vlastníka',
             execution=live.get('status') or 'STOP',input_age_warning=bool(errors))
    r['feasibility']=feasibility(r,policy.active(p,t),errors)
