"""Model-only economic comparison, independent of physical site/FIFO accounting.

Use the same selected DP path, not a second optimiser. Household benefit and
remaining inventory are disjoint quantities. No unmeasured degradation price.
"""
import math

def finite(v):
    return type(v) in (int,float) and math.isfinite(v)

def tariff_value(a,b,energy,hdo,buy,vt):
    if energy<=1e-10:return 0.
    if b<=a or not hdo.get('valid') or hdo.get('conflict'):return None
    cover=cost=0.
    for row in hdo.get('calendar_intervals',[]):
        overlap=max(0,min(b,row['end'])-max(a,row['start']))
        if not overlap:continue
        if row.get('tariff') not in ('NT','VT'):return None
        cover+=overlap;cost+=overlap*(buy if row['tariff']=='NT' else vt)
    return energy*cost/(b-a) if abs(cover-(b-a))<.01 else None

def path_resources(slots,choices,initial,step,eta,minimum,cap,house_floor,hdo,buy,vt,sell):
    e=initial;mode=0;house=avoided=throughput=0.;complete=True;physical_complete=True
    for i,x in enumerate(slots):
        c=choices.get((i,e,mode))
        if c is None:complete=False;physical_complete=False;break
        action,ne,nm=c;h=x['h'];load=x['load'];intervals=[]
        if x.get('manual'):
            complete=False;physical_complete=False
        elif action=='sell':
            delivered=load*h
            intervals=[(x['start'],x['end'],delivered)]
            throughput+=max(0,e-ne)*step
        elif action=='charge':
            outside=max(0,h-x['charge_h'])
            consumed=min(max(0,e-house_floor),math.ceil(load*outside/eta/step))
            delivered=min(load*outside,consumed*step*eta)
            if outside>0:
                for a,b in ((x['start'],x['charge_start']),(x['charge_end'],x['end'])):
                    if b>a:intervals.append((a,b,delivered*(b-a)/(outside*3600)))
            throughput+=(consumed+max(0,ne-(e-consumed)))*step
        else:
            consumed=min(max(0,e-house_floor),math.ceil(load*h/eta/step))
            delivered=min(load*h,consumed*step*eta)
            intervals=[(x['start'],x['end'],delivered)]
            throughput+=(consumed+max(0,ne-(e-consumed)))*step
        for a,b,energy in intervals:
            house+=energy
            value=tariff_value(a,b,energy,hdo,buy,vt)
            if value is None:complete=False
            else:avoided+=value
        e,mode=ne,nm
    if mode in (3,4):complete=False;physical_complete=False
    opening=max(0,(minimum-20)*cap/100+initial*step)
    closing=max(0,(minimum-20)*cap/100+e*step)
    unit=buy/eta
    return dict(complete=complete,physical_complete=physical_complete,house_ac_kwh=round(house,6) if physical_complete else None,
                house_avoided_kc=round(avoided,6) if complete else None,
                opening_usable_dc_kwh=round(opening,6),closing_usable_dc_kwh=round(closing,6) if physical_complete else None,
                stock_value_kc_per_dc_kwh=round(unit,6),inventory_delta_kc=round((closing-opening)*unit,6) if physical_complete else None,
                battery_throughput_dc_kwh=round(throughput,6) if physical_complete else None,
                wear_cost_kc=None,basis='forecast; usable stock above physical 20%, valued at NT replacement cost / charge efficiency')

def expected_charge(w,a,b):
    """AC input for a clipped window, no second efficiency multiplication.
    Legacy windows have only a nominal power estimate; malformed new
    evidence is unknown, never silently replaced by the command ceiling.
    """
    a=max(a,w['start']);b=min(b,w['end'])
    if b<=a:return 0.
    if 'charge_forecast' not in w:
        p=w.get('power')
        return (b-a)*p/3600 if finite(p) and p>=0 else None
    rows=w['charge_forecast']
    if not isinstance(rows,list):return None
    cursor=a;total=0.
    for q in rows:
        if not isinstance(q,dict) or not all(finite(q.get(k)) for k in ('start','end','ac_kwh')) or q['end']<=q['start'] or q['ac_kwh']<0:return None
        x=max(a,q['start']);y=min(b,q['end'])
        if y<=x:continue
        if abs(x-cursor)>1e-5:return None
        total+=q['ac_kwh']*(y-x)/(q['end']-q['start']);cursor=y
    return total if abs(cursor-b)<1e-5 else None

def expected_cash(plan,sale_values):
    """Chronological daily cash estimate, separate from the strict trade gate.
    Split in local civil time, not by a fixed 24h duration. Conditional
    forecasts are marked, manual/gap/unknown evidence is not valued as zero.
    """
    import datetime as dt
    from .energy_plan_policy import TZ
    from .energy_charge import charge_cost_power
    ws=plan.get('windows',[]);buy=plan.get('economics',{}).get('buy_price')
    daily={};details=[];cursor=ws[0]['start'] if ws else None
    complete=bool(ws);conditional=False;legacy=False
    for w in ws:
        a,b=w['start'],w['end']
        if a!=cursor or b<=a:complete=False
        cursor=b
        conditional=conditional or bool(w.get('conditional'))
        if w.get('mode')=='charge' and 'charge_forecast' not in w:legacy=True
        if w.get('mode')=='charge':
            kwh=expected_charge(w,a,b);upper=(b-a)/3600*charge_cost_power(w)
            details.append(dict(start=a,end=b,expected_ac_kwh=kwh,upper_ac_kwh=upper,nominal_kw=w.get('power'),ceiling_kw=charge_cost_power(w),buy_price=buy,expected_cost_kc=kwh*buy if finite(kwh) and finite(buy) else None,upper_cost_kc=upper*buy if finite(buy) else None,end_soc=w.get('end_soc'),reserve=bool(w.get('reserve_charge')),conditional=bool(w.get('conditional'))))
        while a<b:
            day=dt.datetime.fromtimestamp(a,TZ).date()
            end=min(b,dt.datetime.combine(day+dt.timedelta(days=1),dt.time(),TZ).timestamp())
            row=daily.setdefault(day.isoformat(),dict(start=a,end=end,purchase_ac_kwh=0.,purchase_cost_kc=0.,upper_purchase_ac_kwh=0.,upper_purchase_cost_kc=0.,sale_ac_kwh=0.,revenue_kc=0.,complete=True,conditional=False))
            row['end']=end;row['conditional']|=bool(w.get('conditional'))
            if w.get('manual') or w.get('mode') not in ('charge','sell','hold','idle'):row['complete']=False
            elif w['mode']=='charge':
                kwh=expected_charge(w,a,end);upper=(end-a)/3600*charge_cost_power(w)
                if kwh is None or not finite(buy):row['complete']=False
                else:
                    row['purchase_ac_kwh']+=kwh;row['purchase_cost_kc']+=kwh*buy
                    row['upper_purchase_ac_kwh']+=upper;row['upper_purchase_cost_kc']+=upper*buy
            elif w['mode']=='sell':
                try:
                    if not finite(w.get('power')) or w['power']<0:raise ValueError('Neplatný prodejní výkon')
                    v,_=sale_values(dict(w,start=a,end=end),plan.get('approved_prices'))
                    row['revenue_kc']+=v;row['sale_ac_kwh']+=(end-a)/3600*w['power']
                except (ValueError,TypeError,KeyError):row['complete']=False
            a=end
    upper_windows=None
    if 'charge_intents' in (plan.get('own_plan') or {}):
        # Expected AC still comes exclusively from the forecast. The protective
        # upper bound reflects the whole approved NT charge intent.
        from ..own_plan import accounting_windows
        upper_windows=[]
        for row in daily.values():
            row['upper_purchase_ac_kwh']=row['upper_purchase_cost_kc']=0.
        for w in accounting_windows(plan):
            if w['mode']!='charge':continue
            kw=charge_cost_power(w)
            upper_windows.append(dict(start=w['start'],end=w['end'],ceiling_kw=kw,upper_ac_kwh=(w['end']-w['start'])/3600*kw))
            for row in daily.values():
                kwh=max(0,min(row['end'],w['end'])-max(row['start'],w['start']))/3600*kw
                row['upper_purchase_ac_kwh']+=kwh
                if finite(buy):row['upper_purchase_cost_kc']+=kwh*buy
    if not ws or cursor!=plan.get('horizon_end'):complete=False
    fields=('purchase_ac_kwh','purchase_cost_kc','upper_purchase_ac_kwh','upper_purchase_cost_kc','sale_ac_kwh','revenue_kc')
    for row in daily.values():
        if not complete or not row['complete']:
            row['complete']=False
            for k in fields:row[k]=None
        else:
            for k in fields:row[k]=round(row[k],6)
        row['net_kc']=round(row['revenue_kc']-row['purchase_cost_kc'],6) if row['complete'] else None
    complete=complete and all(row['complete'] for row in daily.values())
    result={k:round(sum(row[k] for row in daily.values()),6) if complete else None for k in fields}
    return dict(result,complete=complete,conditional=conditional,legacy_nominal_estimate=legacy,
                net_kc=round(result['revenue_kc']-result['purchase_cost_kc'],6) if complete else None,
                days=[dict(date=day,**row) for day,row in daily.items()],charge_windows=details,
                **({'upper_charge_windows':upper_windows} if upper_windows is not None else {}),
                basis='DP quantised DC gain / charge efficiency; legacy nominal AC estimate; not invoice')

def evaluate(plan,sale_values):
    """Cash cost includes *all* grid charging, including reserve, only once."""
    from .energy_charge import charge_cost_power
    r=dict(plan.get('resource_estimates',{}));e=plan.get('economics',{})
    ws=plan.get('windows',[]);buy=e.get('buy_price')
    path_valid=bool(ws);price_valid=True
    revenue=cost=sale_kwh=0.;blocks=changes=0;last=None
    for w in ws:
        if w.get('manual') or w.get('conditional'):path_valid=False
        if w.get('mode') not in ('charge','sell'):last=None;continue
        kwh=(w['end']-w['start'])*w['power']/3600
        if w['mode']=='charge':
            if finite(buy):cost+=(w['end']-w['start'])/3600*charge_cost_power(w)*buy
            last=None;continue
        if not last or last['end']!=w['start']:blocks+=1;changes+=1
        elif abs(last['power']-w['power'])>1e-9:changes+=1
        last=w;sale_kwh+=kwh
        try:amount,_=sale_values(w,plan.get('approved_prices'));revenue+=amount
        except (ValueError,TypeError,KeyError):price_valid=False
    if 'charge_intents' in (plan.get('own_plan') or {}) and finite(buy):
        from ..own_plan import accounting_windows
        cost=sum((w['end']-w['start'])/3600*charge_cost_power(w)*buy for w in accounting_windows(plan) if w['mode']=='charge')
    if not ws or ws[-1].get('end')!=plan.get('horizon_end') or any(a['end']!=b['start'] for a,b in zip(ws,ws[1:])):path_valid=False
    cost_valid=path_valid and finite(buy)
    revenue_valid=path_valid and price_valid
    valid=cost_valid and revenue_valid and r.get('complete') is True and all(finite(r.get(k)) for k in ('house_avoided_kc','inventory_delta_kc','battery_throughput_dc_kwh'))
    cash=revenue-cost if cost_valid and revenue_valid else None
    forecast=expected_cash(plan,sale_values)
    return dict(r,expected_cash=forecast,complete=valid,revenue_kc=round(revenue,6) if revenue_valid else None,
                all_purchase_cost_kc=round(cost,6) if cost_valid else None,
                cashflow_including_reserve_kc=round(cash,6) if cash is not None else None,
                trade_cashflow_kc=e.get('net'),reserve_cost_kc=e.get('reserve_cost'),
                sale_kwh=round(sale_kwh,6),weighted_sale_price_kwh=round(revenue/sale_kwh,6) if revenue_valid and sale_kwh else None,
                sale_blocks=blocks,sale_setpoints=changes,
                total_value_kc=round(cash+r['house_avoided_kc']+r['inventory_delta_kc'],6) if valid else None,
                global_optimum_guaranteed=False)

def rank(row):
    """No arbitrary monetary hurdle; ties favour fewer switching actions."""
    p=row.get('economic_projection',row) or {}
    value=p.get('total_value_kc')
    if not p.get('complete') or not finite(value):return None
    return (round(value,6),-p.get('sale_blocks',0),-p.get('sale_setpoints',0))
