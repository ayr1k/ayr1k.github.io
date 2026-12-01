import assert from 'node:assert/strict';
import test from 'node:test';
import {createHash} from 'node:crypto';
import {linkRelease,verifiedMirror} from '../src/link-release.js';
test('readiness requires the exact independently reported bytes',async()=>{
 const bytes='release fixture',sha=createHash('sha256').update(bytes).digest('hex'),version='1.8.0';
 const assets=['Setup-x64.exe','Android.apk'].map(s=>{const name='AmberLink-'+version+'-'+s;return {name,state:'uploaded',size:bytes.length,digest:'sha256:'+sha,browser_download_url:'https://github.com/ayr1k/amberLink/releases/download/v'+version+'/'+name};});
 const release={tag_name:'v'+version,assets,draft:false,prerelease:false};
 const {files}=await linkRelease(async()=>Response.json(release));
 const file=files[0],path='/mirror/v1/amberlink/'+version+'/'+file.name;
 const index={schema:1,products:{AmberLink:{repo:'ayr1k/amberLink',versions:{[version]:{files:{[file.name]:{path,sha256:sha,size:bytes.length}}}}}}};
 const server=body=>async url=>url.endsWith('index.json')?Response.json(index):new Response(body);
 assert.equal(await (await verifiedMirror(version,file,server(bytes))).text(),bytes);
 await assert.rejects(verifiedMirror(version,file,server(bytes.toUpperCase())),/checksum/);
 await assert.rejects(verifiedMirror(version,file,server('')),/incomplete/);
 await assert.rejects(linkRelease(async()=>Response.json({...release,prerelease:true})));
});
