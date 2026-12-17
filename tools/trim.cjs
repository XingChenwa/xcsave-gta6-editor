/* Extract the reachable declarations and event handlers of the Edit step only.
   Ranges refer to the NotHGM/save-garage commit recorded in tools/upstream.json. */
const fs = require('node:fs');
const acorn = require('../.work/node_modules/acorn');
const scope = require('../.work/node_modules/eslint-scope');
const source = fs.readFileSync('.work/upstream/ui/app.js','utf8').split(/\r?\n/);
// Drop local photo storage, desktop model import and help for unrelated steps.
for (const [a,b] of [[8497,8500],[13691,13692],[13892,13898],[14157,14167],
                     [21158,21158],[21179,21179],[22702,22707],[23043,23044],
                     [29301,29301],[29312,29314],[32870,32870]]) source.fill('',a-1,b);
source[8496]="    const photoBtns = '';";
source[13891]="    const artTip = '';";
source[23042]="    if(at==='brand') return '';";
source[29313]="  ];";
// XC Save embeds without allow-modals. Await a dialog in the same frame.
const salonPrompt = source.some(line=>line.includes('function wdSalonConfirm('));
for (let i=0; i<source.length; i++) {
  if(salonPrompt) {
    source[i]=source[i].replace(/^  function (wdSalonConfirm|onWardrobe)\(/,'  async function $1(')
      .replace('!wdSalonConfirm(', '!await wdSalonConfirm(');
  }
  source[i]=source[i].replace(/^  function (gbAsk|mmEveryAll|mmGxAct|mmWheelEvery|mmLivOffAll|pmAct|onGarage)\(/,'  async function $1(');
  if([16923,31087].includes(i+1)) source[i]=source[i].replace('e =>','async e =>');
  if(i+1>=6400 && (i+1<24900 || i+1===32179 || i+1===32192)) {
    source[i]=source[i].replace(/\bconfirm\(/g,'await xcAsk(').replace('!gbAsk(s.file)','!await gbAsk(s.file)');
  }
}
const lines = (a,b) => source.slice(a-1,b).join('\n')+'\n';
const opts = {ecmaVersion:2024, ranges:true, locations:true,sourceType:'script'};
const body = acorn.parse(lines(1,33066), opts).body.at(-1).expression.callee.body.body;
const at = node => node.loc.start.line;
const keepEvent = n => (n>=2450 && n<=2672) || (n>=5500 && n<=28229) || (n>=32593 && n<=32627) || (n>=32643 && n<=33021 && n!==32694);
const shim = fs.readFileSync('tools/shell.js','utf8');
const stubs = new Set(acorn.parse(shim,opts).body.flatMap(n=>n.id?[n.id.name]:n.declarations?.map(d=>d.id.name)||[]));
const str = lines(1,33066);
let chunks = [];
for (const n of body) {
  const a=at(n);
  if (n.type==='FunctionDeclaration' || n.type==='VariableDeclaration') {
    if (stubs.has(n.id?.name||n.declarations?.[0].id.name)) continue;
    let txt=str.slice(n.start,n.end);
    if (n.id?.name==='paCard') {
      txt=txt.replace('paAv(id, name)', "npcfFace({name, model: 'cs_'+id}, paAv(id, name))");
    }
    if(a===2679) txt=lines(2679,2681)+
      '    const key = [S.slot,S.tab].join("/");\n'+lines(2704,2712)+
      '    main.innerHTML = viewEdit();\n'+lines(2715,2715)+lines(2725,2725)+lines(2727,2754)+lines(2756,2756);
    if(a===29509) txt=lines(29509,29515)+'      '+source[29515].split("$"+"{group('net'")[0]+'</div>' + String.fromCharCode(96)+';\n  }';
    if(a===1714) txt=lines(1714,1724)+'    copyTo:{}};';
    if(a===1833) txt="const isAuto = s => !!s.sizeLimit;";
    chunks.push(txt);
  } else if ((keepEvent(a) && n.type==='ExpressionStatement') || [7538,7720,7791].includes(a)) {
    let txt=str.slice(n.start,n.end);
    if(a===32596) txt=lines(32596,32598)+lines(32608,32621);
    if(a===32742) txt=lines(32742,32744)+lines(32746,32837);
    if(a===32839) txt=lines(32839,32840)+lines(32842,32842)+lines(32848,32973)+lines(32979,32996);
    chunks.push(txt);
  }
}
chunks.push(lines(31005,31005)+lines(31074,31077)+lines(31080,31093)+lines(31258,31258)+lines(31276,31276)+lines(31125,31145)+lines(31497,32417)+'\n  });');
chunks.push('function changes(s) {\nconst st=S.state,d=draftOf(s.file);\n'+lines(30828,30940)+'return list;\n}');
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



