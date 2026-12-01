import React,{useEffect,useState} from 'react';
import {linkRelease,verifiedMirror,parseLinkRelease} from './link-release.js';

function Artifact({file,version,en}){
 const [phase,setPhase]=useState('idle'),[url,setUrl]=useState('');
 useEffect(()=>()=>{if(url)URL.revokeObjectURL(url);},[url]);
 const t=(zh,eng)=>en?eng:zh;
 return <section className="link-artifact"><h2>{file.name.endsWith('.apk')?'Android APK':'Windows x64'}</h2>
 <p>{file.name} · {(file.size/1048576).toFixed(1)} MiB</p>
 <a href={file.url}>{t('从 GitHub 下载','Download from GitHub')}</a>{url?<a href={url} download={file.name}>{t('下载已校验的镜像包','Download verified mirror copy')}</a>:<button disabled={phase==='busy'} onClick={async()=>{setPhase('busy');try{setUrl(URL.createObjectURL(await verifiedMirror(version,file)));}catch{setPhase('failed');}}}>{phase==='busy'?t('正在校验镜像…','Verifying mirror…'):t('检查镜像下载','Check mirror download')}</button>}
 {phase==='failed'&&<p role="status">{t('镜像暂未就绪，可使用 GitHub 下载。','Mirror unavailable. The GitHub download is available.')}</p>}
 <details><summary>SHA-256</summary><code>{file.sha256}</code></details></section>;
}
export function LinkPage({en}){
 const [release,setRelease]=useState(null),[cached,setCached]=useState(false),[error,setError]=useState(false),[attempt,retry]=useState(0);
 useEffect(()=>{const c=new AbortController();setError(false);const cache='amberlink-verified-release-v1';
 linkRelease(fetch,c.signal).then(result=>{
  if(c.signal.aborted)return;
  setRelease(result);setCached(false);
  try{localStorage.setItem(cache,JSON.stringify({tag_name:'v'+result.version,draft:false,prerelease:false,assets:result.files.map(f=>({name:f.name,digest:'sha256:'+f.sha256,size:f.size,state:'uploaded',browser_download_url:f.url}))}));}catch{}
 }).catch(()=>{if(c.signal.aborted)return;try{setRelease(parseLinkRelease(JSON.parse(localStorage.getItem(cache))));setCached(true);}catch{setError(true);}});return()=>c.abort();},[attempt]);
 const t=(a,b)=>en?b:a;
 return <article className="page article link-release"><h1>AmberLink</h1><p>{t('下载手机应用后，在启动器「设置 → AmberLink」配对电脑。','Install the Android app, then pair it in your launcher under Settings → AmberLink.')}</p>
 {error?<section role="status"><p>{t('暂时没有可验证的公开发行包。','A verified public release is currently unavailable.')}</p><button onClick={()=>retry(attempt+1)}>{t('重新检查','Check again')}</button></section>:!release?<p role="status">{t('检查正式版本…','Checking the stable release…')}</p>:<><p>{release.version}</p>{cached&&<p role="status">{t('GitHub 暂不可用。显示上次验证的版本，可检查镜像下载。','GitHub is unavailable. Showing the last verified release. You can check its mirror.')} <button onClick={()=>retry(attempt+1)}>{t('重试','Retry')}</button></p>}<div className="link-artifacts">{release.files.slice().reverse().map(f=><Artifact key={f.name} file={f} version={release.version} en={en}/>)}</div></>}
 </article>;
}
export function SDKPage({en}){
 const t=(a,b)=>en?b:a;
 return <article className="page article link-release"><h1>{t('插件开发文档','Plugin development')} · SDK 2.0</h1>
 <p>{t('在启动器「设置 → 开发者模式」打开随包作者说明，使用同一版的类型定义、模板和离线打包工具。','Open the bundled author guide under Settings → Developer mode. Use the matching type definitions, templates and offline packager.')}</p>
 <h2>{t('开发与安装','Build and install')}</h2><p>{t('在独立目录中创建 manifest.json 和 JavaScript 入口，声明所需权限。载入开发副本测试，手动重载，再将生成的 .amberplugin 导入启动器。','Create manifest.json and a JavaScript entry in an independent directory. Declare permissions, load and reload the development copy, then import the packaged .amberplugin.')}</p>
 <a href={en?'./sdk/2.0/en.txt':'./sdk/2.0/zh.txt'}>{t('打开版本化 API 参考','Open the versioned API reference')}</a></article>;
}
