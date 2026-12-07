"""中文说明：只做提交包静态完整性检查；不运行应用、不请求网络或改动生产项目。"""
from pathlib import Path
import ast,collections,hashlib,json,re,shutil,subprocess,sys
ROOT=Path(__file__).resolve().parents[1]
SCRIPTS={'.py','.js','.mjs','.cjs','.ts','.tsx','.jsx','.ipynb','.sh','.command','.ps1','.bat'}
PROHIBITED={'.pt','.pth','.ckpt','.safetensors','.onnx','.gguf','.bin','.npz','.npy','.pkl','.pickle','.png','.jpg','.jpeg','.webp','.gif','.mp4','.mov','.webm','.obj','.glb','.blend','.zip'}
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def run():
 files=[p for p in ROOT.rglob('*') if p.is_file() and not any(x in p.relative_to(ROOT).parts for x in ['.git','.venv','.local_runtime','node_modules','__pycache__'])]
 errors=[];secret_hits=[];imports=collections.Counter();js_aliases=[];syntax_checked=0
 patterns={'private_key':r'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----','openai':r'\bsk-(?:proj-)?[A-Za-z0-9_-]{20,}','github':r'\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}','huggingface':r'\bhf_[A-Za-z0-9]{24,}','aws':r'\b(?:AKIA|ASIA)[A-Z0-9]{16}\b','google':r'\bAIza[A-Za-z0-9_-]{30,}'}
 node=shutil.which('node');js_hashes=set();js_failures=[]
 for p in files:
  rel=str(p.relative_to(ROOT));s=p.read_text(errors='replace')
  if p.suffix.lower() in PROHIBITED:errors.append('Excluded media/model/archive format: '+rel)
  if p.stat().st_size>10*1024*1024:errors.append('File above 10 MiB: '+rel)
  for name,pat in patterns.items():
   for match in re.finditer(pat,s):secret_hits.append({'path':rel,'kind':name,'line':s.count('\n',0,match.start())+1})
  if re.search(r'data:image/[^;]+;base64,[A-Za-z0-9+/]{100,}',s):errors.append('Embedded raster payload: '+rel)
  if p.suffix=='.py':
   try:
    tree=ast.parse(s);syntax_checked+=1
    for n in ast.walk(tree):
     if isinstance(n,ast.Import):imports.update(a.name.split('.')[0] for a in n.names)
     elif isinstance(n,ast.ImportFrom) and n.module:imports.update([n.module.split('.')[0]])
   except SyntaxError as e:errors.append(f'Python syntax: {rel}:{e.lineno}: {e.msg}')
  if p.suffix=='.ipynb':
   try:
    n=json.loads(s)
    for c in n.get('cells',[]):
     if c.get('outputs') or c.get('attachments') or c.get('execution_count') is not None:errors.append('Uncleared notebook: '+rel)
   except ValueError:errors.append('Invalid notebook JSON: '+rel)
  elif p.suffix in {'.json','.jsonl'}:
   try:
    if p.suffix=='.jsonl':[json.loads(x) for x in s.splitlines() if x.strip()]
    else:json.loads(s)
   except ValueError:errors.append('Invalid JSON: '+rel)
  if p.suffix in {'.js','.mjs','.cjs'}:
   if node and digest(p) not in js_hashes:
    js_hashes.add(digest(p));result=subprocess.run([node,'--input-type=module','--check'],input=s,text=True,capture_output=True)
    if result.returncode:js_failures.append({'path':rel,'error':result.stderr[-600:]})
   for ref in re.findall(r'''(?:from\s*|import\s*)["'](\.[^"']+)["']''',s):
    if not (p.parent/ref).exists():js_aliases.append({'path':rel,'reference':ref,'status':'Requires server route/import-map or omitted historical asset; review'})
 manifest=json.loads((ROOT/'submission/SOURCE_MANIFEST.json').read_text())
 for item in manifest:
  p=ROOT/item['repository_path']
  if not p.is_file() or digest(p)!=item['submission_sha256']:errors.append('Source manifest mismatch: '+item['repository_path'])
 data=ROOT/'data/manifests';candidates=[json.loads(l) for l in (data/'panoramas_candidates.jsonl').read_text().splitlines()];media=[json.loads(l) for l in (data/'panoramas_images.jsonl').read_text().splitlines()]
 if len(candidates)!=400 or len({x['record_id'] for x in candidates})!=400 or {x['record_id'] for x in candidates}!={x['record_id'] for x in media}:errors.append('400-frame record consistency failed')
 for p in files:
  if 'vendor' in p.parts and p.name.startswith('three') and not (p.parent/'LICENSE').exists():errors.append('Missing Three.js licence: '+str(p.relative_to(ROOT)))
 errors+=['Secret-like content: '+x['path'] for x in secret_hits]
 if js_failures:errors+=['JavaScript syntax: '+x['path'] for x in js_failures]
 # 中文说明：允许复用已逐文件绑定哈希的 V8 只解析结果，不执行 JavaScript。
 js_check='Node not found; not performed' if not node else f'{len(js_hashes)} unique scripts parsed'
 saved_js=ROOT/'submission/JAVASCRIPT_SYNTAX_CHECK.json'
 if not node and saved_js.exists():
  evidence=json.loads(saved_js.read_text());current={str(p.relative_to(ROOT)):digest(p) for p in files if p.suffix in {'.js','.mjs','.cjs'}}
  if evidence.get('status')=='PASS' and evidence.get('source_sha256')==current:js_check=f"{evidence['javascript_files']} files / {evidence['unique_sources_checked']} unique sources parsed by Node V8; hashes matched"
  else:errors.append('JavaScript syntax evidence is stale or failed')
 report={'status':'PASS' if not errors else 'FAIL','scope':'static submission audit only; no production or inference tests','file_count':len(files),'script_and_notebook_count':sum(p.suffix in SCRIPTS for p in files),'unique_script_and_notebook_hashes':len({digest(p) for p in files if p.suffix in SCRIPTS}),'notebooks':sum(p.suffix=='.ipynb' for p in files),'python_files_syntax_checked':syntax_checked,'javascript_syntax_check':js_check,'javascript_syntax_failures':js_failures,'source_manifest_entries_verified':len(manifest),'large_files_over_1MiB':[{ 'path':str(p.relative_to(ROOT)),'bytes':p.stat().st_size} for p in files if p.stat().st_size>1024**2],'logical_bytes':sum(p.stat().st_size for p in files),'secret_pattern_hits':secret_hits,'source_imports':dict(imports),'relative_js_references_requiring_routes_or_assets':js_aliases,'panoramas_records':len(candidates),'panoramas_film_ids':len({x['film_id'] for x in candidates}),'errors':errors,'limitations':['No clean-machine install or media/model restoration tested','No services started, stopped or modified','Pattern-based secret scan is not a guarantee; author review required','Tutor workshop redistribution permission unresolved; notebooks withheld','Original project-code licensing and GitHub visibility require author approval']}
 (ROOT/'submission/VERIFICATION_REPORT.json').write_text(json.dumps(report,indent=2))
 print(json.dumps({k:report[k] for k in ['status','file_count','script_and_notebook_count','notebooks','python_files_syntax_checked','javascript_syntax_check','source_manifest_entries_verified','logical_bytes','panoramas_records','panoramas_film_ids','errors']},indent=2));return bool(errors)
if __name__=='__main__':sys.exit(run())
