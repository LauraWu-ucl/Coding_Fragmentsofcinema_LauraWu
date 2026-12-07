"""中文说明：只检查隔离副本的关键依赖与文件，不启动服务、不推理、不生成资产。"""
from pathlib import Path
import json,os,importlib.util,sys
repo=Path(__file__).resolve().parents[1];root=repo/'.local_runtime/Fragments_of_Cinema';issues=[]
if not (root/'project_config.json').exists():
 print('No private runtime prepared. Read REPRODUCIBILITY.md; source submission itself is valid.');sys.exit(2)
cfg=json.loads((root/'project_config.json').read_text());ds=cfg['primary_dataset']
for key in ['metadata_index','media_index','media_root','dataset_root']:
 if not Path(ds[key]).exists():issues.append('Missing '+key+': '+str(ds[key]))
if Path(ds['metadata_index']).exists() and Path(ds['media_index']).exists():
 a=[json.loads(l) for l in Path(ds['metadata_index']).read_text().splitlines() if l.strip()];b=[json.loads(l) for l in Path(ds['media_index']).read_text().splitlines() if l.strip()]
 if len(a)!=ds['expected_records'] or {x['record_id'] for x in a}!={x['record_id'] for x in b}:issues.append('Archive identity/count mismatch')
 for x in b:
  if not (Path(ds['dataset_root'])/x['local_image_path']).is_file():issues.append('Missing image '+x['record_id'])
for relative in ['09_Editable_Montage_Studio/fixtures/catalog.json','10_Experiments/Cinematic_World_Generator/benchmark-lock.json']:
 if not (root/relative).exists():issues.append('Missing startup data '+relative)
world=Path(cfg['prototypes']['single_world'])
for relative in ['dist/vendor/three.module.js','dist/vendor/three.core.min.js','dist/world.mjs','dist/assets/source.json']:
 if not (world/relative).exists():issues.append('Missing renderer/benchmark asset '+relative)
for name in ['numpy','PIL','requests','bs4','torch','ultralytics']:
 if importlib.util.find_spec(name) is None:issues.append('Missing Python module '+name)
checkpoint=Path(os.environ.get('CSM_SAM',str(Path.home()/'Downloads/sam2.1_b.pt')))
if not checkpoint.is_file():issues.append('SAM checkpoint unavailable; set CSM_SAM')
print(json.dumps({'scope':'static preflight; not a functional acceptance test','issues':issues,'entry_port':cfg['hybrid']['port']},indent=2));sys.exit(bool(issues))
