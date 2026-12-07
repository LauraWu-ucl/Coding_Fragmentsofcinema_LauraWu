"""生产角色适配：复用通过验收的检索/SAM/体素/对白，建筑始终只读。"""
from pathlib import Path
from copy import deepcopy
import hashlib,json,re,threading,uuid,math,mimetypes
from urllib.parse import urlparse,parse_qs
from . import retrieval,voxel,encounter
import canvas_state,workflow
from connected_worlds import digest as assembly_digest
from state import RevisionConflict
ROOT=Path(__file__).resolve().parent
DATA=retrieval.DATA
JOBS={}

def load_result(identity):
    if not re.fullmatch(r'[a-f0-9]{32}',str(identity)):raise ValueError('Invalid character research ID')
    return json.loads((DATA/'results'/f'{identity}.json').read_text())

def save_result(value):encounter.atomic(DATA/'results'/f'{value["request_id"]}.json',value)

def json_view(value):
    # 文件里仍保留规范相对引用；只在 HTTP 视图加生产挂载前缀。
    if isinstance(value,dict):return {k:json_view(v) for k,v in value.items()}
    if isinstance(value,list):return [json_view(x) for x in value]
    if isinstance(value,str) and value.startswith(('/character-assets/','/thumbnails/')):return '/characters'+value
    return value

class CharacterService:
    def __init__(self,store,connected,extraction,project):
        self.store,self.connected,self.project=store,connected,Path(project);self.lock=threading.RLock();self.root=self.project/'05_Exports/Character_NPCs';self.root.mkdir(parents=True,exist_ok=True)
        # 角色与电影提取共用已加载模型/锁/特征，但角色掩膜只写独立库。
        voxel.SAM.lock=extraction.lock;voxel.SAM.features=extraction.features
        def borrow():
            extraction.load_model();voxel.SAM.predictor=extraction.predictor;voxel.SAM.model_hash=extraction.model_hash
        voxel.SAM.load_model=borrow
    def pointer(self,pid):
        self.store.folder(pid);p=self.root/f'{pid}.json'
        return json.loads(p.read_text()) if p.exists() else dict(project_id=pid,revision=0,active_encounter_id=None)
    def write_pointer(self,p):encounter.atomic(self.root/f'{p["project_id"]}.json',p)
    def context(self,pid,cid):
        document=canvas_state.view(self.store.read(pid),cid);state=document['state'];a=state.get('translation',{}).get('architectural_assembly');report=workflow.assessment(state)
        if not a or report['needs_update'] or report['unresolved'] or report['errors']:raise ValueError('Save a current, supported architectural assembly in Translate for this canvas first.')
        title=next((c['title'] for c in document['state'].get('canvases',[]) if c['canvas_id']==cid),state.get('title','Spatial canvas'))
        context=dict(project_id=pid,canvas_id=cid,canvas_name=title,project_revision=document['revision'],assembly_id=a['assembly_id'],geometry_hash=a['geometry_hash'],assembly_digest=assembly_digest(a),
            applied_spatial_intent=state.get('translation',{}).get('spatial_intent',{}).get('intent'),rooms=deepcopy(a['rooms']),
            inventory=[dict(instance_id=i['instance_id'],name=i['name'],category=i['node']['type'],dimensions=i['node']['dimensions'],position=i['node']['position']) for i in a['instances'] if i.get('active',True)])
        return context
    def status(self,pid):
        with self.lock:
            p=self.pointer(pid);document=self.store.read(pid);result=dict(project_id=pid,project_revision=document['revision'],npc_revision=p['revision'],active=None,requires_revalidation=False,error=None)
            if p['active_encounter_id']:
                doc=encounter.read(p['active_encounter_id']);result['active']=doc
                try:
                    context=self.context(pid,doc['canvas_id']);result['current_context']=context
                    result['requires_revalidation']=not doc.get('placement') or context['geometry_hash']!=doc['space']['context']['geometry_hash'] or context['assembly_id']!=doc['space']['context']['assembly_id'] or context['assembly_digest']!=doc['space']['context'].get('assembly_digest')
                except ValueError as e:result['error']=str(e);result['requires_revalidation']=True
            return result
    def library(self,pid):
        available=[]
        for path in (DATA/'characters').glob('*/latest.json'):
            a=json.loads(path.read_text());r=load_result(a['study_request_id']);available.append(dict(character_id=a['character_id'],asset_id=a['asset_id'],name=r['submitted']['character_name'],film=r['resolved_film']['title'],preview_url=a['source']['preview_url']))
        status=self.connected.status(pid)
        return dict(characters=available,spaces=status['canvases'],project_revision=status['revision'],npc=self.status(pid))
    def checked(self,p):
        pid=p['project_id'];doc=self.store.read(pid);pointer=self.pointer(pid)
        if p.get('project_revision')!=doc['revision']:raise RevisionConflict('Project changed. Refresh Character Library before continuing.')
        if p.get('npc_revision')!=pointer['revision']:raise RevisionConflict('Character selection changed. Reload the current character state.')
        return pointer
    def invite(self,p):
        with self.lock,self.store.lock:
            pointer=self.checked(p);cid=p['character_id'];canvas=p['canvas_id']
            if not re.fullmatch(r'character:[a-f0-9]{24}',str(cid)):raise ValueError('Choose a saved character')
            context=self.context(p['project_id'],canvas);a=json.loads((DATA/'characters'/cid.split(':')[1]/'latest.json').read_text());r=load_result(a['study_request_id'])
            identity=uuid.uuid4().hex;doc=dict(schema='fragments-of-cinema.character-encounter/0.2',encounter_id=identity,created_at=retrieval.now(),revision=0,
                project_id=p['project_id'],canvas_id=canvas,character_id=cid,character_name=r['submitted']['character_name'],profile=r['profile'],character_film=r['resolved_film'],asset=a,
                space=dict(context=context,binding_id=context['geometry_hash']),placement=None,messages=[],inference_records=[])
            encounter.save(doc);self.write_pointer(dict(project_id=p['project_id'],revision=pointer['revision']+1,active_encounter_id=identity,previous=pointer))
            return self.status(p['project_id'])
    def remove(self,p):
        with self.lock,self.store.lock:
            old=self.checked(p);self.write_pointer(dict(project_id=p['project_id'],revision=old['revision']+1,active_encounter_id=None,previous=old));return self.status(p['project_id'])
    def place(self,p):
        with self.lock,self.store.lock:
            pointer=self.checked(p)
            if pointer['active_encounter_id']!=p['encounter_id']:raise RevisionConflict('This character was replaced or removed.')
            doc=encounter.read(p['encounter_id']);context=self.context(p['project_id'],doc['canvas_id'])
            if p.get('geometry_hash')!=context['geometry_hash'] or p.get('assembly_id')!=context['assembly_id'] or p.get('assembly_digest')!=context['assembly_digest']:raise RevisionConflict('Assembly changed during placement. Reload Explore to revalidate.')
            v=p['placement'];room=context['rooms'][0]
            if any(type(v.get(k)) not in (int,float) or not math.isfinite(v[k]) for k in ['x','y','z','rotation','scale']):raise ValueError('Invalid local placement')
            if not (room['cx']-room['w']/2<v['x']<room['cx']+room['w']/2 and room['cz']-room['d']/2<v['z']<room['cz']+room['d']/2 and -.2<=v['y']<room['height'] and .2<v['scale']<1.5):raise ValueError('Placement is outside this canvas')
            if v.get('validation')!='existing-navigation-controller':raise ValueError('A safe navigation check is required')
            old=doc.get('placement');doc['placement']=v;doc['placement']['coordinate_space']='canvas-local';doc['space']=dict(context=context,binding_id=context['geometry_hash']);doc['revision']+=1
            doc.setdefault('placement_history',[]).append(dict(previous=old,reason=p.get('reason','Validated invitation'),created_at=retrieval.now(),geometry_hash=context['geometry_hash']))
            encounter.save(doc);pointer['revision']+=1;self.write_pointer(pointer);return self.status(p['project_id'])
    def chat(self,p):
        with self.lock,self.store.lock:
            pointer=self.pointer(p['project_id'])
            if pointer['revision']!=p.get('npc_revision') or pointer['active_encounter_id']!=p.get('encounter_id'):raise RevisionConflict('Character replaced or removed; reopen the current conversation.')
            doc=encounter.read(p['encounter_id']);context=self.context(p['project_id'],doc['canvas_id'])
            if not doc.get('placement') or context['assembly_digest']!=doc['space']['context'].get('assembly_digest'):raise RevisionConflict('The assembly changed; revalidate character placement in Explore first.')
            if doc['revision']!=p.get('revision'):raise RevisionConflict('Conversation changed. Reopen it before sending.')
            # 名称/意图/修订可更新，消息和已验证局部位置不受影响。
            doc['space']=dict(context=context,binding_id=context['geometry_hash']);encounter.save(doc)
        value=encounter.chat(doc['encounter_id'],p)
        if self.pointer(p['project_id'])['revision']!=p.get('npc_revision') or self.pointer(p['project_id'])['active_encounter_id']!=doc['encounter_id']:raise RevisionConflict('Character changed while the reply was generated. The new character is unchanged.')
        # 不把来源已变更后的旧回答显示成当前空间对白。
        if self.context(p['project_id'],doc['canvas_id'])['assembly_digest']!=context['assembly_digest']:raise RevisionConflict('Assembly changed during inference; reload Explore.')
        return value
    def get(self,path,q):
        one=lambda key:q.get(key,[''])[0]
        if path=='/api/config':return dict(token='cookie-authorized',model=retrieval.MODEL)
        if path=='/api/library':return self.library(one('project'))
        if path=='/api/npc/status':return self.status(one('project'))
        if path=='/api/history':return [dict(request_id=v['request_id'],submitted=v['submitted'],created_at=v['created_at'],selected_image_id=v['selected_image_id']) for f in sorted((DATA/'results').glob('*.json'),key=lambda f:f.stat().st_mtime,reverse=True)[:30] for v in [json.loads(f.read_text())]]
        if path.startswith('/api/job/'):
            if path.split('/')[-1] not in JOBS:raise ValueError('Retrieval job unavailable; check Saved studies.')
            return JOBS[path.split('/')[-1]]
        if path.startswith('/api/result/'):return load_result(path.split('/')[-1])
        if path.startswith('/api/character-mask/'):return voxel.SAM.load_run(path.split('/')[-1])
        if path.startswith('/api/character/'):
            cid=path.split('/')[-1]
            if not re.fullmatch('[a-f0-9]{24}',cid):raise ValueError('Invalid character ID')
            f=DATA/'characters'/cid/'latest.json';return json.loads(f.read_text()) if f.exists() else None
        raise ValueError('Unknown character operation')
    def post(self,path,p):
        if path=='/api/npc/invite':return self.invite(p)
        if path=='/api/npc/remove':return self.remove(p)
        if path=='/api/npc/place':return self.place(p)
        if path=='/api/npc/chat':return self.chat(p)
        if path=='/api/retrieve':
            film=p.get('film_title','').strip();name=p.get('character_name','').strip()
            if not film or not name or max(len(film),len(name))>140:raise ValueError('Enter a film title and character name within 140 characters.')
            with self.lock:
                if any(j['status']=='running' for j in JOBS.values()):raise ValueError('Another character retrieval is running. Please wait.')
                identity=uuid.uuid4().hex;JOBS[identity]=dict(status='running',message='Retrieving public evidence…')
            def work():
                try:
                    value=retrieval.retrieve(film,name,identity,lambda msg:JOBS[identity].update(message=msg));save_result(value);JOBS[identity].update(status='complete',result=value,message='Ready for review')
                except Exception as e:JOBS[identity].update(status='error',message=str(e))
            threading.Thread(target=work,daemon=True).start();return dict(request_id=identity)
        if path=='/api/select':
            with self.lock:
                r=load_result(p.get('request_id',''));image=p.get('image_id')
                if image is not None and image not in [i['image_id'] for i in r['images']]:raise ValueError('Reference does not belong to this character study')
                r['selected_image_id']=image;save_result(r);return dict(selected_image_id=image)
        if path in ('/api/segment','/api/voxelise'):
            r=load_result(p.get('request_id',''))
            if r.get('selected_image_id')!=p.get('image_id'):raise ValueError('Reference changed; segment the selected image.')
            if path=='/api/segment':return voxel.segment(r,p)
            value=voxel.build(r,p)
            with self.lock:
                if load_result(r['request_id']).get('selected_image_id')!=value['image_id']:raise ValueError('Reference changed during generation')
                voxel.persist_asset(value)
            return value
        raise ValueError('Unknown character write operation')
    def resource(self,path):
        if path.startswith('/thumbnails/') and re.fullmatch(r'/thumbnails/[a-f0-9]{64}\.jpg',path):return (DATA/path.lstrip('/')).read_bytes(),'image/jpeg'
        if path.startswith('/character-assets/'):
            rel=path.removeprefix('/character-assets/')
            if not re.fullmatch(r'(sam/[a-f0-9]{64}/[0-9]+-(mask|cutout)\.png|references/[a-f0-9]{64}/reference\.png|characters/[a-f0-9]{24}/[a-f0-9]{24}/geometry\.json)',rel):raise ValueError('Invalid character asset path')
            return (DATA/rel).read_bytes(),'application/json' if rel.endswith('.json') else 'image/png'
        names={'/':'index.html','/app.js':'app.js','/character.js':'character.js','/library.js':'library.js','/style.css':'style.css','/placement.mjs':'placement.mjs','/runtime.mjs':'runtime.mjs','/runtime.css':'runtime.css'}
        if path not in names:raise ValueError('Unknown character resource')
        f=ROOT/'static'/names[path];return f.read_bytes(),'text/html' if f.suffix=='.html' else 'text/css' if f.suffix=='.css' else 'text/javascript'
