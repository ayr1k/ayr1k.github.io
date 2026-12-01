"""Create/verify a locked three-repository release inventory. Never publishes."""
import argparse, hashlib, json, pathlib, re, subprocess, sys
def require(ok,msg):
    if not ok:raise ValueError(msg)
def git(repo,*args):return subprocess.check_output(['git','-C',str(repo),*args],text=True).strip()
def asset(path):
    require(path.is_file() and not path.is_symlink(),'Missing or linked asset: '+path.name)
    with path.open('rb') as f:d=hashlib.file_digest(f,'sha256').hexdigest()
    return {'name':path.name,'bytes':path.stat().st_size,'sha256':d}
def validate_lock(lock):
    require(lock.get('schema')==1 and re.fullmatch(r'\d+\.\d+\.\d+',lock.get('version','')),'Invalid lock')
    require(set(lock['sources'])=={'launcher','link','site'},'Exactly three source SHAs required')
    require(all(re.fullmatch('[a-f0-9]{40}',s) for s in lock['sources'].values()),'Invalid source SHA')
    require(lock['mode'] in ('stable','verification'),'Invalid mode')
    require(re.fullmatch('[a-f0-9]{64}',lock['androidCertificateSha256']),'Expected public certificate fingerprint required')
def collect(lock,repos,launcher_assets,link_assets):
    validate_lock(lock)
    for name,sha in lock['sources'].items():
        require(git(repos/name,'rev-parse','HEAD')==sha,'Wrong checkout: '+name)
        require(not git(repos/name,'status','--porcelain'),'Dirty checkout: '+name)
    version=lock['version'];mode=lock['mode'];sha=lock['sources']['launcher']
    package=json.loads((repos/'launcher/prototype/package.json').read_text(encoding='utf-8'))
    require(package['version']==version,'Launcher version mismatch')
    build=json.loads((launcher_assets/'build-inventory.json').read_text(encoding='utf-8'))
    require(build['sourceSha']==sha and build['version']==version,'Launcher inventory source/version mismatch')
    require(build['channel']==('public' if mode=='stable' else 'local'),'Launcher channel mismatch')
    require(build['scope']=='all-platforms','Incomplete platform delivery')
    names=[f'{p}-{version}-{suffix}' for p in ('AMBER','AmberE') for suffix in ('Setup-x64.exe','mac-x64.zip','mac-arm64.zip','linux-x64.deb','freebsd-x64-experimental.tar.gz')]
    names.append('source-'+sha+'.zip')
    records=[]
    for name in names:
        measured=asset(launcher_assets/name)
        matches=[f for f in build['files'] if f['name']==name]
        require(matches==[measured],'Launcher bytes differ from build inventory: '+name)
        records.append(measured)
    source_bytes=subprocess.check_output(['git','-C',str(repos/'launcher'),'archive','--format=zip',sha])
    require(hashlib.sha256(source_bytes).hexdigest()==asset(launcher_assets/('source-'+sha+'.zip'))['sha256'],'Source export does not match fixed commit')
    for product in ('AMBER','AmberE'):
        exe=launcher_assets/f'{product}-{version}-Setup-x64.exe'
        provenance=json.loads(pathlib.Path(str(exe)+'.provenance.json').read_text(encoding='utf-8'))
        require(provenance['commit']==sha and provenance['dirty'] is False and provenance['version']==version and provenance['product']==product and provenance['channel']==build['channel'],'Invalid launcher provenance')
        require(pathlib.Path(str(exe)+'.sha256').read_text(encoding='utf-8').split()[0]==asset(exe)['sha256'],'Launcher checksum mismatch')
    subprocess.run([sys.executable,str(repos/'link/tools/stable_release.py'),'verify','--source-sha',lock['sources']['link'],'--assets',str(link_assets),'--mode',mode,'--certificate-sha256',lock['androidCertificateSha256']],check=True)
    link=json.loads((link_assets/'compatibility.json').read_text(encoding='utf-8'))
    require(link['version']==version and link['sourceSha']==lock['sources']['link'],'Link source/version mismatch')
    require(link['protocol']==1 and link['launcherMajor']==1 and link['launcherMinMinor']<=8,'Incompatible Link')
    return {'schema':1,'lock':lock,'launcher':records,'link':link,'evidence':lock.get('evidence',[]),'untested':lock.get('untested',[])}
def save(path,data):
    text=json.dumps(data,ensure_ascii=False,indent=2)+'\n'
    if path.exists():require(json.loads(path.read_text(encoding='utf-8'))==data,'Same-version manifest conflict; refuse overwrite')
    else:path.write_text(text,encoding='utf-8')
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('command',choices=['create','verify']);p.add_argument('--lock',type=pathlib.Path,required=True);p.add_argument('--checkouts',type=pathlib.Path,required=True);p.add_argument('--launcher-assets',type=pathlib.Path,required=True);p.add_argument('--link-assets',type=pathlib.Path,required=True);p.add_argument('--manifest',type=pathlib.Path,required=True);a=p.parse_args()
    data=collect(json.loads(a.lock.read_text(encoding='utf-8-sig')),a.checkouts,a.launcher_assets,a.link_assets)
    if a.command=='create':save(a.manifest,data)
    else:require(json.loads(a.manifest.read_text(encoding='utf-8'))==data,'Release inventory mismatch')
    print('THREE_REPOSITORY_RELEASE_VERIFIED',data['lock']['version'],data['lock']['mode'])
if __name__=='__main__':main()
