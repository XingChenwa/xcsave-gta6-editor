"""Regression tests for moving upstream extraction anchors."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'tools'))
from sync import remap, move_js, move_py


class SyncTests(unittest.TestCase):
    def test_boundary(self):
        line = remap('@@ -3,0 +4,2 @@\n@@ -9,2 +10,0 @@\n', 'app')
        self.assertEqual([line(3),line(4),line(8),line(11)], [3,6,10,11])
        with self.assertRaises(ValueError):
            line(9)

    def test_script_offsets(self):
        line = remap('@@ -8496,0 +8497,2 @@\n', 'app')
        js = 'source[8496];lines(8496,8500);ecmaVersion:2024;AbortSignal.timeout(90000);chunks.push(shim);'
        self.assertEqual(move_js(js,line),'source[8498];lines(8496,8502);ecmaVersion:2024;AbortSignal.timeout(90000);chunks.push(shim);')
        self.assertEqual(move_py('part(1,1)+part(8496,8500)',line),'part(1,1)+part(8496,8502)')

    def test_no_change(self):
        for name, fn in [('trim.cjs',move_js),('extract.py',move_py)]:
            src = (Path(__file__).resolve().parents[1]/'tools'/name).read_text('utf8')
            self.assertEqual(fn(src, remap('',name)), src)


if __name__ == '__main__':
    unittest.main()
