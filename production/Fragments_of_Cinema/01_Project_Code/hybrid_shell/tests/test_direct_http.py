"""使用隔离 HTTP 服务验证本机授权、版本冲突及无效请求的真实状态码。"""
import importlib.util
import json
from pathlib import Path
import sys
import threading
from urllib.request import Request,urlopen
from urllib.error import HTTPError
import unittest
sys.path.insert(0,str(Path(__file__).parent))
import test_state as fixtures
from studio_sessions import StudioSessions
spec=importlib.util.spec_from_file_location('hybrid_http_test',Path(__file__).parents[1]/'server.py')
server=importlib.util.module_from_spec(spec);spec.loader.exec_module(server)

class DirectHTTPTests(unittest.TestCase):
    def setUp(self):
        fixtures.ProjectTests.setUp(self);fixtures.ProjectTests.compose(self)
        self.original=(server.STORE,server.SESSIONS)
        server.STORE=self.store;server.SESSIONS=StudioSessions(self.store)
        self.http=server.ThreadingHTTPServer(('127.0.0.1',0),server.Handler)
        self.thread=threading.Thread(target=self.http.serve_forever,daemon=True);self.thread.start()
        self.url='http://127.0.0.1:'+str(self.http.server_port)
    def update(self,*args,**kwargs):return fixtures.ProjectTests.update(self,*args,**kwargs)
    def tearDown(self):
        self.http.shutdown();self.http.server_close();self.thread.join()
        server.STORE,server.SESSIONS=self.original
        fixtures.ProjectTests.tearDown(self)
    def request(self,path,value=None,headers=None):
        headers=headers or {}
        if value is not None:headers['Content-Type']='application/json'
        req=Request(self.url+path,data=None if value is None else json.dumps(value).encode(),headers=headers)
        try:
            with urlopen(req) as r:return r.status,json.load(r),r.headers
        except HTTPError as e:return e.code,json.load(e),e.headers
    def authorized(self):
        _,_,headers=self.request('/api/config')
        return {'Cookie':headers['Set-Cookie'].split(';')[0]}
    def test_cookie_origin_host_and_traversal(self):
        payload=dict(project_id=self.project['project_id'],revision=self.project['revision'])
        self.assertEqual(self.request('/api/studio/open',payload)[0],403)
        headers=self.authorized();headers['Origin']='https://example.com'
        self.assertEqual(self.request('/api/studio/open',payload,headers)[0],403)
        self.assertEqual(self.request('/api/config',headers={'Host':'outside.example'})[0],403)
        self.assertEqual(self.request('/api/studio/open',dict(project_id='../../etc/passwd',revision=0),self.authorized())[0],400)
    def test_capability_and_conflict(self):
        _,value,_=self.request('/api/studio/open',dict(project_id=self.project['project_id'],revision=self.project['revision']),self.authorized())
        token=value['url'].split('#hybrid=')[1]
        status,loaded,_=self.request('/api/studio/session',dict(token=token,operation='load'))
        self.assertEqual(status,200)
        payload=dict(token=token,operation='save',revision=loaded['revision'],montage=loaded['montage'])
        self.assertEqual(self.request('/api/studio/session',payload)[0],200)
        self.assertEqual(self.request('/api/studio/session',payload)[0],409)
        self.assertEqual(self.request('/api/studio/session',dict(token='wrong',operation='load'))[0],403)
    def test_missing_and_incompatible_media_no_write(self):
        token=server.SESSIONS.open(self.project['project_id'],self.project['revision'])
        before=self.store.read(self.project['project_id'])
        self.assertEqual(self.request('/api/studio/session',dict(token=token,operation='save',revision=before['revision'],montage={}))[0],400)
        original=self.store.studio_request
        def missing(path,payload):raise ValueError('Local source or mask is missing')
        self.store.studio_request=missing
        status,value,_=self.request('/api/studio/session',dict(token=token,operation='load'))
        self.assertEqual(status,400);self.assertIn('missing',value['error'])
        self.assertEqual(before,self.store.read(self.project['project_id']))
        self.store.studio_request=original
if __name__=='__main__':unittest.main()
