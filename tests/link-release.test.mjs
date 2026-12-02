import assert from 'node:assert/strict';
import test from 'node:test';
import {createHash} from 'node:crypto';
import {linkRelease,verifiedMirror} from '../src/link-release.js';

test('the anonymous AMBER feed requires both installers and rejects damaged bytes',async()=>{
 const bytes='release fixture',sha=createHash('sha256').update(bytes).digest('hex'),version='1.8.10';
 const prefix='/mirror/v1/amberlink/'+version+'/';
 const files=Object.fromEntries(['Setup-x64.exe','Android.apk'].map(s=>{
  const name='AmberLink-'+version+'-'+s;return [name,{path:prefix+name,sha256:sha,size:bytes.length}];
 }));
 const compatibility={path:prefix+'compatibility.json',sha256:sha,size:bytes.length};
 const editions={repo:'ayr1k/amberLink',versions:{'1.8.9':{},[version]:{files,compatibility}}};
 const index={schema:1,products:{AmberLink:editions}};
 const fetchFixture=body=>async (url,options)=>{
  assert.ok(url.startsWith('https://amber.ayuki-ayr1k.com/mirror/v1/'));
  assert.equal(options.credentials,'omit');
  return url.endsWith('index.json')?Response.json(index):new Response(body);
 };
 const {files:[file],version:latest}=await linkRelease(fetchFixture(bytes));
 assert.equal(latest,version);
 assert.equal(await (await verifiedMirror(version,file,fetchFixture(bytes))).text(),bytes);
 await assert.rejects(verifiedMirror(version,file,fetchFixture(bytes.toUpperCase())),/checksum/);
 await assert.rejects(verifiedMirror(version,file,fetchFixture('')),/incomplete/);
 delete editions.versions[version].compatibility;
 await assert.rejects(linkRelease(fetchFixture(bytes)));
});
