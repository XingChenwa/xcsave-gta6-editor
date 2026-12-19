function viewFor() {return 'edit'}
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
  while((await api('/api/loading')).loading){
    main.textContent='正在逐槽校验并读取存档，ASAV 解码可能需要一些时间…';
    await new Promise(resolve=>setTimeout(resolve,600));
  }
  S.state=await api('/api/state');
  if(S.state.localOnly){
    $('#local-only').hidden=false;
    $('#save-target').textContent='将按原格式保存到本地副本。不会修改原始备份或自动传回主机。';
  }
  const scope={slot:'单槽解密',game:'单游戏解密',all:'全部解密'}[S.state.decryptScope];
  if(scope){
    $('#scope').textContent=scope+' · 可编辑 '+S.state.slots.length+' 个存档槽';
    $('#scope').hidden=false;
  }
  $('#issues').textContent=S.state.issues.join('\n');
  if(!S.state.slots.length) {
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
  $('#slots').disabled=false;
  $('#slots').onchange=e=>{S.slot=e.target.value;S.reviewOpen=false;S.mainKey='';renderMain();renderPending()};
  renderMain();
  renderPending();
  if(params.get('saved')) {
    toast(S.state.localOnly?'已保存到本地副本并通过回读校验。':'已写入工作区并回读校验。可在 XC Save 预览变更。','ok');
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
init().catch(e=>{main.textContent='编辑器启动失败 · '+e.message; console.error(e)});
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
  ].map(file=>fetch(base+file).then(r=>r.json()).catch(()=>null)));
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
function m3dFailNote(){return '<p class="note">此模块不加载在线 3D 模型。</p>'}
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

