"""Private, read-only log browser and separate period ZIP, independent of HA runtime."""
import hashlib, heapq, json, math, os, sqlite3, tempfile, time, zipfile, shutil
from pathlib import Path
from .runtime_audit import EXPORT_LOCK, log_snapshot, redact, export_path, STREAMS
from .storage_runtime import active_storage

PERIODS={'1 hodina':3600,'2 hodiny':7200,'24 hodin':86400,'7 dní':604800,'30 dní':2592000,'Vše':None}
LEVELS=('DEBUG','INFO','WARNING','ERROR','CRITICAL')
NOTICES=('notification','phone_notification','phone_notification_error')
MAX_LINE=64*1024*1024

def bounds(period,now):
    if period not in PERIODS:raise ValueError('Neplatné období logů')
    seconds=PERIODS[period]
    return (None if seconds is None else now-seconds,now)

def stamp(value):
    return value if type(value) in (float,int) and math.isfinite(value) and value>0 else None

def encoded(row):
    return json.dumps(redact(row),ensure_ascii=False,allow_nan=False,default=str).encode('utf-8')+b'\n'

def normalize(record,source,position,ts=None):
    if not isinstance(record,dict):raise ValueError('Log není JSON objekt')
    # Imported unparsed bytes are already preserved in the full private export.
    # Do not expose opaque base64 in the interactive log browser.
    record=redact(record)
    if 'raw_base64' in record:record=dict(record,raw_base64='[nečitelný původní záznam v úplném exportu]')
    return dict(ts=stamp(ts if ts is not None else record.get('ts')),source=source,position=position,
                level=str(record.get('level','INFO')).upper(),event=str(record.get('event','unknown')),record=record)

def rows(folder,lo,hi,issues,*,level='',stream='',budget=None,notices=False):
    """DB snapshot first; files may contain archived imported duplicates.
    Suppress only exact imported bytes at same path/offset, never guessed duplicates.
    """
    def take():
        if budget is None:return True
        if budget['scanned']>=10000 or time.monotonic()>budget['deadline']:
            budget['limited']=True;return False
        budget['scanned']+=1;return True
    storage=None
    try:storage=active_storage(folder)
    except (OSError,ValueError,TypeError,KeyError,sqlite3.Error) as exc:issues.append('SQLite: '+type(exc).__name__+': '+str(exc))
    db=None
    from contextlib import ExitStack
    with ExitStack() as stack:
        try:
            if storage is not None:
                db=stack.enter_context(storage.transaction())
                sql='SELECT seq,ts,stream,payload_hash,import_key FROM runtime_events WHERE ts<=?'
                args=[hi]
                if lo is not None:sql+=' AND (ts>=? OR ts<=0)';args.append(lo)
                if level:sql+=' AND upper(level)=?';args.append(level)
                if notices:
                    sql+=' AND event IN (?,?,?)'
                    args.extend(NOTICES)
                if stream:sql+=' AND stream=?';args.append(stream)
                for seq,ts,src,digest,import_key in db.execute(sql+' ORDER BY ts DESC,seq DESC',args):
                    if not take():return
                    try:
                        payload=storage.get(db,digest)
                        yield normalize(payload['record'] if import_key else payload,'db_'+src,seq,ts)
                    except (ValueError,TypeError,KeyError,sqlite3.Error) as exc:issues.append('SQLite záznam '+str(seq)+': '+type(exc).__name__)
        except (OSError,ValueError,TypeError,KeyError,sqlite3.Error) as exc:
            issues.append('SQLite čtení: '+type(exc).__name__+': '+str(exc));db=None
        with log_snapshot(folder) as sources:
            for name,src,size in sources:
                if stream and stream not in name:continue
                remaining=size
                while remaining>0:
                    if not take():return
                    offset=src.tell();raw=src.readline(min(remaining,MAX_LINE))
                    if not raw:
                        issues.append(name+': neočekávaný konec');break
                    remaining-=len(raw)
                    if len(raw)==MAX_LINE and not raw.endswith(b'\n'):
                        issues.append(name+': příliš dlouhý záznam; originál zachován')
                        while remaining and not raw.endswith(b'\n'):
                            raw=src.readline(min(remaining,MAX_LINE));remaining-=len(raw)
                            if not raw:break
                        continue
                    if db is not None:
                        try:
                            imported=db.execute('SELECT payload_hash FROM runtime_events WHERE import_key=?',(name+':'+str(offset),)).fetchone()
                            if imported and storage.get(db,imported[0]).get('raw_sha256')==hashlib.sha256(raw).hexdigest():continue
                        except (ValueError,KeyError,sqlite3.Error):pass
                    try:
                        record=json.loads(raw)
                        row=normalize(record,name,offset)
                        encoded(row)
                    except (ValueError,TypeError,UnicodeError):
                        row=normalize({'level':'WARNING','event':'legacy_unparsed','text':redact(raw.decode('utf-8','replace'))},name,offset)
                    if notices and row['event'] not in NOTICES:continue
                    if level and row['level']!=level:continue
                    ts=row['ts']
                    if ts is None or (ts<=hi and (lo is None or ts>=lo)):yield row

def search(folder,period='24 hodin',level='',stream='',query='',now=None,notices=False,offset=0):
    if type(notices) is not bool or type(offset) is not int or not 0<=offset<=9800 or (offset and not notices):
        raise ValueError('Neplatný rozsah historie')
    if level not in ('',*LEVELS) or stream not in ('',*STREAMS) or not isinstance(query,str) or len(query)>200:
        raise ValueError('Neplatný filtr logů')
    now=time.time() if now is None else now;lo,hi=bounds(period,now)
    issues=[];top=[];matches=0;unknown=0;budget=dict(scanned=0,limited=False,deadline=time.monotonic()+3)
    with EXPORT_LOCK:
        iterator=rows(folder,lo,hi,issues,level=level,stream=stream,budget=budget,notices=notices)
        try:
            for row in iterator:
                text=encoded(row).decode('utf-8')
                if not query or query.casefold() in text.casefold():
                    matches+=1;unknown+=row['ts'] is None
                    record=dict(row,record=text[:12000],detail_truncated=len(text)>12000)
                    if notices:
                        data=row['record']
                        record['notice']={k:data.get(k) for k in ('title','message','reason_code','reason','channel','delivered')}
                        if row['event']=='phone_notification_error':
                            record['notice']['delivered']=False
                    item=(row['ts'] or 0,budget['scanned'],record)
                    if len(top)<200+offset:heapq.heappush(top,item)
                    elif item[:2]>top[0][:2]:heapq.heapreplace(top,item)
        finally:iterator.close()
    scanned=budget['scanned'];truncated=budget['limited']
    return dict(rows=[x[2] for x in sorted(top,reverse=True)[offset:]],notices=notices,offset=offset,scanned=scanned,matches=matches,unknown_time=unknown,
                limited=truncated or matches>200+offset,scan_incomplete=truncated,issues=issues[:100],partial=bool(issues),since=lo,until=hi,period=period)

def export_logs(folder,period='24 hodin',now=None):
    now=time.time() if now is None else now;lo,hi=bounds(period,now)
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    path=export_path(folder,'logs_export');issues=[];count=0;unknown=0;checks={}
    with EXPORT_LOCK:
        with tempfile.NamedTemporaryFile(dir=folder,delete=False) as tmp:temporary=Path(tmp.name)
        try:
            with zipfile.ZipFile(temporary,'w',zipfile.ZIP_DEFLATED,compresslevel=3) as z:
                with tempfile.TemporaryFile(dir=folder) as un:
                    with z.open('logs.jsonl','w',force_zip64=True) as known:
                        hashes=[hashlib.sha256(),hashlib.sha256()];sizes=[0,0]
                        for row in rows(folder,lo,hi,issues):
                            data=encoded(row);i=int(row['ts'] is None)
                            (un if i else known).write(data);hashes[i].update(data);sizes[i]+=len(data)
                            count+=1;unknown+=i
                    un.seek(0)
                    with z.open('unknown_time.jsonl','w',force_zip64=True) as dst:shutil.copyfileobj(un,dst,1024*1024)
                for i,name in enumerate(('logs.jsonl','unknown_time.jsonl')):checks[name]=dict(sha256=hashes[i].hexdigest(),bytes=sizes[i])
                manifest=dict(period=period,since=lo,until=hi,records=count,unknown_time=unknown,partial=bool(issues),issues=issues,files=checks,
                    note='UTC epoch; známé časy v rozsahu, neznámé časy zvlášť. Pořadí zdrojů, nikoli globální čas. Opaque legacy bytes pouze v úplném exportu. Soukromá data; nic se nemaže.')
                z.writestr('manifest.json',encoded(manifest))
            os.replace(temporary,path)
        finally:temporary.unlink(missing_ok=True)
    return dict(path=str(path),**manifest)
