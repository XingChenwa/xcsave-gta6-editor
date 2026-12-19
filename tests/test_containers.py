"""Offline regression cases for the two PS5 service representations. No player data."""
from pathlib import Path
import os
import json
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

base = Path(os.environ.get('XC_MODULE', Path(__file__).resolve().parents[1] / 'module'))
sys.path[:0] = [str(base), str(base / 'engine')]
from workspace import Workspace, Conflict, InvalidSave, read_story
import fixture
import asav
import workspace


def sample():
    return fixture.save((2400, 500))


def container(plain, name):
    # tiny.asav is the synthetic fixture from xcsaveps5rust/test/fixtures.
    template = Path(__file__).with_name('tiny.asav').read_bytes()
    framed = asav.encode(plain, template, new_slot=name)
    return framed.ljust(2 * 1024 * 1024 if name == b'SARC0015' else 8192, b'\0')


class ContainerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        fixture.setup(self.root)
        self.manual = next(self.root.rglob('SARC0000'))
        self.auto = next(self.root.rglob('memory.dat'))
        self.plain = sample()
        self.manual.write_bytes(container(self.plain,b'SARC0000'))
        self.auto.write_bytes(container(self.plain,b'SARC0015'))
        self.w = Workspace(self.root,'smoke')
        self.assertEqual(len(self.w.slots), 3, self.w.issues)
        self.assertEqual(self.w.slots[0]['_bytes'], self.plain)
        self.assertEqual(self.w.slots[1]['_bytes'], self.plain)

    def body(self):
        return dict(selectionId=self.w.version, items=[
            dict(slot=s['file'], money=[fixture.change(s['_bytes'],0,'cash',2900+i)])
            for i,s in enumerate(self.w.slots[:2])])

    def files(self):
        return {p:p.read_bytes() for p in self.root.rglob('*') if p.is_file()}

    def test_fast_open_reports_progress_and_defers_full_checks(self):
        events = []
        with patch('workspace.storycheck.Save', side_effect=AssertionError('unexpected full scan')):
            w = Workspace(self.root, 'smoke', lambda *row: events.append(row))
        self.assertEqual(len(w.slots), 3, w.issues)
        self.assertEqual(events, [(1,3),(2,3),(3,3)])
        before = self.files()
        with patch('workspace.storycheck.Save', side_effect=ValueError('bad envelope')), patch('workspace.os.replace') as replace:
            with self.assertRaises(InvalidSave):
                self.w.commit(self.body())
            replace.assert_not_called()
        self.assertEqual(self.files(),before)

    def test_bad_envelope_never_written(self):
        # The beta can inspect this file by index. Reject modifications before staging.
        raw = self.plain.replace(b'CodeSaveBlocks', b'CodeSaveBroken', 1)
        self.manual.write_bytes(raw)
        w = Workspace(self.root, 'smoke')
        self.assertEqual(len(w.slots), 3, w.issues)
        with self.assertRaises(InvalidSave):
            w.commit(dict(selectionId=w.version,items=[
                dict(slot=w.slots[0]['file'],money=[fixture.change(raw,0,'cash',2900)])]))
        self.assertEqual(self.manual.read_bytes(),raw)

    def test_commit_formats_and_reopen(self):
        before = self.files()
        self.assertEqual(self.w.commit(self.body()),{'saved':2})
        self.assertEqual([len(p.read_bytes()) for p in (self.manual, self.auto)], [8192,2097152])
        after = self.files()
        self.assertEqual(set(before),set(after))
        self.assertEqual({f for f in before if before[f]!=after[f]},{self.manual,self.auto})
        reopened = Workspace(self.root,'smoke')
        for i, slot in enumerate(reopened.slots[:2]):
            self.assertEqual(fixture.item(slot['_bytes'],0,'cash')['value'],2900+i)
            self.assertFalse(asav.verify(slot['_disk']))
            self.w.verify(self.w.slots[i])
        self.assertEqual(reopened.slots[2]['_disk'][:4],b'JSAV')

    def test_second_replace_rollback(self):
        before = self.files()
        replace = os.replace
        def fail(src,dst):
            if dst == self.auto:
                raise PermissionError('busy')
            return replace(src,dst)
        with patch('os.replace',side_effect=fail):
            with self.assertRaises(PermissionError):
                self.w.commit(self.body())
        self.assertEqual(self.files(),before)

    def test_integrity_conflicts_and_wrong_slot(self):
        raw = self.manual.read_bytes()
        with self.assertRaises(InvalidSave):
            read_story(raw,'SARC0002')
        bad = bytearray(raw)
        bad[asav.HEADER+8] ^= 1
        self.manual.write_bytes(bad)
        before = self.files()
        w = Workspace(self.root,'smoke')
        self.assertEqual(len(w.slots),2)
        self.assertIn('完整性',w.issues[0])
        with self.assertRaises(Conflict):
            self.w.commit(self.body())
        self.assertEqual(before,self.files())

    def test_plain_with_companion_unchanged(self):
        self.auto.write_bytes(self.plain)
        self.w = Workspace(self.root,'smoke')
        before = self.files()
        self.w.commit(self.body())
        self.assertEqual(self.auto.read_bytes()[:4],b'JSAV')
        for f in self.root.rglob('chives.dat'):
            self.assertEqual(f.read_bytes(),before[f])

    def test_scopes_and_local_only(self):
        path=self.root/'workspace.json'
        doc=json.loads(path.read_text())
        (self.auto.parent/'chives.dat').unlink()
        for scope in ('slot','game','all',None):
            # The host numbers even the last selected slot from image-000.
            if scope=='slot':
                rows=[doc['images'][0]]
            else:
                rows=doc['images']
            path.write_text(json.dumps(dict(doc,images=rows,localOnly=True,decryptScope=scope)))
            w=Workspace(self.root,'smoke')
            self.assertFalse(w.issues)
            self.assertTrue(w.public()['localOnly'])
            self.assertEqual(w.slots[0]['_bytes'],self.plain)
            if scope!='slot':
                self.assertEqual(w.slots[1]['_bytes'],self.plain)
            public=w.public()['slots']
            self.assertEqual(public[0]['storageFormat'],'ASAV')
            self.assertFalse(any(k.startswith('_') for s in public for k in s))
            json.dumps(public)

    def test_equivalent_edits_keep_input_format(self):
        (self.auto.parent/'chives.dat').unlink()
        self.manual.write_bytes(self.plain)
        companion=self.manual.parent/'chives.json'
        companion.write_bytes(b'{"test":true}')
        self.w=Workspace(self.root,'smoke')
        req=self.body()
        req['items'][1]['money']=req['items'][0]['money']
        self.w.commit(req)
        w=Workspace(self.root,'smoke')
        self.assertEqual(w.slots[0]['_bytes'],w.slots[1]['_bytes'])
        self.assertEqual(self.manual.read_bytes()[:4], b'JSAV')
        self.assertEqual(self.auto.read_bytes()[:4], b'ASAV')
        self.assertEqual(companion.read_bytes(),b'{"test":true}')
        self.assertFalse((self.auto.parent/'chives.dat').exists())

    def test_corrupt_temporary_file_never_replaces_target(self):
        before=self.files()
        def corrupt(path, data):
            tmp=stage(path,data)
            tmp.write_bytes(data[:-1])
            return tmp
        stage=workspace.stage
        with patch('workspace.stage',side_effect=corrupt), patch('workspace.os.replace') as replace:
            with self.assertRaises(InvalidSave):
                self.w.commit(self.body())
            replace.assert_not_called()
        self.assertEqual(self.files(),before)

    def test_bad_readback_restores_both_original_containers(self):
        before=self.files()
        original=Path.read_bytes
        def read(path):
            data=original(path)
            if path==self.auto and data!=before[path]:
                return b'broken'
            return data
        with patch.object(Path,'read_bytes',read),self.assertRaises(OSError):
            self.w.commit(self.body())
        self.assertEqual(self.files(),before)

    def test_reject_bad_format_version_capacity_and_index(self):
        bad_index=bytearray(self.plain)
        struct.pack_into('<I',bad_index,28,0)
        for bad,reason in [(b'xx','过短'),(b'????','未识别'),(self.plain[:4]+bytes(4)+self.plain[8:],'版本'),
                           (bad_index,'校验失败'),(self.auto.read_bytes()[:-1],'容量')]:
            self.auto.write_bytes(bad)
            w=Workspace(self.root,'smoke')
            self.assertEqual(len(w.slots),2)
            self.assertIn(reason,w.issues[0])
            self.assertEqual(self.auto.read_bytes(),bad)


if __name__ == '__main__':
    unittest.main()
