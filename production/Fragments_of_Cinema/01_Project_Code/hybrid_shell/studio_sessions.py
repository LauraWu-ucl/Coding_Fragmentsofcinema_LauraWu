"""本机编辑授权只保存能力令牌，不建立第二套项目注册表。"""
from copy import deepcopy
import secrets
import time
from threading import RLock
from state import RevisionConflict

class StudioSessions:
    def __init__(self,store):
        self.store=store
        self.sessions={}
        self.lock=RLock()

    def open(self,project_id,revision):
        if not isinstance(project_id,str):
            raise ValueError("Invalid project ID")
        with self.store.lock:
            document=self.store.read(project_id)
            if type(revision) is not int or document['revision']!=revision:
                raise RevisionConflict('Project changed. Reload the Hybrid project before opening Studio.')
            self.store.studio_request('/api/validate',self.store.montage_export(document))
            token=secrets.token_urlsafe(32)
            with self.lock:
                self.sessions[token]=dict(project_id=project_id,world_id=document['state'].get('active_world_id'),canvas_id=document['state'].get('active_canvas_id'),opened_revision=revision,expires=time.time()+43200)
            return token

    def request(self,payload):
        if not isinstance(payload,dict) or not isinstance(payload.get('token'),str):
            raise PermissionError('A local editing session is required.')
        with self.lock:
            session=self.sessions.get(payload['token'])
        if not session or session['expires']<time.time():
            raise PermissionError('Editing session expired or service restarted. Reopen from Hybrid Workflow. Your browser draft is retained.')
        project_id=session['project_id']
        # 项目身份只来自授权令牌，禁止请求指定另一个项目或任意路径。
        with self.store.lock:
            document=self.store.read(project_id)
            # 令牌绑定电影世界，切换后旧编辑器不得写入另一个世界。
            # 能力令牌绑定画布身份；迁移或切换后旧编辑器不得写入另一画布。
            if session.get('canvas_id')!=document['state'].get('active_canvas_id') or session.get('world_id')!=document['state'].get('active_world_id'):
                raise RevisionConflict('Spatial canvas changed. Reopen Compose from the current canvas; the previous draft is retained.')
            if payload.get('operation')=='save':
                if type(payload.get('revision')) is not int or not isinstance(payload.get('montage'),dict):
                    raise ValueError('A revision and valid montage document are required.')
                if payload['revision']!=document['revision']:
                    raise RevisionConflict('Save conflict: the project changed. Draft kept. Export JSON or reopen the latest project before reconciling edits.')
                montage=deepcopy(payload['montage'])
                if montage.get('schema_version') not in ('fragments-of-cinema.montage/1.0','fragments-of-cinema.montage/1.1') or not isinstance(montage.get('authored'),dict) or not isinstance(montage['authored'].get('attributes'),dict):
                    raise ValueError('Incompatible montage schema or authorship metadata.')
                montage.setdefault('authored',{}).setdefault('attributes',{})['hybrid_project_context']=self.store.montage_export(document)['authored']['attributes']['hybrid_project_context']
                document=self.store.update(project_id,payload['revision'],'import_montage',montage)
            elif payload.get('operation')!='load':
                raise ValueError('Unknown editing operation.')
            montage=self.store.montage_export(document)
            # 打开和保存均校验真实本地媒体，缺失资产绝不替换成其他图片。
            self.store.studio_request('/api/validate',montage)
            return dict(project_id=project_id,canvas_id=document['state'].get('active_canvas_id'),revision=document['revision'],title=document['state']['title'],montage=montage)
