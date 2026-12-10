import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {createRequire} from 'node:module';
import {readFile,writeFile} from 'node:fs/promises';
import {dirname,join,resolve} from 'node:path';
import {fileURLToPath} from 'node:url';

const [packages, output] = process.argv.slice(2);
const require=createRequire(join(resolve(packages),'entry.cjs'));
for(const pkg of ['playwright','playwright-core']) assert.equal(require(pkg+'/package.json').version,'1.65.2');
const {chromium}=require('playwright');
const web=resolve(dirname(fileURLToPath(import.meta.url)),'..','web');
const html=await readFile(join(web,'index.html'));
const demo=await readFile(join(web,'demo/index.html'));
const icon=await readFile(join(web,'assets/favicon.svg'));
const allowed={'/':[html,'text/html; charset=utf-8'],'/index.html':[html,'text/html; charset=utf-8'],
 '/demo/index.html':[demo,'text/html; charset=utf-8'],'/assets/favicon.svg':[icon,'image/svg+xml']};
const server=createServer((req,res)=>{
 const item=Object.hasOwn(allowed,req.url)&&allowed[req.url];
 if(req.method!=='GET'||!item){res.writeHead(404).end();return;}
 res.writeHead(200,{'Content-Type':item[1],'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'}).end(item[0]);
});
await new Promise((r,f)=>{server.once('error',f);server.listen(0,'127.0.0.1',r);});
const base='http://127.0.0.1:'+server.address().port;
let browser;
try {
 browser=await chromium.launch({channel:'chrome',headless:true});
 assert.equal((await fetch(base+'/api/snapshot')).status,404);
 const reports=[];
 for(const width of [390,1366]){
   const context=await browser.newContext({viewport:{width,height:900},reducedMotion:'reduce'});
   const page=await context.newPage();
   const errors=[],external=[];
   page.on('pageerror',e=>errors.push(e.message));
   page.on('console',m=>{if(m.type()==='error')errors.push(m.text());});
   page.on('request',r=>{if(!r.url().startsWith(base+'/'))external.push(r.url());});
   await page.route('**/*',r=>r.request().url().startsWith(base+'/')?r.continue():r.abort());
   const click=async node=>{await node.focus(); await page.keyboard.press('Enter');};
   const layout=async()=>assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
   const zoom=async()=>{
     await page.evaluate(()=>{document.documentElement.style.fontSize='200%';});
     await layout();await page.evaluate(()=>{document.documentElement.style.fontSize='';});
   };
   await page.goto(base+'/');
   assert.match(await page.locator('.eyebrow').innerText(),/In development · Lab validated/i);
   assert.equal(await page.locator('meta[name=robots]').getAttribute('content'),'noindex, nofollow');
   for(const href of await page.locator('a[href]').evaluateAll(nodes=>nodes.map(n=>n.getAttribute('href')))){
     if(href.startsWith('#'))assert.equal(await page.locator(href).count(),1);
     else { const h=new URL(href,base+'/');assert.equal(h.origin,base); assert.ok(Object.hasOwn(allowed,h.pathname)); }
   }
   const evidence=page.getByRole('link',{name:'See lab results'});
   await click(evidence);
   assert.equal(new URL(page.url()).hash,'#evidence');
   assert.match(await page.locator('#evidence').innerText(),/72 selected checks vs 111 exhaustive checks/);
   assert.match(await page.locator('#evidence').innerText(),/query adapter and check registry/);
   await zoom();
   await click(page.getByRole('link',{name:'Explore the synthetic demo'}));
   await page.waitForURL(base+'/demo/index.html');
   assert.match(await page.locator('.notice').innerText(),/Synthetic data demo/);
   const press=async id=>{const n=page.locator('#'+id);await click(n);assert.ok(await n.evaluate(e=>e===document.activeElement));};
   const decision=async xs=>assert.deepEqual(await Promise.all(['a','b','c'].map(k=>page.locator('#status-'+k).innerText())),xs);
   await decision(['ALLOW','ALLOW','ALLOW']);
   await press('v2');await decision(['DENY','DENY','ALLOW']);
   await press('select-b');assert.match(await page.locator('#detail-reason').innerText(),/dependency A/);
   await press('v3');await decision(['DENY','DENY','ALLOW']);
   await press('generate');await decision(['DENY','DENY','ALLOW']);
   assert.equal(await page.locator('#verification').innerText(),'PASS');
   await press('approve');await decision(['ALLOW','ALLOW','ALLOW']);
   assert.equal(await page.locator('#failure-count').innerText(),'1');
   await zoom();
   assert.ok(await page.evaluate(()=>matchMedia('(prefers-reduced-motion: reduce)').matches));
   await page.reload();await decision(['ALLOW','ALLOW','ALLOW']);
   assert.equal(await page.locator('#failure-count').innerText(),'0');
   assert.deepEqual(external,[]);assert.deepEqual(errors,[]);
   reports.push({width,http:true,internal_links:true,synthetic_sequence:true,no_backend:true,keyboard_focus:true,
    root_text_200_percent:true,reduced_motion:true,external_requests:0,console_errors:0});
   await context.close();
 }
 const report={status:'PASS',playwright:'1.65.2',browser:'Chrome '+browser.version(),reports};
 await writeFile(output,JSON.stringify(report,null,2)+'\n',{flag:'wx'});
 console.log(JSON.stringify(report));
} finally {
 if(browser)await browser.close();
 await new Promise(r=>server.close(r));
}
