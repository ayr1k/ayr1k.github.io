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

class LegacyIndexMigrationTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.api = FakeAPI()
        receipt = self.root / 'activation.json'
        sync.atomic_json(receipt, {'base_commit': '8adb58a7a3dd1f169ed4977a62404e30a84ed01e',
                                   'server_patch_sha256': 'a' * 64, 'legacy_backup_sha256': 'b' * 64,
                                   'patch_reconciled': True, 'nginx_checked': True})
        self.cfg = {'root': str(self.root), 'reserve_bytes': 0, 'activation_receipt': str(receipt)}
        engine = sync.Engine(self.cfg, self.api)
        engine.state['website'] = {'commit': 'a' * 40}
        legacy = {'schema': 1, 'products': {}}
        for product in ('AMBER', 'AmberE'):
            versions = {}
            for n in range(1, 8):
                version = f'3.0.{n}'
                release = self.api.add(product, version)
                engine.sync_release(product, release)
                assets = engine.state['records'][f'{product}/{version}']['release']['files']
                # The previous two-product service listed every ready record.
                versions[version] = {'files': {
                    name: {'size': asset['size'], 'sha256': asset['sha256'],
                           'path': f'/mirror/v1/{product.lower()}/{version}/{name}'}
                    for name, asset in assets.items() if asset['installer']}}
            legacy['products'][product] = {'repo': sync.PRODUCTS[product], 'versions': versions}
        engine.save()
        self.legacy = legacy
        self.index = engine.public / 'mirror' / 'index.json'
        sync.atomic_json(self.index, legacy)
        self.api.add('AmberLink', '3.0.1')
        self.sites = {}
        for commit in ('a' * 40, 'b' * 40):
            page = self.root / commit
            page.mkdir()
            self.sites[commit] = page

    def read_index(self):
        return json.loads(self.index.read_text())['products']

    def timer(self, *, expect_ok=True):
        engine = sync.Engine(self.cfg, self.api)
        pins = {product: set() for product in sync.PRODUCTS}
        pins['AmberE'].add('3.0.1')
        with patch.object(engine, 'pins', return_value=pins), \
             patch('retention.active_pair', return_value=('a' * 40, 'b' * 40)), \
             patch('retention.deployment', side_effect=lambda engine, commit: (self.sites[commit], {})):
            self.assertEqual(engine.run(build=lambda engine: None), expect_ok)
        report = json.loads((engine.private / 'status.json').read_text())
        return json.loads((engine.private / 'plans' / (report['cleanup_plan'] + '.json')).read_text())

    def test_first_and_next_timer_keep_legacy_entries_and_add_link(self):
        first = self.timer()
        second = self.timer()
        index = self.read_index()
        for product, row in self.legacy['products'].items():
            self.assertEqual(index[product], row)
        self.assertIn('compatibility', index['AmberLink']['versions']['3.0.1'])
        for report in (first, second):
            self.assertEqual(report['mode'], 'preview')
            self.assertEqual(report['actions'], [])

    def test_unmanaged_legacy_row_is_not_carried_forward(self):
        row = self.legacy['products']['AMBER']['versions']['3.0.1']
        self.legacy['products']['AMBER']['versions']['2.0.1'] = {'files': {
            name.replace('3.0.1', '2.0.1'): {**asset, 'path': asset['path'].replace('3.0.1', '2.0.1')}
            for name, asset in row['files'].items()}}
        sync.atomic_json(self.index, self.legacy)
        self.timer()
        self.assertNotIn('2.0.1', self.read_index()['AMBER']['versions'])

    def test_invalid_legacy_index_stops_before_transfer_or_rewrite(self):
        for violation in ('bad_path', 'bad_digest', 'wrong_product', 'duplicate_field'):
            with self.subTest(violation=violation):
                legacy = json.loads(json.dumps(self.legacy))
                row = legacy['products']['AMBER']['versions']['3.0.1']['files']
                asset = next(iter(row.values()))
                if violation == 'bad_path':
                    asset['path'] = '/unexpected'
                elif violation == 'bad_digest':
                    asset['sha256'] = '0' * 64
                elif violation == 'wrong_product':
                    legacy['products'].pop('AmberE')
                bad_index = json.dumps(legacy)
                if violation == 'duplicate_field':
                    bad_index = '{"schema":1,' + bad_index[1:]
                self.index.write_text(bad_index)
                engine = sync.Engine(self.cfg, self.api)
                with patch.object(engine, 'sync_product') as transfer, self.assertRaises(sync.SyncError):
                    engine.run(build=lambda engine: self.fail('invalid index must stop website build'))
                transfer.assert_not_called()
                self.assertEqual(self.index.read_text(), bad_index)

    def test_enable_retention_protects_previous_index_and_current_and_rollback_links(self):
        self.timer()
        engine = sync.Engine(self.cfg, self.api)
        current = self.sites['a' * 40] / 'index.html'
        current.write_text('<a href="/mirror/v1/amber/3.0.1/AMBER-3.0.1-Setup-x64.exe">current</a>')
        previous = self.sites['b' * 40] / 'index.html'
        previous.write_text('<a href="/mirror/v1/ambere/3.0.1/AmberE-3.0.1-Setup-x64.exe">rollback</a>')
        retention.policy(engine, True)
        switched = self.timer()
        index = self.read_index()
        self.assertNotIn('3.0.2', index['AMBER']['versions'])
        self.assertIn('3.0.1', index['AmberE']['versions'])
        self.assertIn('3.0.1', index['AmberLink']['versions'])
        self.assertEqual(switched['actions'], [])
        eligible = self.timer()
        demoted = {'AMBER/3.0.2', 'AmberE/3.0.2'}
        self.assertEqual({action['id'] for action in eligible['actions']}, demoted)
        self.assertTrue(all(action['action'] == 'isolated' for action in eligible['actions']))
        self.assertTrue((engine.public / 'mirror/amber/3.0.1').is_dir())
        self.assertTrue((engine.public / 'mirror/ambere/3.0.1').is_dir())

    def test_temporary_asset_api_failure_keeps_ready_and_indexed(self):
        inspect = self.api.inspect
        for code in sorted(sync.TRANSIENT_GITHUB_ERRORS):
            with self.subTest(code=code):
                def inspect_release(repo, release):
                    if repo == sync.PRODUCTS['AMBER'] and release['tag_name'] == 'v3.0.1':
                        raise sync.SyncError(code)
                    return inspect(repo, release)

                with patch.object(self.api, 'inspect', side_effect=inspect_release):
                    report = self.timer(expect_ok=False)
                saved = sync.Engine(self.cfg, self.api).state
                self.assertEqual(saved['records']['AMBER/3.0.1']['status'], 'ready')
                self.assertEqual(saved['release_failures']['AMBER/3.0.1']['code'], code)
                self.assertEqual(report['skip'], 'SYNC_INCOMPLETE')
                self.assertEqual(report['actions'], [])
                self.assertEqual(self.read_index()['AMBER'], self.legacy['products']['AMBER'])

    def hold_legacy_release(self, failure):
        engine = sync.Engine(self.cfg, self.api)
        engine.state['records']['AMBER/3.0.1']['status'] = 'held'
        engine.state.setdefault('release_failures', {})['AMBER/3.0.1'] = {'code': failure}
        engine.save()
        engine.manifest()
        self.assertNotIn('3.0.1', self.read_index()['AMBER']['versions'])

    def test_recovers_old_transient_hold_and_reindexes_after_restart(self):
        failure = 'GITHUB_RATE_LIMIT_OR_FORBIDDEN'
        self.hold_legacy_release(failure)
        inspect = self.api.inspect

        def inspect_release(repo, release):
            if repo == sync.PRODUCTS['AMBER'] and release['tag_name'] == 'v3.0.1':
                raise sync.SyncError(failure)
            return inspect(repo, release)

        with patch.object(self.api, 'inspect', side_effect=inspect_release):
            self.assertEqual(self.timer(expect_ok=False)['skip'], 'SYNC_INCOMPLETE')
        self.assertEqual(sync.Engine(self.cfg, self.api).state['records']['AMBER/3.0.1']['status'], 'held')
        self.assertNotIn('3.0.1', self.read_index()['AMBER']['versions'])
        downloads = self.api.downloads
        with patch.object(sync.Engine, 'manifest', side_effect=OSError('synthetic index interruption')):
            with self.assertRaisesRegex(OSError, 'synthetic index interruption'):
                self.timer()
        self.assertNotIn('3.0.1', self.read_index()['AMBER']['versions'])
        self.timer()
        self.assertEqual(self.read_index()['AMBER'], self.legacy['products']['AMBER'])
        saved = sync.Engine(self.cfg, self.api).state
        self.assertEqual(saved['records']['AMBER/3.0.1']['status'], 'ready')
        self.assertNotIn('restore_compat_index', saved['records']['AMBER/3.0.1'])
        self.assertNotIn('AMBER/3.0.1', saved['release_failures'])
        self.assertEqual(self.api.downloads, downloads)

    def test_invalid_assets_keep_a_real_hold_during_later_rate_limit(self):
        self.hold_legacy_release('GITHUB_UNAVAILABLE')
        release = next(r for r in self.api.data[sync.PRODUCTS['AMBER']] if r['tag_name'] == 'v3.0.1')
        release['assets'][0]['id'] += 1000
        self.assertEqual(self.timer(expect_ok=False)['skip'], 'SYNC_INCOMPLETE')
        saved = sync.Engine(self.cfg, self.api).state
        self.assertEqual(saved['records']['AMBER/3.0.1']['status'], 'held')
        self.assertEqual(saved['release_failures']['AMBER/3.0.1']['code'], 'UPSTREAM_ASSET_CHANGED')
        self.assertNotIn('3.0.1', self.read_index()['AMBER']['versions'])

        inspect = self.api.inspect

        def inspect_release(repo, listed):
            if repo == sync.PRODUCTS['AMBER'] and listed['id'] == release['id']:
                raise sync.SyncError('GITHUB_RATE_LIMIT_OR_FORBIDDEN')
            return inspect(repo, listed)

        with patch.object(self.api, 'inspect', side_effect=inspect_release):
            self.timer(expect_ok=False)
        saved = sync.Engine(self.cfg, self.api).state
        self.assertEqual(saved['release_failures']['AMBER/3.0.1']['code'], 'UPSTREAM_ASSET_CHANGED')
        self.assertEqual(saved['records']['AMBER/3.0.1']['status'], 'held')
        self.assertNotIn('3.0.1', self.read_index()['AMBER']['versions'])

