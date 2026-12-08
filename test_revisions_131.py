"""Tests for immutable revisions, selective restore and optimistic locking."""
import concurrent.futures
import pathlib
import sys
import tempfile
import types
import unittest

base=pathlib.Path(__file__).parent/'custom_components'/'energie_ai_sim'
if 'energie_ai_sim' not in sys.modules:
    m=types.ModuleType('energie_ai_sim')
    m.__path__=[str(base)]
    sys.modules[m.__name__]=m
from energie_ai_sim.storage import Storage
from energie_ai_sim.revisions import GROUPS, Revisions, RevisionConflict

def config(power=3,price=4):
    result={g:{} for g in GROUPS}
    result['battery']={'power':power,'nullable':None}
    result['economy']={'price':price}
    return result

def validate(data):
    if not 0<data['battery']['power']<=15:
        raise ValueError('Power out of range')
    return data

class RevisionTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.storage=Storage(pathlib.Path(self.tmp.name)/'db.sqlite',min_free=0)
        self.storage.initialize()
        self.r=Revisions(self.storage,validate)
        self.first=self.r.save(config(),expected=None)

    def test_noop_and_immutable(self):
        self.assertEqual(self.r.save(config(),expected=self.first),self.first)
        next_id=self.r.save(config(5),expected=self.first)
        self.assertNotEqual(next_id,self.first)
        self.assertEqual(self.r.get(self.first)['config'],config())
        self.assertEqual(self.r.current()['parent_id'],self.first)

    def test_partial_restore_and_restart(self):
        second=self.r.save(config(6,7),expected=self.first)
        preview=self.r.preview_restore(self.first,['battery'],expected=second)
        self.assertEqual(preview['config'],config(3,7))
        self.assertEqual(len(preview['changes']),1)
        self.assertEqual(self.r.current()['id'],second)
        third=self.r.restore(self.first,['battery'],expected=second)
        other=Revisions(Storage(self.storage.path,min_free=0),validate)
        self.assertEqual(other.current()['id'],third)
        self.assertEqual(other.current()['config'],config(3,7))
        self.assertEqual(other.get(second)['config'],config(6,7))

    def test_invalid_and_stale(self):
        with self.assertRaises(ValueError):
            self.r.save(config(16),expected=self.first)
        second=self.r.save(config(8),expected=self.first)
        with self.assertRaises(RevisionConflict):
            self.r.restore(self.first,['battery'],expected=self.first)
        with self.assertRaises(ValueError):
            self.r.restore(self.first,['physical_snapshot'],expected=second)
        self.assertEqual(len(self.r.list()),2)

    def test_concurrent_compare_and_swap(self):
        def save(power):
            try:
                return self.r.save(config(power),expected=self.first)
            except RevisionConflict:
                return None
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            result=list(pool.map(save,[4,5]))
        self.assertEqual(sum(x is not None for x in result),1)
        self.assertEqual(len(self.r.list()),2)

    def test_labels_and_null_vs_missing(self):
        self.r.label(self.first,'Zimní nastavení')
        self.assertEqual(self.r.list()[0]['label'],'Zimní nastavení')
        changed=config()
        del changed['battery']['nullable']
        rev=self.r.save(changed,expected=self.first)
        with self.storage.transaction() as db:
            old,new=db.execute("SELECT old_hash,new_hash FROM config_changes WHERE revision_id=? AND field='nullable'",(rev,)).fetchone()
            self.assertIsNotNone(old)
            self.assertIsNone(self.storage.get(db,old))
            self.assertIsNone(new)

    def test_validation_cannot_change_unselected_group(self):
        second=self.r.save(config(8,9),expected=self.first)
        def validator(data):
            if data['battery']['power']==3:
                data['economy']['price']=1
            return validate(data)
        r=Revisions(self.storage,validator)
        with self.assertRaises(ValueError):
            r.restore(self.first,['battery'],expected=second)
        self.assertEqual(self.r.current()['id'],second)
