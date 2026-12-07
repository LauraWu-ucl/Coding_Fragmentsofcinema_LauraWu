# 仅验证 B3 派生数据与请求防护，不修改原项目或运行全套测试。
from pathlib import Path
from copy import deepcopy
import sys,json,tempfile,hashlib
from urllib.request import Request,urlopen,build_opener,HTTPCookieProcessor
from urllib.error import HTTPError
from http.cookiejar import CookieJar
R=Path('/Users/wudi/Desktop/skills/Fragments_of_Cinema');sys.path[:0]=[str(R/'01_Project_Code/hybrid_shell'),str(R/'01_Project_Code')]
from connected_worlds import ConnectedWorlds
from state import ProjectStore
from project_data import ProjectData
pid=json.loads(Path(__file__).with_name('acceptance.json').read_text())['project_id'];store=ProjectStore(R/'05_Exports/Hybrid_Projects',ProjectData(),None);service=ConnectedWorlds(store,R/'05_Exports/Connected_Worlds');saved=service.latest(pid);assert not saved['stale'];c,l=saved['configuration'],saved['layer'];assert c['corridor_length']==7.2 and len(l['connections'])==2 and len(l['junctions'])==4;assert len(l['opening_adjustments'])==7
for v in l['validation']+l['closure_validation']:assert v['valid']
assert len(set(x['canvas_id'] for x in c['spaces']))==3
# 每次渲染读取精确保存装配：新服务对象不依赖旧服务的场景缓存。
for s in c['spaces']:assert service.input(pid,s['canvas_id'])['architectural_assembly']['geometry_hash']==s['geometry_hash']
d=store.read(pid);node=next(iter(d['state']['canvases'][0]['state']['translation']['nodes'].values()));assert node['position']['x']==-1.425 and node['transform_locked'];initial=json.loads(Path(__file__).with_name('acceptance.json').read_text());byid={v['canvas_id']:v for v in initial['canvases']}
for canvas in d['state']['canvases'][1:]:assert hashlib.sha256(json.dumps(canvas['state']['translation']['architectural_assembly'],sort_keys=True,separators=(',',':')).encode()).hexdigest()==byid[canvas['canvas_id']]['assembly_digest']
# 标准本机授权、修订冲突与跨项目引用检查。
opener=build_opener(HTTPCookieProcessor(CookieJar()));base='http://127.0.0.1:8890';opener.open(base+'/api/config').close()
def rejected(path,payload,expected):
 req=Request(base+path,data=json.dumps(payload).encode(),headers={'Content-Type':'application/json','Origin':base})
 try:opener.open(req);raise AssertionError('Invalid request accepted')
 except HTTPError as e:assert e.code==expected,(e.code,e.read())
ordered=[dict(canvas_id=s['canvas_id'],geometry_hash=s['geometry_hash'],bounds=s['local_bounds'],rotation_y=0) for s in c['spaces']]
rejected('/connected/api/plan',dict(project_id=pid,revision=d['revision']-1,ordered=ordered,length=7.2),409)
rejected('/connected/api/save',dict(project_id=pid,proposal='not-issued',spaces=c['spaces'],layer=l,length=7.2),400)
foreign=store.read('722b5f6a-659a-4d8c-ab32-daa7da7aeccf')['state']['canvases'][0]['canvas_id']
try:opener.open(base+'/connected/api/input?project='+pid+'&canvas='+foreign);raise AssertionError('Foreign canvas accepted')
except HTTPError as e:assert e.code==400
# 旧场景不可复用：在临时副本改变源装配后，旧连接层必须标记过期。
with tempfile.TemporaryDirectory() as folder:
 from shutil import copytree
 root=Path(folder);copytree(R/'05_Exports/Connected_Worlds'/pid,root/'worlds'/pid);fake=ProjectStore(root/'projects',ProjectData(),None);fake.folder(pid).mkdir();changed=deepcopy(d);changed['state']['canvases'][0]['state']['translation']['architectural_assembly']['parameters']['clearance']+=.1;fake.write(fake.folder(pid)/'project.json',changed);assert ConnectedWorlds(fake,root/'worlds').latest(pid)['stale']
print(json.dumps({'project':pid,'revision':d['revision'],'config':c['configuration_id'],'length':c['corridor_length'],'order':[s['title'] for s in c['spaces']],'manual_transform_and_lock':'preserved','other_canvas_assemblies':'unchanged','fresh_service_reload':'passed','stale_revision_409':'passed','cross_project_rejection':'passed','stale_assembly_detection':'passed'},indent=2))
Path(__file__).with_name('saved_checks.json').write_text(json.dumps(dict(configuration=c['configuration_id'],layer=l['connection_layer_id'],revision=d['revision'],checks='all focused saved checks passed'),indent=2))
