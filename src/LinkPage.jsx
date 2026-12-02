import React,{useEffect,useState} from 'react';
import {linkRelease,verifiedMirror,parseLinkRelease} from './link-release.js';

function Artifact({file,version,en}){
 const [phase,setPhase]=useState('idle'),[url,setUrl]=useState('');
 useEffect(()=>()=>{if(url)URL.revokeObjectURL(url);},[url]);
 const t=(zh,eng)=>en?eng:zh;
 return <section className="link-artifact"><h2>{file.name.endsWith('.apk')?'Android APK':'Windows x64'}</h2>
 <p>{file.name} · {(file.size/1048576).toFixed(1)} MiB</p>
 <a href={file.url}>{t('从官网下载','Download from AMBER')}</a>{url?<a href={url} download={file.name}>{t('下载已校验的镜像包','Download verified mirror copy')}</a>:<button disabled={phase==='busy'} onClick={async()=>{setPhase('busy');try{setUrl(URL.createObjectURL(await verifiedMirror(version,file)));}catch{setPhase('failed');}}}>{phase==='busy'?t('正在校验镜像…','Verifying mirror…'):t('检查镜像下载','Check mirror download')}</button>}
 {phase==='failed'&&<p role="status">{t('暂时无法验证下载文件。','The download could not be verified.')}</p>}
 <details><summary>SHA-256</summary><code>{file.sha256}</code></details></section>;
}
export function LinkPage({en}){
 const [release,setRelease]=useState(null),[cached,setCached]=useState(false),[error,setError]=useState(false),[attempt,retry]=useState(0);
 useEffect(()=>{const c=new AbortController();setError(false);const cache='amberlink-mirror-release-v1';
 linkRelease(fetch,c.signal).then(result=>{
  if(c.signal.aborted)return;
  setRelease(result);setCached(false);
  try{localStorage.setItem(cache,JSON.stringify(result.index));}catch{}
 }).catch(()=>{if(c.signal.aborted)return;try{setRelease(parseLinkRelease(JSON.parse(localStorage.getItem(cache))));setCached(true);}catch{setError(true);}});return()=>c.abort();},[attempt]);
 const t=(a,b)=>en?b:a;
 return <article className="page article link-release"><h1>AmberLink</h1>
 <h2 id="amberlink-setup">{t('安装与配对','Install and pair')}</h2>
 <ol aria-labelledby="amberlink-setup">
  <li>{t('在 Windows 上运行本页的 x64 安装程序，选择已安装的 AMBER 或 AmberE。1.7.12 需单独运行这个安装程序。只有支持内置安装的后续启动器版本，才可直接从「设置 → AmberLink」开始安装。','On Windows, run the x64 installer from this page and select your installed AMBER or AmberE edition. With 1.7.12, run this installer separately. Later launcher versions that support built-in installation can start it from Settings → AmberLink.')}</li>
  <li>{t('安装后打开刚选的启动器。1.7.12 此时才会显示「设置 → AmberLink」。进入该页，点「配对手机」，生成一次性二维码或配对链接。','After installation, open the edition you chose. In 1.7.12, Settings → AmberLink appears after installation. Open it and choose Pair phone to generate a one-time QR code or pairing link.')}</li>
  <li>{t('在与电脑同一局域网的手机上安装 Android APK，打开 AmberLink 的「连接电脑」，扫码或输入一次性配对链接。','On a phone connected to the same local network, install the Android APK. In AmberLink, open Connect to computer (连接电脑) and scan the QR code or enter the one-time pairing link.')}</li>
 </ol>
 <p>{t('Android 正式版和预览版可以同时安装，配对与设置不会自动迁移。请先保留预览版，等正式版重新配对成功后再决定是否卸载。','The stable and preview Android apps can be installed side by side. Pairing and settings do not transfer automatically. Keep the preview app until you have paired successfully in the stable app.')}</p>
 {error?<section role="status"><p>{t('暂时没有可验证的公开发行包。','A verified public release is currently unavailable.')}</p><button onClick={()=>retry(attempt+1)}>{t('重新检查','Check again')}</button></section>:!release?<p role="status">{t('检查正式版本…','Checking the stable release…')}</p>:<><p>{release.version}</p>{cached&&<p role="status">{t('官网暂不可用。显示上次核对的版本。','The AMBER feed is unavailable. Showing the last verified release.')} <button onClick={()=>retry(attempt+1)}>{t('重试','Retry')}</button></p>}<div className="link-artifacts">{release.files.slice().reverse().map(f=><Artifact key={f.name} file={f} version={release.version} en={en}/>)}</div></>}
 </article>;
}
export function SDKPage({en}){
 const t=(a,b)=>en?b:a;
 return <article className="page article link-release"><h1>{t('插件开发文档','Plugin development')} · SDK 2.0</h1>
 <p>{t('SDK 2.0 文档适用于支持该 SDK 的启动器版本。AMBER 和 AmberE 1.7.12 请使用随包的 SDK 1.1 说明。','Use this SDK 2.0 reference with a launcher version that supports it. AMBER and AmberE 1.7.12 use the bundled SDK 1.1 guide.')}</p>
 <p>{t('在启动器「设置 → 开发者模式」打开随包作者说明，使用同一版的类型定义、模板和离线打包工具。','Open the bundled author guide under Settings → Developer mode. Use the matching type definitions, templates and offline packager.')}</p>
 <h2>{t('开发与安装','Build and install')}</h2><p>{t('在独立目录中创建 manifest.json 和 JavaScript 入口，声明所需权限。载入开发副本测试，手动重载，再将生成的 .amberplugin 导入启动器。','Create manifest.json and a JavaScript entry in an independent directory. Declare permissions, load and reload the development copy, then import the packaged .amberplugin.')}</p>
 <a href={en?'./sdk/2.0/en.txt':'./sdk/2.0/zh.txt'}>{t('打开版本化 API 参考','Open the versioned API reference')}</a></article>;
}
