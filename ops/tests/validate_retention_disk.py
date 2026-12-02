"""Timer CLI test on a temporary 2–2.5 GiB Linux filesystem. No production endpoints."""
import contextlib
import hashlib
import io
import json
import os
import shutil
import sys
from pathlib import Path
from unittest.mock import patch
from test_sync import FakeAPI
import amber_sync as sync
import site_builder as site
import retention

MiB = 1024 ** 2
RESERVE = 2048 * MiB

def verify(disk, evidence):
    usage = shutil.disk_usage(disk)
    assert os.path.ismount(disk) and RESERVE < usage.total <= 2560 * MiB, 'Use a dedicated bounded mount'
    root = disk/'sync-test'
    root.mkdir(exist_ok=False)
    config = {'root':str(root),'reserve_bytes':RESERVE,'activation_receipt':str(root/'receipt')}
    cfg = root/'config.json'
    sync.atomic_json(cfg,config)
    sync.atomic_json(root/'receipt',{'base_commit':'8adb58a7a3dd1f169ed4977a62404e30a84ed01e',
        'server_patch_sha256':'a'*64,'legacy_backup_sha256':'b'*64,'patch_reconciled':True,'nginx_checked':True})
    api = FakeAPI()
    engine = sync.Engine(config,api)
    for product in ('AMBER','AmberE','AmberLink'):
        for i in range(1,7 if product=='AmberLink' else 2):
            release=api.add(product,'1.0.'+str(i))
            if product=='AmberLink' and i==1:
                apk=next(a for a in release['assets'] if a['name'].endswith('.apk'))
                content=b'candidate test asset\n' * 220000
                old=apk['digest'][7:]
                sha=hashlib.sha256(content).hexdigest()
                api.payloads[apk['browser_download_url']]=content
                apk.update(size=len(content),digest='sha256:'+sha)
                sums=next(a for a in release['assets'] if a['name']=='SHA256SUMS.txt')
                data=api.payloads[sums['browser_download_url']].replace(old.encode(),sha.encode())
                sums.update(size=len(data),digest='sha256:'+hashlib.sha256(data).hexdigest())
                api.payloads[sums['browser_download_url']]=data
            engine.sync_release(product,release)
    for commit,version in [('a'*40,'1.0.5'),('b'*40,'1.0.6')]:
        src=root/commit
        (src/'src').mkdir(parents=True)
        (src/'src/download-catalog.json').write_text(json.dumps({p:{'repo':r,'version':version if p=='AmberLink' else '1.0.1'} for p,r in sync.PRODUCTS.items()}))
        static=src/'dist/client'
        static.mkdir(parents=True)
        (static/'index.html').write_text('<main>Fixture</main>')
        site.publish_site(engine,src,static,commit)
    engine.manifest()
    retention.policy(engine,True)
    ident='AmberLink/1.0.1'
    assert len([r for r in engine.state['records'].values() if r['product']=='AmberLink' and r['status']=='ready'])==6
    artifact=engine.state['records'][ident]['release']
    source=engine.public/'mirror/amberlink/1.0.1'
    def public_files():
        base=engine.public/'mirror'
        return {p.relative_to(base).as_posix():sync.digest(p) for p in base.rglob('*') if p.is_file()}
    def local_website(e):
        assert site.active_pair(e)==('b'*40,'a'*40)
        for rev in site.active_pair(e):
            path,_=site.deployment(e,rev)
            site.validate_static(path)
    def cli(command,now):
        output=io.StringIO()
        with contextlib.redirect_stdout(output),patch.object(sync,'GitHub',return_value=api),patch.object(site,'sync_website',local_website),patch('sys.argv',['amber_sync','--config',str(cfg),command]),patch('time.time',return_value=now):
            code=sync.main()
        return code,[json.loads(line) for line in output.getvalue().splitlines()]
    steps=[]
    def run(label,now,expected,code):
        actual,events=cli('run',now)
        assert actual==code,(label,actual,events[-1])
        _,view=cli('status',now)
        status=view[-1]['status']
        assert events[-1]['event']=='run_complete'
        c=status['components']['cleanup']
        assert c==events[-1]['components']['cleanup']
        assert c['outcome']==expected and all(status['components'][p]['ok'] for p in (*sync.PRODUCTS,'website'))
        plan=json.loads((engine.private/'plans'/(status['cleanup_plan']+'.json')).read_text())
        assert c['plan']==plan['id'] and plan['outcome']==expected
        steps.append({'phase':label,'timerExit':actual,'cleanup':c,'actions':plan['actions']})
        return c
    now=1700000000
    baseline=public_files()
    required=sum(a['size'] for a in artifact['files'].values())
    ballast=disk/'test-only-ballast'
    allocation=shutil.disk_usage(disk).free-RESERVE-MiB
    assert 0 < allocation < 512*MiB
    with ballast.open('xb') as f:os.posix_fallocate(f.fileno(),0,allocation)
    reads=api.downloads
    blocked=run('insufficient',now,'blocked',1)
    assert blocked['code']=='INSUFFICIENT_DISK_SPACE' and blocked['retry']=='next_scheduled_run' and blocked['remediation']
    space=blocked['space']
    assert space['reserve_bytes']==RESERVE and space['recovery_bytes']==required
    assert required<space['available_bytes']<space['required_free_bytes']==RESERVE+required
    assert space['additional_bytes']==RESERVE+required-space['available_bytes'] and space['additional_bytes']>0
    assert baseline==public_files() and not list((engine.private/'quarantine').iterdir()) and api.downloads==reads
    assert json.loads(engine.state_path.read_text())['records'][ident]['status']=='ready'
    ballast.unlink()
    run('next_timer_after_releasing_ballast',now+1,'processed',0)
    row=json.loads(engine.state_path.read_text())['records'][ident]
    q=retention.target(engine,row)
    assert not source.exists() and row['status']=='gc-held' and api.downloads>reads
    sync.inventory(q,artifact)
    isolated=row['isolated']
    allocated=sum(p.stat().st_blocks*512 for p in q.iterdir())
    reads=api.downloads
    run('before_24h',isolated+retention.DAY-1,'no_candidates',0)
    assert q.is_dir() and api.downloads==reads
    free_before=shutil.disk_usage(disk).free
    run('after_24h',isolated+retention.DAY,'processed',0)
    free_delta=shutil.disk_usage(disk).free-free_before
    assert allocated>4*MiB and free_delta>4*MiB and not q.exists() and api.downloads>reads
    assert json.loads(engine.state_path.read_text())['records'][ident]['status']=='gc-released'
    assert json.loads(cfg.read_text())['reserve_bytes']==RESERVE
    result={'entry':'amber_sync.py run/status','volume':'temporary ext4 loopback','reserve_bytes':RESERVE,
        'verified_link_versions':6,'protected_index_unchanged_on_failure':True,'public_files_unchanged_on_failure':True,
        'allocated_quarantine_bytes':allocated,'free_delta_after_release':free_delta,'steps':steps}
    evidence.write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False))
if __name__=='__main__':
    verify(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve())
