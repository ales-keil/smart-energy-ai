"""Calendar presentation and durable calculation evidence; no actuator access."""
import datetime as dt
import uuid
from zoneinfo import ZoneInfo
TZ=ZoneInfo('Europe/Prague')

def calendar_days(t,prices):
    day=dt.datetime.fromtimestamp(t,TZ).date()
    points={}
    for key,value in prices.items():
        try:
            stamp=dt.datetime.fromisoformat(key)
            if stamp.tzinfo is not None:points[int(stamp.timestamp())]=value
        except (ValueError,TypeError):continue
    result=[]
    for offset in range(2):
        date=day+dt.timedelta(days=offset)
        start=int(dt.datetime.combine(date,dt.time(),TZ).timestamp())
        end=int(dt.datetime.combine(date+dt.timedelta(days=1),dt.time(),TZ).timestamp())
        slots=[dict(start=x,end=x+900,price=points.get(x)) for x in range(start,end,900)]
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
