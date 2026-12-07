// 聚焦两个实际输入的生成、来源、重复实例和可走路径，不运行主项目全套回归。
import fs from 'node:fs/promises';import os from 'node:os';import path from 'node:path';import {fileURLToPath,pathToFileURL} from 'node:url';import assert from 'node:assert/strict';
import {makeGroup,voxelBoxes} from '../../01_Project_Code/hybrid_shell/static/translate/navigation.mjs';
const here=path.dirname(fileURLToPath(import.meta.url)),root=path.resolve(here,'../..'),tmp=await fs.mkdtemp(path.join(os.tmpdir(),'foc-generated-'));
try{
 const config=JSON.parse(await fs.readFile(path.join(root,'project_config.json'),'utf8'));const nav=pathToFileURL(path.join(root,'01_Project_Code/hybrid_shell/static/translate/navigation.mjs')).href;
 let text=await fs.readFile(path.join(root,'01_Project_Code/hybrid_shell/static/translate/geometry.mjs'),'utf8');await fs.writeFile(path.join(tmp,'geometry.mjs'),text.replace("'/reference-world/world.mjs'",JSON.stringify(pathToFileURL(path.join(config.prototypes.single_world,'dist/world.mjs')).href)));
 text=await fs.readFile(path.join(here,'assembly.mjs'),'utf8');await fs.writeFile(path.join(tmp,'assembly.mjs'),text.replace("'/shared/geometry.mjs'",JSON.stringify(pathToFileURL(path.join(tmp,'geometry.mjs')).href)));
 text=await fs.readFile(path.join(root,'01_Project_Code/hybrid_shell/static/translate/semantic.mjs'),'utf8');await fs.writeFile(path.join(tmp,'semantic.mjs'),text.replace("'./chair-benchmark.mjs'",JSON.stringify(pathToFileURL(path.join(root,'10_Experiments/Semantic_Voxel_Chair/chair.mjs')).href)));
 text=await fs.readFile(path.join(here,'route-checks.mjs'),'utf8');await fs.writeFile(path.join(tmp,'routes.mjs'),text.replace("'/shared/navigation.mjs'",JSON.stringify(nav)));
 const {assemble}=await import(pathToFileURL(path.join(tmp,'assembly.mjs'))),{buildSemantic}=await import(pathToFileURL(path.join(tmp,'semantic.mjs'))),{checkRoutes}=await import(pathToFileURL(path.join(tmp,'routes.mjs')));const output={};
 for(const name of ['belle','shining']){
  const response=await fetch('http://127.0.0.1:8897/api/world?world='+name);assert(response.ok);const input=await response.json(),before=JSON.stringify(input),layout=assemble(input);assert.equal(JSON.stringify(input),before);assert.deepEqual(layout,assemble(input));assert.equal(layout.boxes.length,new Set(layout.boxes.map(b=>b.id)).size);
  assert.deepEqual(layout.instances.filter(n=>n.origin==='confirmed-film-fragment').map(n=>n.id),input.instances.map(n=>n.instance_id));
  const renamed={...structuredClone(input),film:'Unrelated title',world:'unrelated'};assert.deepEqual(assemble(renamed).boxes,layout.boxes);
  const pose={position:{x:0,y:0,z:0},rotation:{x:0,y:0,z:0}},groups=[makeGroup('shell',pose,layout.boxes),makeGroup('trim',pose,layout.decorations.filter(d=>d.solid))];
  for(const art of layout.artworks){const a=art.rotation,b={x:art.x,y:art.y,z:art.z,w:Math.abs(Math.cos(a))*(art.width+.16)+Math.abs(Math.sin(a))*.11,h:art.width*.6+.16,d:Math.abs(Math.sin(a))*(art.width+.16)+Math.abs(Math.cos(a))*.11,role:'barrier'};groups.push(makeGroup('art',pose,[b]));}
  for(const n of layout.instances.filter(n=>n.origin==='confirmed-film-fragment'&&n.type!=='staircase')){const volume=buildSemantic(n),boxes=Object.entries(volume.parts).flatMap(([part,c])=>voxelBoxes(c,n.type==='floor'||n.type==='doorway'&&part==='threshold'?'support':'barrier'));groups.push(makeGroup(n.id,n,boxes));}
  const validation=checkRoutes({groups},layout);assert(validation.valid,JSON.stringify(validation));output[name]={source_instances:input.instances.length,room_sizes:layout.rooms,origins:[...new Set(layout.instances.map(n=>n.origin))],routes:validation.results.map(r=>({label:r.label,valid:r.valid})),normalization:layout.manifest.normalization};
  if(name==='belle'){
   const shifted=structuredClone(input);shifted.instances[0].translate.position.x+=2;assert.notDeepEqual(assemble(shifted).boxes,layout.boxes);
   const repeated=structuredClone(input),copy=structuredClone(input.instances[0]);copy.instance_id+=':repeat';repeated.instances.push(copy);repeated.assets[copy.instance_id]=repeated.assets[input.instances[0].instance_id];const generated=assemble(repeated);assert.equal(generated.instances.filter(n=>n.origin==='confirmed-film-fragment').length,3);assert.equal(new Set(generated.instances.map(n=>n.id)).size,generated.instances.length);assert.notDeepEqual(generated.instances[0].position,generated.instances[2].position);
  }
 }
 await fs.writeFile('/tmp/foc-world-validation.json',JSON.stringify({status:'passed',checks:['same generator under renamed film title','deterministic output and unchanged input','real stable instance/source IDs','independent repeated instance','changed Translate pose changes geometry','room openings and staircase/landing routes with furniture and trim collision'],worlds:output},null,2));console.log(JSON.stringify(output,null,2));console.log('PASS: both source-driven worlds, provenance, repeat independence and primary circulation.');
}finally{await fs.rm(tmp,{recursive:true,force:true});}
