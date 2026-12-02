import json
import shutil
import unittest
from pathlib import Path
from unittest.mock import patch
from test_sync import FakeAPI
import amber_sync as sync
import retention
from audit_staging import classify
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
            uid=retention.scheduled(self.e,self.status,**kwargs)['id']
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
    def test_legacy_mirror_and_staging_block_cleanup_without_moving_data(self):
        source=retention.public(self.e,self.e.state['records'][self.ident])
        self.status['components'].pop('AmberLink')
        report=self.run_gc(dry=True)
        self.assertEqual((report['outcome'],report['skip']),('skipped','LEGACY_MIRROR_STATUS'))
        self.status['components']['AmberLink']={'ok':True}
        index_path=self.e.public/'mirror'/'index.json'
        index=json.loads(index_path.read_text())
        legacy=json.loads(index_path.read_text())
        legacy['products'].pop('AmberLink')
        index_path.write_text(json.dumps(legacy))
        report=self.run_gc(dry=True)
        self.assertEqual((report['outcome'],report['skip']),('skipped','LEGACY_MIRROR_INDEX'))
        index_path.write_text(json.dumps(index))
        duplicate=self.e.private/'staging'/('a'*32)
        shutil.copytree(source,duplicate)
        unknown=self.e.private/'staging'/('b'*32)
        unknown.mkdir()
        report=self.run_gc(dry=True)
        self.assertEqual(report['skip'],'STAGING_REVIEW_REQUIRED')
        self.assertEqual(report['staging_entries'],2)
        self.assertEqual(report['actions'],[])
        self.assertEqual(classify(self.e,duplicate)['outcome'],'verified_duplicate')
        self.assertEqual(classify(self.e,unknown)['outcome'],'receipt_missing_or_unsafe')
        self.e.state['records'][self.ident]['status']='pending'
        self.assertEqual(classify(self.e,duplicate)['outcome'],'pending_with_verified_public')
        self.assertTrue(source.is_dir() and duplicate.is_dir() and unknown.is_dir())
    def test_link_purge_restart_releases_allocated_blocks(self):
        import hashlib
        import shutil
        for i in range(1,7):
            rel=self.api.add('AmberLink','2.0.'+str(i))
            if i==1:
                # Large enough for a measurable filesystem allocation, outside all site trees.
                apk=next(a for a in rel['assets'] if a['name'].endswith('.apk'))
                body=b'Link RC temporary fixture'*180000
                old=apk['digest'].split(':')[1]
                new=hashlib.sha256(body).hexdigest()
                apk.update(digest='sha256:'+new,size=len(body))
                self.api.payloads[apk['browser_download_url']]=body
                sums=next(a for a in rel['assets'] if a['name']=='SHA256SUMS.txt')
                text=self.api.payloads[sums['browser_download_url']].replace(old.encode(),new.encode())
                self.api.payloads[sums['browser_download_url']]=text
                sums.update(digest='sha256:'+hashlib.sha256(text).hexdigest(),size=len(text))
            self.e.sync_release('AmberLink',rel)
        self.e.manifest()
        retention.policy(self.e,True)
        self.run_gc()
        self.run_gc()
        row=self.e.state['records']['AmberLink/2.0.1']
        folder=retention.target(self.e,row)
        allocated=sum(getattr(f.stat(),'st_blocks',0)*512 for f in folder.iterdir())
        if allocated:self.assertGreater(allocated,4*1024*1024)
        # Simulate termination between two approved unlinks after the holding period.
        self.now+=86401
        row['status']='gc-purging'
        self.e.save()
        (folder/'_release.json').unlink()
        self.e=sync.Engine(self.cfg,self.api)
        before=shutil.disk_usage(self.root).free
        self.run_gc();self.run_gc()
        self.assertFalse(folder.exists())
        self.assertEqual(self.e.state['records']['AmberLink/2.0.1']['status'],'gc-released')
        print('LINK_TEMP_RECLAIM',{'allocatedBefore':allocated,'allocatedAfter':0,
              'filesystemFreeDelta':shutil.disk_usage(self.root).free-before})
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
