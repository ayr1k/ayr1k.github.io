import {MIRROR_ORIGIN,mirrorEntry} from './mirror.js';
const endpoint=MIRROR_ORIGIN+'/mirror/v1/index.json';
const stable=/^(?:0|[1-9][0-9]{0,5})(?:\.(?:0|[1-9][0-9]{0,5})){2}$/;
function compare(a,b){
 const left=a.split('.').map(Number),right=b.split('.').map(Number);
 return left[0]-right[0]||left[1]-right[1]||left[2]-right[2];
}
export async function linkRelease(fetcher=fetch,signal){
 const response=await fetcher(endpoint,{signal,cache:'no-store',credentials:'omit',redirect:'error'});
 if(!response.ok)throw Error('unavailable');
 return parseLinkRelease(await response.json());
}
export function parseLinkRelease(index){
 const product=index?.products?.AmberLink;
 const version=Object.keys(product?.versions||{}).filter(v=>stable.test(v)).sort(compare).at(-1);
 if(index?.schema!==1||!version)throw Error('unavailable');
 const compatibility=product.versions[version].compatibility;
 const path='/mirror/v1/amberlink/'+version+'/compatibility.json';
 if(compatibility?.path!==path||!Number.isSafeInteger(compatibility.size)||compatibility.size<=0||compatibility.size>64000
    ||!/^[a-f0-9]{64}$/.test(compatibility.sha256))throw Error('unavailable');
 const files=['Setup-x64.exe','Android.apk'].map(s=>{
  const name='AmberLink-'+version+'-'+s,entry=mirrorEntry(index,'AmberLink',version,name);
  if(!entry||entry.size>536870912)throw Error('unavailable');
  return {name,url:entry.url,sha256:entry.sha256,size:entry.size};
 });
 return {version,files,index:{schema:1,products:{AmberLink:{repo:product.repo,versions:{[version]:product.versions[version]}}}}};
}
export async function verifiedMirror(version,file,fetcher=fetch,signal){
 const options={signal,cache:'no-store',credentials:'omit',redirect:'error'};
 const r=await fetcher(endpoint,options);
 if(!r.ok)throw Error('Mirror offline');
 const entry=mirrorEntry(await r.json(),'AmberLink',version,file.name);
 if(!entry||entry.sha256!==file.sha256||entry.size!==file.size)throw Error('Mirror pending');
 const response=await fetcher(entry.url,options);
 if(response.status!==200||!response.body)throw Error('Mirror unavailable');
 const reader=response.body.getReader();let size=0;const chunks=[];
 try{for(;;){const {done,value}=await reader.read();if(done)break;size+=value.length;if(size>file.size){await reader.cancel();throw Error('Unexpected length');}chunks.push(value);}}finally{reader.releaseLock();}
 if(size!==file.size)throw Error('Mirror incomplete');
 const blob=new Blob(chunks,{type:'application/octet-stream'});
 const bytes=new Uint8Array(await crypto.subtle.digest('SHA-256',await blob.arrayBuffer()));
 if(Array.from(bytes,b=>b.toString(16).padStart(2,'0')).join('')!==file.sha256)throw Error('Mirror checksum mismatch');
 return blob;
}
