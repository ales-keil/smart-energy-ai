"""Import closed daily 2.6.4 statistics without double counting overlapping days.
Never import a live sample, controller ownership, FIFO lots or an ambiguous carry.
Both ledgers update in one SQLite transaction. Existing data remain authoritative.
"""
import datetime as dt, json, math
from contextlib import closing
from .engine import site_stats,energy_accounts
from .monitoring import get,put
from .data_backup import archive_locked

def read(path):
    if not path.is_file():return None
    if path.stat().st_size>64*1024*1024:raise ValueError('Historický soubor je příliš velký')
    doc=json.loads(path.read_text(encoding='utf-8-sig'))
    if not isinstance(doc,dict) or doc.get('schema')!=2 or not isinstance(doc.get('days'),dict):raise ValueError('Neznámé schéma historie '+path.name)
    return doc

def merge(ledger,source,t,blank,trade=False):
    today=dt.datetime.fromtimestamp(t,site_stats.TZ).date().isoformat();dst=ledger.setdefault('days',{});count=skip=0
    for day,row in sorted(source['days'].items()):
        if dt.date.fromisoformat(day).isoformat()!=day or not isinstance(row,dict):raise ValueError('Neplatný den historie')
        if day>=today or day in dst:skip+=1;continue
        result={}
        for k,default in blank().items():
            v=row.get(k)
            if v is None:
                # New schema must not silently treat an unknown price as zero.
                raise ValueError('Chybí historická hodnota '+k)
            if type(v) not in (int,float) or not math.isfinite(v) or abs(v)>1e12 or (v<0 and k not in ('revenue','matched_revenue')):raise ValueError('Neplatná historická hodnota '+k)
            result[k]=v
        if not trade:
            if result['seconds']>90000 or abs(result['import_nt_kwh']+result['import_vt_kwh']+result['import_unknown_tariff_kwh']-result['import_kwh'])>.01:raise ValueError('Nesouhlasí historické měření tarifu')
        elif result['matched_sell_kwh']+result['unpriced_sell_kwh']>result['sell_kwh']+.01:raise ValueError('Nesouhlasí FIFO historie')
        dst[day]=result;count+=1
    ledger['schema']=2
    return count,skip

def import_history(journal,settings,cfg,t):
    base=journal.base/'packages'/'energie_ai'/'data'
    sources=[('site_ledger',read(base/'energie_bilance_site_data.json'),site_stats.blank,False),('live_ledger',read(base/'baterie_ai_statistiky.json'),energy_accounts.blank,True)]
    if not any(s for _,s,_,_ in sources):raise ValueError('Nenalezeny soubory historie 2.6.4')
    with journal.export_lock,journal.lock:
        backup=archive_locked(journal,settings,cfg,'preimport')
        report={}
        with closing(journal.connect()) as c,c:
            for key,source,blank,trade in sources:
                if source is None:continue
                ledger=get(c,key,{})
                count,skip=merge(ledger,source,t,blank,trade)
                report[key]={'imported':count,'skipped_overlap_or_today':skip,'carry_skipped':bool(source.get('carry'))}
                ledger['history']='Import uzavřených dnů 2.6.4 bez překryvu'
                put(c,key,ledger)
            put(c,'history_import',{'at':t,'result':report})
        return {'path':str(backup),'report':report}
