"""逐实例的人工空间规则；二维布局与三维参数分别保存，不声称像素重建。"""
import math
from copy import deepcopy
TYPES=('staircase','chair','sofa','side_table','christmas_tree','cabinet','window','column','bollard','door','arch','wall','floor','doorway')
RESOLUTIONS=(16,24,32,40)

def recommend(fragment):
    # 人工类别优先；泛类家具才参考名称中的语义词，支持编号、复数与组合标签。
    import re
    authored=fragment.get('authored',{})
    category=str(authored.get('architectural_category') or fragment.get('architectural_category','')).lower()
    name=str(authored.get('name','')).lower()
    def normalize(value):
        value=re.sub(r'(?<=[a-z])(?=\d)|(?<=\d)(?=[a-z])',' ',value)
        return re.sub(r'[^a-z]+',' ',value).strip()
    aliases={'stairs':'staircase','stair':'staircase','stairway':'staircase','bigstaircase':'staircase','big staircase':'staircase','archway':'arch','arches':'arch','doorway':'doorway','columns':'column','windows':'window','doors':'door','floors':'floor','walls':'wall','couch':'sofa','settee':'sofa','side table':'side_table','console table':'side_table','table':'side_table','christmas tree':'christmas_tree','tree':'christmas_tree'}
    category=normalize(category)
    if re.search(r'\bbollards?\b',name) and category in ('column','bollard','other'):return 'bollard'
    if category in aliases:return aliases[category]
    if category in TYPES:return category
    if re.search(r'\bbollards?\b',name) and category in ('column','other'):return 'bollard'
    if category not in ('furniture','other','', 'architectural structure','structure','plants','plant'):return None
    text=normalize(name)
    patterns=[('christmas_tree',r'\b(?:christmas tree|conifer|tree)\b'),('side_table',r'\b(?:side table|console table|end table|nightstand|table)\b'),('staircase',r'\b(?:bigstaircase|staircase|stairs|stairway|stair)\b'),('sofa',r'\b(?:sofa|couch|settee)\b'),('chair',r'\b(?:chair|armchair|wingback)\b'),('cabinet',r'\b(?:cabinet|cupboard|wardrobe|bookcase)\b'),('arch',r'\b(?:arch|arches|archway|arcade)\b'),('column',r'\b(?:column|columns|pillar|pillars)\b'),('window',r'\bwindows?\b'),('doorway',r'\bdoorways?\b'),('door',r'\bdoors?\b'),('wall',r'\bwalls?\b'),('floor',r'\bfloors?\b')]
    return next((kind for kind,pattern in patterns if re.search(pattern,text)),None)

def defaults(kind,fragment):
    # 真实切片纵横比只影响初始比例；深度与尺度仍是人工设计假设。
    w,h=fragment['base_size'];aspect=w/max(1,h)
    if kind=='chair':return dict(width=round(max(1.1,min(2.2,1.9*aspect*.8)),1),height=1.9,depth=1.35)
    if kind=='sofa':return dict(width=round(max(2.2,min(3.6,1.55*aspect)),2),height=1.25,depth=1.15)
    if kind=='side_table':return dict(width=round(max(.55,min(1.6,1.15*aspect)),2),height=1.15,depth=.65)
    if kind=='christmas_tree':return dict(width=round(max(1,min(2.5,2.8*aspect)),2),height=2.8,depth=round(max(1,min(2.5,2.8*aspect)),2))
    if kind=='staircase':return dict(width=round(max(2.6,min(6.2,3*aspect)),2),height=3,depth=6)
    if kind=='arch':return dict(width=round(max(2.4,min(8,5*aspect)),2),height=5,depth=.75)
    if kind=='cabinet':return dict(width=round(max(.7,min(3,2.4*aspect)),2),height=2.4,depth=.65)
    if kind=='window':return dict(width=round(max(.6,min(4,2.8*aspect)),2),height=2.8,depth=.35)
    if kind in ('column','bollard'):
        height=1.7 if kind=='bollard' else 4;width=round(max(.35,min(.85,height*aspect*.32)),2)
        return dict(width=width,height=height,depth=width)
    if kind=='door':return dict(width=round(max(.8,min(2,2.6*aspect)),2),height=2.6,depth=.35)
    if kind=='floor':return dict(width=4,height=.3,depth=3)
    return dict(width=3,height=3,depth=6 if kind=='staircase' else .6)

def prepare(state):
    nodes=state.setdefault('translation',{'nodes':{}})['nodes']
    for i,f in enumerate((state.get('montage') or {}).get('fragments',[])):
        if f['deleted'] or not f['assets'].get('mask'):continue
        kind=recommend(f)
        # 初始位置和尺寸是人工默认值，不从二维画布位置推断尺度或连通性。
        new_node=f['fragment_id'] not in nodes
        nodes.setdefault(f['fragment_id'],dict(instance_id=f['fragment_id'],source_id=f['source_scene_id'],
            library_fragment_id=f['authored']['attributes'].get('library_fragment_id',f['fragment_id']),
            type=kind,position=dict(x=i*4,y=0,z=0),rotation=dict(x=0,y=0,z=0),
            dimensions=defaults(kind,f),steps=12,density=3,supports={},resolution=24,rule_mode='auto',
            geometry_origin='authored procedural rule',texture_origin='source pixels inside confirmed SAM mask'))
        node=nodes[f['fragment_id']]
        if (new_node or node.get('type') is None) and kind=='staircase' and node.get('rule_mode','auto')=='auto':
            node.setdefault('assembly_profile','compact')
        # 旧的非空规则按手工覆盖保留；旧未支持项可采用新建议，既有变换不变。
        node.setdefault('rule_mode','manual' if node['type'] is not None else 'auto')
        # 旧项目保持变换；手动规则视为需保护的既有作者调整。
        node.setdefault('placement_intent','Boundary' if node['type']=='wall' else 'Freestanding')
        node.setdefault('transform_locked',False)
        node.setdefault('manual_transform',node.get('rule_mode')=='manual')
        node['recommended_type']=kind
        node['suggested_dimensions']=defaults(kind,f)
        if node['rule_mode']=='auto':node['type']=kind
    return nodes

def edit(state,payload):
    nodes=prepare(state);identity=payload['instance_id']
    active={f['fragment_id'] for f in (state.get('montage') or {}).get('fragments',[]) if not f['deleted'] and f['assets'].get('mask')}
    if identity not in active:raise ValueError('Choose an active confirmed SAM instance in Compose')
    previous=nodes[identity];value=payload['parameters']
    if not isinstance(value,dict) or value.get('type') not in (*TYPES,None):raise ValueError('Unsupported geometry rule')
    result=deepcopy(previous);result['type']=value['type']
    # 显式人工复核说明随规则保存，不改写来源名字或 SAM 类别。
    if 'rule_assignment_evidence' in value:
        evidence=value['rule_assignment_evidence']
        if not isinstance(evidence,str) or len(evidence)>500:raise ValueError('Invalid rule assignment evidence')
        result['rule_assignment_evidence']=evidence
    intent=value.get('placement_intent',previous.get('placement_intent','Freestanding'))
    if intent not in ('Wall-bound','Freestanding','Boundary'):raise ValueError('Invalid placement intent')
    locked=value.get('transform_locked',previous.get('transform_locked',False))
    manual=value.get('manual_transform',previous.get('manual_transform',False))
    if type(locked) is not bool or type(manual) is not bool:raise ValueError('Invalid transform protection')
    if not payload.get('generated') and any(value.get(k)!=previous.get(k) for k in ('position','rotation','dimensions')):manual=True
    result.update(placement_intent=intent,transform_locked=locked,manual_transform=manual)
    for key,axes,bounds in [('position',('x','y','z'),(-100,100)),('rotation',('x','y','z'),(-360,360)),('dimensions',('width','height','depth'),(.1,30))]:
        data=value.get(key)
        if not isinstance(data,dict) or set(data)!=set(axes):raise ValueError('Invalid '+key)
        for axis in axes:
            v=data[axis]
            if type(v) not in (int,float) or not math.isfinite(v) or not bounds[0]<=v<=bounds[1]:raise ValueError('Invalid '+key+' '+axis)
        result[key]=deepcopy(data)
    steps=value.get('steps',12)
    if type(steps) is not int or not 4<=steps<=32:raise ValueError('Stairs require 4–32 steps')
    result['steps']=steps
    resolution=value.get('resolution',previous.get('resolution',24))
    if type(resolution) is not int or resolution not in RESOLUTIONS:raise ValueError('Unsupported voxel resolution')
    mode=value.get('rule_mode','manual' if value['type']!=previous['type'] else previous.get('rule_mode','manual'))
    if mode not in ('auto','manual'):raise ValueError('Invalid rule mode')
    result.update(resolution=resolution,rule_mode=mode)
    # 新参数是增量选项；旧项目缺省时保留原值，不改写已有三维变换。
    density=value.get('density',previous.get('density',3))
    if type(density) is not int or not 0<=density<=5:raise ValueError('Spatial density must be 0–5')
    supports=value.get('supports',previous.get('supports',{}))
    if not isinstance(supports,dict) or len(supports)>32:raise ValueError('Invalid supporting structures')
    import re
    for key,override in supports.items():
        if not re.fullmatch(r'ground|landing|passage|lintel|(?:passage_wall|stair_wall)_-?1|column_-?1_[0-4]',key) or not isinstance(override,dict):raise ValueError('Unknown supporting structure')
        if set(override)-set(('enabled','x','y','z','w','h','d')):raise ValueError('Invalid support parameter')
        for axis,v in override.items():
            if axis=='enabled':
                if type(v) is not bool:raise ValueError('Invalid support visibility')
            elif type(v) not in (int,float) or not math.isfinite(v) or not ((.01<=v<=100) if axis in ('w','h','d') else (-100<=v<=100)):raise ValueError('Invalid support dimension or position')
    result.update(density=density,supports=deepcopy(supports));nodes[identity]=result
