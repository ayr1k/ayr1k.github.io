import React, {useEffect,useState} from 'react';
import catalog from './download-catalog.json';
import {availableMirrors,probeMirror} from './mirror.js';
import {ArrowUpRight,DownloadSimple,WindowsLogo,AppleLogo,LinuxLogo,TerminalWindow} from '@phosphor-icons/react';
import './downloads.css';

export function DownloadPage({en,product}) {
 const t=(zh,english)=>en?english:zh;
 const {version,windowsVersion=version,windowsTag,repo:repository}=catalog[product];
 const repo=`https://github.com/${repository}`;
 const [mirrors,setMirrors]=useState({});
 const tag=v=>v===windowsVersion&&windowsTag?windowsTag:"v"+v;
 const release=v=>repo+`/releases/tag/${tag(v)}`;
 const file=(v,name)=>repo+`/releases/download/${tag(v)}/`+name;
 const platforms=[
  {id:'windows',version:windowsVersion,icon:WindowsLogo,title:'Windows',tag:t('已验证启动与界面','Startup & UI verified'),detail:t('x64 · 安装程序 EXE','x64 · EXE installer'),body:t('安装时可选择中英文。同产品覆盖安装保留游戏数据。','Choose Chinese or English during installation. Same-product upgrades retain game data.'),links:[['Windows x64',`${product}-${windowsVersion}-Setup-x64.exe`]]},
  {id:'mac',icon:AppleLogo,title:'macOS',tag:t('待实机验证','Device testing pending'),detail:t('Intel / Apple Silicon · 应用 ZIP','Intel / Apple Silicon · App ZIP'),body:t('按芯片选择下载，解压后移入“应用程序”。未签名、未公证，Gatekeeper 可能阻止打开；尚未完成 Mac 实机和游戏验证。','Choose your chip, unzip, then move the app to Applications. Unsigned and not notarized; Gatekeeper may block it. Mac launch and gameplay have not been verified.'),links:[['Intel x64',`${product}-${version}-mac-x64.zip`],['Apple Silicon',`${product}-${version}-mac-arm64.zip`]]},
  {id:'linux',icon:LinuxLogo,title:'Linux',tag:t('部分验证','Partially verified'),detail:'x64 · Debian / Ubuntu · DEB',body:t('通过软件包管理器安装依赖，并配置可用的桌面密钥库。Ubuntu/WSL 已验证运行环境、地图和 Java 安装；完整桌面、账号加密与游戏仍需实测。','Install dependencies with your package manager and configure a desktop keyring. Runtime, map and Java installation were checked in Ubuntu/WSL; full desktop, credential encryption and gameplay still need testing.'),links:[['Linux x64',`${product}-${version}-linux-x64.deb`]]},
  {id:'freebsd',icon:TerminalWindow,title:'FreeBSD',tag:t('实验包 · 服务端与工具','Experimental · Servers & tools'),detail:'amd64 · TAR.GZ',body:t('暂不支持 Minecraft 游戏客户端，未做 FreeBSD 实机验证。需系统提供 Electron、OpenJDK、密钥库及 C 编译器，并按包内说明构建地图程序。','Minecraft client launch is unavailable; no FreeBSD device testing has been done. Requires system Electron, OpenJDK, a keyring and a C compiler. Build the map helper using the included instructions.'),links:[[t('FreeBSD 实验包','FreeBSD experimental'),`${product}-${version}-freebsd-x64-experimental.tar.gz`]]}
 ];
 useEffect(()=>{
  const controller=new AbortController();
  const timeout=setTimeout(()=>controller.abort(),5000);
  setMirrors({});
  for(const releaseVersion of new Set([windowsVersion,version])){
   const names=platforms.filter(p=>(p.version??version)===releaseVersion).flatMap(p=>p.links.map(([,name])=>name));
   availableMirrors(product,releaseVersion,names,fetch,controller.signal)
    .then(value=>{if(!controller.signal.aborted)setMirrors(current=>({...current,...value}));}).catch(()=>{});
  }
  return ()=>{clearTimeout(timeout);controller.abort();};
 },[product,version,windowsVersion]);
 async function mirrorClick(event,releaseVersion,name) {
  event.preventDefault();
  const entry=mirrors[name];
  try {
   if(entry && await probeMirror(entry,fetch,AbortSignal.timeout(5000))) {window.location.assign(entry.url);return;}
  } catch {}
  setMirrors(current=>{const next={...current};delete next[name];return next;});
  window.location.assign(file(releaseVersion,name));
 }
 return <section className="page download-page">
  <span className="eyebrow">DOWNLOAD</span>
  <h1>{t('选择你的版本，开始下一次冒险。','Choose your edition. Start your next adventure.')}</h1>
  <p className="lede">{t(`Windows x64 稳定版为 ${windowsVersion}。macOS 和 Linux 稳定版为 ${version}，FreeBSD 实验包也继续使用 ${version}。`,`Windows x64 stable is ${windowsVersion}. macOS and Linux stable, and the experimental FreeBSD package, remain on ${version}.`)}{' '}<a href="#/amberlink">{t('AmberLink 下载','Download AmberLink')}</a></p>
  <nav className="edition-switch" aria-label={t('产品版本','Product edition')}>
   {['AMBER','AmberE'].map(name=><a key={name} href={'#/download'+(name==='AmberE'?'?product=ambere':'')} aria-current={product===name?'page':undefined}>{name}</a>)}
  </nav>
  <div className="download-main"><div><h2>{product}</h2><p>{product==='AMBER'?t('微软登录、正版资格验证与已验证离线身份。','Microsoft sign-in, ownership verification and verified offline identities.'):t('独立的离线与第三方账号版本，不提供微软登录。','Independent offline and third-party edition, without Microsoft sign-in.')}</p></div><span className="release-label">{t('免费开源 · 未签名','Free & open source · Unsigned')}</span></div>
  <div className="platform-downloads">
   {platforms.map(p=>{const releaseVersion=p.version??version;return <section className="platform-download" key={p.id} data-platform={p.id} aria-labelledby={'platform-'+p.id}>
    <div className="platform-heading"><p.icon size={30}/><div><h3 id={'platform-'+p.id}>{p.title} <small>{releaseVersion}</small></h3><span>{p.detail}</span></div></div>
    <div className="platform-description"><span className="platform-status">{p.tag}</span><p>{p.body}</p></div>
    <div className="platform-actions">{p.links.map(([label,name])=><React.Fragment key={name}>
     <a className="button green" href={file(releaseVersion,name)}><DownloadSimple size={19}/>{label} · GitHub</a>
     {mirrors[name]&&<a className="button mirror-download" href={mirrors[name].url} onClick={event=>mirrorClick(event,releaseVersion,name)} aria-label={t(`${label} 服务器备用下载`,`${label} server mirror`)}>{t('服务器备用下载','Server mirror')}{p.links.length>1?` · ${label}`:''}</a>}
    </React.Fragment>)}</div>
   </section>;
   })}
  </div>
  <div className="download-links">
   {[...Array.from(new Set([windowsVersion,version])).flatMap(v=>[[t(`${v} 发布说明`,`${v} release notes`),release(v)],[t(`${v} 完整源码`,`${v} full source`),file(v,`${product}-${v}-source.zip`)],[`${v} SHA-256`,file(v,'SHA256SUMS.txt')]]),[t('平台安装说明','Platform setup'),repo+`/blob/v${version}/prototype/PLATFORMS-1.3.5.md`]].map(([label,url])=><a key={label} href={url} target="_blank" rel="noreferrer">{label}<ArrowUpRight size={18}/></a>)}
  </div>
  <div className="install-notes"><h3>{t('安装与升级','Installing and upgrading')}</h3><ul>
   <li>{t('升级前保存并停止服务端、关闭游戏与启动器，并备份重要存档。','Save and stop servers, close games and the launcher, and back up important worlds before upgrading.')}</li>
   <li>{t('全部包未签名；请核对 GitHub Releases 来源和 SHA-256。macOS 包也未公证。','All packages are unsigned. Verify the GitHub Releases source and SHA-256. macOS packages are also not notarized.')}</li>
   {windowsVersion!==version&&<li>{t(`Windows 上从 ${version} 升级到 ${windowsVersion}，请在此页下载同版别 EXE 并运行一次。`,`To upgrade from ${version} to ${windowsVersion} on Windows, download and run the EXE for your edition from this page.`)}</li>}
   <li>{t('AMBER 和 AmberE 使用独立的数据目录。账号加密记录不能直接跨系统迁移，请在新系统重新登录。','AMBER and AmberE use separate data directories. Encrypted account stores are not portable across operating systems; sign in again on the new system.')}</li>
  </ul></div>
  <a className="text-link" href={repo+'/releases'}>{t('查看历史版本','Browse previous releases')}<ArrowUpRight size={18}/></a>
 </section>;
}
