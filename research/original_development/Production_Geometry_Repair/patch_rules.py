# 扩展生产语义规则；受保护原型、来源像素和用户二维编辑保持只读。
from pathlib import Path
H=Path('/Users/wudi/Desktop/skills/Fragments_of_Cinema/01_Project_Code/hybrid_shell')
p=H/'translation.py';s=p.read_text().replace("TYPES=('staircase','chair','cabinet'","TYPES=('staircase','chair','sofa','side_table','christmas_tree','cabinet'")
a=s.index('def recommend(');b=s.index('\ndef defaults',a)
s=s[:a]+'''def recommend(fragment):
    # 人工类别优先；泛类家具才参考名称中的语义词，支持编号、复数与组合标签。
    import re
    authored=fragment.get('authored',{})
    category=str(authored.get('architectural_category') or fragment.get('architectural_category','')).lower()
    name=str(authored.get('name','')).lower()
    def normalize(value):
        value=re.sub(r'(?<=[a-z])(?=\\d)|(?<=\\d)(?=[a-z])',' ',value)
        return re.sub(r'[^a-z]+',' ',value).strip()
    aliases={'stairs':'staircase','stair':'staircase','stairway':'staircase','bigstaircase':'staircase','big staircase':'staircase','archway':'arch','arches':'arch','doorway':'doorway','columns':'column','windows':'window','doors':'door','floors':'floor','walls':'wall','couch':'sofa','settee':'sofa','side table':'side_table','console table':'side_table','table':'side_table','christmas tree':'christmas_tree','tree':'christmas_tree'}
    category=normalize(category)
    if category in aliases:return aliases[category]
    if category in TYPES:return category
    if re.search(r'\\bbollards?\\b',name) and category in ('column','other'):return 'bollard'
    if category not in ('furniture','other','', 'architectural structure','structure','plants','plant'):return None
    text=normalize(name)
    patterns=[('christmas_tree',r'\\b(?:christmas tree|conifer|tree)\\b'),('side_table',r'\\b(?:side table|console table|end table|nightstand|table)\\b'),('staircase',r'\\b(?:bigstaircase|staircase|stairs|stairway|stair)\\b'),('sofa',r'\\b(?:sofa|couch|settee)\\b'),('chair',r'\\b(?:chair|armchair|wingback)\\b'),('cabinet',r'\\b(?:cabinet|cupboard|wardrobe|bookcase)\\b'),('arch',r'\\b(?:arch|arches|archway|arcade)\\b'),('column',r'\\b(?:column|columns|pillar|pillars)\\b'),('window',r'\\bwindows?\\b'),('doorway',r'\\bdoorways?\\b'),('door',r'\\bdoors?\\b'),('wall',r'\\bwalls?\\b'),('floor',r'\\bfloors?\\b')]
    return next((kind for kind,pattern in patterns if re.search(pattern,text)),None)
''' + s[b:]
s=s.replace("if kind=='cabinet':return", "if kind=='sofa':return dict(width=round(max(2.2,min(3.6,1.55*aspect)),2),height=1.25,depth=1.15)\n    if kind=='side_table':return dict(width=round(max(.55,min(1.6,1.15*aspect)),2),height=1.15,depth=.65)\n    if kind=='christmas_tree':return dict(width=round(max(1,min(2.5,2.8*aspect)),2),height=2.8,depth=round(max(1,min(2.5,2.8*aspect)),2))\n    if kind=='staircase':return dict(width=round(max(2.6,min(6.2,3*aspect)),2),height=3,depth=6)\n    if kind=='arch':return dict(width=round(max(2.4,min(8,5*aspect)),2),height=5,depth=.75)\n    if kind=='cabinet':return")
s=s.replace("height=1.7 if kind=='bollard' else 3;width=round(max(.35,min(1.4,height*aspect)),2)","height=1.7 if kind=='bollard' else 4;width=round(max(.35,min(.85,height*aspect*.32)),2)")
p.write_text(s)
p=H/'static/translate/semantic.mjs';s=p.read_text().replace("['chair','cabinet'","['chair','sofa','side_table','christmas_tree','cabinet'")
s=s.replace("if(type==='cabinet'){",'''// 家具为独立语义部件的实心体素，不把原掩膜空洞挤出到三维。
 if(type==='sofa'){
  if(y<.15&&a>.32&&a<.46&&b>.25&&b<.44)return 'feet';
  if(y>=.14&&y<.4&&a<.47&&b<.44)return 'base';
  if(y>=.39&&y<.54&&a<.37&&z>-.27&&z<.44)return 'seat';
  if(y>=.4&&y<.96&&a<.46&&z<-.25&&z>-.46)return 'backrest';
  if(y>=.38&&y<.79&&a>.36&&a<.49&&z>-.3&&z<.45)return 'armrests';
 }else if(type==='side_table'){
  if(y>.88&&a<.5&&b<.5)return 'tabletop';
  if(y>.64&&y<=.88&&a<.46&&b<.43)return z>.27?'drawer':'apron';
  if(y>.02&&y<=.65&&a>.29&&a<.46&&b>.27&&b<.44)return 'legs';
 }else if(type==='christmas_tree'){
  if(y<.16&&Math.hypot(x,z)<.075)return 'trunk';
  if(y>=.1&&y<.98){const tier=Math.floor((y-.1)/.18),base=.1+tier*.18,radius=(.98-y)*.52+.025+Math.max(0,.07-(y-base)*.4);if(Math.hypot(x,z)<radius)return y>.81?'crown':Math.floor(y*10)%2?'branches':'foliage';}
 }else if(type==='cabinet'){''')
p.write_text(s)
p=H/'semantic_colors.py';s=p.read_text();s=s.replace(" 'chair':CHAIR_REGIONS,",""" 'chair':CHAIR_REGIONS,
 # 采样区域只约定源图上的部件位置；每个颜色仍核验为真实蒙版内的原始 RGB。
 'sofa':{'feet':(0,.85,1,1),'base':(.1,.68,.9,.95),'seat':(.15,.4,.85,.75),'backrest':(.14,.05,.86,.4),'armrests':(0,.15,.22,.8)},
 'side_table':{'tabletop':(0,0,1,.15),'drawer':(.15,.12,.85,.32),'apron':(.1,.15,.9,.35),'legs':(0,.35,1,1)},
 'christmas_tree':{'trunk':(.35,.86,.65,1),'crown':(.3,0,.7,.25),'branches':(.05,.3,.95,.85),'foliage':(.1,.2,.9,.85)},""");p.write_text(s)
p=H/'assembly.py';s=p.read_text();s=s.replace("MAPPING='montage-plan-v1:","MAPPING='montage-plan-v2 (authored perspective-depth interpretation; no metric reconstruction):")
s=s.replace("canvas=montage['canvas'];ordered=[]",'''canvas=montage['canvas'];ordered=[]
    # 重复柱列的浅透视画面可展开深度，保持两侧及相对偏移；明确记录人工投影假设。
    columns=[f for f in montage['fragments'] if not f['deleted'] and nodes.get(f['fragment_id'],{}).get('type')=='column']
    depth_factor=1.0
    if len(columns)>=4:
        sx=max(f['position']['x'] for f in columns)-min(f['position']['x'] for f in columns)
        sy=max(f['position']['y'] for f in columns)-min(f['position']['y'] for f in columns)
        depth_factor=round(min(3,max(1,sx/max(80,sy)/2.5)),4)''')
s=s.replace("scale=max(.35,min(3,f['base_size'][1]*abs(f['scale']['y'])/480));base=translation.defaults(n['type'],f)","scale=max(.35,min(3,f['base_size'][1]*abs(f['scale']['y'])/480));base=translation.defaults(n['type'],f)\n        if n['type']=='arch':scale=max(1.05,scale)")
s=s.replace("(f['position']['y']-canvas['height']/2)/160)),5))","(f['position']['y']-canvas['height']/2)/160*depth_factor)),5))")
s=s.replace("n['rotation']=pos(0,angle,0);ordered.append(n)",'''n['rotation']=pos(0,angle,0)
        if n['type']=='staircase':
            # 人体尺度与可爬踏步限制只用于显式再生成；锁定和手工变换在上方已跳过。
            n['dimensions']['height']=min(4.2,max(2.4,n['dimensions']['height']))
            n['dimensions']['width']=min(8,max(2.6,n['dimensions']['width']))
            n['dimensions']['depth']=min(9,max(5.4,n['dimensions']['depth']))
            n['steps']=max(12,min(32,math.ceil(n['dimensions']['height']/.24)))
        ordered.append(n)''')
s=s.replace("if n['type'] in ('chair','cabinet','column','bollard','staircase'):","if n['type'] in ('chair','sofa','side_table','christmas_tree','cabinet','column','bollard','staircase'):")
s=s.replace("'mapping':MAPPING}","'mapping':MAPPING,'depth_interpretation':{'factor':depth_factor,'origin':'Authored perspective-depth expansion for repeated column groups; not metric recovery'}}")
# 自动更新派生落台，不改手工落台；与原型相同的默认尺寸保持原值。
s=s.replace("w=8.2,h=.44*h/3", "w=max(8.2,n['dimensions']['width']+.8),h=.44*h/3")
s=s.replace("if sid not in a['supports']:","if sid not in a['supports'] or (a['supports'][sid].get('generated_by')=='stair-rule' and not n.get('manual_transform') and not n.get('transform_locked')):",1)
s=s.replace("deepcopy(n['rotation']),replaces=dict(owner=source_id,part='landing'))", "deepcopy(n['rotation']),generated_by='stair-rule',replaces=dict(owner=source_id,part='landing'))")
p.write_text(s)
p=H/'static/translate/geometry.mjs';s=p.read_text().replace("if(b.id.startsWith('stair_')", "// 宽楼梯保持落台不窄于梯段；标准 7875 参数逐项不变。\n   if(b.id==='landing')next.w=Math.max(b.w,w+.8);\n   if(b.id.startsWith('stair_')",1);p.write_text(s)
p=H/'static/translate/app.js';s=p.read_text().replace("'staircase','chair','cabinet'","'staircase','chair','sofa','side_table','christmas_tree','cabinet'");p.write_text(s)
# 独立画布重命名复用既有事务与修订，不重排空间或改写构图。
p=H/'state.py';s=p.read_text().replace('elif action=="rename":','''elif action=="rename_canvas":
                    if not canvas_state.enabled(state):raise ValueError('Spatial canvas project required')
                    title=payload.get('title','').strip();identity=payload.get('canvas_id')
                    if not 1<=len(title)<=200:raise ValueError('Canvas title must contain 1–200 characters')
                    canvas_state.commit(state);canvas=next((c for c in state['canvases'] if c['canvas_id']==identity),None)
                    if canvas is None:raise ValueError('Unknown spatial canvas')
                    canvas['title']=title
                    if canvas['state'].get('montage'):canvas['state']['montage']['title']=title
                    canvas_state.project(state)
                elif action=="rename":''',1);p.write_text(s)
print('Production rules patched; user project still unchanged')
