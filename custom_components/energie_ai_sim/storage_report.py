"""Actual storage measurements. No implicit cleanup, vacuum or forecast fabrication."""
import datetime as dt, os, shutil, sqlite3, time
from pathlib import Path
from zoneinfo import ZoneInfo
from .runtime_audit import is_log_name,is_diagnostic_export
from .storage_runtime import active_storage

TZ=ZoneInfo('Europe/Prague')
DAY=86400
def size(path):
    try:return path.stat().st_size if path.is_file() and not path.is_symlink() else 0
    except FileNotFoundError:return 0

def day_start(now):
    return dt.datetime.combine(dt.datetime.fromtimestamp(now,TZ).date(),dt.time(),TZ).timestamp()

def trend(points,now):
    # Payload size is independent of WAL checkpoint oscillations.
    recent=[p for p in points if now-30*DAY<=p['ts']<=now]
    if len(recent)<3 or recent[-1]['ts']-recent[0]['ts']<2*DAY:return dict(bytes_per_day=None,days_observed=None,projection={})
    first,last=recent[0],recent[-1]
    days=(last['ts']-first['ts'])/DAY
    rate=(last['packed_bytes']-first['packed_bytes'])/days
    return dict(bytes_per_day=round(rate),days_observed=round(days,2),
        projection={str(d):round(max(0,rate)*d) for d in (7,30,365)} if rate>=0 else {})

def report(folder,now=None,*,sample=False,storage=None):
    now=time.time() if now is None else now;folder=Path(folder)
    out=dict(at=now,available=False,issues=[],files={},counts={},history=[],growth=trend([],now),integrity='neověřeno')
    try:
        disk=shutil.disk_usage(folder)
        out['disk']=dict(total=disk.total,free=disk.free,used=disk.used)
        path=folder/'comparison.sqlite'
        sizes=dict(db=size(path),wal=size(Path(str(path)+'-wal')),shm=size(Path(str(path)+'-shm')),logs=0,exports=0,archives=0,other=0)
        for root,dirs,files in os.walk(folder,followlinks=False):
            dirs[:]=[d for d in dirs if not (Path(root)/d).is_symlink()]
            for name in files:
                p=Path(root)/name
                if p in (path,Path(str(path)+'-wal'),Path(str(path)+'-shm')):continue
                category='archives' if p.parent!=folder else 'logs' if is_log_name(name) else 'exports' if is_diagnostic_export(name) else 'other'
                sizes[category]+=size(p)
        out['files']=sizes;out['total_bytes']=sum(sizes.values())
    except OSError as exc:out['issues'].append('Soubory: '+str(exc))
    try:
        storage=storage or active_storage(folder)
        if storage is None:return out
        with storage.transaction() as db:
            count,raw,packed=db.execute('SELECT count(*),coalesce(sum(raw_size),0),coalesce(sum(packed_size),0) FROM payloads').fetchone()
            counts={}
            tables={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            for table in ('runtime_events','config_revisions','plan_runs','plan_variants','model_revisions','samples','snapshots','forecasts','changes','incidents'):
                if table in tables:counts[table]=db.execute('SELECT count(*) FROM '+table).fetchone()[0]
            m=db.execute('SELECT p.raw_size,p.packed_size FROM model_revisions m JOIN payloads p ON p.digest=m.payload_hash ORDER BY m.id DESC LIMIT 1').fetchone()
            latest=db.execute('SELECT max(ts) FROM storage_stats').fetchone()[0]
            valid=db.execute('PRAGMA quick_check').fetchall()==[('ok',)] and db.execute('PRAGMA foreign_key_check').fetchone() is None
            out.update(available=True,counts=counts,payload_count=count,raw_bytes=raw,packed_bytes=packed,
                saved_bytes=raw-packed,compression_pct=round(100*(raw-packed)/raw,2) if raw else None,
                model_raw_bytes=m[0] if m else None,model_packed_bytes=m[1] if m else None,
                integrity='quick_check + foreign_key_check OK' if valid else 'ERROR')
        if sample and valid and (latest is None or latest<day_start(now)) and 'db' in out['files']:
            with storage.transaction(write=True) as db:
                # A concurrent self-check may have recorded the day already.
                if not db.execute('SELECT 1 FROM storage_stats WHERE ts>=? AND ts<=? LIMIT 1',(day_start(now),now)).fetchone():
                    db.execute('INSERT INTO storage_stats VALUES(?,?,?,?,?)',(now,out['files']['db'],out['files']['wal'],raw,packed))
        with storage.transaction() as db:
            # One newest sample per civil day; retain underlying measurements indefinitely.
            daily={}
            for t,d,w,r,p in db.execute('SELECT ts,db_bytes,wal_bytes,raw_bytes,packed_bytes FROM storage_stats WHERE ts>=? AND ts<=? ORDER BY ts',(now-366*DAY,now)):
                daily[dt.datetime.fromtimestamp(t,TZ).date().isoformat()]=dict(ts=t,db_bytes=d,wal_bytes=w,raw_bytes=r,packed_bytes=p)
            points=list(daily.values());out['history']=points;out['growth']=trend(points,now)
    except (OSError,ValueError,TypeError,KeyError,sqlite3.Error) as exc:out['issues'].append('SQLite: '+type(exc).__name__+': '+str(exc))
    return out

def export_breakdown(db,active):
    """Measure the pinned SQLite snapshot without expanding BLOBs.
    Reference byte totals are not physical disk usage and categories may overlap.
    Do not call periodically: these queries are part of an explicit full export.
    """
    out=dict(sqlite_logical_bytes=db.execute('PRAGMA page_count').fetchone()[0]*db.execute('PRAGMA page_size').fetchone()[0],legacy_tables={},payloads=None,references={})
    for table in ('samples','snapshots'):
        count,packed=db.execute('SELECT count(*),coalesce(sum(length(data)),0) FROM '+table).fetchone()
        out['legacy_tables'][table]=dict(rows=count,stored_data_bytes=packed)
    if not active:return out
    count,raw,packed=db.execute('SELECT count(*),coalesce(sum(raw_size),0),coalesce(sum(packed_size),0) FROM payloads').fetchone()
    out['payloads']=dict(unique_objects=count,raw_bytes=raw,packed_bytes=packed)
    queries={
        'runtime_events':'SELECT payload_hash AS digest FROM runtime_events',
        'model_revisions':'SELECT payload_hash AS digest FROM model_revisions',
        'plan_inputs':'SELECT inputs_hash AS digest FROM plan_runs',
        'plan_results':'SELECT result_hash AS digest FROM plan_runs',
        'plan_previous':'SELECT old_hash AS digest FROM plan_runs',
        'plan_model_links':'SELECT m.payload_hash AS digest FROM plan_runs r JOIN model_revisions m ON m.id=r.model_id',
        'plan_variants':'SELECT payload_hash AS digest FROM plan_variants',
        'config_revisions':'SELECT payload_hash AS digest FROM config_revisions',
    }
    for key,query in queries.items():
        # Group first; a repeated hash needs only one payload row lookup.
        n,u,expanded,unique,packed=db.execute(
            'SELECT coalesce(sum(r.n),0),count(*),coalesce(sum(r.n*p.raw_size),0),coalesce(sum(p.raw_size),0),coalesce(sum(p.packed_size),0) '
            'FROM (SELECT digest,count(*) AS n FROM ('+query+') WHERE digest IS NOT NULL GROUP BY digest) r JOIN payloads p ON p.digest=r.digest'
        ).fetchone()
        out['references'][key]=dict(references=n,unique_objects=u,expanded_raw_bytes=expanded,unique_raw_bytes=unique,unique_packed_bytes=packed,repeated_raw_bytes=expanded-unique)
    return out
