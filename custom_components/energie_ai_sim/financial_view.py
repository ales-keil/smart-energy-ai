"""Read-only financial presentation. Civil-day estimates are not FIFO or gate groups."""
import datetime as dt
from .engine import site_stats as site,energy_plan_policy as policy
from .engine.energy_charge import charge_cost_power

def rounded(value,digits=4):
    return round(value,digits) if value is not None else None

def plan_day(plan,day):
    lo,hi=day['start'],day['end']
    econ=plan.get('economics') or {}
    buy=site.num(econ.get('buy_price'));cap=site.num(plan.get('capacity_kwh'))
    approved=plan.get('approved_prices')
    windows=[];covered=0;last=lo;previous=None;invalid=False
    totals=dict(buy_kwh=0.,sell_kwh=0.,cost=0.,revenue=0.,reserve_cost=0.)
    missing_cost=missing_revenue=missing_energy=False
    for w in sorted(plan.get('windows',[]),key=lambda v:v['start']):
        start,end=w['start'],w['end']
        a,z=max(lo,start),min(hi,end)
        end_soc=site.num(w.get('end_soc'))
        manual=bool(w.get('manual'));mode=w.get('mode')
        prior=site.num(w.get('start_soc'))
        if prior is None and previous and previous['end']==start and not previous.get('manual'):
            prior=site.num(previous.get('end_soc'))
        previous=w
        if z<=a:continue
        if a<last:invalid=True
        covered+=max(0,z-max(last,a));last=max(last,z)
        power=site.num(w.get('power'));active=not manual and mode in ('charge','sell')
        # Charge rows are conservative AC upper bounds; SOC remains forecast.
        if active and mode=='charge' and power is not None:power=charge_cost_power(w)
        kwh=(z-a)/3600*power if active and power is not None and power>=0 else None
        delta=(end_soc-prior)*cap/100 if not manual and a==start and z==end and prior is not None and end_soc is not None and cap is not None and cap>0 else None
        amount=None
        if active and kwh is None:missing_energy=True
        if active and mode=='charge':
            if kwh is not None:totals['buy_kwh']+=kwh
            if buy is None or kwh is None:missing_cost=True
            else:
                cost=kwh*buy;totals['cost']+=cost;amount=-cost
                if w.get('reserve_charge'):totals['reserve_cost']+=cost
        if active and mode=='sell':
            if kwh is not None:totals['sell_kwh']+=kwh
            if kwh is not None:
                try:amount,_=policy.sale_values(dict(w,start=a,end=z),approved)
                except (ValueError,TypeError,KeyError):pass
            if amount is None:missing_revenue=True
            else:totals['revenue']+=amount
        windows.append(dict(start=a,end=z,mode=mode,manual=manual,conditional=bool(w.get('conditional')),reserve=bool(w.get('reserve_charge')),power=power,kwh=rounded(kwh),upper=active and mode=='charge',amount=rounded(amount),delta_dc_kwh=rounded(delta),end_soc=end_soc if z==end else None,avg=rounded(amount/kwh) if mode=='sell' and amount is not None and kwh else site.num(w.get('avg'))))
    available=bool(windows) and not invalid
    if missing_energy:totals['buy_kwh']=totals['sell_kwh']=None
    if missing_cost:totals['cost']=totals['reserve_cost']=None
    if missing_revenue:totals['revenue']=None
    if not available:totals=dict.fromkeys(totals)
    net=totals['revenue']-totals['cost'] if totals['revenue'] is not None and totals['cost'] is not None else None
    return dict(date=day['date'],covered_seconds=covered if available else None,complete=available and covered==hi-lo,available=available,conditional=any(w['conditional'] for w in windows),manual=any(w['manual'] for w in windows),price_basis='approved_quarters' if approved is not None else 'window_average_estimate',net=rounded(net,2),windows=windows,**{k:rounded(v) for k,v in totals.items()})

def actual_site(rows,span):
    """Known priced subtotals stay separate from full (possibly unknown) totals."""
    rows=list(rows)
    measured=sum(r.get('seconds',0) for r in rows)
    gaps=sum(r.get('gap_seconds',0) for r in rows)
    result=dict(available=measured>0,days=sum(r.get('seconds',0)>0 for r in rows),hours=rounded(measured/3600,2) if rows else None,gap_hours=rounded(gaps/3600,2) if rows else None,coverage=rounded(min(100,100*measured/span),2) if rows and span>0 else None,complete_time=bool(measured and measured>=span-1))
    vals={k:sum(site.upgrade_row(dict(r))[k] for r in rows) for k in site.blank()}
    for k in ('import_kwh','export_kwh','import_nt_kwh','import_vt_kwh','import_unknown_tariff_kwh','unpriced_import_kwh','unpriced_export_kwh'):
        result[k]=rounded(vals[k]) if measured else None
    cost_ok=measured>0 and vals['unpriced_import_kwh']<=1e-8
    revenue_ok=measured>0 and vals['unpriced_export_kwh']<=1e-8
    result.update(cost=rounded(vals['cost'],2) if cost_ok else None,revenue=rounded(vals['revenue'],2) if revenue_ok else None,
                  net=rounded(vals['revenue']-vals['cost'],2) if cost_ok and revenue_ok else None,
                  known_cost=rounded(vals['cost'],2) if measured else None,known_revenue=rounded(vals['revenue'],2) if measured else None,
                  known_net=rounded(vals['revenue']-vals['cost'],2) if measured else None,complete_price=bool(cost_ok and revenue_ok))
    return result

def view(calendar,history,sources,ledger,trade,now):
    today=site.local_day(now);key=today.isoformat();days=ledger.get('days',{})
    closed={k:v for k,v in days.items() if k<key}
    actual=[]
    for d in calendar:
        date=d['date'];span=min(now,d['end'])-d['start']
        row=actual_site([days[date]] if date==key and date in days else [],max(0,span))
        actual.append(dict(date=date,future=date>key,**row))
    periods={}
    for n in (1,7,30,60):
        start=today-dt.timedelta(days=n)
        periods[str(n)]=actual_site((v for k,v in closed.items() if k>=start.isoformat()),site.midnight(today)-site.midnight(start))
    first=dt.date.fromisoformat(min(closed)) if closed else today
    total=actual_site(closed.values(),site.midnight(today)-site.midnight(first))
    total['from']=first.isoformat() if closed else None
    estimates=[]
    for d in history:
        for name,state in d['sources'].items():
            for kind in ('original','latest'):
                revision=state[kind]
                if kind=='original' and revision['id']==state['latest']['id']:continue
                detail=revision.get('financial')
                estimates.append(dict(date=d['date'],source=name,revision=kind,id=revision['id'],created=revision.get('created'),stale=bool(state.get('stale') or kind=='original'),detail=detail))
    gates=[]
    for name,item in sources.items():
        p=item.get('plan') or {};econ=p.get('economics')
        if not econ:continue
        gates.append(dict(source=name,available=bool(item.get('available')),created=p.get('created'),strategy=econ.get('strategy'),scope=econ.get('scope'),minimum=econ.get('minimum'),enabled=econ.get('enabled'),ok=econ.get('ok'),net=econ.get('net'),reserve_cost=econ.get('reserve_cost'),prior_adaptive_cost=econ.get('prior_adaptive_cost'),rejected_net=econ.get('rejected_net'),groups=econ.get('groups',[]),cycles=econ.get('cycles',[]),capacity_kwh=p.get('capacity_kwh'),efficiency_cycle=p.get('efficiency_cycle')))
    return dict(actual_days=actual,periods=periods,total=total,trade_today={k[5:]:v for k,v in trade.items() if k.startswith('dnes_')},estimates=estimates,gates=gates)
