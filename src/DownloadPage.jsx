import React, {useEffect,useState} from 'react';
import catalog from './download-catalog.json';
import {availableMirrors,probeMirror} from './mirror.js';
import {ArrowUpRight,DownloadSimple,WindowsLogo,AppleLogo,LinuxLogo,TerminalWindow} from '@phosphor-icons/react';
import './downloads.css';

export function DownloadPage({en,product}) {
 const t=(zh,english)=>en?english:zh;
 const {version,windowsVersion=version,linuxVersion=version,platformReleaseTag,repo:repository}=catalog[product];
 const repo=`https://github.com/${repository}`;
 const [mirrors,setMirrors]=useState({});
 const tag=v=>(v===windowsVersion||v===linuxVersion)&&platformReleaseTag ? platformReleaseTag : "v"+v;
 const release=v=>repo+`/releases/tag/${tag(v)}`;
 const file=(v,name)=>repo+`/releases/download/${tag(v)}/`+name;
 const platforms=[
  {id:'windows',version:windowsVersion,icon:WindowsLogo,title:'Windows',tag:t('已验证启动与界面','Startup & UI verified'),detail:t('x64 · 安装程序 EXE','x64 · EXE installer'),body:t('安装时可选择中英文。同产品覆盖安装保留游戏数据。','Choose Chinese or English during installation. Same-product upgrades retain game data.'),links:[['Windows x64',`${product}-${windowsVersion}-Setup-x64.exe`]]},
  {id:'mac',icon:AppleLogo,title:'macOS',tag:t('有限支持','Limited support'),detail:t('Intel / Apple Silicon · 应用 ZIP','Intel / Apple Silicon · App ZIP'),body:t('按芯片选择下载，解压后移入“应用程序”。未签名、未公证，Gatekeeper 可能阻止打开；尚未完成 Mac 实机和游戏验证。','Choose your chip, unzip, then move the app to Applications. Unsigned and not notarized; Gatekeeper may block it. Mac launch and gameplay have not been verified.'),links:[['Intel x64',`${product}-${version}-mac-x64.zip`],['Apple Silicon',`${product}-${version}-mac-arm64.zip`]]},
  {id:'linux',version:linuxVersion,icon:LinuxLogo,title:'Linux',tag:t('常规支持','Regular support'),detail:'x64 · Debian / Ubuntu · DEB',body:t('安装 DEB 时请让软件包管理器处理依赖，并确保桌面密钥库可用。','Install the DEB with your package manager to resolve dependencies and make sure a desktop keyring is available.'),links:[['Linux x64',`${product}-${linuxVersion}-linux-x64.deb`]]},
  {id:'freebsd',icon:TerminalWindow,title:'FreeBSD',tag:t('历史实验包','Archived experimental package'),detail:'amd64 · TAR.GZ',body:t('暂不支持 Minecraft 游戏客户端，未做 FreeBSD 实机验证。需系统提供 Electron、OpenJDK、密钥库及 C 编译器，并按包内说明构建地图程序。','Minecraft client launch is unavailable; no FreeBSD device testing has been done. Requires system Electron, OpenJDK, a keyring and a C compiler. Build the map helper using the included instructions.'),links:[[t('FreeBSD 实验包','FreeBSD experimental'),`${product}-${version}-freebsd-x64-experimental.tar.gz`]]}
 ];
 useEffect(()=>{
  const controller=new AbortController();
  const timeout=setTimeout(()=>controller.abort(),5000);
  setMirrors({});
  for(const releaseVersion of new Set([windowsVersion,linuxVersion,version])){
   const names=platforms.filter(p=>(p.version??version)===releaseVersion).flatMap(p=>p.links.map(([,name])=>name));
   availableMirrors(product,releaseVersion,names,fetch,controller.signal)
    .then(value=>{if(!controller.signal.aborted)setMirrors(current=>({...current,...value}));}).catch(()=>{});
  }
  return ()=>{clearTimeout(timeout);controller.abort();};
 },[product,version,windowsVersion,linuxVersion]);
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
  <p className="lede">{t(`Windows x64 为 ${windowsVersion}，Linux x64 为 ${linuxVersion}。macOS 有限支持和 FreeBSD 历史实验包均提供 ${version}。`,`Windows x64 is ${windowsVersion} and Linux x64 is ${linuxVersion}. Version ${version} is available for macOS under limited support and as an archived FreeBSD experiment.`)}{' '}<a href="#/amberlink">{t('AmberLink 下载','Download AmberLink')}</a></p>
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
   {[...Array.from(new Set([windowsVersion,linuxVersion,version])).flatMap(v=>[[t(`${v} 发布说明`,`${v} release notes`),release(v)],[t(`${v} 完整源码`,`${v} full source`),file(v,`${product}-${v}-source.zip`)],[`${v} SHA-256`,file(v,'SHA256SUMS.txt')]]),[t('平台安装说明','Platform setup'),repo+`/blob/v${version}/prototype/PLATFORMS-1.3.5.md`]].map(([label,url])=><a key={label} href={url} target="_blank" rel="noreferrer">{label}<ArrowUpRight size={18}/></a>)}
  </div>
  <div className="install-notes"><h3>{t('安装与升级','Installing and upgrading')}</h3><ul>
   <li>{t('升级前保存并停止服务端、关闭游戏与启动器，并备份重要存档。','Save and stop servers, close games and the launcher, and back up important worlds before upgrading.')}</li>
   <li>{t('全部包未签名；请核对 GitHub Releases 来源和 SHA-256。macOS 包也未公证。','All packages are unsigned. Verify the GitHub Releases source and SHA-256. macOS packages are also not notarized.')}</li>
   <li>{t('Windows 和 Linux 用户可从 1.8.1 的「关于 → 检查更新」升级。更早版本请从此页下载同版别安装包。Windows 运行 EXE，Linux 用软件包管理器安装 DEB。','On Windows and Linux, update from 1.8.1 through About → Check for updates. For earlier versions, download the package for your edition here. Run the EXE on Windows or install the DEB with your Linux package manager.')}</li>
   <li>{t('AMBER 和 AmberE 使用独立的数据目录。账号加密记录不能直接跨系统迁移，请在新系统重新登录。','AMBER and AmberE use separate data directories. Encrypted account stores are not portable across operating systems; sign in again on the new system.')}</li>
  </ul></div>
  <a className="text-link" href={repo+'/releases'}>{t('查看历史版本','Browse previous releases')}<ArrowUpRight size={18}/></a>
 </section>;
}
