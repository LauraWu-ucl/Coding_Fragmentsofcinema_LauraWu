// 只在临时文件中适配浏览器导入路径，正式素材与原型代码保持只读。
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import {fileURLToPath,pathToFileURL} from 'node:url';
import path from 'node:path';
import os from 'node:os';
import * as nav from '../static/translate/navigation.mjs';
import {wallCells,outsideOpenings} from '../static/translate/assembly.mjs';
const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'../../..');
const config=JSON.parse(await fs.readFile(path.join(root,'project_config.json'),'utf8'));
const temporary=await fs.mkdtemp(path.join(os.tmpdir(),'foc-explore-'));
try{
 const worldPath=path.join(config.prototypes.single_world,'dist/world.mjs');
 let text=await fs.readFile(path.join(root,'01_Project_Code/hybrid_shell/static/translate/geometry.mjs'),'utf8');
 await fs.writeFile(path.join(temporary,'geometry.mjs'),text.replace("'/reference-world/world.mjs'",JSON.stringify(pathToFileURL(worldPath).href)));
 text=await fs.readFile(path.join(root,'01_Project_Code/hybrid_shell/static/translate/semantic.mjs'),'utf8');
 await fs.writeFile(path.join(temporary,'semantic.mjs'),text.replace("'./chair-benchmark.mjs'",JSON.stringify(pathToFileURL(path.join(root,'10_Experiments/Semantic_Voxel_Chair/chair.mjs')).href)));
 const {boxesFor}=await import(pathToFileURL(path.join(temporary,'geometry.mjs'))),{buildSemantic}=await import(pathToFileURL(path.join(temporary,'semantic.mjs')));
 const pose={position:{x:0,y:0,z:0},rotation:{x:0,y:0,z:0}};
 const group=(id,boxes,node=pose)=>nav.makeGroup(id,node,boxes);
 const floor={x:0,y:-.15,z:0,w:20,h:.3,d:20,role:'support'};
 const player=(x=0,y=0,z=4)=>({x,y,z,grounded:true,vy:0});
 const walk=(w,p,x,z,n=300)=>{for(let i=0;i<n;i++){p=nav.move(w,p,x,z);p=nav.gravity(w,p,1/60);}return p;};
 // 实墙和家具都是障碍，斜向实例使用局部坐标检查。
 let w={groups:[group('floor',[floor]),group('wall',[{x:0,y:1.5,z:0,w:8,h:3,d:.3,role:'barrier'}])]};
 let p=walk(w,player(),0,-.05);assert(p.z>.30);assert(p.y===0);
 const rotated={position:{x:0,y:0,z:0},rotation:{x:0,y:45,z:0}};w.groups[1]=group('wall',[{x:0,y:1.5,z:0,w:8,h:3,d:.3,role:'barrier'}],rotated);p=walk(w,player(),0,-.05);assert(p.z>.3);
 // 门框保留真正中空区域，低门槛作为可跨越表面。
 const doorway={...pose,type:'doorway',dimensions:{width:3,height:3,depth:.4},resolution:24};const volume=buildSemantic(doorway),db=[];
 for(const [part,cells]of Object.entries(volume.parts))db.push(...nav.voxelBoxes(cells,part==='threshold'?'support':'barrier'));
 w={groups:[group('floor',[floor]),group('door',db)]};p=walk(w,player(),0,-.05,130);assert(p.z<-2);assert(p.grounded);
 // 原始 7875 楼梯必须由同一碰撞参数到达落台和走廊。
 const node={...pose,type:'staircase',steps:12,density:3,supports:{},dimensions:{width:3,height:3,depth:6}};
 w={groups:[group('stairs',boxesFor(node))],spawnHints:[{x:0,y:0,z:7.4}]};p=nav.spawn(w);assert.equal(p.z,7.4);p=walk(w,p,0,-.04,520);assert(Math.abs(p.y-3)<.001);assert(p.z<-12);assert(p.grounded);
 // 改变落台位置后通行不能继续误用旧碰撞体。
 const broken=boxesFor({...node,supports:{landing:{enabled:false}}});w={groups:[group('stairs',broken)]};p=walk(w,player(0,0,2),0,-.04,220);assert(p.y<2.99||p.z>-5.5);
 // 显式桥接地板使用作者连接的旋转矩阵；没有桥接时应离开支撑面。
 const fa={x:0,y:-.15,z:0,w:4,h:.3,d:4,role:'support'},fb={...fa,x:8};
 const bridge={position:{x:4,y:0,z:0},rotation:{x:0,y:90,z:0}};
 w={groups:[group('a',[fa]),group('b',[fb]),group('passage',[{x:0,y:-.12,z:0,w:1.4,h:.24,d:4,role:'support'}],bridge)]};p=walk(w,player(0,0,0),.04,0,200);assert(Math.abs(p.y)<.001);assert(p.x>7.9);assert(p.grounded);
 // 重力落到楼板，空场景或过窄空间拒绝生成虚假出生点。
 w={groups:[group('floor',[floor])]};p={...player(0,2,0),grounded:false};for(let i=0;i<100;i++)p=nav.gravity(w,p,1/60);assert.equal(p.y,0);assert(p.grounded);assert.equal(nav.spawn({groups:[]}),null);
 // 真实跨影片项目：重复实例、墙孔和作者楼板使用与 Translate 相同的数据。
 const project=JSON.parse(await fs.readFile(path.join(root,'05_Exports/Hybrid_Projects/fe711490-61ad-4a69-b0d9-0ce6b6ce236d/project.json'),'utf8'));
 // 从实际保存的窗墙关系计算局部孔洞，不依赖临时文件或固定测试快照。
 const hints={openings:{}};const saved=project.state.translation;
 for(const r of Object.values(saved.assembly?.relationships||{})){
  if(!r.enabled||r.kind!=='window_in_wall')continue;const n=saved.nodes[r.from],wall=saved.assembly.supports[r.to]||saved.nodes[r.to];if(!n||!wall||wall.removed)continue;
  const a=wall.rotation.y*Math.PI/180,dx=n.position.x-wall.position.x,dz=n.position.z-wall.position.z,clearance=Math.max(...Object.values(n.dimensions))/((n.resolution||24)*2)+.025;
  if(Math.abs(Math.sin(a)*dx+Math.cos(a)*dz)>.1)continue;
  (hints.openings[r.to]??=[]).push({x:Math.cos(a)*dx-Math.sin(a)*dz,y:n.position.y+n.dimensions.height/2-wall.position.y,width:n.dimensions.width+2*clearance,height:n.dimensions.height+2*clearance});
 }
 const groups=[];for(const f of project.state.montage.fragments){if(f.deleted||!f.assets.mask)continue;const n=project.state.translation.nodes[f.fragment_id];if(!n?.type)continue;let boxes=[];
  if(n.type==='staircase')boxes=boxesFor(n);else for(const [part,raw]of Object.entries(buildSemantic(n).parts)){const cells=n.type==='wall'?raw.filter(c=>outsideOpenings(c,hints.openings[f.fragment_id]||[])):raw;boxes.push(...nav.voxelBoxes(cells,n.type==='floor'||n.type==='doorway'&&part==='threshold'?'support':'barrier'));}groups.push(group(f.fragment_id,boxes,n));
 }
 for(const s of Object.values(project.state.translation.assembly.supports)){if(s.removed)continue;const boxes=s.kind==='wall'?wallCells(s.dimensions,hints.openings[s.support_id]||[]):[{x:0,y:0,z:0,w:s.dimensions.width,h:s.dimensions.height,d:s.dimensions.depth}];groups.push(group(s.support_id,boxes.map(b=>({...b,role:s.kind==='wall'?'barrier':'support'})),s));}
 w={groups};p=nav.spawn(w);assert(p&&p.grounded);assert.equal(groups.length,8);assert(!nav.blocked(w,p.x,p.y,p.z));const chair=project.state.translation.nodes['instance:3c3b24f1-6a79-456b-a8b0-b21efe6d34ba'];assert(nav.blocked(w,chair.position.x,.2,chair.position.z));
 // 改动几何并重新构建，碰撞坐标跟随实例，而不是缓存旧布局。
 const shifted=structuredClone(chair);shifted.position.x+=6;const chairGroup=groups.find(g=>g.identity===chair.instance_id),changed=group(chair.instance_id,chairGroup.boxes,shifted);assert(!nav.blocked({groups:[changed]},chair.position.x,.2,chair.position.z));assert(nav.blocked({groups:[changed]},shifted.position.x,.2,shifted.position.z));
 console.log('PASS: wall/furniture collision, rotated instances, doorway passage, 7875 stair/landing traversal, gravity, missing floor, actual cross-film geometry, independent instances and edited collision rebuild.');
}finally{await fs.rm(temporary,{recursive:true,force:true});}
