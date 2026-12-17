"""Only public Save Garage WebP paths from the bundled catalogues may leave the machine."""
from hashlib import sha256
from http.client import HTTPSConnection, HTTPException
import json
import os
from queue import LifoQueue
import re
import ssl
from tempfile import NamedTemporaryFile
from time import monotonic

LIMIT = 4 * 1024 * 1024


def catalogue(root):
    def read(path):
        return json.loads((root/path/'manifest.json').read_bytes())

    for path in ('thumbs', 'thumbs/hair'):
        index = read(path)
        for who, ids in index['items'].items():
            for key in ids:
                yield f'{path}/{who}/{key}.webp'
        for key in index.get('npc', []):
            yield f'{path}/npc/{key}.webp'
    cars = read('carpics')
    keys = {value for group in ('models', 'standouts', 'police') for value in cars[group].values()}
    keys.update(f'{key}/{i}' for key, variants in cars['configs'].items() for i in variants)
    for key in keys:
        for size in cars['sizes']:
            yield f"carpics/{cars['set']}/{key}-{size}.webp"
    missions = read('missions')
    for item in missions['chapters'].values():
        yield item['file']
        yield item['sm']
    for item in missions['missions'].values():
        yield item['file']


def online_images(config):
    if not config or not config.strip():
        return True
    try:
        settings = json.loads(config)
    except (ValueError, RecursionError):
        return False
    return isinstance(settings, dict) and settings.get('onlineImages', True) is True


class Gallery:
    def __init__(self, root, cache, online=True):
        self.online = online
        self.paths = frozenset(catalogue(root))
        self.cache = cache
        self.retry = {}
        self.offline_until = 0
        self.pool = LifoQueue(4)
        for _ in range(4):
            self.pool.put(None)
        self.context = ssl.create_default_context()

    def close(self):
        for _ in range(self.pool.maxsize):
            conn = self.pool.get()
            if conn is not None:
                conn.close()

    def allows(self, path):
        if path in self.paths:
            return True
        match = re.fullmatch(r'map/sat/([0-7])/(0|[1-9][0-9]{0,2})/(0|[1-9][0-9]{0,2})\.webp', path)
        if not match:
            return False
        z, x, y = map(int, match.groups())
        return max(x, y) < 2**z

    def get(self, path):
        if not self.allows(path):
            return None
        target = self.cache/(sha256(path.encode()).hexdigest()+'.webp')
        try:
            return target.read_bytes()
        except OSError:
            pass
        if not self.online or self.retry.get(path, 0) > monotonic():
            return None
        conn = self.pool.get()
        try:
            if monotonic() < self.offline_until:
                return None
            for attempt in range(2):
                reused = conn is not None
                conn = conn or HTTPSConnection('savegarage.dev', timeout=5, context=self.context)
                try:
                    conn.request('GET', '/assets3d/'+path, headers={'Accept':'image/webp'})
                    response = conn.getresponse()
                    data = response.read(LIMIT+1)
                    break
                except (OSError, HTTPException):
                    conn.close()
                    conn = None
                    if not reused or attempt:
                        self.offline_until = monotonic()+15
                        return None
            if len(data) > LIMIT:
                conn.close()
                conn = None
            if (response.status != 200 or len(data) > LIMIT or data[:4] != b'RIFF'
                    or data[8:12] != b'WEBP' or int.from_bytes(data[4:8], 'little')+8 != len(data)):
                self.retry[path] = monotonic() + (3600 if response.status == 404 else 60)
                return None
        finally:
            self.pool.put(conn)
        temp = None
        try:
            self.cache.mkdir(parents=True, exist_ok=True)
            with NamedTemporaryFile(dir=self.cache, delete=False, suffix='.part') as temp:
                temp.write(data)
            os.replace(temp.name, target)
        except OSError:
            # A full or read-only cache must not prevent display.
            if temp:
                try:
                    os.unlink(temp.name)
                except OSError:
                    pass
        return data
