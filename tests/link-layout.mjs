import {readFile,mkdir,writeFile} from 'node:fs/promises';
import {resolve,extname,sep} from 'node:path';
import {pathToFileURL} from 'node:url';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
const {chromium}=await import(pathToFileURL(resolve(process.env.PLAYWRIGHT_MODULE)).href);
const root=resolve('dist/client'),out=resolve(process.env.SCREENSHOT_DIR||'review/link180');
await mkdir(out,{recursive:true});const browser=await chromium.launch({headless:true,...(process.env.BROWSER_EXE?{executablePath:process.env.BROWSER_EXE}:{})});
const summary=[];
try{
 const bytes=Buffer.from('layout candidate fixture'),sha=createHash('sha256').update(bytes).digest('hex'),version='1.8.0';
 const assets=['Setup-x64.exe','Android.apk'].map(s=>{const name='AmberLink-'+version+'-'+s;return {name,state:'uploaded',size:bytes.length,digest:'sha256:'+sha,browser_download_url:'https://github.com/ayr1k/amberLink/releases/download/v'+version+'/'+name};});
 const files=Object.fromEntries(assets.map(a=>[a.name,{path:'/mirror/v1/amberlink/'+version+'/'+a.name,sha256:sha,size:bytes.length}]));
 for(const [width,height,scale,language,host] of [[320,740,1.3,'zh','amber.ayuki-ayr1k.com'],[390,844,1.3,'en','ayr1k.github.io'],[1280,800,1,'zh','ayr1k.github.io'],[1280,800,1,'en','amber.ayuki-ayr1k.com']]){
  const context=await browser.newContext({viewport:{width,height}});let broken=false,offline=false;
  await context.addInitScript(lang=>localStorage.setItem('amber-site-language',lang),language);
  await context.route('**/*',async route=>{
   const url=new URL(route.request().url()),path=url.pathname;
   if(url.hostname==='api.github.com')return route.fulfill({status:offline?503:200,json:{tag_name:'v'+version,draft:false,prerelease:false,assets}});
   if(path.endsWith('/mirror/v1/index.json'))return route.fulfill({json:{schema:1,products:{AmberLink:{repo:'ayr1k/amberLink',versions:{[version]:{files}}}}}});
   if(path.startsWith('/mirror/'))return route.fulfill({body:broken?Buffer.alloc(bytes.length):bytes});
   if(url.hostname!==host)return route.abort();
   const file=resolve(root,'.'+(path==='/'?'/index.html':path));if(!file.startsWith(root+sep))return route.abort();
   try{return await route.fulfill({body:await readFile(file),contentType:({'.html':'text/html','.css':'text/css','.js':'application/javascript','.json':'application/json','.svg':'image/svg+xml','.txt':'text/plain;charset=utf-8','.woff2':'font/woff2'})[extname(file)]||'application/octet-stream'});}catch{return route.fulfill({status:404});}
  });
  const page=await context.newPage();await page.goto('https://'+host+'/#/amberlink');await page.getByRole('heading',{name:'Android APK'}).waitFor();
  async function capture(state){
   if(scale!==1)await page.evaluate(scale=>{const sizes=[...document.querySelectorAll('main *')].filter(n=>!n.dataset.enlarged).map(n=>[n,parseFloat(getComputedStyle(n).fontSize)]);for(const [n,s] of sizes){n.style.fontSize=s*scale+'px';n.dataset.enlarged='1';}},scale);
   const overflow=await page.locator('.link-release').evaluate(n=>n.scrollWidth-n.clientWidth);assert.ok(overflow<=1,'Link article overflows '+overflow);
   const name=[language,width+'x'+height,scale,state].join('-')+'.png';await page.screenshot({path:resolve(out,name)});summary.push({host,width,height,scale,language,state,file:name});
  }
  const cards=page.locator('.link-artifact');broken=true;await cards.first().getByRole('button').click();await cards.first().getByRole('status').waitFor();await capture('mirror-error');
  broken=false;await cards.first().getByRole('button').click();await cards.first().locator('a[download]').waitFor();await capture('verified');
  offline=true;await page.reload();await page.getByText(/GitHub 暂不可用|GitHub is unavailable/).first().waitFor();await capture('cached-release');
  await page.evaluate(()=>localStorage.removeItem('amberlink-verified-release-v1'));await page.reload();await page.locator('.link-release section[role=status]').waitFor();await capture('unavailable');
  await page.goto('https://'+host+'/#/sdk/2.0');await page.locator('.link-release a').first().waitFor();await capture('sdk');await page.locator('.link-release a').first().click();await page.getByText(/bulk.bin/).first().waitFor();
  await context.close();
 }
 await writeFile(resolve(out,'dimensions.json'),JSON.stringify(summary,null,2));
}finally{await browser.close();}
