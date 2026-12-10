import assert from 'node:assert/strict';
import {spawn,spawnSync} from 'node:child_process';
import {createRequire} from 'node:module';
import {writeFile} from 'node:fs/promises';
import {join} from 'node:path';
const [cid,modules,output]=process.argv.slice(2);
const require=createRequire(join(modules,'entry.cjs'));
assert.equal(require('playwright/package.json').version,'1.65.2');
assert.equal(require('playwright-core/package.json').version,'1.65.2');
const {chromium}=require('playwright');
const browser=await chromium.launch({headless:true,channel:'chrome'});
const tests=[];
try{
 for(const width of [390,1366]){
   const store='browser-'+width+'-'+Date.now().toString(36);
   const init=spawnSync('docker',['exec','--env','PATH=/scratch/tools:/usr/local/bin:/usr/bin:/bin',cid,'python3','-m',
     'tracoryn.core','--db','/scratch/run/'+store+'.rl','--release','/release','init'],{encoding:'utf8',timeout:50000});
   assert.equal(init.status,0,init.stdout+init.stderr);
   const server=spawn('python',['-m','tracoryn.serve','--container',cid,'--store',store],{windowsHide:true,stdio:['ignore','pipe','pipe']});
   let stderr='';server.stderr.on('data',d=>{stderr+=d;});
   let ctx;
   try{
     const url=await new Promise((resolve,reject)=>{
       let buf='';const timer=setTimeout(()=>reject(Error('relay startup timeout: '+stderr)),30000);
       server.stdout.on('data',d=>{buf+=d;const match=buf.match(/http:\/\/127\.0\.0\.1:\d+\/real\/index\.html/);
         if(match){clearTimeout(timer);resolve(match[0]);}});
       server.once('exit',c=>{clearTimeout(timer);reject(Error('relay stopped '+c+': '+stderr));});
     });
     const base=new URL(url).origin;
     const denied=await fetch(base+'/api/command',{method:'POST',headers:{Origin:'https://unrelated.invalid',
       'X-Tracoryn-Intent':'local-v1','Content-Type':'application/json'},body:'{}'});
     assert.equal(denied.status,403);
     ctx=await browser.newContext({viewport:{width,height:900},reducedMotion:'reduce'});
     const page=await ctx.newPage(), errors=[],external=[];
     page.on('pageerror',e=>errors.push(e.message));
     page.on('console',m=>{if(m.type()==='error')errors.push(m.text());});
     page.on('request',r=>{if(!r.url().startsWith(base+'/')) external.push(r.url());});
     await page.route('**/*',r=>r.request().url().startsWith(base+'/')?r.continue():r.abort());
     await page.goto(base+'/index.html');assert.equal(await page.locator('h1').innerText(),'A fix is not proof.');
     const cdp=await ctx.newCDPSession(page);
     await cdp.send('DOM.enable');await cdp.send('CSS.enable');
     const doc=await cdp.send('DOM.getDocument');
     const heading=await cdp.send('DOM.querySelector',{nodeId:doc.root.nodeId,selector:'h1'});
     const fonts=(await cdp.send('CSS.getPlatformFontsForNode',{nodeId:heading.nodeId})).fonts;
     const layout=async()=>assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
     await layout();
     await page.goto(base+'/demo/index.html');assert.match(await page.locator('.notice').innerText(),/Synthetic data demo/);
     await page.goto(url);
     const wait=async n=>{
       try { await page.waitForFunction(n=>document.getElementById('status').textContent.startsWith('Authoritative snapshot '+n+' ·'),n,{timeout:15000}); }
       catch (error) { throw new Error(JSON.stringify({n,status:await page.locator('#status').innerText(),errors,external,stderr}),{cause:error}); }
     };
     const auth=async(a,b,c,n)=>{
       await wait(n);
       for(const [id,value] of Object.entries({a,b,c}))assert.equal(await page.locator('#status-'+id).innerText(),value);
      assert.equal(await page.locator('#m-control-state').textContent(),'PASS');
     };
     const press=async id=>{
       const l=page.locator('#'+id);await l.focus();await page.keyboard.press('Enter');
       assert.ok(await l.evaluate(el=>el===document.activeElement));
     };
     await auth('ALLOW','ALLOW','ALLOW',1);await press('v3');await auth('ALLOW','ALLOW','ALLOW',1);
     await press('v2');await auth('DENY','DENY','ALLOW',2);await press('select-b');
     assert.match(await page.locator('#path-list').innerText(),/inventory → A → B/);
     await page.screenshot({path:join(output,'real-v2-'+width+'.png'),fullPage:true});
     await press('v3');await auth('DENY','DENY','ALLOW',3);await press('approve');await auth('DENY','DENY','ALLOW',3);
     await press('generate');await auth('DENY','DENY','ALLOW',4);
     assert.equal(await page.locator('#verification').innerText(),'PASS');assert.equal(await page.locator('#approval').innerText(),'PENDING');
     await press('approve');await auth('ALLOW','ALLOW','ALLOW',5);await press('approve');await auth('ALLOW','ALLOW','ALLOW',5);
     await page.reload();await auth('ALLOW','ALLOW','ALLOW',5);
     assert.equal(await page.locator('#history-list li').count(),5);
     assert.match(await page.locator('#history-list li').nth(1).innerText(),/FAIL/);
     assert.equal(await page.locator('#failure-count').innerText(),'1');
     await page.screenshot({path:join(output,'real-v3-'+width+'.png'),fullPage:true});
     await page.evaluate(()=>document.documentElement.style.fontSize='200%');await layout();
     assert.ok(await page.evaluate(()=>matchMedia('(prefers-reduced-motion: reduce)').matches));
     assert.deepEqual(external,[]);assert.deepEqual(errors,[]);
     tests.push({width,status:'PASS',fonts,external,errors,keyboard:true,focus:true,text_200_percent:true,
       reduced_motion:true,reopened_history_count:5,cross_origin_request_rejected:true});
     console.log('PASS '+width+'px real Relate UI');
   } finally {
     if(ctx)await ctx.close();
     server.kill();
   }
 }
 const result={status:'PASS',playwright:'1.65.2',playwright_core:'1.65.2',browser:'Chrome '+browser.version(),tests};
 await writeFile(join(output,'j1-ui.json'),JSON.stringify(result,null,2)+'\n',{flag:'wx'});
 console.log(JSON.stringify(result));
}finally{await browser.close();}
