"""从已保存且完整的装配生成隔离测试项目；不编辑任何原项目或复制媒体。"""
from pathlib import Path
from copy import deepcopy
from datetime import datetime,timezone
import sys,json,uuid,hashlib
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
sys.path[:0]=[str(ROOT/'01_Project_Code'),str(ROOT/'01_Project_Code/hybrid_shell')]
import canvas_state,workflow
from state import ProjectStore
from project_data import ProjectData

def prepare():
    folder=ROOT/'05_Exports/Hybrid_Projects';backup=ROOT/'08_Documentation/Backups'/('multi_space_A_'+datetime.now().strftime('%Y%m%d_%H%M%S'));backup.mkdir(parents=True)
    # 记录所有原文件，便于证明此次实验没有改写接受版本和项目历史。
    files=list(folder.rglob('*.json'))+list((ROOT/'01_Project_Code/hybrid_shell').rglob('*.py'))
    (backup/'original_hashes.json').write_text(json.dumps({str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in files}))
    candidates=[];seen=set()
    for path in sorted(folder.glob('*/project.json')):
        d=json.loads(path.read_text());s=d['state']
        if s['title'].startswith('Milestone A ·'):continue
        views=s.get('canvases') or [dict(canvas_id=w['world_id'],title=w['film_title'],state=w['state']) for w in s.get('film_worlds',[])] or [dict(canvas_id=None,title=s['title'],state=s)]
        for c in views:
            t=c['state'];a=t.get('translation',{}).get('architectural_assembly')
            if not a or a['geometry_hash'] in seen:continue
            full={**deepcopy(s),**deepcopy(t)}
            r=workflow.assessment(full)
            if r['missing'] or r['extra'] or r['errors'] or not r['supported'] or r['needs_update']:continue
            seen.add(a['geometry_hash']);kinds={i['node']['type'] for i in a['instances'] if i.get('active',True)}
            candidates.append(dict(project_id=d['project_id'],canvas_id=c['canvas_id'],revision=d['revision'],state=full,title=c['title'],kinds=kinds,area=sum(r['w']*r['d'] for r in a['rooms'])))
    chosen=[];kinds=set()
    while len(chosen)<3:
        options=[c for c in candidates if c not in chosen]
        if not options:raise ValueError('Need three complete saved assemblies')
        pick=max(options,key=lambda c:(len(c['kinds']-kinds),c['area']));chosen.append(pick);kinds|=pick['kinds']
    data=ProjectData();store=ProjectStore(folder,data,None);doc=store.create('Milestone A · isolated three-space test')
    sources={};fragments={};evidence={};canvases=[];lineage=[]
    for index,c in enumerate(chosen):
        state=c['state'];shared=state.get('project_assets',{});local=canvas_state.local(state);montage=local.get('montage') or {};needed={f['source_scene_id'] for f in montage.get('fragments',[])}
        catalog=shared.get('fragments',state.get('extraction',{}).get('fragments',{}));scenes=shared.get('sources',state.get('scenes',{}))
        for source in needed:
            record=deepcopy(scenes[source]);previous=sources.setdefault(source,record)
            if previous['image_reference']['sha256']!=record['image_reference']['sha256']:raise ValueError('Conflicting source pixels')
        for f in montage.get('fragments',[]):
            if not f['assets'].get('mask'):continue
            fid=f['authored']['attributes'].get('library_fragment_id',f['fragment_id'])
            if fid in catalog:
                record=deepcopy(catalog[fid]);previous=fragments.setdefault(fid,record)
                if previous['mask']['mask_sha256']!=record['mask']['mask_sha256']:raise ValueError('Conflicting confirmed mask')
            else:canvas_state.merge_records(evidence,{fid:canvas_state.evidence(f)},'mask evidence')
        cid='canvas:'+str(uuid.uuid4());canvases.append(dict(canvas_id=cid,title='Test space '+str(index+1)+' · '+c['title'],state=local));lineage.append(dict(test_canvas_id=cid,source_project_id=c['project_id'],source_canvas_id=c['canvas_id'],source_revision=c['revision'],geometry_hash=local['translation']['architectural_assembly']['geometry_hash']))
    selected=[i for i in sources if i in data.records]
    s=store.empty_state(doc['state']['title']);s.update(canvas_schema=canvas_state.SCHEMA,project_assets=dict(selection=selected,sources=sources,fragments=fragments,mask_evidence=evidence),canvases=canvases,active_canvas_id=canvases[0]['canvas_id'],test_fixture=dict(origin='Cloned existing saved assemblies; no new generation',lineage=lineage))
    canvas_state.validate_envelope(s);canvas_state.project(s);doc['state']=s
    store.write(store.folder(doc['project_id'])/'revisions/00000000.json',dict(state=s));store.write(store.folder(doc['project_id'])/'project.json',doc)
    report=dict(project_id=doc['project_id'],lineage=lineage,protection_manifest=str(backup/'original_hashes.json'))
    (HERE/'test-project.json').write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
if __name__=='__main__':prepare()
