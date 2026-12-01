import json
import unittest
from pathlib import Path
from unittest.mock import patch
from test_sync import FakeAPI
import amber_sync as sync
import retention
from tempfile import TemporaryDirectory

class RetentionTest(unittest.TestCase):
    def setUp(self):
        self.temp=TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.api=FakeAPI()
        self.cfg={'root':str(self.root),'reserve_bytes':0}
        self.e=sync.Engine(self.cfg,self.api)
        self.e.state['website']={'commit':'a'*40}
        for n in range(1,8):
            release=self.api.add('AMBER','1.0.'+str(n))
            self.e.sync_release('AMBER',release)
        self.e.manifest()
        pages=self.root/'page-fixtures'
        pages.mkdir()
        self.pages=pages
        self.status={'components':{x:{'ok':True} for x in (*sync.PRODUCTS,'website')}}
        self.ident='AMBER/1.0.1'
        self.now=1700000000
    def run_gc(self,**kwargs):
        with patch('retention.active_pair',return_value=('a'*40,'b'*40)),patch('retention.deployment',return_value=(self.pages,{})),patch('retention.time.time',return_value=self.now):
            uid=retention.scheduled(self.e,self.status,**kwargs)
        return json.loads((self.e.private/'plans'/(uid+'.json')).read_text())
    def test_preview_failure_references_and_disk_reclamation(self):
        row=self.e.state['records'][self.ident]
        src=retention.public(self.e,row)
        self.assertEqual(self.run_gc()['mode'],'preview')
        self.assertTrue(src.exists())
        retention.policy(self.e,True)
        self.status['components']['website']['ok']=False
        self.assertEqual(self.run_gc()['skip'],'SYNC_INCOMPLETE')
        self.status['components']['website']['ok']=True
        with patch.object(self.e,'pins',return_value={p:({'1.0.2'} if p=='AMBER' else set()) for p in sync.PRODUCTS}):
            self.assertFalse(self.run_gc(previous_refs={self.ident})['candidates'])
        ref=self.pages/'index.html'
        ref.write_text('<a href="/mirror/v1/amber/1.0.1/AMBER-1.0.1-Setup-x64.exe">file</a>')
        self.assertNotIn(self.ident,self.run_gc(dry=True)['candidates'])
        ref.unlink()
        size=sum(f.stat().st_size for f in src.iterdir())
        self.run_gc()
        self.assertFalse(src.exists())
        q=retention.target(self.e,row)
        self.assertTrue(q.exists())
        self.e=sync.Engine(self.cfg,self.api)
        self.now+=86399
        self.assertFalse(self.run_gc()['actions'])
        self.now+=1
        with patch.object(self.e,'pins',return_value={p:({'1.0.1'} if p=='AMBER' else set()) for p in sync.PRODUCTS}):
            self.run_gc()
        self.assertTrue(q.exists())
        record=self.e.state['records'][self.ident]
        asset=next(iter(record['release']['files'].values()))
        original=self.api.payloads[asset['url']]
        self.api.payloads[asset['url']]=b'damaged'
        self.assertIn('skip',self.run_gc())
        self.assertTrue(q.exists())
        self.api.payloads[asset['url']]=original
        report=self.run_gc()
        self.assertEqual(next(a['bytes'] for a in report['actions'] if a['id']==self.ident),size)
        self.assertFalse(q.exists())
        self.assertFalse(self.run_gc()['actions'])
        retention.restore(self.e,'AMBER','1.0.1')
        sync.inventory(src,record['release'])
        self.assertNotIn(self.ident,self.run_gc()['candidates'])
    def test_unsafe_path_does_not_delete_and_interrupted_move_recovers(self):
        retention.policy(self.e,True)
        self.run_gc()
        row=self.e.state['records'][self.ident]
        q=retention.target(self.e,row)
        row['status']='gc-moving'
        self.e.save()
        self.e=sync.Engine(self.cfg,self.api)
        self.run_gc()
        self.assertTrue(q.exists())
        self.now+=86401
        (q/'foreign.exe').write_bytes(b'preserve')
        self.assertIn('skip',self.run_gc())
        self.assertEqual((q/'foreign.exe').read_bytes(),b'preserve')
