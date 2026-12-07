"""中文说明：在独立目录整理学术提交，原项目只读；不复制图片、模型或私人项目。"""
from pathlib import Path
import os,json,hashlib,shutil,csv,re,collections
BASE=Path('/Users/wudi/Documents/Codex/2026-11-03/referenced-chatgpt-conversation-this-is-an')
CANON=Path('/Users/wudi/Desktop/skills/Fragments_of_Cinema')
OUT=BASE/'outputs/Fragments_of_Cinema_GitHub_Submission'
if OUT.exists():raise SystemExit('Submission directory already exists; refusing to overwrite')
OUT.mkdir(); manifest=[]; excluded=[]; notebook_changes=[]
CODE={'.py','.js','.mjs','.cjs','.ts','.tsx','.jsx','.html','.css','.scss','.ipynb','.sh','.command','.toml','.ini','.cfg','.yaml','.yml','.glsl','.vert','.frag','.bat','.ps1'}
PRUNE={'.git','.codex','.agents','.venv','venv','env','node_modules','__pycache__','.ipynb_checkpoints','Backups','backups','checkpoints','cache','caches','.cache','logs','validation','validation_output','validation_outputs','screenshots'}
SKIP_ROOTS={'Final_Recovery_Audit','Freeze_20261125','Fragments_of_Cinema_Class_Datasets','Fragments_of_Cinema_GitHub_Submission'}
CONFIG={'project_config.json','benchmark-lock.json','world-benchmarks.json','catalog.json','package.json','package-lock.json','tsconfig.json','import-map.json'}
def sha(b):return hashlib.sha256(b).hexdigest()
def sanitize_notebook(data,name):
 j=json.loads(data); removed=0
 for c in j.get('cells',[]):
  removed+=len(c.get('outputs',[]));c.pop('attachments',None)
  if c.get('cell_type')=='code':c['outputs']=[];c['execution_count']=None
  c['metadata']={k:v for k,v in c.get('metadata',{}).items() if k in ('tags',)}
 j['metadata']={k:v for k,v in j.get('metadata',{}).items() if k in ('kernelspec','language_info')}
 notebook_changes.append({'path':name,'outputs_removed':removed,'attachments_and_execution_metadata_removed':True})
 return (json.dumps(j,ensure_ascii=False,indent=1)+'\n').encode()
def copy(p,dst,label):
 if p.is_symlink():return
 data=p.read_bytes();orig=sha(data);change='byte-identical'
 if p.suffix=='.ipynb':data=sanitize_notebook(data,str(dst));change='notebook outputs/attachments/metadata removed'
 target=OUT/dst;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(data);shutil.copymode(p,target)
 manifest.append({'source_group':label,'source_relative_path':str(p.relative_to(source_root)) if p.is_relative_to(source_root) else p.name,'repository_path':str(dst),'source_sha256':orig,'submission_sha256':sha(data),'bytes':len(data),'preparation':change})
def allowed(p):
 n=p.name
 if p.suffix=='.ipynb' and ('workshop' in n.lower()):return False
 return p.suffix.lower() in CODE or n in CONFIG or n.endswith('.schema.json') or n.lower().startswith(('license','copying','notice')) or (n.lower().startswith('requirements') and n.endswith('.txt')) or n in ('Makefile','Dockerfile','.gitignore') or (n=='README.md') or n=='spatial_vocabulary.csv' or (n.endswith('.json') and 'tests' in p.parts and 'fixtures' in p.parts)
def tree(src,dst,label):
 global source_root
 source_root=src
 if not src.exists():return
 for d,ds,fs in os.walk(src,followlinks=False):
  ds[:]=[x for x in ds if x not in PRUNE and not x.startswith(('FINAL_','PRE_')) and not (Path(d)/x).is_symlink()]
  for n in fs:
   p=Path(d)/n;rel=p.relative_to(src)
   if allowed(p):copy(p,dst/rel,label)
   elif p.suffix=='.ipynb':excluded.append({'source_group':label,'path':str(rel),'reason':'Tutor workshop notebook: redistribution permission not established'})
# 中文说明：保持生产目录结构；所有权重、私人导出和缓存目录均不进入公开副本。
for n in ['01_Project_Code','03_Notebooks','06_Research_and_Reports','09_Editable_Montage_Studio','10_Experiments']:
 tree(CANON/n,Path('production/Fragments_of_Cinema')/n,'accepted-production/'+n)
source_root=CANON
for p in CANON.iterdir():
 if p.is_file() and (p.suffix=='.command' or p.name=='project_config.json'):copy(p,Path('production/Fragments_of_Cinema')/p.name,'accepted-production/root')
# 中文说明：原始开发脚本和早期原型按原目录保留，避免漏掉手势、CLIP、YOLO 或 MCP 研究。
for p in sorted((BASE/'outputs').iterdir()):
 if p.is_dir() and p.name not in SKIP_ROOTS:tree(p,Path('research/original_development')/p.name,'original-development/'+p.name)
for p in sorted((BASE/'work').iterdir()):
 if p.is_dir() and p.name!='submission_preparation':tree(p,Path('research/work_versions')/p.name,'work-version/'+p.name)
other=Path('/Users/wudi/Documents/Codex/2026-11-03/cinematic-spatial-fragments-github-https-github')
for n in ['outputs','work']:tree(other/n,Path('research/early_web_gesture')/n,'early-web-gesture/'+n)
for task,label in [('task-b-build-the-editable-cinematic','original_montage_studio'),('task-a-build-the-fragments-of','original_archive')]:
 p=Path('/Users/wudi/Documents/Codex/2026-11-18')/task/'outputs';tree(p,Path('research')/label,label)
# 中文说明：只发布来源清单；原始电影和角色图像及图像衍生资产不复制。
D=OUT/'data/manifests';D.mkdir(parents=True)
def redact_paths(x):
 if isinstance(x,dict):return {k:redact_paths(v) for k,v in x.items() if k not in ('response_headers',)}
 if isinstance(x,list):return [redact_paths(v) for v in x]
 if isinstance(x,str) and x.startswith('/Users/'):return '[local-only]/'+Path(x).name
 return x
for stem,src in [('panoramas_candidates',BASE/'outputs/Panoramas_of_Cinema_Archive_Study/data/candidates.jsonl'),('panoramas_images',BASE/'outputs/Panoramas_Cinematic_Images/metadata/images.jsonl')]:
 rows=[redact_paths(json.loads(l)) for l in src.read_text().splitlines() if l.strip()]
 (D/(stem+'.jsonl')).write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in rows))
for src,name in [(CANON/'02_Datasets/Cinematic_Frames/metadata.csv','cinematic_50.csv'),(CANON/'02_Datasets/Architectural_References/metadata.csv','architecture_20.csv'),(CANON/'02_Datasets/Spatial_Descriptions/spatial_descriptions.csv','spatial_descriptions_20.csv')]:
 with src.open(encoding='utf-8-sig') as f:reader=csv.DictReader(f);rows=[redact_paths(row) for row in reader];fields=reader.fieldnames
 with (D/name).open('w',encoding='utf-8',newline='') as f:w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
# 中文说明：Three.js 的 MIT 版权声明必须随库文件一起保留。
for p in OUT.rglob('*'):
 if p.is_file() and 'vendor' in p.parts and p.name.startswith('three'):
  lic=p.parent/'LICENSE'
  if not lic.exists():raise RuntimeError('Three.js license absent: '+str(p))
(OUT/'submission').mkdir()
(OUT/'submission/SOURCE_MANIFEST.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2))
(OUT/'submission/NOTEBOOK_PREPARATION.json').write_text(json.dumps(notebook_changes,ensure_ascii=False,indent=2))
(OUT/'submission/WITHHELD_NOTEBOOKS.json').write_text(json.dumps(excluded,ensure_ascii=False,indent=2))
shutil.copy2(__file__,OUT/'submission/build_submission.py')
print(json.dumps({'directory':str(OUT),'collected_files':len(manifest),'scripts_notebooks':sum(Path(x['repository_path']).suffix in {'.py','.js','.mjs','.cjs','.ts','.tsx','.jsx','.ipynb','.sh','.command','.ps1','.bat'} for x in manifest),'notebooks':len(notebook_changes),'withheld_notebooks':len(excluded),'size_bytes':sum(p.stat().st_size for p in OUT.rglob('*') if p.is_file())},indent=2))
