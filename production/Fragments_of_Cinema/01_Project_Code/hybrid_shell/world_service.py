"""生产项目到受保护世界生成器的只读适配；不调用示例预设、不写回用户项目。"""
from pathlib import Path
from functools import lru_cache
from collections import OrderedDict,Counter
import hashlib,json,types,re
ROOT=Path(__file__).resolve().parents[2]
BENCH=ROOT/'10_Experiments/Cinematic_World_Generator'

@lru_cache(maxsize=1)
def approved():
    # 所有已批准基准在独立清单中锁定；加载时检查源码，不在基准目录写字节码。
    hashes=json.loads((Path(__file__).parent/'world-benchmarks.json').read_text())
    for filename,digest in hashes.items():
        if hashlib.sha256(Path(filename).read_bytes()).hexdigest()!=digest:raise ValueError('Protected benchmark changed: '+Path(filename).name)
    module=types.ModuleType('approved_world_runtime');module.__file__=str(BENCH/'server.py')
    exec(compile((BENCH/'server.py').read_bytes(),str(BENCH/'server.py'),'exec'),module.__dict__)
    return module

class WorldService:
    def __init__(self,store):
        self.store=store;self.cache=OrderedDict();self.colors={};self.surfaces={}
    def input(self,project_id,revision=None):
        document=self.store.read(project_id)
        if revision is not None and document['revision']!=revision:
            from state import RevisionConflict
            raise RevisionConflict('Project changed. Reload Explore from the main workflow.')
        digest=hashlib.sha256(json.dumps(document,sort_keys=True).encode()).hexdigest();key=(project_id,digest)
        if key in self.cache:self.cache.move_to_end(key);return self.cache[key]
        # 新装配必须覆盖当前实例，防止旧空壳被误当成成功生成的世界。
        if document['state'].get('translation',{}).get('architectural_assembly'):
            from workflow import assessment
            report=assessment(document['state'])
            if report['missing'] or report['extra']:raise ValueError('Saved assembly is out of date. Return to Compose and Continue to Translate to update active instances.')
        engine=approved();state=document['state'];instances=[];assets={};warnings=[];films=[]
        fragments=(state.get('montage') or {}).get('fragments',[])
        for f in sorted(fragments,key=lambda f:(f['layer_order'],f['fragment_id'])):
            if f['deleted']:continue
            if not f['assets'].get('mask'):
                warnings.append(f['authored']['name']+': full frame / segmentation pending, not translated');continue
            node=state.get('translation',{}).get('nodes',{}).get(f['fragment_id']);kind=node.get('type') if node else None
            if kind not in (*engine.REGIONS,'staircase'):
                warnings.append(f['authored']['name']+': save a supported Translate rule first');continue
            binaries=engine.verified_assets(document,f);fid=f['authored']['attributes'].get('library_fragment_id',f['fragment_id']);source=f['source_scene_id'];film=f['source_derived']['film_provenance'].get('film_title','Unverified film title')
            if film not in films:films.append(film)
            asset=dict(fragment_id=fid,source_id=source,name=f['authored']['name'],rule=kind,film=film,provenance=f['source_derived']['film_provenance'],urls={role:'/world/media/'+f['assets'][role]['sha256'] for role in ('source','mask','cutout')},hashes={role:f['assets'][role]['sha256'] for role in ('source','mask','cutout')})
            color_key=tuple(asset['hashes'][role] for role in ('source','mask','cutout'))+(kind,)
            if color_key not in self.colors:
                if kind=='staircase':
                    preferred=json.loads((engine.WORLD/'assets/source.json').read_text());box=preferred['texture_crop'] if preferred['id']==source and preferred['mask_sha256']==asset['hashes']['mask'] else None
                    binary=engine.patch(binaries[0],binaries[1],box);sha=hashlib.sha256(binary).hexdigest();engine.TEXTURES[sha]=binary;self.colors[color_key]={'tread_url':'/world/texture/'+sha}
                else:self.colors[color_key]=engine.palette(*binaries,f,kind)
            asset.update(self.colors[color_key])
            # 建筑面材只取确认蒙版内部；无证据时共享渲染器使用中性作者材料。
            if state.get('translation',{}).get('architectural_assembly'):
                patch_key=color_key[:3]+('patch',)
                if patch_key not in self.colors:
                    binary=engine.patch(binaries[0],binaries[1],None);patch_sha=hashlib.sha256(binary).hexdigest();engine.TEXTURES[patch_sha]=binary;self.colors[patch_key]='/world/texture/'+patch_sha
                asset['texture_patch_url']=self.colors[patch_key]
            assets[f['fragment_id']]=asset
            instances.append(dict(instance_id=f['fragment_id'],fragment_id=fid,source_id=source,type=kind,compose={k:f[k] for k in ('position','scale','rotation','base_size','layer_order')},translate=node,name=f['authored']['name'],film=film))
        if not instances:raise ValueError('No supported saved SAM instances. Add confirmed fragments in Compose, then save their rules in Translate. No demo assets were substituted.')
        # 仅用当前项目中占比最高的来源作公共建筑材质；每个物件仍使用自己的原始像素。
        counts=Counter(a['source_id'] for a in assets.values());dominant=max(counts,key=counts.get);first=next(a for a in assets.values() if a['source_id']==dominant);sha=first['hashes']['source']
        if sha not in self.surfaces:
            samples=engine.surface_samples(engine.MEDIA[sha][0]);self.surfaces[sha]={role:{**sample,'url':'/world'+sample['url'],'source_id':dominant} for role,sample in samples.items()}
        if len(films)>1:warnings.append('Mixed-source project assembly. Separate film-world transitions and inter-film corridors are not implemented.')
        result=dict(canvas_id=state.get('active_canvas_id') or state.get('active_world_id') or 'single:'+project_id,architectural_assembly=state.get('translation',{}).get('architectural_assembly'),placement_plan=({'version':2,**state['translation']['generation']} if state.get('translation',{}).get('generation') else None),schema='cinematic-world-input/1',world=state.get('active_world_id') or project_id,world_id=state.get('active_world_id'),film=' / '.join(films),films=films,project_title=state['title'],project_id=project_id,revision=document['revision'],input_sha256=digest,instances=instances,assets=assets,surfaces=self.surfaces[sha],connections=(state.get('montage') or {}).get('connections',[]),saved_supports=state.get('translation',{}).get('assembly',{}),warnings=warnings,policy=dict(upper_gallery=True,minimum_clear_width=1.4),rights='Existing local educational source permissions only; no publication rights implied')
        self.cache[key]=result
        while len(self.cache)>6:self.cache.popitem(last=False)
        return result
    def binary(self,path):
        engine=approved();kind,digest=path.removeprefix('/world/').split('/',1)
        if not re.fullmatch('[a-f0-9]{64}',digest):raise ValueError('Invalid content-addressed asset')
        if kind=='media':return engine.MEDIA[digest]
        if kind=='texture':return engine.TEXTURES[digest],'image/png'
        raise ValueError('Unknown world asset')
    def static(self,path):
        engine=approved();local=Path(__file__).parent/'static/world'
        own={'/world/':local/'index.html','/world/app.js':local/'app.js','/world/shared-scene.mjs':local/'shared-scene.mjs','/world/architectural-runtime.mjs':local/'architectural-runtime.mjs','/world/placement-planner.mjs':local/'placement-planner.mjs','/world/assembly.mjs':local/'assembly.mjs','/world/interaction-contract.mjs':local/'interaction-contract.mjs'}
        shared={'/world/approved-assembly.mjs':BENCH/'assembly.mjs','/world/route-checks.mjs':BENCH/'route-checks.mjs','/world/controller.mjs':ROOT/'10_Experiments/Cinematic_Interior/controller.mjs','/world/benchmark.css':ROOT/'10_Experiments/Cinematic_Interior/style.css',**{k:v for k,v in engine.SHARED.items() if k.startswith(('/shared/','/vendor/'))}}
        p=own.get(path) or shared.get(path)
        if p is None:return None
        return p.read_bytes(),'text/html' if p.suffix=='.html' else 'text/css' if p.suffix=='.css' else 'text/javascript'
