import {MIRROR_ORIGIN,mirrorEntry} from './mirror.js';
const endpoint='https://api.github.com/repos/ayr1k/amberLink/releases/latest';
export async function linkRelease(fetcher=fetch,signal){
 const response=await fetcher(endpoint,{signal});if(!response.ok)throw Error('unavailable');
 return parseLinkRelease(await response.json());
}
export function parseLinkRelease(r){
 if(r.draft!==false||r.prerelease!==false||!/^v\d+\.\d+\.\d+$/.test(r.tag_name))throw Error('unavailable');
 const version=r.tag_name.slice(1);
 const files=['Setup-x64.exe','Android.apk'].map(s=>{
  const name='AmberLink-'+version+'-'+s,url='https://github.com/ayr1k/amberLink/releases/download/'+r.tag_name+'/'+name;
  const a=r.assets.find(v=>v.name===name&&v.browser_download_url===url&&v.state==='uploaded');
  if(!a||!/^sha256:[a-f0-9]{64}$/.test(a.digest)||!Number.isSafeInteger(a.size)||a.size<=0||a.size>536870912)throw Error('unavailable');
  return {name,url,sha256:a.digest.slice(7),size:a.size};
 });
 return {version,files};
}
export async function verifiedMirror(version,file,fetcher=fetch,signal){
 const r=await fetcher(MIRROR_ORIGIN+'/mirror/v1/index.json',{signal,cache:'no-store'});
 if(!r.ok)throw Error('Mirror offline');
 const entry=mirrorEntry(await r.json(),'AmberLink',version,file.name);
 if(!entry||entry.sha256!==file.sha256||entry.size!==file.size)throw Error('Mirror pending');
 const response=await fetcher(entry.url,{signal,cache:'no-store',redirect:'error'});
 if(response.status!==200||!response.body)throw Error('Mirror unavailable');
 const reader=response.body.getReader();let size=0;const chunks=[];
 try{for(;;){const {done,value}=await reader.read();if(done)break;size+=value.length;if(size>file.size){await reader.cancel();throw Error('Unexpected length');}chunks.push(value);}}finally{reader.releaseLock();}
 if(size!==file.size)throw Error('Mirror incomplete');
 const blob=new Blob(chunks,{type:'application/octet-stream'});
 const bytes=new Uint8Array(await crypto.subtle.digest('SHA-256',await blob.arrayBuffer()));
 if(Array.from(bytes,b=>b.toString(16).padStart(2,'0')).join('')!==file.sha256)throw Error('Mirror checksum mismatch');
 return blob;
}
