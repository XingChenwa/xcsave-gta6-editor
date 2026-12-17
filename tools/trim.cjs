/* Extract the reachable declarations and event handlers of the Edit step only.
   Ranges refer to the NotHGM/save-garage commit recorded in tools/upstream.json. */
const fs = require('node:fs');
const acorn = require('../.work/node_modules/acorn');
const scope = require('../.work/node_modules/eslint-scope');
const source = fs.readFileSync('.work/upstream/ui/app.js','utf8').split(/\r?\n/);
// Drop local photo storage, desktop model import and help for unrelated steps.
for (const [a,b] of [[8539,8542],[14005,14006],[14206,14212],[14471,14481],
                     [21508,21508],[21529,21529],[23052,23057],[23393,23394],
                     [29655,29655],[29666,29668],[33242,33242]]) source.fill('',a-1,b);
source[8538]="    const photoBtns = '';";
source[14205]="    const artTip = '';";
source[23392]="    if(at==='brand') return '';";
source[29667]="  ];";
// XC Save embeds without allow-modals. Await a dialog in the same frame.
const salonPrompt = source.some(line=>line.includes('function wdSalonConfirm('));
for (let i=0; i<source.length; i++) {
  if(salonPrompt) {
    source[i]=source[i].replace(/^  function (wdSalonConfirm|onWardrobe)\(/,'  async function $1(')
      .replace('!wdSalonConfirm(', '!await wdSalonConfirm(');
  }
  source[i]=source[i].replace(/^  function (gbAsk|mmEveryAll|mmGxAct|mmWheelEvery|mmLivOffAll|pmAct|onGarage)\(/,'  async function $1(');
  // A multi-ASAV commit can outlast the upstream timeout. Wait for the server's write result.
  if(source[i].includes('await fetch(path, {method:')) {
    source[i]=source[i].replace('signal: AbortSignal.timeout(90000)',"signal: path === '/api/patch-many' ? undefined : AbortSignal.timeout(90000)");
  }
  if([17250,31451].includes(i+1)) source[i]=source[i].replace('e =>','async e =>');
  if(i+1>=6414 && (i+1<25250 || i+1===32551 || i+1===32564)) {
    source[i]=source[i].replace(/\bconfirm\(/g,'await xcAsk(').replace('!gbAsk(s.file)','!await gbAsk(s.file)');
  }
}
const lines = (a,b) => source.slice(a-1,b).join('\n')+'\n';
const opts = {ecmaVersion:2024, ranges:true, locations:true,sourceType:'script'};
const body = acorn.parse(lines(1,33439), opts).body.at(-1).expression.callee.body.body;
const at = node => node.loc.start.line;
const keepEvent = n => (n>=2455 && n<=2677) || (n>=5514 && n<=28581) || (n>=32965 && n<=32999) || (n>=33015 && n<=33394 && n!==33066);
const shim = fs.readFileSync('tools/shell.js','utf8');
const stubs = new Set(acorn.parse(shim,opts).body.flatMap(n=>n.id?[n.id.name]:n.declarations?.map(d=>d.id.name)||[]));
const str = lines(1,33439);
let chunks = [];
for (const n of body) {
  const a=at(n);
  if (n.type==='FunctionDeclaration' || n.type==='VariableDeclaration') {
    if (stubs.has(n.id?.name||n.declarations?.[0].id.name)) continue;
    let txt=str.slice(n.start,n.end);
    if (n.id?.name==='paCard') {
      txt=txt.replace('paAv(id, name)', "npcfFace({name, model: 'cs_'+id}, paAv(id, name))");
    }
    if(a===2684) txt=lines(2684,2686)+
      '    const key = [S.slot,S.tab].join("/");\n'+lines(2709,2717)+
      '    main.innerHTML = viewEdit();\n'+lines(2720,2720)+lines(2730,2730)+lines(2732,2759)+lines(2761,2761);
    if(a===29863) txt=lines(29863,29869)+'      '+source[29869].split("$"+"{group('net'")[0]+'</div>' + String.fromCharCode(96)+';\n  }';
    if(a===1719) txt=lines(1719,1729)+'    copyTo:{}};';
    if(a===1838) txt="const isAuto = s => !!s.sizeLimit;";
    chunks.push(txt);
  } else if ((keepEvent(a) && n.type==='ExpressionStatement') || [7576,7758,7829].includes(a)) {
    let txt=str.slice(n.start,n.end);
    if(a===32968) txt=lines(32968,32970)+lines(32980,32993);
    if(a===33114) txt=lines(33114,33116)+lines(33118,33209);
    if(a===33211) txt=lines(33211,33212)+lines(33214,33214)+lines(33220,33346)+lines(33352,33369);
    chunks.push(txt);
  }
}
chunks.push(lines(31369,31369)+lines(31438,31441)+lines(31444,31457)+lines(31622,31622)+lines(31640,31640)+lines(31489,31509)+lines(31861,32789)+'\n  });');
chunks.push('function changes(s) {\nconst st=S.state,d=draftOf(s.file);\n'+lines(31190,31304)+'return list;\n}');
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
const output=lines(1,2)+'// Modified for XC Save on 2026-12-17. Edit step with public artwork.\n(()=>{\n'+roots.filter(n=>used.has(n)).map(n=>code.slice(n.start,n.end)).join('\n\n')+'\n})();\n';
fs.writeFileSync('module/ui/app.js',output.replaceAll('href="#i-','href="icons.svg#i-')
   .replace("tiles: assets ? assets + 'map/m3d/' : null", "tiles: null")
   .replaceAll('target="_blank"', ''));
console.log(used.size,roots.length,output.length);
console.log([...new Set(scope.analyze(acorn.parse(output,opts),{ecmaVersion:2024,optimistic:true}).globalScope.through.map(r=>r.identifier.name))].join(' '));



