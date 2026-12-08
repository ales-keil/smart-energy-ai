"""Stabilization section 01: transactional content-addressed SQLite storage.

No Home Assistant imports and no physical I/O. The caller owns the database
path; existing comparison.sqlite tables are left intact. Activation and the
one-time legacy import are separate work. Call from an executor, not HA loop.
"""
from contextlib import contextmanager, closing
from pathlib import Path
import hashlib
import json
import math
import os
import sqlite3
import time
import zlib

SCHEMA = 1  # independent storage schema; do not alter legacy PRAGMA user_version
MAX_PAYLOAD = 64 * 1024 * 1024
MIN_FREE = 512 * 1024 * 1024
DDL = (
    """CREATE TABLE IF NOT EXISTS storage_schema(
        singleton INTEGER PRIMARY KEY CHECK(singleton=1), version INTEGER NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS payloads(
        digest TEXT PRIMARY KEY CHECK(length(digest)=64), codec TEXT NOT NULL CHECK(codec IN ('json','zlib')),
        raw_size INTEGER NOT NULL CHECK(raw_size>=0), packed_size INTEGER NOT NULL CHECK(packed_size>=0),
        data BLOB NOT NULL CHECK(length(data)=packed_size))""",
    """CREATE TABLE IF NOT EXISTS config_revisions(
        id INTEGER PRIMARY KEY, parent_id INTEGER REFERENCES config_revisions(id),
        created REAL NOT NULL, source TEXT NOT NULL, payload_hash TEXT NOT NULL REFERENCES payloads(digest))""",
    """CREATE TABLE IF NOT EXISTS config_current(
        singleton INTEGER PRIMARY KEY CHECK(singleton=1),
        revision_id INTEGER NOT NULL REFERENCES config_revisions(id))""",
    """CREATE TABLE IF NOT EXISTS config_changes(
        revision_id INTEGER NOT NULL REFERENCES config_revisions(id),
        group_name TEXT NOT NULL, field TEXT NOT NULL,
        old_hash TEXT REFERENCES payloads(digest), new_hash TEXT REFERENCES payloads(digest),
        PRIMARY KEY(revision_id,group_name,field))""",
    """CREATE TABLE IF NOT EXISTS revision_labels(
        revision_id INTEGER PRIMARY KEY REFERENCES config_revisions(id), label TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS model_revisions(
        id INTEGER PRIMARY KEY, created REAL NOT NULL, source TEXT NOT NULL,
        payload_hash TEXT NOT NULL REFERENCES payloads(digest))""",
    """CREATE TABLE IF NOT EXISTS plan_runs(
        id TEXT PRIMARY KEY, request_id TEXT NOT NULL, created REAL NOT NULL,
        mode TEXT NOT NULL CHECK(mode IN ('STOP','SIM','LIVE')), trigger TEXT NOT NULL,
        revision_id INTEGER REFERENCES config_revisions(id), model_id INTEGER REFERENCES model_revisions(id),
        inputs_hash TEXT REFERENCES payloads(digest), old_hash TEXT REFERENCES payloads(digest),
        result_hash TEXT REFERENCES payloads(digest), status TEXT NOT NULL,
        completed REAL, reason TEXT)""",
    """CREATE TABLE IF NOT EXISTS plan_variants(
        run_id TEXT NOT NULL REFERENCES plan_runs(id), ordinal INTEGER NOT NULL,
        label TEXT NOT NULL, status TEXT NOT NULL, reason TEXT,
        payload_hash TEXT REFERENCES payloads(digest), PRIMARY KEY(run_id,ordinal))""",
    """CREATE TABLE IF NOT EXISTS runtime_events(
        seq INTEGER PRIMARY KEY, ts REAL NOT NULL, stream TEXT NOT NULL,
        level TEXT NOT NULL, event TEXT NOT NULL, correlation TEXT,
        payload_hash TEXT NOT NULL REFERENCES payloads(digest),
        import_key TEXT UNIQUE)""",
    """CREATE TABLE IF NOT EXISTS migration_state(
        name TEXT PRIMARY KEY, completed REAL NOT NULL, manifest_hash TEXT REFERENCES payloads(digest))""",
    """CREATE TABLE IF NOT EXISTS storage_stats(
        ts REAL PRIMARY KEY, db_bytes INTEGER NOT NULL, wal_bytes INTEGER NOT NULL,
        raw_bytes INTEGER NOT NULL, packed_bytes INTEGER NOT NULL)""",
    "CREATE INDEX IF NOT EXISTS runtime_events_time ON runtime_events(ts,seq)",
    "CREATE INDEX IF NOT EXISTS runtime_events_stream_time ON runtime_events(stream,ts,seq)",
    "CREATE INDEX IF NOT EXISTS plan_runs_request ON plan_runs(request_id,created)",
    "CREATE INDEX IF NOT EXISTS plan_runs_time ON plan_runs(created)",
)
REQUIRED = {
    'storage_schema': {'singleton','version'}, 'payloads': {'digest','codec','raw_size','packed_size','data'},
    'config_revisions': {'id','parent_id','created','source','payload_hash'},
    'config_current': {'singleton','revision_id'},
    'config_changes': {'revision_id','group_name','field','old_hash','new_hash'},
    'revision_labels': {'revision_id','label'},
    'model_revisions': {'id','created','source','payload_hash'},
    'plan_runs': {'id','request_id','created','mode','trigger','revision_id','model_id','inputs_hash','old_hash','result_hash','status','completed','reason'},
    'plan_variants': {'run_id','ordinal','label','status','reason','payload_hash'},
    'runtime_events': {'seq','ts','stream','level','event','correlation','payload_hash','import_key'},
    'migration_state': {'name','completed','manifest_hash'},
    'storage_stats': {'ts','db_bytes','wal_bytes','raw_bytes','packed_bytes'},
}


def canonical(value):
    """Stable JSON, no NaN or arbitrary stringification of invalid values."""
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('utf-8')
    if len(raw) > MAX_PAYLOAD:
        raise ValueError('Payload exceeds storage limit')
    return raw


def validate_schema(db):
    row = db.execute('SELECT version FROM storage_schema WHERE singleton=1').fetchone()
    if row != (SCHEMA,):
        raise ValueError('Unsupported storage schema')
    for table, fields in REQUIRED.items():
        actual = {r[1] for r in db.execute('PRAGMA table_info('+table+')')}
        if not fields <= actual:
            raise ValueError('Incomplete storage table: '+table)


class Storage:
    """One SQLite file, short independent transactions, no shared connections."""

    def __init__(self, path, *, min_free=MIN_FREE, timeout=5):
        self.path = Path(path)
        self.min_free = min_free
        self.timeout = timeout

    def _open(self, *, write=False, create=False):
        if self.path.is_symlink():
            raise OSError('Refusing symlink database')
        if write:
            import shutil
            if shutil.disk_usage(self.path.parent).free < self.min_free:
                raise OSError('Insufficient free space for storage write')
        if create:
            # Restrictive permissions before SQLite creates any sidecars.
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            os.close(fd)
        mode = 'rw' if write else 'ro'
        db = sqlite3.connect(self.path.resolve().as_uri()+'?mode='+mode, uri=True, timeout=self.timeout, isolation_level=None)
        try:
            db.execute('PRAGMA foreign_keys=ON')
            db.execute('PRAGMA busy_timeout='+str(int(self.timeout*1000)))
            if write:
                db.execute('PRAGMA synchronous=FULL')
            else:
                db.execute('PRAGMA query_only=ON')
            return db
        except BaseException:
            db.close()
            raise

    def initialize(self):
        """Explicit opt-in. The caller must back up existing DB before upgrade."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            db = self._open(write=True, create=not self.path.exists())
        except FileExistsError:
            db = self._open(write=True)
        with closing(db):
            if db.execute('PRAGMA quick_check').fetchone() != ('ok',):
                raise ValueError('SQLite quick_check failed')
            db.execute('BEGIN IMMEDIATE')
            try:
                tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                if 'storage_schema' in tables:
                    validate_schema(db)
                else:
                    if tables.intersection(REQUIRED):
                        raise ValueError('Partial storage schema; refusing overwrite')
                    for sql in DDL:
                        db.execute(sql)
                    db.execute('INSERT INTO storage_schema VALUES(1,?)', (SCHEMA,))
                    validate_schema(db)
                db.commit()
            except BaseException:
                db.rollback()
                raise
            if db.execute('PRAGMA journal_mode=WAL').fetchone()[0].lower() != 'wal':
                raise OSError('Cannot enable WAL')

    @contextmanager
    def transaction(self, *, write=False):
        with closing(self._open(write=write)) as db:
            db.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
            try:
                validate_schema(db)
                yield db
                db.commit()
            except BaseException:
                db.rollback()
                raise

    @staticmethod
    def put(db, value):
        raw = canonical(value)
        digest = hashlib.sha256(raw).hexdigest()
        packed = zlib.compress(raw, 6)
        codec, data = ('zlib', packed) if len(packed) < len(raw) else ('json', raw)
        db.execute('INSERT OR IGNORE INTO payloads VALUES(?,?,?,?,?)', (digest,codec,len(raw),len(data),data))
        # Verify an existing content-addressed row rather than silently accepting corruption.
        Storage.get(db,digest)
        return digest

    @staticmethod
    def get(db, digest):
        row = db.execute('SELECT codec,raw_size,packed_size,data FROM payloads WHERE digest=?',(digest,)).fetchone()
        if row is None:
            raise KeyError(digest)
        codec, size, packed_size, data = row
        if not 0 <= size <= MAX_PAYLOAD or len(data) != packed_size or packed_size > MAX_PAYLOAD:
            raise ValueError('Invalid payload length')
        if codec == 'zlib':
            decoder = zlib.decompressobj()
            try:
                raw = decoder.decompress(data,size+1)
            except zlib.error as exc:
                raise ValueError('Invalid compressed payload') from exc
            if not decoder.eof or decoder.unused_data or decoder.unconsumed_tail:
                raise ValueError('Invalid compressed payload')
        elif codec == 'json':
            raw = data
        else:
            raise ValueError('Unknown payload codec')
        if len(raw) != size or hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError('Payload checksum mismatch')
        return json.loads(raw)

    def append_event(self, stream, record, *, import_key=None):
        """Caller is responsible for redaction; never stringify arbitrary objects."""
        if not isinstance(record,dict) or not isinstance(stream,str) or not stream:
            raise ValueError('Invalid event')
        ts = record.get('ts',time.time())
        if type(ts) not in (int,float) or not math.isfinite(ts):
            raise ValueError('Invalid event timestamp')
        with self.transaction(write=True) as db:
            digest = self.put(db,record)
            if import_key is not None:
                old = db.execute('SELECT seq,stream,payload_hash FROM runtime_events WHERE import_key=?',(import_key,)).fetchone()
                if old:
                    if old[1:] != (stream,digest):
                        raise ValueError('Conflicting imported event')
                    return old[0]
            return db.execute('INSERT INTO runtime_events(ts,stream,level,event,correlation,payload_hash,import_key) VALUES(?,?,?,?,?,?,?)',
                (ts,stream,str(record.get('level','INFO')),str(record.get('event','unknown')),record.get('correlation'),digest,import_key)).lastrowid

    def stats(self):
        with self.transaction() as db:
            count,raw,packed = db.execute('SELECT count(*),coalesce(sum(raw_size),0),coalesce(sum(packed_size),0) FROM payloads').fetchone()
            counts = {table:db.execute('SELECT count(*) FROM '+table).fetchone()[0] for table in ('runtime_events','config_revisions','plan_runs','model_revisions')}
        def size(path):
            try:
                return path.stat().st_size
            except FileNotFoundError:
                return 0
        return dict(payload_count=count,raw_bytes=raw,packed_bytes=packed,db_bytes=size(self.path),
                    wal_bytes=size(Path(str(self.path)+'-wal')),shm_bytes=size(Path(str(self.path)+'-shm')),counts=counts)

    def check(self, *, full=False):
        with self.transaction() as db:
            result = db.execute('PRAGMA integrity_check' if full else 'PRAGMA quick_check').fetchall()
            if result != [('ok',)] or db.execute('PRAGMA foreign_key_check').fetchone():
                raise ValueError('Storage integrity check failed')
            if full:
                for digest, in db.execute('SELECT digest FROM payloads'):
                    self.get(db,digest)
        return True
