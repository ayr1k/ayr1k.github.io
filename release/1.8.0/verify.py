"""Validate the reviewed candidate handoff. Never publishes or changes a checkout."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
from urllib.parse import urlsplit

HERE=Path(__file__).resolve().parent
def require(ok,msg):
    if not ok:raise ValueError(msg)

def git(root,*args):
    return subprocess.check_output(['git','-C',str(root),*args],text=True).strip()

def locked_manifest(repos=None):
    data=json.loads((HERE/'candidate.json').read_text(encoding='utf-8-sig'))
    require(data['schema']==1 and data['channel']=='candidate' and data['version']=='1.8.0-rc.1','Invalid release identity')
    require(set(data['repositories'])=={'launcher','link','site'},'Incomplete repository list')
    for name,repo in data['repositories'].items():
        sha=repo['sourceSha']
        require(re.fullmatch('[a-f0-9]{40}',sha) and repo['pr'].startswith('https://github.com/'+repo['repository']+'/pull/'),'Invalid source '+name)
        repo['candidateSha']=sha
        if name=='link' and repo.get('acceptanceSha'):
            require(re.fullmatch('[a-f0-9]{40}',repo['acceptanceSha']),'Invalid Link acceptance revision')
            repo['candidateSha']=repo['acceptanceSha']
        if name=='site' or repos:
            root=(repos/name if repos else HERE.parents[1])
            head=git(root,'rev-parse','HEAD')
            require(git(root,'rev-parse',sha+'^{commit}')==sha,'Missing reviewed revision')
            if name=='site':
                require(git(root,'merge-base',sha,head)==sha,'Site source is not in checkout')
                delta=git(root,'diff','--name-only',sha,head)
                require(all(p.startswith('release/1.8.0/') for p in delta.splitlines()),'Site content differs from reviewed tree')
                repo['candidateSha']=head
            elif name=='link' and repo.get('acceptanceSha'):
                require(head==repo['acceptanceSha'] and git(root,'merge-base',sha,head)==sha,'Wrong Link checkout')
                paths=git(root,'diff','--name-only',sha,head).splitlines()
                allowed={'.github/workflows/rc-install.yml','qa/rc-artifacts.json','qa/rc-install.ps1','qa/rc-settings.mjs'}
                require(set(paths)<=allowed,'Link product or build inputs changed after packaging')
            else:require(head==sha,'Wrong checkout for '+name)
    require(set(a['product'] for a in data['assets'])=={'AMBER','AmberE','Link Windows','Link Android'},'Missing candidate package')
    for a in data['assets']:
        require(Path(a['name']).name==a['name'] and re.fullmatch('[a-f0-9]{64}',a['sha256']) and a['bytes']>0,'Invalid asset')
        require(a['sourceSha']==data['repositories'][a['repo']]['sourceSha'],'Asset/source mismatch')
        require(urlsplit(a['url']).netloc=='github.com' and '/actions/runs/' in a['url'] and '/artifacts/' in a['url'],'Invalid artifact link')
    for e in data["screenshots"]:
        path=HERE/"evidence"/e["name"]
        require(path.parent==HERE/"evidence","Invalid evidence name")
        b=path.read_bytes()
        require(b.startswith(bytes.fromhex("89504e470d0a1a0a")) and [int.from_bytes(b[i:i+4],"big") for i in (16,20)]==e["pixels"],"Screenshot dimensions changed")
        require(hashlib.sha256(b).hexdigest()==e["sha256"],"Screenshot changed")
    return data

def verify_files(data,root,signatures):
    for a in data['assets']:
        matches=[p for p in root.rglob(a['name']) if p.is_file() and not p.is_symlink()]
        require(len(matches)==1,'Expected one '+a['name'])
        f=matches[0]
        with f.open('rb') as s:
            require(f.stat().st_size==a['bytes'] and hashlib.file_digest(s,'sha256').hexdigest()==a['sha256'],'Mismatch '+a['name'])
        if signatures and a['name'].endswith('.apk'):
            signer=shutil.which('apksigner') or shutil.which('apksigner.bat')
            analyzer=shutil.which('apkanalyzer') or shutil.which('apkanalyzer.bat')
            require(signer and analyzer,'Android SDK build-tools and command-line tools required')
            cert=subprocess.check_output([signer,'verify','--print-certs',str(f)],text=True).lower()
            require('certificate sha-256 digest: '+a['signerSha256'] in cert,'APK signer mismatch')
            require(subprocess.check_output([analyzer,'manifest','application-id',str(f)],text=True).strip()==a['applicationId'],'APK identity mismatch')
        print('SHA256 OK',a['name'])

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--assets',type=Path)
    parser.add_argument('--signatures',action='store_true')
    parser.add_argument('--checkouts',type=Path,help='Directory containing launcher, link and site clones at the candidate PR heads')
    parser.add_argument('--output',type=Path,help='Write the resolved inventory including the exact documentation commit')
    args=parser.parse_args()
    data=locked_manifest(args.checkouts)
    if args.signatures:require(args.assets,'--signatures requires --assets')
    if args.assets:verify_files(data,args.assets,args.signatures)
    if args.output:args.output.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    for n,r in data['repositories'].items():print(n,r['candidateSha'])
if __name__=='__main__':main()
