"""Scheduled retention for managed Release mirrors. Caller holds private/run.lock."""
import errno
import json
import os
import re
import tempfile
import time
import uuid
from pathlib import Path
from amber_sync import (NAME, PRODUCTS, SHA, InsufficientSpace, SyncError, atomic_json, checksum_text, confined,
                        digest, index_row, inventory, key, log, release_record, require, sync_dir)
from site_builder import active_pair, deployment

DAY = 86400
BATCH = 2

def listed_versions(engine):
    pins = engine.pins()
    for product in PRODUCTS:
        rows = [r['version'] for r in engine.state['records'].values()
                if r['product'] == product and r['status'] == 'ready']
        pins[product].update(sorted(rows,key=key,reverse=True)[:5])
        pins[product].update(engine.state.get("restored_pins",{}).get(product,[]))
    return pins

def policy(engine, enabled):
    atomic_json(confined(engine.root,'private/retention-policy.json'),{'schema':1,'enabled':enabled})
    log('retention_policy',enabled=enabled)

def retention_enabled(engine):
    settings = confined(engine.root, 'private/retention-policy.json')
    if not settings.exists():
        return False
    value = json.loads(settings.read_text())
    require(isinstance(value, dict) and type(value.get('schema')) is int and value['schema'] == 1
            and type(value.get('enabled')) is bool, 'INVALID_POLICY')
    return value['enabled']


def unique_index_fields(pairs):
    fields = dict(pairs)
    require(len(fields) == len(pairs), 'DUPLICATE_INDEX_FIELD')
    return fields


def validate_index_asset(asset, expected_path):
    require(isinstance(asset, dict) and set(asset) == {'size', 'sha256', 'path'}
            and type(asset['size']) is int and asset['size'] > 0
            and isinstance(asset['sha256'], str) and SHA.fullmatch(asset['sha256'])
            and asset['path'] == expected_path, 'INVALID_INDEX_ASSET')


def read_index(engine, *, allow_legacy=False, allow_missing=False):
    path = confined(engine.root, 'public/mirror/index.json')
    if allow_missing and not path.exists():
        return {}
    index = json.loads(path.read_text(encoding='utf-8'), object_pairs_hook=unique_index_fields)
    require(isinstance(index, dict) and set(index) == {'schema', 'products'}
            and type(index['schema']) is int and index['schema'] == 1
            and isinstance(index['products'], dict), 'INCOMPLETE_INDEX')
    products = index['products']
    legacy = set(products) == {'AMBER', 'AmberE'}
    require(allow_legacy or not legacy, 'LEGACY_MIRROR_INDEX')
    require(legacy or set(products) == set(PRODUCTS), 'INCOMPLETE_INDEX')
    for product, row in products.items():
        require(isinstance(row, dict) and set(row) == {'repo', 'versions'}
                and row['repo'] == PRODUCTS[product] and isinstance(row['versions'], dict), 'INVALID_INDEX')
        for version, published in row['versions'].items():
            key(version)
            valid_keys = {'files', 'compatibility'} if product == 'AmberLink' else {'files'}
            require(isinstance(published, dict) and set(published) <= valid_keys
                    and isinstance(published.get('files'), dict) and published['files'], 'INVALID_INDEX_VERSION')
            prefix = f'/mirror/v1/{product.lower()}/{version}/'
            for name, asset in published['files'].items():
                require(NAME.fullmatch(name), 'INVALID_INDEX_FILENAME')
                validate_index_asset(asset, prefix + name)
            if 'compatibility' in published:
                validate_index_asset(published['compatibility'], prefix + 'compatibility.json')
                require(published['compatibility']['size'] <= 64_000, 'INVALID_INDEX_COMPATIBILITY')
            # Only the verified journal can authorize the retention of an indexed ready version.
            ident = product + '/' + version
            record = engine.state['records'].get(ident)
            if record and record['status'] == 'ready':
                release = record['release']
                require(record['product'] == release['product'] == product
                        and record['version'] == release['version'] == version
                        and release['repo'] == row['repo']
                        and engine.state['observations'].get(ident) == release['identity']
                        and index_row(record) == published, 'INDEX_RECORD_MISMATCH')
    return products


def indexed_refs(products):
    return {product + '/' + version for product, row in products.items() for version in row['versions']}


def index_refs(engine):
    return indexed_refs(read_index(engine))


def page_refs(engine):
    refs=set()
    for commit in active_pair(engine):
        if not commit:continue
        root,_=deployment(engine,commit)
        for file in root.rglob('*'):
            require(not file.is_symlink(),'UNSAFE_PAGE_REFERENCE')
            if file.suffix.lower() not in ('.js','.html','.css','.json','.mjs','.txt','.svg') or not file.is_file():continue
            require(file.stat().st_size<=32*1024*1024,'UNINSPECTED_PAGE_REFERENCE')
            for product,version in re.findall(r'/mirror/v1/(amber|ambere|amberlink)/(\d+\.\d+\.\d+)/',file.read_text(encoding='utf-8')):
                refs.add(next(p for p in PRODUCTS if p.lower()==product)+'/'+version)
    return refs

def approved(engine,row):
    p,v=row['product'],row['version']
    key(v)
    require(p in PRODUCTS and engine.state['records'][p+'/'+v] is row,'UNMANAGED_RECORD')
    rec=row['release']
    require(rec['product']==p and rec['version']==v and rec['repo']==PRODUCTS[p] and
            engine.state['observations'][p+'/'+v]==rec['identity'],'INCOMPLETE_PROVENANCE')
    fresh=release_record(p,engine.api.release(PRODUCTS[p],rec['identity']['id']))
    require(fresh==rec,'RECOVERY_SOURCE_CHANGED')
    return rec

def recovery(engine,row,work):
    rec=approved(engine,row)
    engine.space(sum(a['size'] for a in rec['files'].values()))
    for name,asset in rec['files'].items():
        path=confined(work,name)
        engine.api.download(asset,path)
        require(path.stat().st_size==asset['size'] and digest(path)==asset['sha256'],'RESTORE_SOURCE_INTEGRITY')
    atomic_json(work/'_release.json',rec,0o644)
    (work/'SHA256SUMS.mirror.txt').write_text(checksum_text(rec),encoding='utf-8')
    inventory(work,rec)

def target(engine,row):
    expected=row['product'].lower()+'-'+row['version']+'-'
    name=row['quarantine']
    require(name.startswith(expected) and re.fullmatch('[a-f0-9]{32}',name[len(expected):]),'INVALID_QUARANTINE_PATH')
    return confined(engine.root,'private/quarantine/'+name)

def public(engine,row):
    return confined(engine.root,'public/mirror/'+row['product'].lower()+'/'+row['version'])

def verified_tree(path,rec,remaining=False):
    if not remaining:
        inventory(path,rec)
    require(path.is_dir() and not path.is_symlink(),'INVALID_QUARANTINE')
    valid=set(rec['files'])|{'_release.json','SHA256SUMS.mirror.txt'}
    for f in path.iterdir():
        require(f.name in valid and f.is_file() and not f.is_symlink() and f.stat().st_nlink==1,'UNSAFE_QUARANTINE_CONTENT')
        if remaining:
            if f.name in rec['files']:
                require(digest(f)==rec['files'][f.name]['sha256'],'INTEGRITY')
            elif f.name=='_release.json':
                require(json.loads(f.read_text())==rec,'INVALID_RECEIPT')
            else:
                require(f.read_text()==checksum_text(rec),'INVALID_CHECKSUM')

def process(engine,row,now):
    rec=row['release']
    with tempfile.TemporaryDirectory(dir=engine.private) as work:
        recovery(engine,row,Path(work))
    if row['status']=='ready':
        verified_tree(public(engine,row),rec)
        row.update(status='gc-moving',quarantine=row['product'].lower()+'-'+row['version']+'-'+uuid.uuid4().hex)
        engine.save()
    q=target(engine,row)
    if row['status']=='gc-moving':
        src=public(engine,row)
        require(src.exists()!=q.exists(),'MOVE_STATE_UNKNOWN')
        if src.exists():
            verified_tree(src,rec)
            os.replace(src,q)
            sync_dir(src.parent)
            sync_dir(q.parent)
        verified_tree(q,rec)
        row.update(status='gc-held',isolated=now)
        engine.save()
        return 'isolated',0
    require(row['isolated']+DAY<=now,'HOLD_PERIOD')
    if row['status']=='gc-held':
        verified_tree(q,rec)
        row['status']='gc-purging'
        engine.save()
    freed=0
    if q.exists():
        verified_tree(q,rec,remaining=True)
        for f in q.iterdir():
            freed+=f.stat().st_size
            f.unlink()
        q.rmdir()
        sync_dir(q.parent)
    row['status']='gc-released'
    engine.save()
    return 'released',freed

def scheduled(engine,status,dry=False,previous_refs=()):
    plan_id=uuid.uuid4().hex
    report={'id':plan_id,'schema':1,'time':int(time.time()),'mode':'preview','candidates':[],'actions':[]}
    try:
        require(isinstance(status,dict),'INVALID_SYNC_STATUS')
        components=status.get('components')
        require(isinstance(components,dict),'INVALID_SYNC_STATUS')
        require(not ({'AMBER','AmberE','website'} <= components.keys() and 'AmberLink' not in components),
                'LEGACY_MIRROR_STATUS')
        require(all(isinstance(components.get(p),dict) and components[p].get('ok') is True
                    for p in (*PRODUCTS,'website')) and not engine.state.get('release_failures'),'SYNC_INCOMPLETE')
        require(active_pair(engine)[0] and engine.state.get('website',{}).get('commit'),'SITE_STATE_INCOMPLETE')
        # The caller holds run.lock. Entries left at this point still need
        # recovery or a separate retirement decision before cleanup may run.
        staging_count=sum(1 for _ in confined(engine.root,'private/staging').iterdir())
        if staging_count:
            report['staging_entries']=staging_count
            raise SyncError('STAGING_REVIEW_REQUIRED')
        require(all(r['status'] in ('ready','quarantined','gc-moving','gc-held','gc-purging','gc-released') for r in engine.state['records'].values()),'INCOMPLETE_STATE')
        if retention_enabled(engine) and not dry:
            report['mode']='enabled'
        keep=listed_versions(engine)
        indexed=index_refs(engine)|set(previous_refs)|page_refs(engine)
        eligible=[]
        for ident,row in sorted(engine.state['records'].items()):
            ready=sum(1 for r in engine.state['records'].values() if r['product']==row['product'] and r['status']=='ready')
            if ready<5:continue
            if row['status'] in ('quarantined','gc-released') or ident in indexed or row['version'] in keep[row['product']]:continue
            if row['status'] in ('gc-held','gc-purging') and report['time']-row['isolated']<DAY:continue
            approved(engine,row)
            if row['status']=='ready':verified_tree(public(engine,row),row['release'])
            report['candidates'].append(ident)
            eligible.append((ident,row))
        batch=eligible[:BATCH]
        if batch:
            require(engine.private.stat().st_dev==engine.root.stat().st_dev==confined(engine.root,'public/mirror').stat().st_dev,
                    'RECOVERY_VOLUME_MISMATCH')
            # Recovery copies run sequentially. Check the largest before moving any member.
            required=max(sum(a['size'] for a in row['release']['files'].values()) for _,row in batch)
            engine.space(required)
        for ident,row in batch:
            if report['mode']=='preview':
                with tempfile.TemporaryDirectory(dir=engine.private) as work:recovery(engine,row,Path(work))
                action,size='verified-preview',0
            else:
                action,size=process(engine,row,report['time'])
            report['actions'].append({'id':ident,'action':action,'bytes':size})
    except (OSError,ValueError,KeyError,TypeError,SyncError) as exc:
        report['skip']=str(exc) if isinstance(exc,SyncError) else type(exc).__name__
        if isinstance(exc,InsufficientSpace):
            report['space']=exc.space
        elif isinstance(exc,OSError) and exc.errno in (errno.ENOSPC,getattr(errno,'EDQUOT',-1)):
            report['skip']='INSUFFICIENT_DISK_SPACE'
        if report['skip']=='INSUFFICIENT_DISK_SPACE':
            report['remediation']='扩充同步卷或释放其他已确认可回收的空间，保留恢复副本所需容量及配置的预留空间。 / Increase free space on the sync volume for the recovery copy and configured reserve.'
            report['retry']='next_scheduled_run'
        elif report['skip'] in ('LEGACY_MIRROR_INDEX','LEGACY_MIRROR_STATUS'):
            report['remediation']='先核实 AmberLink 凭据与资产，再执行获准的正常同步，保持清理预演。 / Verify the AmberLink binding and assets, then run the approved normal sync in preview mode.'
        elif report['skip']=='STAGING_REVIEW_REQUIRED':
            report['remediation']='先审计暂存，再恢复或单项退休。 / Audit staging before recovery or individual retirement.'
        expected=('SYNC_INCOMPLETE','SITE_STATE_INCOMPLETE','INCOMPLETE_STATE',
                  'LEGACY_MIRROR_INDEX','LEGACY_MIRROR_STATUS','STAGING_REVIEW_REQUIRED')
        report['outcome']='skipped' if report['skip'] in expected else 'blocked'
    else:
        report['outcome']=('no_candidates' if not eligible else
                           'previewed' if report['mode']=='preview' else 'processed')
    atomic_json(engine.private/'plans'/(plan_id+'.json'),report)
    log('scheduled_retention',**report)
    return report

def restore(engine,product,version):
    require(product in PRODUCTS,'UNKNOWN_PRODUCT')
    key(version)
    row=engine.state['records'][product+'/'+version]
    require(row['status'].startswith('gc-'),'NOT_IN_RETENTION')
    dst=public(engine,row)
    q=target(engine,row)
    if dst.exists():
        verified_tree(dst,row['release'])
    elif q.exists() and row['status'] in ('gc-held','gc-moving'):
        verified_tree(q,row['release'])
        os.replace(q,dst)
        sync_dir(dst.parent)
        sync_dir(q.parent)
    else:
        with tempfile.TemporaryDirectory(dir=engine.private) as work:
            tree=Path(work)/'files'
            tree.mkdir()
            recovery(engine,row,tree)
            for f in tree.iterdir():f.chmod(0o644)
            tree.chmod(0o755)
            os.replace(tree,dst)
            sync_dir(dst.parent)
    row.update(status='ready')
    engine.state.setdefault('restored_pins',{}).setdefault(product,[]).append(version)
    engine.save()
    engine.manifest()
    log('retention_restored',product=product,version=version)
