const {chromium,webkit}=require('../.work/node_modules/playwright-core');
const path=require('node:path'), cp=require('node:child_process'), fs=require('node:fs');
const assert = require('node:assert/strict');
const {createServer}=require('node:net');
const {once}=require('node:events');
const python=process.platform==='win32'?'python':'python3';
const tmp=fs.mkdtempSync(path.resolve('.work/模块 测试-'));
const input=path.resolve(process.argv[2]||'module');
const base=input.endsWith('.zip')?path.join(tmp,'编辑器 module'):input;
if(base!==input) cp.execFileSync(python,['-B','-m','zipfile','-e',input,base]);
const root=path.join(tmp,'workspace');
cp.execFileSync(python,['-B','-c',"import sys,pathlib;sys.path[:0]=[sys.argv[1]+'/engine','tests'];import fixture,wardrobe;fixture.setup(pathlib.Path(sys.argv[2]));wardrobe.add(pathlib.Path(sys.argv[2]))",base,root]);
const manifest=path.join(root,'workspace.json');
fs.writeFileSync(manifest,JSON.stringify({...JSON.parse(fs.readFileSync(manifest)),decryptScope:'game',localOnly:true}));
cp.execFileSync(python,['-B','-c',"import sys,pathlib;sys.path.insert(0,'tests');from test_containers import container;p=next(pathlib.Path(sys.argv[1]).rglob('memory.dat'));p.write_bytes(container(p.read_bytes(),b'SARC0015'));(p.parent/'chives.dat').unlink()",root],{env:{...process.env,XC_MODULE:base}});
const mod=JSON.parse(fs.readFileSync(path.join(base,'module.json')));
const command=mod.entry.command.includes('/')?path.join(base,mod.entry.command):python;
let browser,child;
(async()=>{
  // Ask the OS for a free loopback port. Windows runners reserve some ranges.
  const probe=createServer().listen(0,'127.0.0.1');
  await once(probe,'listening');
  const {port}=probe.address(),url='http://127.0.0.1:'+port;
  await new Promise(resolve=>probe.close(resolve));
  const env={...process.env,XCSAVE_MODULE_DATA_DIR:path.join(tmp,'data'),XCSAVE_WORKSPACE_PATH:root,XCSAVE_WORKSPACE_ID:'smoke',XCSAVE_PORT:String(port)};
  child=cp.spawn(command,mod.entry.args,{cwd:path.resolve(base,mod.entry.workingDir||'.'),env,windowsHide:true,stdio:'inherit'});
  browser=process.platform==='darwin'||process.env.XC_BROWSER==='webkit'?
    await webkit.launch({headless:true}):await chromium.launch({channel:'msedge',headless:true});
  const outer=await browser.newPage({viewport:{width:1250,height:820}});
  outer.setDefaultTimeout(15000);
  if(!process.env.TEST_GALLERY) await outer.route('**/gallery/**/*.webp',r=>r.abort());
  let remote=0, polls=0;
  await outer.route('**/api/state?progress',r=>{
    if(++polls===1) return r.fulfill({json:{loading:true,index:1,total:4}});
    return r.continue();
  });
  await outer.route('https://savegarage.dev/assets3d/**',r=>{
    if (!r.request().url().endsWith('/manifest.json')) return r.abort();
    remote++;
    if(remote===1) return r.abort();
    return r.fulfill({json:{format:'save-garage-web3d/1',characters:{
      lucia:{base:{file:'characters/lucia/test.glb',bytes:10}}
    }},headers:{'access-control-allow-origin':'*'}});
  });
  const errors=[];
  outer.on('request',r=>{
    const marker=r.headers()['x-xc-editor'];
    if (r.url().startsWith(url+'/api/') ? marker!=='1' : marker!==undefined) errors.push(r.url());
  });
  outer.on('pageerror',e=>{errors.push(e);console.log(e.stack.slice(0,520))});
  outer.on('console',m=>{if(m.type()==='error'&&!m.text().startsWith('Failed to load resource')) console.log(m.text().slice(0,180))});
  outer.on('response',async r=>{if(r.status()>=400) {console.log(r.status(),r.url().slice(22,105)); if(r.url().includes('/api/')) errors.push(r.url())}});
  const deadline=Date.now()+30000;
  for(;;){
    try{
      const res=await fetch(url,{signal:AbortSignal.timeout(1000)});
      await res.body?.cancel();
      assert.ok(res.ok,`Startup returned HTTP ${res.status}`);
      break;
    }catch(e){
      const starting=e.name==='TimeoutError'||e.cause?.code==='ECONNREFUSED';
      if(!starting||child.exitCode!==null||Date.now()>=deadline) throw e;
      await new Promise(r=>setTimeout(r,150));
    }
  }
  await outer.setContent('<style>*{margin:0;border:0}</style><iframe width="1250" height="820" sandbox="allow-scripts allow-same-origin allow-forms allow-downloads" src="'+url+'"></iframe>');
  const page=outer.frames()[1];
  const confirmSave=async()=>{
    await Promise.all([
      outer.waitForEvent('framenavigated',f=>f===page && f.url().includes('saved=')),
      page.click('#apply')
    ]);
    await page.waitForFunction(()=>document.querySelector('#toast')?.textContent.includes('回读'));
  };
  const checkPicture=async selector=>{
    const img=page.locator(selector).first();
    await img.scrollIntoViewIfNeeded({timeout:8000});
    await img.evaluate(i=>i.decode());
    assert.ok(await img.evaluate(i=>i.naturalWidth>0 && new URL(i.currentSrc).origin===location.origin));
  };
  await page.locator('.pa-face .npcf-img').first().waitFor();
  assert.match(await page.locator('#local-only').innerText(),/导入替换/);
  assert.deepEqual(await page.locator('#slots option').evaluateAll(opts=>opts.map(o=>o.text.slice(-4))),['JSAV','ASAV','JSAV','JSAV']);
  assert.match(await page.locator('#scope').innerText(),/单游戏解密.*4 个存档槽/);
  const portraits=page.locator('.pa-face .npcf-img');
  assert.deepEqual(await portraits.evaluateAll(images=>images.map(i=>i.alt)),['Mandy','Vicki','Sexyy Red','Valentina']);
  await portraits.evaluateAll(images=>Promise.all(images.map(i=>i.decode())));
  assert.ok(await portraits.evaluateAll(images=>images.every(i=>i.naturalWidth>0 && new URL(i.src).origin===location.origin)));
  await page.locator('.pa-card').screenshot({path:'.work/portraits.png'});
  console.log((await page.locator('body').innerText()).slice(0,280));
  await outer.screenshot({path:'.work/home.png'});
  const tab=async id=>{await page.locator('[data-act="tab"][data-tab="'+id+'"]').first().click();await page.waitForTimeout(350)};
  assert.ok(polls>=2);
  assert.equal(remote,0);
  assert.equal(await page.locator('#xc-retry').isVisible(),false);
  await page.click('#models');
  await page.waitForFunction(()=>!document.querySelector('#models').disabled);
  assert.equal(remote,1);
  assert.equal(await page.locator('#models').getAttribute('aria-pressed'),'false');
  await tab('money');
  await checkPicture('img[src*="-avatar-256.webp"]');
  await outer.screenshot({path:'.work/money.png'});
  const cash=page.locator('input[data-edit=money]').first();
  console.log(await cash.evaluate(e=>e.outerHTML.slice(0,350)));
  await cash.fill('5999'); await page.click('#undo'); assert.equal(await cash.inputValue(),'10000'); await cash.fill('6100');
  await page.locator('#slots').selectOption({index:1});
  await cash.fill('6200');
  await page.click('#save');
  assert.match(await page.locator('#summary').innerText(),/JSAV.*ASAV/);
  assert.match(await page.locator('#save-target').innerText(),/本地副本/);
  await confirmSave();
  console.log('after', (await page.locator('body').innerText()).slice(-320));
  assert.equal(await cash.inputValue(),'6200');
  await page.locator('#slots').selectOption({index:0});
  assert.equal(await cash.inputValue(),'6100');
  for(const id of ['stats','all','data','missions','completion','trophies','world','teleport','ammo','consumables','garage','wardrobe','npcswap','body','fix','overview']) {
    await tab(id);await page.locator('#panel .loading').first().waitFor({state:'hidden',timeout:6000});
    if(['garage','wardrobe','teleport'].includes(id)) await outer.screenshot({path:'.work/'+id+'.png'});console.log(id,(await page.locator('#panel').innerText()).slice(0,36).replaceAll('\n',' '));
  }
  await page.locator('#slots').selectOption({index:2});
  await tab('garage');
  await page.locator('#panel .loading').first().waitFor({state:'hidden',timeout:6000});
  console.log('cars', (await page.locator('#panel').innerText()).slice(0,300));
  if(process.env.TEST_GALLERY){
    const car='[data-act="art-preview"][data-kind="vehicle"]';
    await checkPicture(car+' img');
    await page.locator(car).first().click();
    await checkPicture('dialog.lightbox img');
    await page.waitForTimeout(300);
    await outer.screenshot({path:'.work/car-preview.png'});
    await page.click('[data-act="lightbox-close"]');
  }
  await outer.screenshot({path:'.work/car.png'});
  assert.match(await page.locator('#panel').innerText(),/Chavos/);
  console.log(await page.locator('#panel [data-act]').evaluateAll(ns=>[...new Set(ns.map(n=>n.dataset.act))].slice(0,28)));
  await page.locator('[data-act="ga-customize"]').first().click();
  await page.waitForTimeout(450);
  const plate=page.locator('input[data-half]').first();
  await plate.fill('GTA');
  await plate.blur();
  await page.click('#save');
  await confirmSave();
  await page.locator('[data-act="ga-customize"]').first().click();
  assert.equal(await plate.inputValue(),'GTA');
  for(const group of ['ga','wd']){
    if(group==='wd') {await page.locator('#slots').selectOption({index:3});await tab('wardrobe');await page.locator('#wd-tab-clothing').waitFor()}
    const selector='[id^="'+group+'-tab-"]';
    const list=await page.locator(selector).evaluateAll(nodes=>nodes.map(x=>x.id));
    for(const id of list) {
      console.log(id);
      await page.locator('#'+id).click({timeout:8000});
      await page.waitForTimeout(400);
      if(process.env.TEST_GALLERY && id==='wd-tab-clothing'){
        await checkPicture('#panel img[src*="-portrait-1200.webp"]');
        const pics=page.locator('#panel img[src*="/gallery/thumbs/"]');
        await checkPicture('#panel img[src*="/gallery/thumbs/"]');
        await pics.first().evaluate(i=>i.scrollIntoView({block:'center',behavior:'instant'}));
        await pics.evaluateAll(ns=>Promise.all(ns.slice(0,6).map(i=>i.decode())));
        await outer.screenshot({path:'.work/clothing.png'});
      }
      if(id==='wd-tab-clothing'){
        assert.match(await page.locator('.sb-bird').first().textContent(), /Bird in the Hand/);
        await page.locator('[data-act="wd-cat"][data-cat="cosmetics"]').first().click();
        const pick=page.locator('#panel input[data-wd-item]:enabled:not(:checked)').first();
        await pick.waitFor({state:'attached',timeout:6000});
        const key=await pick.getAttribute('data-wd-item');
        const item=page.locator('#panel input[data-wd-item="'+key+'"]').first();
        const prompt=page.locator('dialog.xc-ask[open]');
        await item.evaluate(e=>e.click());
        assert.match(await prompt.innerText(),/美发(?:店|沙龙)/);
        await prompt.locator('button').first().click();
        await page.waitForFunction(k=>!document.querySelector('input[data-wd-item="'+k+'"]').checked,key);
        assert.equal(await page.locator('#pending').isVisible(),false);
        await item.evaluate(e=>e.click());
        await prompt.locator('button.primary').click();
        await page.locator('#undo').click();
        assert.equal(await page.locator('#pending').isVisible(),false);
      }
      if(id==='wd-tab-fursuit'){
        assert.match(await page.locator('#wd-tab-fursuit').innerText(),/玩偶服/);
        await page.locator('[data-fursuit-host] [data-fs-panel] > *').first().waitFor();
      }
      if(id==='wd-tab-editor'){
        const slot=page.locator('[data-act="oe-pick"]:not([data-slot="current"])').first();
        await slot.click();
        const advanced=page.locator('[data-act="w3e-adv"]');
        await advanced.click();
        const code=page.locator('[data-oe="hash"]');
        await code.fill('Body piercing name 800930D2 809A989F 4B2B0CC9');
        const version=page.locator('[data-oe-ver]');
        await version.waitFor();
        assert.equal(await version.inputValue(),'4b2b0cc9');
        assert.equal(await version.locator('option').count(),21);
        await code.fill('');
        await advanced.click();
        await page.locator('[data-act="w3e-src"][data-k="other"]').click();
        const classic=page.locator('[data-oe-npc-host]');
        const tiles=classic.locator('[data-wdx-oc-try]');
        await tiles.first().waitFor({state:'attached'});
        assert.ok(await tiles.count()<100, 'NPC catalogue must render only the visible rows and buffer');
        const scroll=classic.locator('[data-wdx-oc-root]');
        await scroll.evaluate(el=>{el.scrollTop=el.scrollHeight});
        await page.waitForFunction(()=>{
          const el=document.querySelector('[data-oe-npc-host] [data-wdx-oc-root]');
          const row=el?.querySelector('.wdx-oc-row:last-child');
          return row && el.scrollTop>0 && row.getBoundingClientRect().top<el.getBoundingClientRect().bottom
            && row.getBoundingClientRect().bottom>el.getBoundingClientRect().top;
        });
        await classic.locator('[data-wdx-oc-q]').fill('021504f5');
        await page.waitForFunction(()=>document.querySelector('[data-oe-npc-host] [data-wdx-id="021504f5"] .wdx-oc-name')?.textContent==='Pants Jeans');
        await page.locator('[data-act="w3e-src"][data-k="wardrobe"]').click();
        await page.locator('[data-wdx-preview]').evaluate(e=>e.click());
        await page.locator('[data-wdx-src="other"]').click({timeout:8000});
        const tile=page.locator('[data-wdx-oc-try]');
        await tile.first().waitFor({state:'attached',timeout:6000});
        assert.ok(await tile.count()<100, 'New wardrobe must also keep the list windowed');
        await page.locator('[data-wdx-oc-char="jason"]').click();
        const search=page.locator('[data-wdx-oc-q]');
        await search.fill('000e4270');
        await page.locator('[data-wdx-oc-try][data-wdx-id="000e4270"]').waitFor({state:'attached'});
        await page.locator('[data-wdx-oc-qx]').click();
        assert.equal(await search.inputValue(),'');
        await page.locator('[data-wdx-preview]').evaluate(e=>e.click());
      }
      if (id==='ga-tab-merge') await page.locator('[data-act="st-exit"]:visible').first().click();
    }
  }
  await tab('body');
  await page.click('#models');
  await page.locator('#models[aria-pressed="true"]').waitFor();
  await page.locator('[data-act="bs-3d"]').waitFor();
  assert.equal(remote,2);
  assert.equal(await page.locator('[data-wd-exp]').isChecked(),false);
  await page.click('[data-act="bs-3d"]');
  // Simulate the collapsed list. Updating the preview must still finish.
  await page.locator('.bs-grid').evaluate(grid=>grid.querySelector('.cl-sl-list')?.remove());
  const arms=page.locator('.b3d-filters [data-b3d-region="Arms"]');
  await arms.click();
  assert.equal(await arms.getAttribute('aria-pressed'),'true');
  await page.click('[data-act="bs-3d"]');
  await page.click('#models');
  await page.locator('[data-act="bs-3d"]').waitFor({state:'detached'});
  assert.equal(await page.locator('#models').getAttribute('aria-pressed'),'false');
  assert.deepEqual(errors,[]);
})().catch(e=>{console.error(e);process.exitCode=1}).finally(async()=>{child?.kill();await browser?.close()});





