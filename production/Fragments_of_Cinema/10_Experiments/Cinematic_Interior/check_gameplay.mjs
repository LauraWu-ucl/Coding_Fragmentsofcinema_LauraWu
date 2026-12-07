// 只验证独立实验的通路、楼梯、碰撞与尺度，不运行主项目测试集。
import fs from 'node:fs/promises';
import path from 'node:path';
import os from 'node:os';
import {fileURLToPath,pathToFileURL} from 'node:url';
import assert from 'node:assert/strict';
import {makeGroup,voxelBoxes,move,gravity,blocked,HEIGHT} from '../../01_Project_Code/hybrid_shell/static/translate/navigation.mjs';
const here=path.dirname(fileURLToPath(import.meta.url)),root=path.resolve(here,'../..'),tmp=await fs.mkdtemp(path.join(os.tmpdir(),'foc-interior-'));
try{
 const config=JSON.parse(await fs.readFile(path.join(root,'project_config.json'),'utf8'));
 const geometry=(await fs.readFile(path.join(root,'01_Project_Code/hybrid_shell/static/translate/geometry.mjs'),'utf8')).replace("'/reference-world/world.mjs'",JSON.stringify(pathToFileURL(path.join(config.prototypes.single_world,'dist/world.mjs')).href));await fs.writeFile(path.join(tmp,'geometry.mjs'),geometry);
 const layoutCode=(await fs.readFile(path.join(here,'layout.mjs'),'utf8')).replace("'/shared/geometry.mjs'",JSON.stringify(pathToFileURL(path.join(tmp,'geometry.mjs')).href));await fs.writeFile(path.join(tmp,'layout.mjs'),layoutCode);
 const sem=(await fs.readFile(path.join(root,'01_Project_Code/hybrid_shell/static/translate/semantic.mjs'),'utf8')).replace("'./chair-benchmark.mjs'",JSON.stringify(pathToFileURL(path.join(root,'10_Experiments/Semantic_Voxel_Chair/chair.mjs')).href));await fs.writeFile(path.join(tmp,'semantic.mjs'),sem);
 const {makeLayout}=await import(pathToFileURL(path.join(tmp,'layout.mjs'))),{buildSemantic}=await import(pathToFileURL(path.join(tmp,'semantic.mjs')));const layout=makeLayout();
 assert.equal(layout.boxes.length,new Set(layout.boxes.map(b=>b.id)).size);const groups=[makeGroup('shell',{position:{x:0,y:0,z:0},rotation:{x:0,y:0,z:0}},layout.boxes)];
 for(const f of layout.furniture){const boxes=Object.values(buildSemantic({...f,type:f.kind,resolution:32}).parts).flatMap(c=>voxelBoxes(c,'barrier'));groups.push(makeGroup(f.id,f,boxes));if(f.kind==='chair')assert(f.dimensions.height<=HEIGHT*1.05);}
 const world={groups};let p={...layout.spawn};assert(!blocked(world,p.x,p.y,p.z));
 const walk=(dx,dz,n)=>{for(let i=0;i<n;i++){p=move(world,p,dx,dz);p=gravity(world,p,1/60);}};
 walk(0,-.025,316);assert(p.z<-4.2&&p.grounded);walk(.025,0,112);assert(Math.abs(p.x-2.8)<.04);walk(0,-.025,195);assert(Math.abs(p.y-1.6)<.001&&p.grounded);
 walk(-.025,0,132);assert(p.x<-.45&&Math.abs(p.y-1.6)<.001);walk(.025,0,132);walk(0,.025,195);assert(Math.abs(p.y)<.001&&p.grounded);
 p={...layout.spawn,z:5.8};walk(-.025,0,500);assert(p.x>-4.7&&p.x<-4.5);assert(blocked(world,0,3,2));const chair=layout.furniture[0];assert(blocked(world,chair.position.x,.15,chair.position.z));
 console.log('PASS · doorway traversal; full stair ascent, gallery crossing and descent; wall/furniture/ceiling collision; safe spawn; consistent chair/human scale; unique assembly IDs.');
}finally{await fs.rm(tmp,{recursive:true,force:true});}
