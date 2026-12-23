function viewFor() {return 'edit'}
// With no-referrer WebKit sends Origin: null on POST. Allow a referrer only
// on our same-origin API calls. The server still rejects an unrelated Origin.
function xcApiFetch(path, options) {
  return fetch(path, {...options, mode:'same-origin', referrerPolicy:'same-origin',
    headers:{...options.headers, 'X-XC-Editor':'1'}});
}
function xcAsk(message, notice=false) {
  const box=document.createElement('dialog');
  box.className='xc-ask';
  box.innerHTML='<p></p><div class="xc-row"><button class="btn quiet">取消</button><button class="btn primary">确定</button></div>';
  box.querySelector('p').textContent=message;
  const [no,yes]=box.querySelectorAll('button');
  no.hidden=notice;
  no.onclick=()=>box.close();
  yes.onclick=()=>box.close('yes');
  document.body.append(box);
  return new Promise(resolve=>{
    box.onclose=()=>{box.remove();resolve(box.returnValue==='yes')};
    box.showModal();
  });
}
function alert(message){xcAsk(message,true)}
function xboxUI() {return false}
function noteTag() {return ''}
function pendingDec() {return false}
function renderJob() {}
function dkSchedule() {}
function problemToast(err) {toast(err.detail || err.message || String(err),'error')}
function problemCard(err,opts={}) {
  return '<div class="callout">该存档暂时无法读取此项 · '+esc(err?.detail||err?.message||err)+(opts.fixHtml||'')+'</div>';
}
function findGo(go) {
  if(!go?.tab) return;
  S.tab=go.tab;
  if(go.wd) S.wd.sub=go.wd;
  if(go.cat) S.wd.cat=go.cat;
  if(go.ga) S.ga.sub=go.ga;
  if(go.open) S.keep[go.open]=true;
  S.mainKey='';renderMain();renderPending();
  if(go.open) main.querySelector('details[data-keep="'+CSS.escape(go.open)+'"]')?.scrollIntoView();
}
function viewEdit() {
  const s=slotOf(S.slot),home=S.tab==='overview';
  const header = home ?
    '<section class="title-card save-head"><div class="sh-meta">'+slotTag(s)+slotIdTag(s)+saved(s.savedAt)+'</div><h1 data-no-i18n>'+esc(missionName(s))+'</h1><p>'+moneySummary(s)+'</p>'+
    (isAuto(s)?'<p>自动存档会在游戏下次保存时覆盖。</p>':'')+'</section>'+taskHub(s) : sectionNav(S.tab);
  return header+'<section id="panel" role="tabpanel">'+panel(s)+'</section>';
}
function changed() {return S.state.slots.filter(s=>editCount(draftOf(s.file),s.file)>0)}
function renderPending() {
  const s=slotOf(S.slot);
  if(!s) return;
  const dirtySlots=changed();
  const count=dirtySlots.reduce((n,x)=>n+editCount(draftOf(x.file),x.file),0);
  const here=dirtySlots.includes(s);
  pendingEl.hidden=!count;
  if(!count) return;
  let review='';
  if(S.reviewOpen) {
    review=dirtySlots.map(x=>'<h3>'+esc(x.subtitle)+'</h3><ul class="review">'+changes(x).map(c=>'<li><span>'+esc(c.label||'修改')+'</span><span>'+esc(c.plain??(fmtChange(c.value)+' → '+fmtChange(c.newValue)))+'</span></li>').join('')+'</ul>').join('');
  }
  pendingEl.innerHTML='<div class="xc-row"><button class="btn quiet" data-act="review">'+count+' 项修改 · '+dirtySlots.length+' 个槽位 '+(S.reviewOpen?'收起':'查看')+'</button>'+
    (here?'<button class="btn quiet" id="undo">撤销当前槽修改</button>':'')+
    '<button class="btn primary" id="save">保存全部到工作区</button></div>'+review;
}
async function commitChanges() {
  if(S.saving) return;
  const items=changed().map(x=>({slot:x.file,...draftList(draftOf(x.file))}));
  if(!items.length) return;
  if(!$('#confirm-save').open){
    S.reviewOpen=true;renderPending();
    $('#summary').textContent=changed().map(x=>x.subtitle+' · '+x.storageFormat).join('、');
    $('#risk').hidden=!items.some(x=>x.raw.length||x.stats.length);
    $('#confirm-save').showModal();return;
  }
  $('#confirm-save').close();
  S.saving=true;document.body.inert=true;
  try {
    for(const x of items) if(x.outfitEditor && !await oeGate(x.slot)) return;
    toast('正在校验并按原格式保存，请勿关闭编辑器…');
    const r=await api('/api/patch-many',{items,selectionId:S.state.selectionId});
    S.drafts={};
    location.replace('/?'+new URLSearchParams({slot:S.slot,tab:S.tab,saved:r.saved}));
  } catch(e) {problemToast(e)}
  finally { S.saving=false; document.body.inert=false; }
}
async function init() {
  const params=new URLSearchParams(location.search);
  const start=performance.now();
  let prior=0, lastMotion=start;
  for(;;){
    const state=await api('/api/state?progress');
    if(!state?.loading){
      if(!Array.isArray(state?.slots)) throw Error('无法获取工作区状态，请重新连接');
      S.state=state;
      break;
    }
    const seconds=Math.floor((performance.now()-start)/1000);
    const progress=state.total ? ' · 镜像 '+state.index+' / '+state.total : '';
    main.textContent='正在读取存档'+progress+' · '+seconds+' 秒。多槽 ASAV 解码可能需要一些时间。';
    if(state.index!==prior){prior=state.index; lastMotion=performance.now()}
    if(performance.now()-lastMotion>=180000) throw Error('读取进度超过 3 分钟没有变化。可重新连接，或在 XC Save 中选择单个槽位打开。');
    await new Promise(resolve=>setTimeout(resolve,600));
  }
  if(S.state.localOnly){
    $('#local-only').hidden=false;
    if(S.state.pcWorkspace){
      $('#local-only').textContent='正在编辑 PC 存档副本。保存后回到 XC Save 的「PC 存档」预览写回或另存 ASAV。';
      $('#save-target').textContent='仅保存到 PC 存档副本。原文件保持不变，写回或导出由 XC Save 处理。';
    } else {
      $('#save-target').textContent='将按原格式保存到本地副本。不会修改原始备份或自动传回主机。';
    }
  }
  const scope=S.state.pcWorkspace?'PC 本地副本':{slot:'单槽解密',game:'单游戏解密',all:'全部解密'}[S.state.decryptScope];
  if(scope){
    $('#scope').textContent=scope+' · 可编辑 '+S.state.slots.length+' 个存档槽';
    $('#scope').hidden=false;
  }
  const warnings=S.state.saveWarnings||[];
  $('#issues').textContent=[...S.state.issues,...warnings].join('\n');
  if(!S.state.slots.length) {
    if(S.state.pcWorkspace){
      main.textContent='没有可编辑的 PC 剧情存档。请在 XC Save 的「PC 存档」重新选择槽位或独立 ASAV 文件。';
      return;
    }
    const message=S.state.issues.length ? '请按上方提示检查对应文件。缺少 chives.dat 也可能是正常情况，请勿从其他槽位复制文件。' : '请在 XC Save 的游戏库中选择 GTA VI 和对应备份，或从存档库打开已导入的 PS5 备份。';
    main.innerHTML='<section class="title-card"><h1>没有可编辑的剧情存档</h1><p>'+esc(message)+'</p><p>支持 JSAV 和 ASAV 格式的手动槽（SARC）及自动槽（memory.dat）。切换备份前请停止编辑器。</p></section>';
    return;
  }
  S.slot=slotOf(params.get('slot'))?.file||S.state.slots[0].file;
  S.tab=SECTIONS.some(([id])=>id===params.get('tab'))?params.get('tab'):'overview';
  for(const s of S.state.slots) {
    seedDraft(s);
    $('#slots').add(new Option(T(label(s))+' · '+s.subtitle+' · '+s.storageFormat,s.file));
  }
  $('#slots').value=S.slot;
  await m3dLoad();
  const models=$('#models');
  models.hidden=!S.state.online3d;
  models.onclick=toggleModels;
  $('#slots').disabled=false;
  $('#slots').onchange=e=>{S.slot=e.target.value;S.reviewOpen=false;S.mainKey='';renderMain();renderPending()};
  renderMain();
  renderPending();
  if(params.get('saved')) {
    if(warnings.length) toast('部分修改未应用。其余修改已保存并通过回读校验，请查看顶部提示。','error');
    else toast(S.state.localOnly?'已保存到本地副本并通过回读校验。':'已写入工作区并回读校验。可在 XC Save 预览变更。','ok');
    history.replaceState(null,'','/');
  }
}
document.addEventListener('click',e=>{
  const b=e.target.closest('button');
  if(!b || !S.state?.slots?.length) return;
  if(b.dataset.act==='save'||b.id==='save'||b.id==='apply') commitChanges();
  if(b.id==='cancel-save') $('#confirm-save').close();
  if(b.id==='undo'){
    const s=slotOf(S.slot);
    for(const map of [S.drafts,S.stuntSel,S.stuntTick,S.stuntKeys,S.stuntPick,S.preview]) delete map[s.file];
    seedDraft(s);S.mainKey='';renderMain();renderPending();
  }
  if(b.dataset.act==='pb-close') toastEl.classList.remove('show');
});
window.addEventListener('beforeunload',e=>{
  if(!S.saving && S.state?.slots && changed().length) {e.preventDefault();e.returnValue=''}
});
init().then(()=>{
  clearTimeout(window.xcBootTimer);
  $('#xc-retry').hidden=true;
}).catch(e=>{
  main.textContent='编辑器启动失败 · '+e.message;
  $('#xc-retry').hidden=false;
});
function supportNudge(){return ''}

function saveCurrentSlot(){commitChanges();return true}
function dkFlush(){return Promise.resolve()}


function mmHqIndex(){return false}
// Keep the overview usable without a connection. The other pictures use the local gallery.
const localFaces = new Set(PA_LOOKS.map(([id])=>NF?.key('cs_'+id)));
function npcfLoad(){return S.models3d?.manifest?.npcFaces || localFaces}
function npcfUrl(model){
  return NF?.url(model,localFaces,location.origin+'/') || NF?.url(model,npcfLoad(),S.models3d?.assets?.base) || '';
}
function stImpGo(){}
function oaLoad(){S.outfitArt={items:{}};return Promise.resolve(S.outfitArt)}
async function m3dLoad(){
  if(S.models3d?.manifest) return S.models3d;
  const base=new URL('/gallery/',location.href).href;
  const [thumbs,hair,cars,npcItems]=await Promise.all([
    'thumbs/manifest.json','thumbs/hair/manifest.json','carpics/manifest.json','npc-items.json'
  ].map(file=>fetch(base+file,{signal:AbortSignal.timeout(4500)}).then(r=>r.json()).catch(()=>null)));
  const sets=j=>({lucia:new Set(j?.items?.lucia),jason:new Set(j?.items?.jason)});
  const manifest={web3d:false,npcItems,chars:{},bases:{},garments:{},vehicles:{},garage:{},
    items:{lucia:{},jason:{}},looks:{lucia:{},jason:{}},
    thumbs:sets(thumbs),hairThumbs:sets(hair),npcFaces:NF.faces(thumbs),carpics:gaCarpics(cars,base)};
  return S.models3d={assets:{base},manifest};
}
function carFallback(model){
  const pic=gaArt(model);
  return pic ? ' data-local-car="art/vehicles/'+esc(pic[1])+'"' : '';
}
document.addEventListener('error',e=>{
  const img=e.target;
  if(!(img instanceof HTMLImageElement) || !img.src.startsWith(location.origin+'/gallery/') || img.hasAttribute('data-npcf-img')) return;
  if(img.dataset.localCar){
    const btn=img.closest('[data-act="art-preview"]');
    if(btn) btn.dataset.src=img.dataset.localCar;
    img.removeAttribute('srcset');
    img.src=img.dataset.localCar;
  } else img.style.visibility='hidden';
},true);
function m3dFailNote(){
  return '<p class="note">'+(S.state.online3d?'可用页面顶部的「开启在线 3D」加载预览。':'在线资源已在模块设置中关闭。')+'</p>';
}
function xcModelProgress(bytes){
  if(bytes>64*1024*1024) throw Error('3D 目录过大');
  const button=$('#models'), size=Math.floor(bytes/1048576);
  if(button.disabled && size>0) {
    const label='正在加载 3D · '+size+' MB';
    if(button.textContent!==label) button.textContent=label;
  }
}
async function toggleModels(){
  const button=$('#models'), M=S.models3d;
  if(!S.state.online3d || button.disabled || !M) return;
  button.disabled=true;
  const active=!!M.manifest.web3d;
  try {
    if(active){
      S.wd.body3d=false;
      S.wd.gun3d=false;
      m3dDlg?.close();
      b3dClose();
      w3dClose();
      gn3dClose();
      if (S.ga?.pol?.want || GP.viewer) gpClose();
      if (S.ga?.ge?.want || GE.viewer) geClose();
      M.manifest=M.gallery;
      delete M.remote;
    } else {
      button.textContent='正在加载 3D 目录…';
      const base='https://savegarage.dev/assets3d/';
      const online=await m3dManifest(base);
      if(!online?.web3d || !Object.keys(online.chars).length) throw Error('format');
      M.gallery=M.manifest;
      const {thumbs,hairThumbs,npcFaces,carpics}=M.gallery;
      // Browse all known pieces. Only real models belong in online.items.
      const npcItems={};
      for(const who of ['lucia','jason']){
        npcItems[who]={...M.gallery.npcItems?.[who], ...online.items[who]};
      }
      M.remote={base};
      M.manifest={...online,thumbs,hairThumbs,npcFaces,carpics,npcItems};
    }
  } catch(e) {
    toast('无法加载在线 3D，已保留图片模式。请检查网络或稍后重试。','error');
    return;
  } finally {
    button.disabled=false;
    button.textContent=M.manifest.web3d?'关闭在线 3D':'开启在线 3D';
    button.setAttribute('aria-pressed',String(!!M.manifest.web3d));
  }
  M3X=null;
  ocatClose();
  if(NW3.root) nw3Close();
  S.mainKey='';
  renderMain();
  renderPending();
  toast(active?'已切换到图片模式':'已开启在线 3D。模型按需加载，预览效果仅供参考。','ok');
}
function testedBadge(key){
  const badge=window.SGTested?.badge(key);
  return badge ? '<span class="xc-tested">原作测试记录</span>'+badge : '';
}
document.addEventListener('click',e=>{
  if(!S.state?.slots?.length && e.target.closest('[data-act]')){e.stopImmediatePropagation();return}
  const link=e.target.closest('a[href]');
  if(link && /^https?:/.test(link.protocol) && link.origin!==location.origin){
    e.preventDefault();e.stopImmediatePropagation();
    navigator.clipboard?.writeText(link.href).then(()=>toast('已复制来源链接','ok'),()=>toast(link.href));
  }
},true);

