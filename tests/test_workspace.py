import json
import os
import shutil
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

base = Path(os.environ.get("XC_MODULE",Path(__file__).resolve().parents[1]/"module"))
sys.path[:0] = [str(base), str(base/'engine')]
from workspace import Workspace, Conflict
import fixture
import garage
import money
import charlooks
import editor
import savedit
import world


class ServerTests(unittest.TestCase):
    def test_loopback_startup_without_reverse_dns(self):
        from server import Handler, LoopbackServer
        with patch('socket.getfqdn', side_effect=AssertionError('unexpected DNS lookup')):
            with LoopbackServer(('127.0.0.1', 0), Handler) as service:
                self.assertEqual(service.server_name, '127.0.0.1')
                self.assertGreater(service.server_port, 0)
                self.assertEqual(service.server_port, service.socket.getsockname()[1])


class WardrobeTests(unittest.TestCase):
    def test_merge_two_npc_pieces(self):
        import featurelib
        import npcwear
        import wardrobe
        app = json.loads(wardrobe.appearance())
        for person in app[featurelib.CODE][featurelib.key(charlooks.LOOKS)][charlooks.K_OUTFITS]:
            person[charlooks.K_CACHE] = [json.loads(charlooks.EMPTY_ENTRY) for _ in range(charlooks.CACHE_N)]
        data = wardrobe.save(app=json.dumps(app, separators=(',', ':')).encode())
        pieces = ['0033d0ab', '003f0af1']
        before = npcwear.read(data)
        edit = {'experimental': True, 'lucia': {'kits': [[p, npcwear.BASE] for p in pieces]}}
        updated, _ = savedit.apply(data, editor.patch_edits({'npcWear': edit}))
        after = npcwear.read(updated)
        self.assertEqual(after['lucia']['free'], before['lucia']['free'] - 2)
        self.assertEqual(after['lucia']['worn'], pieces)
        self.assertEqual(after['jason'], before['jason'])

    def test_new_appearance_edits_reach_the_engine(self):
        for key in ('eyeColour', 'npcWear', 'fursuit'):
            with self.subTest(key=key):
                edit = {'experimental': True, 'jason': {'kit': '44e21c90'}}
                self.assertEqual(editor.patch_edits({key: edit})[key], edit)
                with self.assertRaises(ValueError):
                    editor.patch_edits({key: 'on'})


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        # Windows runners can provide TEMP as an 8.3 path. Match the workspace's canonical paths.
        self.root = Path(tmp.name).resolve()
        fixture.setup(self.root)
        self.ws = Workspace(self.root,'smoke')
        self.a,self.b,self.car = self.ws.slots
        self.before = self.files()

    def test_custom_look_session(self):
        class Routes(editor.EditorRoutes):
            def _send(self, status, payload):
                return status, payload

        route = Routes()
        path = '/api/charlooks/custom'
        dump = 'npc.1=cs_vicki|look:2,=3cd8ba84:44e21c90,=9a20772d:44e21c90,=adb206b7:44e21c90'
        status, payload = route.editor_post(path, dict(who='lucia', dump=dump, name='Test look'))
        self.assertEqual(status, 200)
        look = payload['look']['id']
        self.assertIn(('lucia', look), editor.charlooks_customs())
        self.assertIsNone(charlooks._preset('lucia', look))
        apply = savedit.apply
        def check_scope(*args):
            self.assertIsNotNone(charlooks._preset('lucia', look))
            return apply(*args)
        with patch.object(savedit, 'apply', side_effect=check_scope) as check:
            self.ws.commit(dict(selectionId=self.ws.version, items=[self.cash(self.a,6400)]))
            check.assert_called_once()
        self.assertIsNone(charlooks._preset('lucia', look))
        self.assertIn(('lucia', look), editor.charlooks_customs())
        Workspace(self.root, 'smoke')
        self.assertFalse(editor.charlooks_customs())

    def test_hotel_protected_in_recovery(self):
        hotel = garage.VALET_SAFEHOUSE
        self.assertTrue(garage._give_breaks_story(hotel))
        self.assertFalse(garage._recoverable(hotel))
        safe = next(k for k, v in garage.PROPERTIES.items() if k != hotel and v['kind']=='safehouse')
        self.assertTrue(garage._give_breaks_story(safe))
        self.assertTrue(garage._recoverable(safe))
        result = garage.recover_preview(self.car['_bytes'], [format(hotel, '08x')])
        self.assertIn('safehouse_kept', str(result))
        self.assertEqual(self.files(), self.before)

    def files(self):
        return {p:p.read_bytes() for p in self.root.rglob('*') if p.is_file()}

    def cash(self, slot, amount):
        return dict(slot=slot['file'],money=[fixture.change(slot['_bytes'],0,'cash',amount)])

    def body(self):
        return dict(selectionId=self.ws.version,items=[
            dict(self.cash(self.a,6400),world=dict(health=125)),
            self.cash(self.b,6500),
            dict(slot=self.car['file'],garage={'plates':[{'key':'00002001','from':'EN4  76T','to':'LUC IA1'}]})])

    def test_roundtrip(self):
        body=self.body()
        self.assertEqual(self.ws.commit(body),{'saved':3})
        with self.assertRaises(Conflict):
            self.ws.commit(body)
        loaded=Workspace(self.root,'smoke')
        a,b,c=loaded.slots
        self.assertEqual(fixture.item(a['_bytes'],0,'cash')['value'],6400)
        self.assertEqual(fixture.item(b['_bytes'],0,'cash')['value'],6500)
        self.assertEqual(world.read(a['_bytes'])['health'],125)
        self.assertEqual(garage.read(c['_bytes'])['vehicles'][0]['plate'],'LUC  IA1')
        after=self.files()
        self.assertEqual(self.before.keys(),after.keys())
        self.assertEqual({p for p in self.before if self.before[p]!=after[p]}, {s['_path'] for s in loaded.slots})

    def test_skipped_npc_wear_is_reported_until_next_save(self):
        import featurelib
        change = self.cash(self.a, 6400)
        change['npcWear'] = {'experimental': True, 'lucia': {'kits': [['10591fb9', '44e21c90']]}}
        with patch('npcwear.apply', side_effect=featurelib.FeatureError('verify_failed')):
            self.ws.commit(dict(selectionId=self.ws.version, items=[change]))
        warnings = self.ws.public()['saveWarnings']
        self.assertEqual(len(warnings), 1)
        self.assertIn('未应用NPC 服装', warnings[0])
        self.assertIn(self.a['subtitle'], warnings[0])
        loaded = Workspace(self.root, 'smoke')
        self.assertEqual(fixture.item(loaded.slots[0]['_bytes'], 0, 'cash')['value'], 6400)
        self.ws.commit(dict(selectionId=self.ws.version, items=[self.cash(self.a, 6500)]))
        self.assertEqual(self.ws.public()['saveWarnings'], [])

    def test_safehouse_cash_does_not_change_uncollected_mail(self):
        mailbox = 0x809f0363
        raw = fixture.save((50, 60), property_boxes=[(mailbox, 120), (money.SAFEHOUSE_BOX, None)])
        self.a['_path'].write_bytes(raw)
        w = Workspace(self.root, 'smoke')
        stash = fixture.item(raw, 0, 'stash')
        self.assertEqual((stash['value'], stash['max']), (0, 20000))
        self.assertFalse(any(r['kind'] == 'other' for r in w.slots[0]['items']))
        change = dict(slot=w.slots[0]['file'], money=[fixture.change(raw, 0, 'stash', 500)])
        w.commit(dict(selectionId=w.version, items=[change]))
        saved = self.a['_path'].read_bytes()
        self.assertEqual(fixture.item(saved, 0, 'stash')['value'], 500)
        inv = money._inventory(savedit.section(saved, money.SEC_INV), 0)
        mail_rows = money._children(inv, inv['item'].index(mailbox))
        self.assertEqual([inv['qty'][i] for i in mail_rows], [120])

    @unittest.skipIf(os.name == 'nt', 'Creating Windows symlinks may require privileges')
    def test_symlink_inside_workspace_refused(self):
        p = self.a['_path']
        original = p.with_name('original')
        p.rename(original)
        p.symlink_to(original)
        self.assertRaises(Conflict, self.ws.commit, self.body())
        reopened = Workspace(self.root, 'smoke')
        self.assertNotIn('SARC0000', [s['inner'] for s in reopened.slots])
        self.assertEqual(original.read_bytes(), self.before[p])

    def test_block_unsafe_boost(self):
        for model in ['firetruk2','wheelchair']:
            with self.assertRaisesRegex(garage.fl.FeatureError, 'mod_boost_crash'):
                garage._check_mods(garage.J(model), [('boost',1)], force=True)

    def test_reset_only_slider_layers(self):
        slider=next(k for k,v in charlooks.SHAPE_LAYER.items() if v in charlooks.SLIDER_LAYERS)
        other=('unrelated',0)
        self.assertEqual(charlooks.reset_shape('lucia',[(slider,0),other]),[other])

    def test_external_change(self):
        body=self.body()
        self.b['_path'].write_bytes(b'changed')
        before=self.files()
        with self.assertRaises(Conflict):
            self.ws.commit(body)
        self.assertEqual(before,self.files())

    def test_batch_failure(self):
        body=self.body()
        body['items'][1]['money'][0]['newValue']=-1
        with self.assertRaises(Exception):
            self.ws.commit(body)
        self.assertEqual(self.files(),self.before)

    def test_rollback(self):
        replace=os.replace
        def fail_second(src,dst):
            if dst==self.b['_path']:
                raise PermissionError('locked')
            replace(src,dst)
        with patch('os.replace',side_effect=fail_second):
            with self.assertRaises(PermissionError):
                self.ws.commit(self.body())
        self.assertEqual(self.files(),self.before)

    def test_no_session(self):
        self.assertEqual(Workspace('',None).public()['slots'],[])
        with self.assertRaises(Conflict):
            Workspace(self.root,'wrong-id')

    def test_exclusions(self):
        p=self.root/'workspace.json'
        m=json.loads(p.read_text())
        m['images'][0]['titleId']='PPSA99999'
        p.write_text(json.dumps(m))
        self.b['_path'].write_bytes(b'ASAV')
        w=Workspace(self.root,'smoke')
        self.assertEqual([s['inner'] for s in w.slots],['SARC0001'])
        self.assertTrue(w.issues)

    def test_allowlist(self):
        for bad in ['../../workspace.json','chives.dat','image-002']:
            with self.assertRaises(ValueError):
                self.ws.commit(dict(selectionId=self.ws.version,items=[{'slot':bad}]))
        self.assertEqual(self.files(),self.before)

    def test_manifest_scope(self):
        path=self.root/'workspace.json'
        doc=json.loads(path.read_text())
        for title in ['ppsa01547','Ppsa38500','PPSA29660']:
            fixture.write_sfo(self.b['_path'].parent,title.upper())
            row=dict(doc['images'][1],titleId=title)
            path.write_text(json.dumps(dict(id='smoke',images=[row])))
            w=Workspace(self.root,'smoke')
            self.assertEqual([s['inner'] for s in w.slots],['memory.dat'])
        path.write_text(json.dumps(dict(id='smoke',images=[])))
        self.assertFalse(Workspace(self.root,'smoke').slots)
        path.write_text(json.dumps(dict(images=doc['images'])))
        with self.assertRaises(Conflict):
            Workspace(self.root,'smoke')
        path.unlink()
        with self.assertRaises(Conflict):
            Workspace(self.root,'smoke')

    def test_malformed_image_paths(self):
        path=self.root/'workspace.json'
        doc=json.loads(path.read_text())
        row=doc['images'][0]
        for bad in [dict(row,prefix='../image-000'),dict(row,leaf='..'),
                    dict(row,leaf='C:/tmp'),dict(row,leaf='a\\b'),dict(row,leaf='')]:
            path.write_text(json.dumps(dict(doc,images=[bad])))
            with self.assertRaises(Conflict):
                Workspace(self.root,'smoke')
        path.write_text(json.dumps(dict(doc,images=[row,row])))
        with self.assertRaises(Conflict):
            Workspace(self.root,'smoke')

    def test_last_slot_renumbered(self):
        leaf='sdimg_SAVEDATASARC0015'
        folder=self.root/'image-000'/leaf
        folder.mkdir()
        fixture.write_sfo(folder)
        (folder/'SARC0015').write_bytes(fixture.sample())
        path=self.root/'workspace.json'
        row=dict(index=0,prefix='image-000',leaf=leaf,titleId='PPSA01547')
        for extra in [{},{'decryptScope':'slot'}]:
            path.write_text(json.dumps(dict(id='smoke',images=[row],**extra)))
            w=Workspace(self.root,'smoke')
            self.assertEqual(w.public()['decryptScope'],extra.get('decryptScope'))
            self.assertEqual([s['inner'] for s in w.slots],['SARC0015'])
            self.assertEqual(w.slots[0]['_path'],folder/'SARC0015')
        # A single selected image can also contain more than one progress file.
        (folder/'memory.dat').write_bytes(fixture.sample())
        self.assertEqual(len(Workspace(self.root,'smoke').slots),2)

    def test_sfo_required_per_image(self):
        path=self.root/'workspace.json'
        doc=json.loads(path.read_text())
        path.write_text(json.dumps(dict(doc,decryptScope='game')))
        folder=self.a['_path'].parent
        sfo=folder/'sce_sys'/'param.sfo'
        mismatched=fixture.write_sfo(folder,'PPSA29660').read_bytes()
        for data in [b'',b'broken',mismatched[:-2],mismatched,None]:
            if data is None:
                sfo.unlink()
            else:
                sfo.write_bytes(data)
            w=Workspace(self.root,'smoke')
            self.assertEqual(w.scope,'game')
            self.assertEqual([s['inner'] for s in w.slots],['memory.dat','SARC0001'])
            self.assertIn('image-000 / sce_sys/param.sfo',w.issues[0])
        path.write_text(json.dumps(dict(doc,images=doc['images'][:1])))
        self.assertFalse(Workspace(self.root,'smoke').slots)

    def test_sfo_change_blocks_batch(self):
        body=self.body()
        fixture.write_sfo(self.b['_path'].parent,'PPSA38500')
        before=self.files()
        with self.assertRaisesRegex(Conflict,'param.sfo'):
            self.ws.commit(body)
        self.assertEqual(before,self.files())

    def test_all_same_leaf_only_target_changes(self):
        path=self.root/'workspace.json'
        row=json.loads(path.read_text())['images'][0]
        rows=[row]
        for prefix,title in [('image-003','PPSA99999'),('image-004','PPSA01547')]:
            dest=self.root/prefix/row['leaf']
            shutil.copytree(self.a['_path'].parent,dest)
            fixture.write_sfo(dest,title)
            rows.append(dict(row,prefix=prefix,titleId=title))
        (dest/'extra').mkdir()
        (dest/'extra'/'unknown.dat').write_bytes(b'untouched')
        path.write_text(json.dumps(dict(id='smoke',images=rows,decryptScope='all')))
        w=Workspace(self.root,'smoke')
        self.assertEqual(len(w.slots),2)
        self.assertEqual(w.scope,'all')
        self.assertFalse(w.issues)
        before=self.files()
        w.commit(dict(selectionId=w.version,items=[self.cash(w.slots[1],6400)]))
        reopened=Workspace(self.root,'smoke')
        self.assertEqual(fixture.item(reopened.slots[1]['_bytes'],0,'cash')['value'],6400)
        after=self.files()
        self.assertEqual(before.keys(),after.keys())
        self.assertEqual([p for p in before if before[p]!=after[p]],[dest/'SARC0000'])

    def test_empty_workspace_reasons(self):
        path=self.root/'workspace.json'
        doc=json.loads(path.read_text())
        row=doc['images'][0]
        for title, reason in [('PPSA99999','游戏不匹配'),('','缺少游戏 ID')]:
            path.write_text(json.dumps(dict(doc,images=[dict(row,titleId=title)])))
            w=Workspace(self.root,'smoke')
            self.assertFalse(w.slots)
            self.assertIn(reason,w.issues[0])
        path.write_text(json.dumps(dict(doc,images=[row])))
        for data,reason in [(b'ASAV','格式不支持'),(b'JSAV','损坏')]:
            self.a['_path'].write_bytes(data)
            w=Workspace(self.root,'smoke')
            self.assertFalse(w.slots)
            self.assertIn(reason,w.issues[0])
        self.a['_path'].unlink()
        self.assertIn('系统数据',Workspace(self.root,'smoke').issues[0])


if __name__=='__main__':
    unittest.main()
