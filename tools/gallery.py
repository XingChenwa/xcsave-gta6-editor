"""Bundle Save Garage's editor art and pin its public image indexes."""
import json
from pathlib import Path
import shutil
from urllib.request import urlopen

root = Path(__file__).resolve().parents[1]
ui = root/'module/ui'
shutil.copytree(root/'.work/upstream/ui/art', ui/'art', dirs_exist_ok=True,
                ignore=shutil.ignore_patterns('icon.svg', 'wordmark.svg'))
for name, path in {
    'thumbs':'thumbs/manifest.json',
    'thumbs-hair':'thumbs/hair/manifest.json',
    'carpics':'carpics/manifest.json',
    'missions':'missions/manifest.json',
    'map':'map/sat/meta.json',
}.items():
    cached = root/'.work/latest'/f'{name}.json'
    target = ui/'gallery'/path
    target.parent.mkdir(parents=True, exist_ok=True)
    if cached.exists():
        data = cached.read_bytes()
    else:
        try:
            with urlopen('https://savegarage.dev/assets3d/'+path, timeout=15) as response:
                data = response.read()
        except OSError:
            print('Using bundled image index:', path)
            data = target.read_bytes()
    print(name, json.loads(data)['format'])
    target.write_bytes(data)

# The embedded editor has no online model manifest. Build only the display index
# for Other Clothing Items. Keep the upstream wear-state checks at write time.
source = json.loads((root/'.work/upstream/engine/npcclothes.json').read_bytes())
items = {'lucia': {}, 'jason': {}}
parts = {'tops':'top', 'bottoms':'bottom', 'acc':'accessory'}
for row in source['entries']:
    for body, who in [('female', 'lucia'), ('male', 'jason')]:
        if row['body'] not in (body, 'both'):
            continue
        key = row['hash']
        items[who].setdefault(key, {'slot': parts.get(row['slot'], row['slot']), 'n': row['name'] or key})
(ui/'gallery/npc-items.json').write_text(json.dumps(items, sort_keys=True, indent=1)+'\n', 'utf8', newline='\n')
