"""直连会话回归：身份、版本冲突、来源和磁盘状态均不可被绕过。"""
from copy import deepcopy
import sys
from pathlib import Path
import unittest
import uuid
sys.path.insert(0,str(Path(__file__).parent))
import test_state as fixtures
from state import ProjectStore,RevisionConflict
studio_request=fixtures.studio_request
from studio_sessions import StudioSessions

class DirectStudioTests(unittest.TestCase):
    # 复用隔离临时目录，绝不修改用户的真实项目。
    def setUp(self):
        fixtures.ProjectTests.setUp(self);self.compose();self.sessions=StudioSessions(self.store)
        self.token=self.sessions.open(self.project['project_id'],self.project['revision'])

    def tearDown(self):fixtures.ProjectTests.tearDown(self)
    def update(self,action,payload=None):return fixtures.ProjectTests.update(self,action,payload)
    def compose(self):return fixtures.ProjectTests.compose(self)

    def request(self,operation='load',**values):
        return self.sessions.request(dict(token=self.token,operation=operation,**values))

    def test_direct_save_restart_and_unrelated_parameters(self):
        node=next(iter(self.project['state']['spatial']['nodes']))
        self.update('spatial_parameter',dict(node_id=node,parameter='width',value=3.4))
        loaded=self.request();edited=deepcopy(loaded['montage'])
        edited['fragments'][0]['position']['x']+=45
        a,b=edited['fragments']
        edited['connections']=[dict(id='direct-link',**{'from':a['fragment_id'],'to':b['fragment_id']},kind='passage',enabled=True,origin='authored',attributes={})]
        saved=self.request('save',revision=loaded['revision'],montage=edited)
        restored=ProjectStore(self.folder.name,self.data,studio_request).read(saved['project_id'])
        self.assertEqual(restored['state']['spatial']['nodes'][node]['parameters']['width'],3.4)
        self.assertEqual(restored['state']['montage']['fragments'][0]['position'],edited['fragments'][0]['position'])
        self.assertEqual(restored['state']['montage']['fragments'][0]['source_derived'],edited['fragments'][0]['source_derived'])
        self.assertEqual(restored['state']['montage']['fragments'][0]['assets'],edited['fragments'][0]['assets'])
        self.assertEqual(restored['revision'],saved['revision'])
        self.assertEqual(restored['state']['montage']['connections'],edited['connections'])
        self.assertTrue(restored['state']['spatial']['connections'][0]['effective_enabled'])

    def test_reviewed_sam_masks_survive_direct_save(self):
        self.update('import_montage',fixtures.bridge.legacy.generate())
        token=self.sessions.open(self.project['project_id'],self.project['revision'])
        loaded=self.sessions.request(dict(token=token,operation='load'))
        assets=deepcopy([f['assets'] for f in loaded['montage']['fragments']])
        loaded['montage']['fragments'][0]['rotation']+=5
        saved=self.sessions.request(dict(token=token,operation='save',revision=loaded['revision'],montage=loaded['montage']))
        self.assertEqual([f['assets'] for f in saved['montage']['fragments']],assets)
        self.assertTrue(all(a['mask'] for a in assets))

    def test_instance_edges_saveback_preserves_authored_width(self):
        self.update('import_montage',fixtures.bridge.legacy.generate())
        base=self.project['state']['montage']['fragments'][0]
        node='scene:'+base['source_scene_id']
        self.update('spatial_parameter',dict(node_id=node,parameter='width',value=3.4))
        loaded=self.request();montage=loaded['montage'];montage['schema_version']=fixtures.bridge.SCHEMA
        instance=deepcopy(montage['fragments'][0]);instance['authored']['attributes']['library_fragment_id']=instance['fragment_id']
        instance['fragment_id']='instance:'+str(uuid.uuid4());instance['layer_order']=len(montage['fragments']);montage['fragments'].append(instance)
        edge=dict(id='instance-saveback',**{'from':instance['fragment_id'],'to':montage['fragments'][1]['fragment_id']},kind='passage',enabled=True,origin='authored',attributes={})
        montage['connections'].append(edge)
        saved=self.request('save',revision=loaded['revision'],montage=montage)
        disk=self.store.read(saved['project_id'])
        self.assertEqual(disk['state']['spatial']['nodes'][node]['parameters']['width'],3.4)
        self.assertIn(edge,disk['state']['montage']['connections'])
        self.assertIn(instance['fragment_id'],disk['state']['spatial']['nodes'][node]['fragment_ids'])
        with self.assertRaises(RevisionConflict):self.request('save',revision=loaded['revision'],montage=montage)

    def test_conflict_keeps_disk_unchanged(self):
        loaded=self.request();self.update('rename',dict(title='Newer edit'))
        before=self.store.read(self.project['project_id'])
        with self.assertRaises(RevisionConflict):self.request('save',revision=loaded['revision'],montage=loaded['montage'])
        self.assertEqual(before,self.store.read(self.project['project_id']))

    def test_unauthorized_and_paths(self):
        with self.assertRaises(PermissionError):self.sessions.request(dict(token='bad',operation='load'))
        with self.assertRaises(ValueError):self.sessions.open('../../etc/passwd',0)
        with self.assertRaises(ValueError):self.request('save',revision='2',montage={})
        with self.assertRaises(PermissionError):StudioSessions(self.store).request(dict(token=self.token,operation='load'))

    def test_missing_media_cannot_commit(self):
        loaded=self.request();before=self.store.read(self.project['project_id'])
        original=self.store.studio_request
        def missing(path,payload):raise ValueError('Local source or mask is missing')
        self.store.studio_request=missing
        with self.assertRaisesRegex(ValueError,'missing'):self.request('save',revision=loaded['revision'],montage=loaded['montage'])
        self.assertEqual(before,self.store.read(self.project['project_id']))
        self.store.studio_request=original

    def test_invalid_payload_and_cross_project_not_retargeted(self):
        loaded=self.request();other=self.store.create('Other')
        result=self.sessions.request(dict(token=self.token,operation='load',project_id=other['project_id']))
        self.assertEqual(result['project_id'],self.project['project_id'])
        bad=deepcopy(loaded['montage']);bad['fragments'][0]['assets']['source']['url']='/etc/passwd'
        with self.assertRaises(ValueError):self.request('save',revision=loaded['revision'],montage=bad)
        self.assertEqual(self.store.read(other['project_id']),other)

if __name__=='__main__':unittest.main()
