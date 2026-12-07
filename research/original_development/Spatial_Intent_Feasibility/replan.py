"""只重算本地确定性提案，复用已保存的真实 Ollama 输出。"""
from pathlib import Path
import json,hashlib
import prototype as p
r=json.loads((p.HERE/'results.json').read_text());doc=json.loads((p.HERE/'input_snapshot.json').read_text())
for v in r['results']:
 c=next(c for c in doc['state']['canvases'] if c['canvas_id']==v['context']['canvas_id']);v['proposal']=p.proposal(c,v['meaning'])
(p.HERE/'results.json').write_text(json.dumps(r,indent=2));assert hashlib.sha256(p.PROJECT.read_bytes()).hexdigest()==r['source_hash'];print('Production unchanged; model responses reused')
