"""Recreate the editor subset from the pinned Save Garage source checkout."""
import ast
import builtins
import json
from pathlib import Path
import shutil
import subprocess
import symtable
import textwrap

ROOT = Path(__file__).resolve().parents[1]
src = ROOT / '.work/upstream'
pin = json.loads((ROOT/'tools/upstream.json').read_bytes())
if subprocess.check_output(['git','rev-parse','HEAD'], cwd=src, text=True).strip() != pin['commit']:
    raise SystemExit('Upstream revision does not match tools/upstream.json. Run tools/sync.py first.')
out = ROOT / 'module'
engine = out / 'engine'
ui = out / 'ui'
for folder in (engine,ui):
    folder.mkdir(exist_ok=True,parents=True)
for f in ('LICENSE','NOTICE','CREDITS.md'):
    shutil.copyfile(src / f, out / f)
lines = (src/'engine/app.py').read_text('utf8').splitlines(True)
def part(a,b):
    return ''.join(lines[a-1:b])

code = part(1,1) + '''# Modified for XC Save, 2026-12-20. Editor functions only.
import json, math, re, threading
from pathlib import Path
from urllib.parse import parse_qs
import money, savedit
DATA = None
def scrub(msg):
    return msg

VERSION = "1.63.1"
UI = Path(__file__).resolve().parents[1] / 'ui'
STATE = {'session': True, 'slots': []}
CACHE = {}
LOCK = threading.RLock()

def slot_by_file(name):
    return next((s for s in STATE['slots'] if s['file'] == name), None)

def slot_bytes(slot):
    return slot['_bytes']

def is_ps5_session():
    return True

def mm_base_words(slot):
    return {}

'''
code = code.replace('VERSION = "1.63.1"', 'VERSION = "' + pin['version'] + '"')
code += part(142,143)+part(1828,1835)+part(3959,4016)
code += part(4138,4143)+part(4191,4216)+part(4229,4454)
code += part(4468,4533).replace('path, written = written_path(slot)\n    st = path.stat()', 'written = False').replace('path.read_bytes()', 'slot_bytes(slot)').replace(', str(path), st.st_size, st.st_mtime_ns','')
code += part(4661,4691)+part(6345,6392)+part(6114,6242)
code += '\n' + part(1132,1132) + '\n'
code += '''
class EditorRoutes:
    def editor_get(self, url):
        path = url.path
'''
code += part(10687,10821)+part(10838,10891)+part(10895,10979)+part(10992,11019)
code += '''        return self._send(404, {'error':'not_found'})

    def editor_post(self, path, body):
'''
code += textwrap.indent(textwrap.dedent(part(11442,11592)), ' '*8)
code += "        return self._send(404, {'error':'not_found'})\n"
(engine/'editor.py').write_text(code,encoding='utf8',newline='\n')
def undefined(t):
    return {s.get_name() for s in t.get_symbols() if s.is_global() and s.is_referenced()}.union(*(undefined(x) for x in t.get_children()))
tree = symtable.symtable(code, 'editor.py', 'exec')
missing = undefined(tree)-set(tree.get_identifiers())-set(dir(builtins))
if missing:
    raise SystemExit(f'Missing editor dependencies: {sorted(missing)}')
todo = {'editor','savetimes'}
done = set()
while todo:
    name = todo.pop()
    done.add(name)
    if name != 'editor':
        shutil.copyfile(src/'engine'/f'{name}.py', engine/f'{name}.py')
    tree = ast.parse((engine/f'{name}.py').read_text('utf8'))
    for node in ast.walk(tree):
        names = [n.name for n in node.names] if isinstance(node,ast.Import) else [node.module] if isinstance(node,ast.ImportFrom) else []
        for n in names:
            if n not in done and (src/'engine'/f'{n}.py').is_file():
                todo.add(n)
shutil.copyfile(src/'engine/bodysliders.json',engine/'bodysliders.json')
print(len(done),sorted(done))
for f in ('fonts','map','wardrobe','vendor','map3d','studio'):
    shutil.copytree(src/'ui'/f,ui/f,dirs_exist_ok=True)
# Keep the local gallery and the optional online catalogue independent.
for rel, old, new in [
    # WebView may deny even reading sessionStorage in a sandboxed frame.
    ('wardrobe/store.js', "(typeof sessionStorage !== 'undefined' ? sessionStorage : null)",
     "(() => { try { return globalThis.sessionStorage; } catch { return null; } })()"),
    ('wardrobe/browse-other.js', 'data-wdx-oc-qclear', 'data-wdx-oc-qx'),
    ('wardrobe/browse-other.js', 'class="wdx-oc-chars"', 'class="wdx-oc-chars" data-wdx-oc-chars'),
    # Use the same catalogue for browsing and for the full-outfit guard.
    ('wardrobe/browse-other.js', 'function manifest() { try { return typeof host.models3d === \'function\' ? (host.models3d() || {}).manifest || null : null; } catch { return null; } }',
     '''function manifest() {
    const m = host.models3d?.()?.manifest;
    return m?.npcItems ? {...m, items: m.npcItems} : m;
  }'''),
    ('wardrobe/browse-other.js', 'name: gn || nm || id', 'name: nm || gn || id'),
    ('wardrobe/browse-other.js', 'const th = e.hasModel ? thumb(e.id, e.who) : null;',
     '''const m = manifest();
    const hair = m?.hairThumbs?.[e.who]?.has(e.id);
    const th = hair || m?.thumbs?.[e.who]?.has(e.id)
      ? {url: '/gallery/thumbs/' + (hair ? 'hair/' : '') + e.who + '/' + e.id + '.webp'} : thumb(e.id, e.who);'''),
    ('wardrobe/browse-other.js', 'href="#i-', 'href="icons.svg#i-'),
    ('map3d/data.js', 'if (!base || (typeof navigator !== \'undefined\' && navigator.onLine === false)) return null;',
     'if (!base) return null;'),
    ('map3d/data.js', 'const [tiles, sat, old] = await Promise.all(',
     "const [tiles, sat, old] = base.endsWith('/gallery/map/') ? [null, await getJson(base + 'sat/meta.json'), null] : await Promise.all("),
    ('wardrobe/viewer.js', 'const a = host.models3d?.()?.assets,', 'const a = host.models3d?.()?.remote,'),
    ('wardrobe/data.js', 'const a = await assets();', 'const a = m3d()?.manifest ? null : await assets();')
]:
    p = ui/rel
    text = p.read_text('utf8')
    if old not in text:
        raise SystemExit(f'Review XC Save adaptation in {rel}: {old}')
    p.write_text(text.replace(old, new), encoding='utf8', newline='\n')
for f in ('body-preview.js','tokens.css','styles.css','mm-studio.css','mm-studio-mymods.css','icons-LICENSE.txt','i18n.js','i18n/zh-CN.json','tested-status.js','garmentsearch.js','favpieces.js','sharecode2-data.js','sharecode2.js','outfitshare.js','quality3d.js','npcfaces.js','viewer3d.js','garage3d.js','guns3d.js','body3d.js','teleport-gamemap.js','teleport-map.js','teleport-places.js'):
    (ui/f).parent.mkdir(exist_ok=True)
    shutil.copyfile(src/'ui'/f,ui/f)
html = (src/'ui/index.html').read_text('utf8')
(ui/'icons.svg').write_text('<svg xmlns="http://www.w3.org/2000/svg">'+html.split('<svg class="sprite"')[1].split('>',1)[1].split('</svg>')[0]+'</svg>',encoding='utf8',newline='\n')


lang = ui/'i18n.js'
strings = lang.read_text('utf8')
strings = strings.replace("let saved = 'en'", "let saved = 'zh-CN'")
strings = strings.replace("saved = localStorage.getItem(KEY) || 'en'", "saved = localStorage.getItem(KEY) || 'zh-CN'")
lang.write_text(strings.replace("document.title = 'Save Garage'", "document.title = 'GTA VI · 剧情存档编辑器'").rstrip()+'\n\n', encoding='utf8', newline='\n')

# Fill untranslated editor strings without overriding future upstream translations.
zh = ui/'i18n/zh-CN.json'
messages = zh.read_text('utf8')
for key, translation in json.loads((ROOT/'tools/editor-zh.json').read_bytes()).items():
    quoted = json.dumps(key, ensure_ascii=False)
    messages = messages.replace(quoted + ': ' + quoted, quoted + ': ' + json.dumps(translation, ensure_ascii=False))
zh.write_text(messages, encoding='utf8', newline='\n')
