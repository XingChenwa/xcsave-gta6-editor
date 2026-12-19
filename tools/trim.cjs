/* Extract the reachable declarations and event handlers of the Edit step only.
   Ranges refer to the NotHGM/save-garage commit recorded in tools/upstream.json. */
const fs = require('node:fs');
const acorn = require('../.work/node_modules/acorn');
const scope = require('../.work/node_modules/eslint-scope');
const source = fs.readFileSync('.work/upstream/ui/app.js','utf8').split(/\r?\n/);
// Drop local photo storage, desktop model import and help for unrelated steps.
for (const [a,b] of [[8557,8560],[14309,14310],[14510,14516],[14775,14785],
                     [21842,21842],[21863,21863],[23386,23391],[23727,23728],
                     [30063,30063],[30074,30076],[33659,33659]]) source.fill('',a-1,b);
source[8556]="    const photoBtns = '';";
source[14509]="    const artTip = '';";
source[23726]="    if(at==='brand') return '';";
source[30075]="  ];";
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
  if([17573,31859].includes(i+1)) source[i]=source[i].replace('e =>','async e =>');
  if(i+1>=6418 && (i+1<25646 || i+1===32968 || i+1===32981)) {
    source[i]=source[i].replace(/\bconfirm\(/g,'await xcAsk(').replace('!gbAsk(s.file)','!await gbAsk(s.file)');
  }
}
const lines = (a,b) => source.slice(a-1,b).join('\n')+'\n';
const opts = {ecmaVersion:2024, ranges:true, locations:true,sourceType:'script'};
const body = acorn.parse(lines(1,33856), opts).body.at(-1).expression.callee.body.body;
const at = node => node.loc.start.line;
const keepEvent = n => (n>=2459 && n<=2681) || (n>=5518 && n<=28989) || (n>=33382 && n<=33416) || (n>=33432 && n<=33811 && n!==33483);
const shim = fs.readFileSync('tools/shell.js','utf8');
const stubs = new Set(acorn.parse(shim,opts).body.flatMap(n=>n.id?[n.id.name]:n.declarations?.map(d=>d.id.name)||[]));
const str = lines(1,33856);
let chunks = [];
for (const n of body) {
  const a=at(n);
  if (n.type==='FunctionDeclaration' || n.type==='VariableDeclaration') {
    if (stubs.has(n.id?.name||n.declarations?.[0].id.name)) continue;
    let txt=str.slice(n.start,n.end);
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
    if(a===2688) txt=lines(2688,2690)+
      '    const key = [S.slot,S.tab].join("/");\n'+lines(2713,2721)+
      '    main.innerHTML = viewEdit();\n'+lines(2724,2724)+lines(2734,2734)+lines(2736,2763)+lines(2765,2765);
    if(a===30271) txt=lines(30271,30277)+'      '+source[30277].split("$"+"{group('net'")[0]+'</div>' + String.fromCharCode(96)+';\n  }';
    if(a===1723) txt=lines(1723,1733)+'    copyTo:{}};';
    if(a===1842) txt="const isAuto = s => !!s.sizeLimit;";
    chunks.push(txt);
  } else if ((keepEvent(a) && n.type==='ExpressionStatement') || [7573,7755,7826].includes(a)) {
    let txt=str.slice(n.start,n.end);
    if(a===33385) txt=lines(33385,33387)+lines(33397,33410);
    if(a===33531) txt=lines(33531,33533)+lines(33535,33626);
    if(a===33628) txt=lines(33628,33629)+lines(33631,33631)+lines(33637,33763)+lines(33769,33786);
    chunks.push(txt);
  }
}
chunks.push(lines(31777,31777)+lines(31846,31849)+lines(31852,31865)+lines(32030,32030)+lines(32040,32040)+lines(32042,32048)+lines(31897,31917)+lines(32269,33206)+'\n  });');
chunks.push('function changes(s) {\nconst st=S.state,d=draftOf(s.file);\n'+lines(31598,31712)+'return list;\n}');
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
const output=lines(1,2)+'// Modified for XC Save on 2026-12-19. Edit step with public artwork.\n(()=>{\n'+roots.filter(n=>used.has(n)).map(n=>code.slice(n.start,n.end)).join('\n\n')+'\n})();\n';
if (!output.includes("path === '/api/patch-many' ? undefined")) throw Error('Multi-slot save timeout guard missing');
fs.writeFileSync('module/ui/app.js',output.replaceAll('href="#i-','href="icons.svg#i-')
   .replace("tiles: assets ? assets + 'map/m3d/' : null", "tiles: null")
   .replaceAll("new URL(S.models3d?.assets?.base || '').host", "new URL(S.models3d?.remote?.base || '').host")
   .replace('assets: S.models3d.assets, baked:', 'assets: S.models3d.remote, baked:')
   .replaceAll('target="_blank"', ''));
console.log(used.size,roots.length,output.length);
console.log([...new Set(scope.analyze(acorn.parse(output,opts),{ecmaVersion:2024,optimistic:true}).globalScope.through.map(r=>r.identifier.name))].join(' '));



