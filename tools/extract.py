"""Recreate the editor subset from the pinned Save Garage source checkout."""
import ast
import base64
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

code = part(1,1) + '''# Modified for XC Save, 2026-12-23. Editor functions only.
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
code += part(190,191)+part(1883,1890)+part(4014,4071)
code += part(4193,4198)+part(4246,4271)+part(4284,4527)
code += part(4541,4606).replace('path, written = written_path(slot)\n    st = path.stat()', 'written = False').replace('path.read_bytes()', 'slot_bytes(slot)').replace(', str(path), st.st_size, st.st_mtime_ns','')
code += part(4734,4764)+part(6435,6482)+part(6191,6332)
code += '\n' + part(1187,1187) + '\n'
code += '''
class EditorRoutes:
    def editor_get(self, url):
        path = url.path
'''
code += part(10802,10936)+part(10953,11006)+part(11010,11094)+part(11107,11134)
code += '''        return self._send(404, {'error':'not_found'})

    def editor_post(self, path, body):
'''
code += textwrap.indent(textwrap.dedent(part(11559,11710)), ' '*8)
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
# XC Save runs Python with -B. Avoid recompiling 115k adjacent string
# literals per process. Store the original compressed payload byte for byte.
for name in ('charlookscachex', 'npcwearcache'):
    p = engine / (name + '.py')
    text = p.read_text('utf8')
    start = text.index('_Z = (')
    end = text.index('\n)', start) + 2
    payload = ast.literal_eval(text[start + len('_Z = '):end])
    p.with_suffix('.zlib').write_bytes(base64.b64decode(payload, validate=True))
    text = text[:start] + text[end:]
    assert text.count('base64.b64decode(_Z)') == 1
    text = text.replace('import base64', '# XC Save: read the bundled compressed catalogue on demand.\nfrom pathlib import Path')
    text = text.replace('base64.b64decode(_Z)', "Path(__file__).with_suffix('.zlib').read_bytes()")
    p.write_text(text, encoding='utf8', newline='\n')

# Only custom item code queries and writes need the extra 40,981 entries.
p = engine / 'charlooks.py'
text = p.read_text('utf8')
assignment = 'CUSTOM_CACHE = {**{k: v.encode() for k, v in CCX.entries().items()}, **ALL_CACHE}'
assert text.count(assignment) == 1
text = text.replace(assignment, '''# XC Save: preserve the upstream read-only mapping interface and precedence.
from collections.abc import Mapping
from functools import cached_property


class _CustomCache(Mapping):
    @cached_property
    def _entries(self):
        return {**{k: v.encode() for k, v in CCX.entries().items()}, **ALL_CACHE}

    def __getitem__(self, key):
        return self._entries[key]

    def __iter__(self):
        return iter(self._entries)

    def __len__(self):
        return len(self._entries)


CUSTOM_CACHE = _CustomCache()''')
p.write_text(text, encoding='utf8', newline='\n')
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
    # Use the same catalogue for browsing and for the full-outfit guard.
    ('wardrobe/browse-other.js', 'function manifest() { try { return typeof host.models3d === \'function\' ? (host.models3d() || {}).manifest || null : null; } catch { return null; } }',
     '''function manifest() {
    const m = host.models3d?.()?.manifest;
    return m?.npcItems ? {...m, items: m.npcItems} : m;
  }'''),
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
redesign = ['redesign/' + name + '.css' for name in 'money guns garage completion npcswap body world stats teleport misc wardrobe system'.split()]
for f in (*redesign,'fursuit.js','fursuit-data.js','fursuit.css','body-preview.js','tokens.css','styles.css','mm-studio.css','mm-studio-mymods.css','icons-LICENSE.txt','i18n.js','i18n/zh-CN.json','tested-status.js','garmentsearch.js','favpieces.js','sharecode2-data.js','sharecode2.js','outfitshare.js','quality3d.js','npcfaces.js','viewer3d.js','garage3d.js','guns3d.js','body3d.js','teleport-gamemap.js','teleport-map.js','teleport-places.js'):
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
messages = json.loads(zh.read_bytes())
for key, translation in json.loads((ROOT/'tools/editor-zh.json').read_bytes()).items():
    if messages.get(key, key) == key:
        messages[key] = translation
zh.write_text(json.dumps(messages, ensure_ascii=False, indent=0), encoding='utf8', newline='\n')
