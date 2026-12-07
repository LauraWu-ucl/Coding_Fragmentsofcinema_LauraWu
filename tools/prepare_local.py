"""中文说明：只在被 Git 忽略的隔离副本调整路径；不写入原项目、不下载或启动服务。"""
from pathlib import Path
import argparse,json,shutil,hashlib,os
REPO=Path(__file__).resolve().parents[1]
def hashfile(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 ap=argparse.ArgumentParser(description=__doc__)
 ap.add_argument('--project-assets',type=Path,required=True)
 ap.add_argument('--archive-root',type=Path)
 ap.add_argument('--include-saved-projects',action='store_true')
 ap.add_argument('--hybrid-port',type=int,default=18990)
 ap.add_argument('--archive-port',type=int,default=18880)
 ap.add_argument('--studio-port',type=int,default=17883)
 ap.add_argument('--plan',action='store_true',help='Only inspect source paths and print plan; write nothing')
 a=ap.parse_args();private=a.project_assets.expanduser().resolve()
 if not (private/'project_config.json').is_file():ap.error('Private asset installation must contain project_config.json')
 cfg=json.loads((private/'project_config.json').read_text());ports=[a.hybrid_port,a.archive_port,a.studio_port]
 if len(set(ports))!=3 or any(p<1024 or p>65535 for p in ports):ap.error('Choose three distinct unprivileged ports')
 if set(ports)&{8890,8880,7883}:ap.error('Use isolated ports; original production ports are protected by this preparation tool')
 archive=(a.archive_root or Path(cfg['primary_dataset']['dataset_root'])).expanduser().resolve()
 runtime=REPO/'.local_runtime';root=runtime/'Fragments_of_Cinema'
 plan={'source':str(private),'runtime':str(root),'archive':str(archive),'ports':ports,'include_private_projects':a.include_saved_projects,'required_missing':[str(p) for p in [archive/'metadata/images.jsonl',archive/'images',Path(cfg['primary_dataset']['metadata_index'])] if not p.exists()]}
 if a.plan:print(json.dumps(plan,indent=2));return
 if runtime.exists():ap.error('.local_runtime already exists; preserve or rename it before preparing another copy')
 if not archive.exists():ap.error('Permitted private archive not found; no automatic download is performed')
 # 中文说明：先复制提交源代码，私人资产仅放在忽略目录；生产源保持只读。
 shutil.copytree(REPO/'production/Fragments_of_Cinema',root,symlinks=True)
 for name in ['02_Datasets','04_Model_Assets']+(['05_Exports'] if a.include_saved_projects else []):
  if (private/name).exists():shutil.copytree(private/name,root/name,symlinks=False,dirs_exist_ok=True)
 (root/'05_Exports').mkdir(exist_ok=True)
 # 中文说明：还原基准实验的私有贴片/来源配置，但不复制旧检查点。
 source_ext={'.py','.js','.mjs','.cjs','.html','.css','.md','.command'}
 for top in ['09_Editable_Montage_Studio/fixtures','10_Experiments']:
  for d,ds,fs in os.walk(private/top):
   ds[:]=[x for x in ds if x not in ['checkpoints','Backups','__pycache__']]
   for n in fs:
    p=Path(d)/n
    if p.suffix in source_ext or p.name=='benchmark-lock.json':continue
    dst=root/p.relative_to(private);dst.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,dst)
 mapping={str(private):str(root)}
 # 中文说明：外部代码基准复制到隔离目录；原始 400 张媒体仍以只读路径引用。
 for key,folder in [('single_world','Fragments_of_Cinema_Playable'),('multi_world','Fragments_of_Cinema_Multi_Fragment'),('archive_A','Fragments_of_Cinema_Archive_Interface')]:
  old=Path(cfg['prototypes'][key]).expanduser().resolve();dst=runtime/'external'/folder
  if old.exists():shutil.copytree(old,dst,symlinks=False,ignore=shutil.ignore_patterns('__pycache__','checkpoints','Backups','node_modules'))
  else:shutil.copytree(REPO/'research/original_development'/folder,dst)
  mapping[str(old)]=str(dst);cfg['prototypes'][key]=str(dst)
 # 中文说明：只替换隔离副本中的明确旧根路径，记录每项差异供检查。
 rewrites=[]
 for p in runtime.rglob('*'):
  if not p.is_file() or p.suffix not in {'.py','.js','.mjs','.html','.css','.json','.command'}:continue
  try:old=p.read_text()
  except UnicodeError:continue
  new=old
  for before,after in sorted(mapping.items(),key=lambda x:-len(x[0])):new=new.replace(before,after)
  if new!=old:p.write_text(new);rewrites.append({'path':str(p.relative_to(runtime)),'kind':'local path relocation','before_sha256':hashlib.sha256(old.encode()).hexdigest(),'after_sha256':hashfile(p)})
 cfg['canonical_project_root']=str(root)
 cfg['primary_dataset'].update(dataset_root=str(archive),media_root=str(archive/'images'),media_index=str(archive/'metadata/images.jsonl'))
 cfg['archive']['port']=a.archive_port;cfg['prototypes']['montage_port']=a.studio_port;cfg['hybrid']['port']=a.hybrid_port
 (root/'project_config.json').write_text(json.dumps(cfg,indent=2))
 start=root/'01_Project_Code/hybrid_shell/start_workflow.py';s=start.read_text()
 for old,new in [('8890',str(a.hybrid_port)),('8880',str(a.archive_port)),('7883',str(a.studio_port))]:s=s.replace(old,new)
 start.write_text(s)
 # 中文说明：原始校验清单不改；重定位副本生成独立哈希，不能冒充原发布版本。
 for rel in ['01_Project_Code/hybrid_shell/world-benchmarks.json','10_Experiments/Cinematic_World_Generator/benchmark-lock.json']:
  p=root/rel;value=json.loads(p.read_text())
  def refresh(x):
   if isinstance(x,dict):
    for k,v in list(x.items()):
     if isinstance(v,str) and len(v)==64:
      target=Path(k) if Path(k).is_absolute() else root/'10_Experiments/Cinematic_Interior'/k
      if target.is_file():x[k]=hashfile(target)
     else:refresh(v)
  refresh(value);p.write_text(json.dumps(value,indent=2))
 for d,ds,fs in os.walk(private/'01_Project_Code',followlinks=False):
  ds[:]=[n for n in ds if n not in ['__pycache__','cache']]
  for n in ds+fs:
   p=Path(d)/n
   if p.is_symlink():
    dst=root/p.relative_to(private)
    if not dst.exists() and not dst.is_symlink():dst.parent.mkdir(parents=True,exist_ok=True);dst.symlink_to(os.readlink(p))
 (runtime/'PREPARATION_RECORD.json').write_text(json.dumps({'plan':plan,'path_mapping':mapping,'rewrites':rewrites,'scope':'derived private runtime only; original frozen source unmodified'},indent=2))
 print('Prepared private isolated copy. Review tools/check_local.py before starting services.')
 print('python '+str(start));print('URL: http://127.0.0.1:'+str(a.hybrid_port)+'/')
if __name__=='__main__':main()
