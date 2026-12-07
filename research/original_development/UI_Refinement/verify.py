# 仅核对界面控件与受保护文件，不运行生成器或修改项目数据。
from pathlib import Path
from html.parser import HTMLParser
import json,hashlib,datetime,shutil
R=Path('/Users/wudi/Desktop/skills/Fragments_of_Cinema');B=sorted((R/'08_Documentation/Backups').glob('B3_ACCEPTED_BEFORE_UI_*'))[-1]
class IDs(HTMLParser):
 def __init__(self):super().__init__();self.ids=[]
 def handle_starttag(self,t,attrs):
  for k,v in attrs:
   if k=='id':self.ids.append(v)
def ids(p):
 a=IDs();a.feed(p.read_text());return a.ids
checks={}
for old,new in [(B/'hybrid_static/index.html',R/'01_Project_Code/hybrid_shell/static/index.html'),(B/'studio_static/index.html',R/'09_Editable_Montage_Studio/integration/static/index.html'),(B/'hybrid_static/translate/index.html',R/'01_Project_Code/hybrid_shell/static/translate/index.html'),(B/'hybrid_static/connected/index.html',R/'01_Project_Code/hybrid_shell/static/connected/index.html'),(B/'hybrid_static/world/index.html',R/'01_Project_Code/hybrid_shell/static/world/index.html')]:
 before,after=ids(old),ids(new);checks[str(new.relative_to(R))]={'missing_controls':sorted(set(before)-set(after)),'duplicate_ids':sorted({x for x in after if after.count(x)>1})}
protected=json.loads((B/'protected.json').read_text());changed=[p for p,h in protected.items() if not Path(p).exists() or hashlib.sha256(Path(p).read_bytes()).hexdigest()!=h]
assert not changed,changed
assert all(not v['missing_controls'] and not v['duplicate_ids'] for v in checks.values()),checks
C=R/'08_Documentation/Backups'/('B3_UI_REFINED_'+datetime.datetime.now().strftime('%Y%m%d_%H%M%S'));C.mkdir()
files=[]
for base,dest in [(B/'hybrid_static',R/'01_Project_Code/hybrid_shell/static'),(B/'studio_static',R/'09_Editable_Montage_Studio/integration/static')]:
 for old in base.rglob('*'):
  if not old.is_file():continue
  p=dest/old.relative_to(base)
  if p.exists() and p.read_bytes()!=old.read_bytes():
   relative=p.relative_to(R);target=C/relative;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,target);files.append(str(relative))
report={'rollback':str(B),'refined_checkpoint':str(C),'changed_files':files,'control_checks':checks,'protected_files_checked':len(protected),'protected_files_changed':changed,'scope':'Presentation only; no generation, persistence, collision or project data changes.'}
(C/'UI_CHECKS.json').write_text(json.dumps(report,indent=2));Path('outputs/UI_Refinement/RESULT.json').write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
