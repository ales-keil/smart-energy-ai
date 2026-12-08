"""Configuration history, independent of HA and actuator recovery.

Only configuration groups are stored here. Runtime state (mode, physical
snapshot, pending commands and execution plan) is deliberately excluded.
Validation is supplied by the caller and runs before committing any change.
"""
from copy import deepcopy
import time
from .storage import canonical

GROUPS = frozenset(('decision','battery','economy','car','house','manual',
                    'adaptive','notifications','diagnostics','mapping','layout'))

class RevisionConflict(ValueError):
    """The preview is no longer based on the current revision."""


def checked(value, validate):
    if not isinstance(value,dict) or set(value)!=GROUPS or any(not isinstance(v,dict) for v in value.values()):
        raise ValueError('Invalid configuration groups')
    result=validate(deepcopy(value))
    if not isinstance(result,dict) or set(result)!=GROUPS or any(not isinstance(v,dict) for v in result.values()):
        raise ValueError('Invalid validated configuration')
    canonical(result)
    return result


class Revisions:
    def __init__(self, storage, validate):
        self.storage=storage
        self.validate=validate

    def _read(self,db,revision):
        row=db.execute('SELECT id,parent_id,created,source,payload_hash FROM config_revisions WHERE id=?',(revision,)).fetchone()
        if row is None:
            raise ValueError('Unknown configuration revision')
        return dict(id=row[0],parent_id=row[1],created=row[2],source=row[3],
                    config=self.storage.get(db,row[4]))

    def _current(self,db):
        row=db.execute('SELECT revision_id FROM config_current WHERE singleton=1').fetchone()
        return self._read(db,row[0]) if row else None

    def current(self):
        with self.storage.transaction() as db:
            return self._current(db)

    def get(self,revision):
        with self.storage.transaction() as db:
            return self._read(db,revision)

    def list(self,limit=100,before=None):
        if type(limit) is not int or not 1<=limit<=1000:
            raise ValueError('Invalid limit')
        with self.storage.transaction() as db:
            return [dict(id=i,parent_id=p,created=t,source=s,label=l)
                for i,p,t,s,l in db.execute(
                    'SELECT r.id,r.parent_id,r.created,r.source,l.label FROM config_revisions r '
                    'LEFT JOIN revision_labels l ON l.revision_id=r.id '
                    'WHERE (? IS NULL OR r.id<?) ORDER BY r.id DESC LIMIT ?', (before,before,limit))]

    @staticmethod
    def changes(old,new):
        result=[]
        for group in sorted(GROUPS):
            a=(old or {}).get(group,{})
            b=new.get(group,{})
            for field in sorted(set(a)|set(b)):
                if field in a and field in b and canonical(a[field])==canonical(b[field]):
                    continue
                result.append(dict(group=group,field=field,old_present=field in a,
                    new_present=field in b,old=a.get(field),new=b.get(field)))
        return result

    def _commit(self,db,config,expected,source):
        if not isinstance(source,str) or not source or len(source)>200:
            raise ValueError('Invalid revision source')
        current=self._current(db)
        actual=current['id'] if current else None
        if actual!=expected:
            raise RevisionConflict('Configuration changed; reload preview')
        config=checked(config,self.validate)
        if current and canonical(current['config'])==canonical(config):
            return actual
        digest=self.storage.put(db,config)
        revision=db.execute('INSERT INTO config_revisions(parent_id,created,source,payload_hash) VALUES(?,?,?,?)',
            (actual,time.time(),source,digest)).lastrowid
        for change in self.changes(current['config'] if current else None,config):
            old_hash=self.storage.put(db,change['old']) if change['old_present'] else None
            new_hash=self.storage.put(db,change['new']) if change['new_present'] else None
            db.execute('INSERT INTO config_changes VALUES(?,?,?,?,?)',(revision,change['group'],change['field'],old_hash,new_hash))
        db.execute('INSERT INTO config_current VALUES(1,?) ON CONFLICT(singleton) DO UPDATE SET revision_id=excluded.revision_id',(revision,))
        return revision

    def save(self,config,*,expected,source='settings'):
        with self.storage.transaction(write=True) as db:
            return self._commit(db,config,expected,source)

    def _candidate(self,db,revision,groups,expected):
        if not isinstance(groups,(list,tuple,set,frozenset)) or not groups or not set(groups)<=GROUPS:
            raise ValueError('Invalid restore groups')
        current=self._current(db)
        if current is None or current['id']!=expected:
            raise RevisionConflict('Configuration changed; reload preview')
        old=self._read(db,revision)['config']
        candidate=deepcopy(current['config'])
        for group in groups:
            candidate[group]=deepcopy(old[group])
        candidate=checked(candidate,self.validate)
        # A validator must not implicitly change unselected groups.
        for group in GROUPS-set(groups):
            if canonical(candidate[group])!=canonical(current['config'][group]):
                raise ValueError('Restore would change unselected group: '+group)
        return current,candidate

    def preview_restore(self,revision,groups,*,expected):
        with self.storage.transaction() as db:
            current,candidate=self._candidate(db,revision,groups,expected)
            return dict(from_revision=revision,expected=expected,groups=sorted(set(groups)),
                        changes=self.changes(current['config'],candidate),config=candidate)

    def restore(self,revision,groups,*,expected):
        with self.storage.transaction(write=True) as db:
            _,candidate=self._candidate(db,revision,groups,expected)
            return self._commit(db,candidate,expected,'restore:'+str(revision))

    def label(self,revision,label):
        if not isinstance(label,str) or not label.strip() or len(label)>120:
            raise ValueError('Invalid revision label')
        with self.storage.transaction(write=True) as db:
            self._read(db,revision)
            db.execute('INSERT INTO revision_labels VALUES(?,?) ON CONFLICT(revision_id) DO UPDATE SET label=excluded.label',
                       (revision,label.strip()))
