"""Check image routing with a temporary cache and optional live samples."""
from pathlib import Path
import os
import re
import sys
import tempfile
import unittest
from unittest.mock import patch

module = Path(os.environ.get("XC_MODULE",Path(__file__).resolve().parents[1]/"module"))
sys.path.insert(0, str(module))
from gallery import Gallery, online_images


class TestGallery(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.g = Gallery(module/'ui/gallery', Path(tmp.name))
        self.addCleanup(self.g.close)

    def test_catalogue(self):
        self.assertTrue(all(re.fullmatch(r'[a-zA-Z0-9/_-]+\.webp', key) for key in self.g.paths))
        self.assertTrue(self.g.allows('map/sat/7/127/127.webp'))
        for key in ['map/sat/8/0/0.webp','map/sat/3/8/2.webp','../foo.webp','thumbs/npc/bad.webp',
                    'https://example.org/a.webp','carpics/v1/test.glb','map/sat/0/0/0.webp?x']:
            self.assertFalse(self.g.allows(key))

    def test_offline_setting(self):
        for value in [None, '', '{}', '{"onlineImages":true}']:
            self.assertTrue(online_images(value))
        for value in ['{"onlineImages":false}', '{"onlineImages":"false"}', 'bad json', '[]']:
            self.assertFalse(online_images(value))
        self.g.online = False
        with patch('gallery.HTTPSConnection') as connect:
            self.assertIsNone(self.g.get(next(iter(self.g.paths))))
            connect.assert_not_called()

    def test_cache(self):
        key = next(iter(self.g.paths))
        data = next((module/'ui/thumbs/npc').glob('*.webp')).read_bytes()
        with patch('gallery.HTTPSConnection') as connect:
            response = connect.return_value.getresponse.return_value
            response.status = 200
            response.read.side_effect = [b'bad data', data]
            self.assertIsNone(self.g.get(key))
            self.g.retry.clear()
            self.assertEqual(self.g.get(key), data)
            self.g.online = False
            self.assertEqual(self.g.get(key), data)
            self.assertEqual(response.read.call_count, 2)

    @unittest.skipUnless(os.getenv('TEST_GALLERY'), 'live public image samples')
    def test_live(self):
        for prefix in ['thumbs/lucia/', 'thumbs/jason/', 'thumbs/npc/', 'thumbs/hair/lucia/',
                       'thumbs/hair/jason/', 'carpics/', 'missions/chapter-', 'missions/m/', 'map/']:
            key = 'map/sat/0/0/0.webp' if prefix=='map/' else min(x for x in self.g.paths if x.startswith(prefix))
            with self.subTest(path=key):
                data = self.g.get(key)
                print(key,len(data or b''))
                self.assertTrue(data)
                self.assertEqual(data, self.g.get(key))


if __name__ == '__main__':
    unittest.main()
