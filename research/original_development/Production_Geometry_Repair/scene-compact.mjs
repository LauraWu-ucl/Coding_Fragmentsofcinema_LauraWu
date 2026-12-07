// Translate 与 Explore 只用此几何配方渲染、碰撞和材质实现，不再各自改写布局。
import * as T from 'file:///Users/wudi/Documents/Codex/2026-11-03/referenced-chatgpt-conversation-this-is-an/outputs/Fragments_of_Cinema_Playable/dist/vendor/three.module.js';
import {buildSemantic} from 'file:///Users/wudi/Documents/Codex/2026-11-03/referenced-chatgpt-conversation-this-is-an/outputs/Production_Geometry_Repair/semantic-test.mjs';
import {boxesFor} from 'file:///Users/wudi/Documents/Codex/2026-11-03/referenced-chatgpt-conversation-this-is-an/outputs/Production_Geometry_Repair/geometry-compact.mjs';
import {makeGroup,voxelBoxes,spawn,move,gravity,blocked} from 'file:///Users/wudi/Documents/Codex/2026-11-03/referenced-chatgpt-conversation-this-is-an/outputs/Production_Geometry_Repair/navigation-test.mjs';
export function recipes(a){
 const sources=a.instances.filter(i=>i.active!==false&&i.node.type).map(i=>{
  const n=i.node;let boxes=[],parts=null;
  if(n.type==='staircase')boxes=boxesFor(n).filter(b=>b.id!=='ground'&&!(a.suppressed_stair_parts?.[i.instance_id]||[]).includes(b.id));
  else{parts=buildSemantic(n).parts;for(const [part,cells] of Object.entries(parts))boxes.push(...voxelBoxes(cells,n.type==='floor'||n.type==='doorway'&&part==='threshold'?'support':'barrier'));}
  return {...i,boxes,parts};
 });
 const zero={position:{x:0,y:0,z:0},rotation:{x:0,y:0,z:0}},groups=[makeGroup('architecture:completion',zero,a.boxes.filter(b=>!b.disabled)),...sources.map(i=>makeGroup(i.instance_id,i.node,i.boxes))];
 return {sources,groups,assembly_id:a.assembly_id,geometry_hash:a.geometry_hash};
}
function simulate(world,start,points){
 let p={...start};const trace=[{...p}];
 for(const target of points){let n=Math.max(1,Math.ceil(Math.hypot(target.x-p.x,target.z-p.z)/.03)),dx=(target.x-p.x)/n,dz=(target.z-p.z)/n;
  for(let j=0;j<n;j++){p=move(world,p,dx,dz);p=gravity(world,p,1/60);}trace.push({...p});
  if(Math.hypot(p.x-target.x,p.z-target.z)>.13||Math.abs(p.y-(target.y||0))>.15)return {valid:false,reason:'Blocked or unsupported approach to '+JSON.stringify(target),trace};
 }return {valid:true,trace};
}
function path(world,from,to,bounds){
 // 确定性网格寻路只寻找有脚下支撑和身体净空的点；最终路径由真实移动器复核。
 const step=.28,key=(x,z)=>x+','+z,p=(x,z)=>({x:bounds[0]+x*step,y:from.y,z:bounds[1]+z*step,vy:0,grounded:true});
 const start=[Math.round((from.x-bounds[0])/step),Math.round((from.z-bounds[1])/step)],goal=[Math.round((to.x-bounds[0])/step),Math.round((to.z-bounds[1])/step)],queue=[start],seen=new Map([[key(...start),null]]);let found=null;
 for(let cursor=0;cursor<queue.length&&cursor<18000;cursor++){
  const [x,z]=queue[cursor];if(Math.hypot(x-goal[0],z-goal[1])<1.5){found=[x,z];break;}
  for(const [dx,dz]of [[0,-1],[-1,0],[1,0],[0,1]]){const nx=x+dx,nz=z+dz,k=key(nx,nz),q=p(nx,nz);if(q.x<bounds[0]||q.x>bounds[2]||q.z<bounds[1]||q.z>bounds[3]||seen.has(k)||blocked(world,q.x,q.y,q.z))continue;const next=move(world,p(x,z),dx*step,dz*step);if(Math.hypot(next.x-q.x,next.z-q.z)>.04||!next.grounded)continue;seen.set(k,[x,z]);queue.push([nx,nz]);}
 }
 if(!found)return null;const reverse=[];for(let q=found;q;q=seen.get(key(...q)))reverse.push(p(...q));return [from,...reverse.reverse(),to];
}
export function validateNavigation(a,data){
 const world={groups:data.groups,spawnHints:[a.spawn_hint]},origin=spawn(world),results=[];
 if(!origin)return {valid:false,spawn:null,results:[{valid:false,reason:'No safe supported spawn. Move a blocking object or enlarge the floor.'}]};
 const room=a.rooms[0],bounds=[room.cx-room.w/2+.25,room.cz-room.d/2+.25,room.cx+room.w/2-.25,room.cz+room.d/2+.9];
 for(const r of a.route_requirements){
  // 对显式连接的每一段寻找可行走路线，而非仅给第一个端点绕障。
  let current={...origin},trace=[{...origin}],route={valid:true};
  for(const target of r.points){let segment=simulate(world,current,[target]);if(!segment.valid){const via=path(world,current,target,bounds);if(via)segment=simulate(world,current,via.slice(1));}trace.push(...(segment.trace||[]).slice(1));if(!segment.valid){route=segment;break;}current=trace.at(-1);}
  results.push({id:r.id,...route,trace});
 }
 for(const r of a.stairs){const via=path(world,origin,r.entry,bounds);const route=via?simulate(world,origin,[...via.slice(1),r.exit,r.landing]):{valid:false,reason:'No ground route to stair entry'};results.push({id:r.id,...route});}
 return {valid:results.every(r=>r.valid),spawn:origin,results};
}
const textureCache=new Map();async function texture(url){if(!textureCache.has(url))textureCache.set(url,new T.TextureLoader().loadAsync(url).then(t=>{t.colorSpace=T.SRGBColorSpace;t.magFilter=t.minFilter=T.NearestFilter;t.generateMipmaps=false;return t;}));return textureCache.get(url);}
export async function renderAssembly(scene,input,a){
 const data=recipes(a),root=new T.Group(),proxies=[],unit=new T.BoxGeometry(1,1,1),ownedMaterials=[];root.name=a.assembly_id;root.userData.geometry_hash=a.geometry_hash;
 const mat=(color,map=null)=>{const m=new T.MeshStandardMaterial({color,map,roughness:.94});ownedMaterials.push(m);return m;};
 const materials={floor:mat('#62594b'),wall:mat('#afa89b'),ceiling:mat('#a49c8e'),edge:mat('#38332d')};
 for(const role of ['floor','wall']){const binding=a.materials[role],asset=input.assets[binding?.instance_id];if(asset?.texture_patch_url){materials[role].map=await texture(asset.texture_patch_url);materials[role].color.set('#e6e1d7');}}
 function proxy(box,n){const mesh=new T.Mesh(unit,new T.MeshBasicMaterial({side:T.DoubleSide}));ownedMaterials.push(mesh.material);mesh.position.set(box.x,box.y,box.z);mesh.scale.set(box.w,box.h,box.d);const g=new T.Group();g.position.set(n.position.x,n.position.y,n.position.z);g.rotation.set(...['x','y','z'].map(v=>T.MathUtils.degToRad(n.rotation[v]||0)));g.add(mesh);g.updateMatrixWorld(true);proxies.push(mesh);}
 for(const b of a.boxes.filter(b=>!b.disabled)){const mesh=new T.Mesh(unit,materials[b.material]||materials.wall);mesh.position.set(b.x,b.y,b.z);mesh.scale.set(b.w,b.h,b.d);mesh.castShadow=mesh.receiveShadow=true;mesh.userData.geometry_id=b.geometry_id;const g=new T.Group();g.userData.support_id=b.id;g.userData.instance_id=b.id;g.add(mesh);root.add(g);proxy(b,{position:{x:0,y:0,z:0},rotation:{}});}
 for(const i of data.sources){const n=i.node,asset=input.assets[i.instance_id];if(!asset)throw Error('Verified material missing for '+i.instance_id);const g=new T.Group();g.userData.instance_id=i.instance_id;g.userData.geometry_id=i.geometry_id;g.position.set(n.position.x,n.position.y,n.position.z);g.rotation.set(...['x','y','z'].map(v=>T.MathUtils.degToRad(n.rotation[v]||0)));root.add(g);
  if(n.type==='staircase'){
   const tread=mat('#e8e2d4',await texture(asset.tread_url)),stairMaterials=[materials.edge,materials.edge,tread,materials.edge,materials.edge,materials.edge];
   for(const b of i.boxes){const m=new T.Mesh(unit,b.material==='source'?stairMaterials:materials[b.material]||materials.wall);m.position.set(b.x,b.y,b.z);m.scale.set(b.w,b.h,b.d);m.castShadow=m.receiveShadow=true;m.userData.instance_id=i.instance_id;g.add(m);proxy(b,n);}
  }else{
   for(const [part,cells]of Object.entries(i.parts)){const palette=asset.palettes?.[part];if(!palette)throw Error('Verified palette missing: '+part);const mesh=new T.InstancedMesh(unit,mat('#fff'),cells.length),dummy=new T.Object3D(),color=new T.Color();
    for(const [j,c]of cells.entries()){dummy.position.set(c.x,c.y,c.z);dummy.scale.setScalar(c.cell);dummy.updateMatrix();mesh.setMatrixAt(j,dummy.matrix);const rgb=palette.rgb[Math.floor(c.v*palette.size)*palette.size+Math.floor(c.u*palette.size)];color.setRGB(...rgb.map(v=>v/255),T.SRGBColorSpace);mesh.setColorAt(j,color);}mesh.instanceMatrix.needsUpdate=true;mesh.instanceColor.needsUpdate=true;mesh.castShadow=mesh.receiveShadow=true;mesh.userData.instance_id=i.instance_id;g.add(mesh);
   }// 镜头沿用批准实现的保守物件包络；玩家仍使用精确体素碰撞。
   if(['doorway','arch'].includes(n.type)){for(const b of i.boxes)proxy(b,n);}
   else proxy({x:0,y:n.dimensions.height/2,z:0,w:n.dimensions.width,h:n.dimensions.height,d:n.dimensions.depth},n);
  }
 }
 // 同样的环境光和局部投影策略用于编辑预览和游戏；灯位只随真实边界适配。
 const hemi=new T.HemisphereLight('#c8d2d7','#5d503e',1.25),fill=new T.DirectionalLight('#c4d5df',1);fill.position.set(4,4,5);root.add(hemi,fill);
 const room=a.rooms[0];for(const sign of [-1,1]){const light=new T.SpotLight('#e9ce9d',55,Math.max(room.w,room.d)*2,.95,.6,1.8);light.position.set(room.cx+sign*room.w*.22,room.height-.18,room.cz+sign*room.d*.22);light.target.position.set(room.cx,0,room.cz);light.castShadow=true;light.shadow.mapSize.set(1024,1024);light.shadow.bias=-.0003;light.shadow.normalBias=.025;root.add(light,light.target);}
 scene.add(root);
 const ownedObjects=[...root.children];return {...data,root,proxies,dispose(){root.removeFromParent();for(const object of ownedObjects){object.removeFromParent();object.traverse(o=>{if(o.isInstancedMesh)o.dispose();});}unit.dispose();ownedMaterials.forEach(m=>m.dispose());}};
}
