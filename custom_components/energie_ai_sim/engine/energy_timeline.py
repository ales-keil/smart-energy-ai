"""One read-only timeline derived from actual switches and controller priorities."""
import datetime as dt,json
from zoneinfo import ZoneInfo
TZ=ZoneInfo('Europe/Prague')
def value(s,e):return s.get(e,{}).get('state','unknown')
def number(s,e,default=0):
 try:return float(value(s,e))
 except (ValueError,TypeError):return default
def epoch(s,e):
 try:
  x=dt.datetime.fromisoformat(value(s,e));return x.replace(tzinfo=TZ).timestamp() if x.tzinfo is None else x.timestamp()
 except (ValueError,TypeError):return None
def journal(s,e):
 try:
  raw=value(s,e);return json.loads(raw[3:] if raw.startswith('v1:') else raw)
 except (ValueError,TypeError):return {}
def manual_reservations(s,now,end):
 """Only armed sale is a reservation; schedule checkbox alone is a setting."""
 on=lambda e:value(s,e)=='on'
 out=[]
 a=epoch(s,'input_datetime.nt_baterie_od');b=epoch(s,'input_datetime.nt_baterie_do')
 if on('input_boolean.nt_baterie_plan_zapnuto') and a is not None and b is not None and b>max(a,now) and a<end:
  out.append(dict(start=max(now,a),end=min(b,end),kind='charge'))
 sale=journal(s,'input_text.fve_prodej_zurnal');owned=journal(s,'input_text.nt_baterie_prodej')
 if not owned and (on('input_boolean.fve_prodej_zapnuto') or sale.get('p','idle')!='idle'):
  b=sale.get('e',0)
  if on('input_boolean.fve_prodej_plan') and sale.get('p','idle')=='idle':b=epoch(s,'input_datetime.fve_prodej_do') or 0
  if not on('input_boolean.fve_prodej_zapnuto') or sale.get('p')=='stop':b=now+900
  if not isinstance(b,(int,float)) or b<=now:b=end if on('input_boolean.fve_prodej_zapnuto') else now+900
  floor=number(s,'input_number.fve_prodej_min_soc',0) if on('input_boolean.fve_prodej_soc') else 0
  out.insert(0,dict(start=now,end=min(b,end),kind='sale',min_soc=max(0,min(100,floor))))
 return out

def build(s,hdo,ai,now):
 rows=[];on=lambda e:value(s,e)=='on'
 def add(owner,action,start,end,condition,power=None,status='plán'):
  if end is not None and end<=now:return
  rows.append(dict(owner=owner,action=action,start=max(now,start),end=end,power=power,status=status,condition=condition))
 manual=[]
 a=epoch(s,'input_datetime.nt_baterie_od');b=epoch(s,'input_datetime.nt_baterie_do')
 if on('input_boolean.nt_baterie_plan_zapnuto') and a is not None and b is not None and b>a:
  manual.append((a,b,'Ruční nabíjení'));add('Baterie manuál','nabíjení',a,b,'Do cílového SOC; mimo NT s upozorněním',number(s,'input_number.nt_baterie_plan_kw'))
 a=epoch(s,'input_datetime.fve_prodej_od');b=epoch(s,'input_datetime.fve_prodej_do');sale=journal(s,'input_text.fve_prodej_zurnal');owned=journal(s,'input_text.nt_baterie_prodej')
 if on('input_boolean.fve_prodej_plan') and on('input_boolean.fve_prodej_zapnuto') and not owned and a is not None and b is not None and b>a:
  manual.append((a,b,'Ruční prodej'));add('Prodej manuál','prodej',a,b,'Platí nastavené SOC, časové a cenové limity',number(s,'input_number.fve_prodej_vykon')/1000)
 if (on('input_boolean.fve_prodej_zapnuto') or sale.get('p','idle')!='idle') and not owned:
  end=sale.get('e');end=end if isinstance(end,(int,float)) and end>now else None
  manual.append((now,end or now+172800,'Ruční prodej'))
  add('Prodej manuál','prodej / předání',now,end,value(s,'input_text.fve_prodej_stav'),number(s,'input_number.fve_prodej_vykon')/1000,'běží / připravuje se')
 selling=[]
 for w in ai.get('windows',[]):
  if w['mode']=='hold':continue
  conflicts=[label for a,b,label in manual if a<w['end'] and b>w['start']]
  active=on('input_boolean.nt_baterie_zapnuto');reason='; '.join(conflicts)
  status='blokováno: '+reason if conflicts else ('podmíněný plán' if w.get('conditional') else 'plán') if active else 'návrh – AI vypnutá'
  if active and not conflicts and w['mode']=='sell':selling.append((w['start'],w['end']))
  add('Baterie AI','nabíjení' if w['mode']=='charge' else 'prodej',w['start'],w['end'],reason or 'Podmíněno skutečným SOC, NT a dostupnými daty',w['power'],status)
 windows=list(hdo.get('windows',[]))
 if hdo.get('nt') and hdo.get('current_end') and not any(w['start']<=now<w['end'] for w in windows):windows.insert(0,dict(start=now,end=hdo['current_end']))
 def pieces(a,b):
  cuts={a,b}
  for x,y in selling+[(x,y) for x,y,label in manual if label=='Ruční prodej']:
   if a<x<b:cuts.add(x)
   if a<y<b:cuts.add(y)
  cuts=sorted(cuts)
  for x,y in zip(cuts,cuts[1:]):
   blocked=any(i<y and j>x for i,j in selling+[(i,j) for i,j,label in manual if label=='Ruční prodej'])
   yield x,y,blocked
 if on('input_boolean.nabijeni_auta_nizky_tarif'):
  margin=number(s,'input_number.auto_nt_stop_minuty',5)*60
  soc=number(s,'sensor.el999hb_state_of_charge',-1);target=number(s,'input_number.auto_cilove_soc',100)
  for w in windows:
   a=max(now,w['start']);b=w['end']-margin
   if b<=a:continue
   for a,b,blocked in pieces(a,b):
    add('Auto NT','nabíjení',a,b,'Čeká na uvolnění prodejem' if blocked else 'Cílové SOC dosaženo' if soc>=target else 'Vyžaduje připojené auto; skončí dříve při cílovém SOC',status='blokováno prodejem' if blocked else 'cíl dosažen' if soc>=target else 'plánované povolené okno')
 if on('input_boolean.domacnost_nizky_tarif'):
  for w in windows:
   a=max(now,w['start']);b=w['end']-number(s,'input_number.auto_nt_stop_minuty',5)*60
   if b<=a:continue
   for a,b,blocked in pieces(a,b):add('Domácnost NT','napájení ze sítě / ochrana baterie',a,b,'Prodej má v existujícím řadiči přednost' if blocked else 'Při potvrzeném NT; obnova původního SOC na konci',status='blokováno prodejem' if blocked else 'plán')
 j=journal(s,'input_text.auto_rizeni_zurnal')
 for mode in ('FVE','Grid'):
  if j.get('m')==mode or j.get('n')==mode:add('Auto '+mode,'nabíjení',now,None,value(s,'input_text.auto_rizeni_zprava')+'; konec podle cílového SOC, čas zatím nelze určit',status='aktivní / čeká')
 return sorted(rows,key=lambda w:(w['start'],w['owner']))[:160]
