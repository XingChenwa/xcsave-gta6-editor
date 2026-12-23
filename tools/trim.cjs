/* Extract the reachable declarations and event handlers of the Edit step only.
   Ranges refer to the NotHGM/save-garage commit recorded in tools/upstream.json. */
const fs = require('node:fs');
const acorn = require('../.work/node_modules/acorn');
const scope = require('../.work/node_modules/eslint-scope');
const source = fs.readFileSync('.work/upstream/ui/app.js','utf8').split(/\r?\n/);
// Drop local photo storage, desktop model import and help for unrelated steps.
for (const [a,b] of [[8842,8845],[14801,14802],[15002,15008],[15267,15277],
                     [22386,22386],[22407,22407],[23933,23938],[24274,24275],
                     [30664,30664],[30675,30677],[34429,34429]]) source.fill('',a-1,b);
source[8841]="    const photoBtns = '';";
source[15001]="    const artTip = '';";
source[24273]="    if(at==='brand') return '';";
source[30676]="  ];";
// XC Save embeds without allow-modals. Await a dialog in the same frame.
const salonPrompt = source.some(line=>line.includes('function wdSalonConfirm('));
for (let i=0; i<source.length; i++) {
  if (source[i].includes('const preview = `<div class="bs-3d"')) {
    source[i]=source[i].replace('const preview = ', "const preview = !S.models3d?.manifest?.web3d ? '' : ");
  }
  if(salonPrompt) {
    source[i]=source[i].replace(/^  function (wdSalonConfirm|onWardrobe)\(/,'  async function $1(')
      .replace('!wdSalonConfirm(', '!await wdSalonConfirm(');
  }
  source[i]=source[i].replace(/^  function (gbAsk|mmEveryAll|mmGxAct|mmWheelEvery|mmLivOffAll|pmAct|onGarage)\(/,'  async function $1(');
  // A multi-ASAV commit can outlast the upstream timeout. Wait for the server's write result.
  if(source[i].includes('await fetch(path, {method:')) {
    source[i]=source[i].replace('signal: AbortSignal.timeout(90000)',"signal: path === '/api/patch-many' ? undefined : AbortSignal.timeout(90000)");
  }
  if([18080,32594].includes(i+1)) source[i]=source[i].replace('e =>','async e =>');
  if(i+1>=6549 && (i+1<26198 || i+1===33733 || i+1===33746)) {
    source[i]=source[i].replace(/\bconfirm\(/g,'await xcAsk(').replace('!gbAsk(s.file)','!await gbAsk(s.file)');
  }
}
const lines = (a,b) => source.slice(a-1,b).join('\n')+'\n';
const opts = {ecmaVersion:2024, ranges:true, locations:true,sourceType:'script'};
const body = acorn.parse(lines(1,34638), opts).body.at(-1).expression.callee.body.body;
const at = node => node.loc.start.line;
const keepEvent = n => (n>=2522 && n<=2744) || (n>=5647 && n<=29550) || (n>=34151 && n<=34185) || (n>=34202 && n<=34593 && n!==34253);
const shim = fs.readFileSync('tools/shell.js','utf8');
const stubs = new Set(acorn.parse(shim,opts).body.flatMap(n=>n.id?[n.id.name]:n.declarations?.map(d=>d.id.name)||[]));
const str = lines(1,34638);
let chunks = [];
for (const n of body) {
  const a=at(n);
  if (n.type==='FunctionDeclaration' || n.type==='VariableDeclaration') {
    if (stubs.has(n.id?.name||n.declarations?.[0].id.name)) continue;
    let txt=str.slice(n.start,n.end);
    if (['api','getOnce','progressExport'].includes(n.id?.name)) {
      txt=txt.replace('fetch(', 'xcApiFetch(');
    }
    if (n.id?.name==='oeAddHash') {
      // The same full-outfit warning applies before online 3D is enabled.
      txt=txt.replace('const m3it = w3dItem(who, id)', 'const m3it = S.models3d?.manifest?.npcItems?.[who]?.[id] || w3dItem(who, id)');
    }
    if (n.id?.name==='m3dGetJson') {
      txt=txt.replace("const dec = new TextDecoder(), parts = [];", "const dec = new TextDecoder(), parts = []; let received=0;")
        .replace('parts.push(dec.decode(value,', 'received+=value.byteLength; xcModelProgress(received); parts.push(dec.decode(value,');
    }
    if (n.id?.name==='m3dManifest') {
      // Keep portraits, thumbnails, and map requests on the existing local gallery.
      txt=txt.replace("await m3dFetchJson(new URL('manifest.json', base).href)", "await m3dGetJson(new URL('manifest.json', base).href, {stall:15e3, cap:90e3})")
        .replace(/^[ \t]*const side = async [^\n]+\n/m,'')
        .replace(/out\.thumbs = [\s\S]*?out\.web3d = true;/, 'out.web3d = true;');
      if(txt.includes('await side(') || !txt.includes('out.web3d = true;')) throw Error('Review 3D manifest extraction');
    }
    if (n.id?.name==='paCard') {
      txt=txt.replace('paAv(id, name)', "npcfFace({name, model: 'cs_'+id}, paAv(id, name))");
    }
    if(a===2751) txt=lines(2751,2753)+
      '    const key = [S.slot,S.tab].join("/");\n'+lines(2776,2784)+
      '    main.innerHTML = viewEdit();\n'+lines(2787,2787)+lines(2797,2797)+lines(2799,2828)+lines(2830,2830);
    if(a===30872) txt=lines(30872,30878)+'      '+source[30878].split("$"+"{group('net'")[0]+'</div>' + String.fromCharCode(96)+';\n  }';
    if(a===1774) txt=lines(1774,1784)+'    copyTo:{}};';
    if(a===1893) txt="const isAuto = s => !!s.sizeLimit;";
    chunks.push(txt);
  } else if ((keepEvent(a) && n.type==='ExpressionStatement') || [7804,7986,8057].includes(a)) {
    let txt=str.slice(n.start,n.end);
    if(a===34154) txt=lines(34154,34156)+lines(34166,34179);
    if(a===34301) txt=lines(34301,34303)+lines(34305,34396);
    if(a===34398) txt=lines(34398,34399)+lines(34401,34401)+lines(34407,34544)+lines(34550,34568);
    chunks.push(txt);
  }
}
// Keep the native-action guard: the wardrobe toggles its own Advanced details.
chunks.push(lines(32512,32512)+lines(32581,32584)+lines(32587,32600)+lines(32758,32759)+lines(32765,32765)+lines(32775,32775)+lines(32777,32783)+lines(32632,32652)+lines(33022,33975)+'\n  });');
chunks.push('function changes(s) {\nconst st=S.state,d=draftOf(s.file);\n'+lines(32330,32447)+'return list;\n}');
chunks.push(shim);
const code='(()=>{\n'+chunks.join('\n\n').replace('gaCarImg(key, cls)', 'gaCarImg(key, cls, carFallback(m))')+'\n})();';
fs.writeFileSync('.work/combined.js',code);
const tree=acorn.parse(code,opts);
const roots = tree.body[0].expression.callee.body.body;
const manager=scope.analyze(tree,{ecmaVersion:2024,sourceType:'script',optimistic:true});
const outer=manager.scopes[1];
let used = new Set(roots.filter(n=>!['FunctionDeclaration','VariableDeclaration'].includes(n.type)));
const parent = new Map();
for (const v of outer.variables) {
  if(!v.defs.length) continue;
  const definition = v.defs[0].parent||v.defs[0].node;
  for(const ref of v.references) {
    const i = ref.identifier.start;
    const r = roots.find(n=>n.start<=i && i<n.end);
    if (!parent.has(r)) parent.set(r,new Set());
    parent.get(r).add(definition);
  }
}
for (const n of used) for (const dep of parent.get(n)||[]) used.add(dep);
const output=lines(1,2)+'// Modified for XC Save on 2026-12-23. Edit step with public artwork.\n(()=>{\n'+roots.filter(n=>used.has(n)).map(n=>code.slice(n.start,n.end)).join('\n\n')+'\n})();\n';
if (!output.includes("path === '/api/patch-many' ? undefined")) throw Error('Multi-slot save timeout guard missing');
fs.writeFileSync('module/ui/app.js',output.replaceAll('href="#i-','href="icons.svg#i-')
   .replace("tiles: assets ? assets + 'map/m3d/' : null", "tiles: null")
   .replaceAll("new URL(S.models3d?.assets?.base || '').host", "new URL(S.models3d?.remote?.base || '').host")
   .replace('assets: S.models3d.assets, baked:', 'assets: S.models3d.remote, baked:')
   .replaceAll('target="_blank"', ''));
console.log(used.size,roots.length,output.length);
console.log([...new Set(scope.analyze(acorn.parse(output,opts),{ecmaVersion:2024,optimistic:true}).globalScope.through.map(r=>r.identifier.name))].join(' '));



