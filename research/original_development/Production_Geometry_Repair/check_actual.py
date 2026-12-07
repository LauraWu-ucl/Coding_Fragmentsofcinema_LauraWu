# 对修订 51 的只读副本检查真实素材、规则和编辑保护，不写正式项目。
import sys,json,hashlib
from copy import deepcopy
from pathlib import Path
H=Path('/Users/wudi/Desktop/skills/Fragments_of_Cinema/01_Project_Code/hybrid_shell');sys.path.insert(0,str(H));import translation,assembly
from semantic_colors import palette
B=Path(Path(__file__).with_name('backup.txt').read_text());doc=json.loads((B/'05_Exports/Hybrid_Projects/b2eeb85d-33f5-4853-80e3-51bf0d5539a5/project.json').read_text());out=[]
for c in doc['state']['canvases']:
 s=deepcopy(c['state']);old=deepcopy(s);translation.prepare(s)
 for f in s['montage']['fragments']:
  if f['deleted']:continue
  n=s['translation']['nodes'][f['fragment_id']]
  if f['authored']['name']=='staircase' and c['title']=='Mixed-film workshop':n.update(type='arch',rule_mode='manual',rule_assignment_evidence='Reviewed cutout shows a vaulted arch; original name/category retained.')
  if f['authored']['name']=='cabinet':n.update(type='side_table',rule_mode='manual',rule_assignment_evidence='Reviewed slim table with legs and top; source name retained.')
 assembly.generate(s,True);a=s['translation']['architectural_assembly'];assert not a['unsupported'];assert not a['constraints']['edit_validation']['errors'];assert s['montage']==old['montage']
 for k,n in old['translation']['nodes'].items():
  if n.get('manual_transform') or n.get('transform_locked'):
   for key in ['position','rotation','dimensions']:assert n[key]==s['translation']['nodes'][k][key],(k,key)
 again=deepcopy(s);assembly.generate(again,True);assert again['translation']==s['translation'],'Non-idempotent regeneration: '+c['title']
 # 颜色和透明掩膜核验沿用生产函数；不下载或重采样源文件。
 for f in s['montage']['fragments']:
  if f['deleted']:continue
  n=s['translation']['nodes'][f['fragment_id']]
  if n['type']!='staircase':
   p=palette(*[Path(f['assets'][role]['original_path']).read_bytes() for role in ['source','mask','cutout']],f,n['type']);assert all(len(v['rgb'])==576 for v in p['palettes'].values())
 out.append(dict(canvas_id=c['canvas_id'],title=c['title'],state=s));print(c['title'],len(a['instances']),'rules',[(i['name'],i['node']['type']) for i in a['instances']])
Path(__file__).with_name('candidate_canvases.json').write_text(json.dumps(out,indent=2));print('Composition / lock / regeneration / source-pixel checks passed')
