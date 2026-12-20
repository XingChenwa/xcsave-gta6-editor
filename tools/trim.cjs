/* Extract the reachable declarations and event handlers of the Edit step only.
   Ranges refer to the NotHGM/save-garage commit recorded in tools/upstream.json. */
const fs = require('node:fs');
const acorn = require('../.work/node_modules/acorn');
const scope = require('../.work/node_modules/eslint-scope');
const source = fs.readFileSync('.work/upstream/ui/app.js','utf8').split(/\r?\n/);
// Drop local photo storage, desktop model import and help for unrelated steps.
for (const [a,b] of [[8657,8660],[14439,14440],[14640,14646],[14905,14915],
                     [21972,21972],[21993,21993],[23516,23521],[23857,23858],
                     [30194,30194],[30205,30207],[33934,33934]]) source.fill('',a-1,b);
source[8656]="    const photoBtns = '';";
source[14639]="    const artTip = '';";
source[23856]="    if(at==='brand') return '';";
source[30206]="  ];";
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
  if([17703,32115].includes(i+1)) source[i]=source[i].replace('e =>','async e =>');
  if(i+1>=6447 && (i+1<25776 || i+1===33242 || i+1===33255)) {
    source[i]=source[i].replace(/\bconfirm\(/g,'await xcAsk(').replace('!gbAsk(s.file)','!await gbAsk(s.file)');
  }
}
const lines = (a,b) => source.slice(a-1,b).join('\n')+'\n';
const opts = {ecmaVersion:2024, ranges:true, locations:true,sourceType:'script'};
const body = acorn.parse(lines(1,34131), opts).body.at(-1).expression.callee.body.body;
const at = node => node.loc.start.line;
const keepEvent = n => (n>=2485 && n<=2707) || (n>=5547 && n<=29119) || (n>=33656 && n<=33690) || (n>=33707 && n<=34086 && n!==33758);
const shim = fs.readFileSync('tools/shell.js','utf8');
const stubs = new Set(acorn.parse(shim,opts).body.flatMap(n=>n.id?[n.id.name]:n.declarations?.map(d=>d.id.name)||[]));
const str = lines(1,34131);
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
    if(a===2714) txt=lines(2714,2716)+
      '    const key = [S.slot,S.tab].join("/");\n'+lines(2739,2747)+
      '    main.innerHTML = viewEdit();\n'+lines(2750,2750)+lines(2760,2760)+lines(2762,2790)+lines(2792,2792);
    if(a===30402) txt=lines(30402,30408)+'      '+source[30408].split("$"+"{group('net'")[0]+'</div>' + String.fromCharCode(96)+';\n  }';
    if(a===1749) txt=lines(1749,1759)+'    copyTo:{}};';
    if(a===1868) txt="const isAuto = s => !!s.sizeLimit;";
    chunks.push(txt);
  } else if ((keepEvent(a) && n.type==='ExpressionStatement') || [7661,7843,7914].includes(a)) {
    let txt=str.slice(n.start,n.end);
    if(a===33659) txt=lines(33659,33661)+lines(33671,33684);
    if(a===33806) txt=lines(33806,33808)+lines(33810,33901);
    if(a===33903) txt=lines(33903,33904)+lines(33906,33906)+lines(33912,34038)+lines(34044,34061);
    chunks.push(txt);
  }
}
chunks.push(lines(32033,32033)+lines(32102,32105)+lines(32108,32121)+lines(32286,32286)+lines(32296,32296)+lines(32298,32304)+lines(32153,32173)+lines(32543,33480)+'\n  });');
chunks.push('function changes(s) {\nconst st=S.state,d=draftOf(s.file);\n'+lines(31854,31968)+'return list;\n}');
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
const output=lines(1,2)+'// Modified for XC Save on 2026-12-20. Edit step with public artwork.\n(()=>{\n'+roots.filter(n=>used.has(n)).map(n=>code.slice(n.start,n.end)).join('\n\n')+'\n})();\n';
if (!output.includes("path === '/api/patch-many' ? undefined")) throw Error('Multi-slot save timeout guard missing');
fs.writeFileSync('module/ui/app.js',output.replaceAll('href="#i-','href="icons.svg#i-')
   .replace("tiles: assets ? assets + 'map/m3d/' : null", "tiles: null")
   .replaceAll("new URL(S.models3d?.assets?.base || '').host", "new URL(S.models3d?.remote?.base || '').host")
   .replace('assets: S.models3d.assets, baked:', 'assets: S.models3d.remote, baked:')
   .replaceAll('target="_blank"', ''));
console.log(used.size,roots.length,output.length);
console.log([...new Set(scope.analyze(acorn.parse(output,opts),{ecmaVersion:2024,optimistic:true}).globalScope.through.map(r=>r.identifier.name))].join(' '));



