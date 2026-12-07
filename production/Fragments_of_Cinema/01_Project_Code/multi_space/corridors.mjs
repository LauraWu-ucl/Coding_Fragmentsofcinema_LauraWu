// B1 只创建独立连接层；复用原几何配方与碰撞器，不启用玩家控制器。
import * as T from '/vendor/three.module.js';
import {recipes} from '/world/shared-scene.mjs';
import {makeGroup,surfaces,blocked,move,gravity,RADIUS,HEIGHT,STEP} from '/shared/navigation.mjs';
export const CELL=.15,THICKNESS=.15;
const copy=x=>structuredClone(x),zero={x:0,y:0,z:0},vec=p=>new T.Vector3(...p);
function worldPoint(space,p,direction=false){const v=vec(p).applyAxisAngle(new T.Vector3(0,1,0),space.world_transform.rotation_y*Math.PI/180);if(!direction)v.add(vec(space.world_transform.position));return v.toArray();}
function localPoint(space,p){return vec(p).sub(vec(space.world_transform.position)).applyAxisAngle(new T.Vector3(0,1,0),-space.world_transform.rotation_y*Math.PI/180).toArray();}
// 静态电影体素只建立一次；候选洞口只重建小型围护碰撞组。
const recipeCache=new Map(),sourceCache=new Map();
function worldGroups(config,assemblies){return config.spaces.flatMap((s,i)=>{
 const a=assemblies[i],key=JSON.stringify([s.canvas_id,a.geometry_hash,s.world_transform]);
 if(!sourceCache.has(key)){
  if(!recipeCache.has(a.geometry_hash))recipeCache.set(a.geometry_hash,recipes(a));
  sourceCache.set(key,recipeCache.get(a.geometry_hash).groups.slice(1).map(g=>{const p=worldPoint(s,[g.position.x,g.position.y,g.position.z]),yaw=Math.atan2(g.s,g.c)*180/Math.PI+s.world_transform.rotation_y;return makeGroup(s.canvas_id+':'+g.identity,{position:{x:p[0],y:p[1],z:p[2]},rotation:{x:0,y:yaw,z:0}},g.boxes);}));
 }
 return [makeGroup(s.canvas_id+':completion',{position:{x:s.world_transform.position[0],y:s.world_transform.position[1],z:s.world_transform.position[2]},rotation:{x:0,y:s.world_transform.rotation_y,z:0}},a.boxes.filter(b=>!b.disabled)),...sourceCache.get(key)];
});}
function box(id,x,y,z,w,h,d,role='barrier',material='wall'){return {id,geometry_id:id,x,y,z,w,h,d,role,material,origin:'authored-corridor-overlay'};}
function subtract(b,cut,prefix){
 // 将原墙盒精确分割为洞口外的非重叠盒；仅作用于复制的围护结构。
 const lo=[b.x-b.w/2,b.y-b.h/2,b.z-b.d/2],hi=[b.x+b.w/2,b.y+b.h/2,b.z+b.d/2],l=lo.map((v,i)=>Math.max(v,cut.min[i])),r=hi.map((v,i)=>Math.min(v,cut.max[i]));if(l.some((v,i)=>v>=r[i]))return null;
 const out=[],a=[...lo],z=[...hi];for(let axis=0;axis<3;axis++){for(const side of [-1,1]){const p=[...a],q=[...z];if(side<0)q[axis]=l[axis];else p[axis]=r[axis];if(q[axis]-p[axis]>.0001)out.push({...b,id:prefix+':'+out.length,geometry_id:prefix+':'+out.length,x:(p[0]+q[0])/2,y:(p[1]+q[1])/2,z:(p[2]+q[2])/2,w:q[0]-p[0],h:q[1]-p[1],d:q[2]-p[2],origin:'authored-opening-adjustment',original_boundary_id:b.original_boundary_id||b.id});}a[axis]=l[axis];z[axis]=r[axis];}return out;
}
function cutOpening(assembly,side,u,y,width,height,id){
 const a=copy(assembly),r=a.rooms[0],wall=side==='south'?r.cz+r.d/2:side==='north'?r.cz-r.d/2:side==='east'?r.cx+r.w/2:r.cx-r.w/2,lateral=side==='east'||side==='west';const min=lateral?[wall-.4,y,u-width/2]:[u-width/2,y,wall-.4],max=lateral?[wall+.4,y+height,u+width/2]:[u+width/2,y+height,wall+.4];const suppressed=[],replacements=[];
 a.boxes=a.boxes.flatMap(b=>{if(!(b.original_boundary_id||b.id).startsWith('auth:boundary:'+side+':'))return [b];const parts=subtract(b,{min,max},id+':'+b.id);if(parts===null)return [b];suppressed.push(b.id);replacements.push(...parts);return parts;});
 return {assembly:a,adjustment:{side,lateral_coordinate:u,floor_elevation:y,width,height,suppressed_box_ids:suppressed,replacement_boxes:replacements,origin:'authored procedural enclosure opening; source geometry untouched'}};
}
function endpointCandidates(config,assemblies,index,role,used,width,height,face=null){
 const s=config.spaces[index],a=assemblies[index],room=a.rooms[0],options=[],sides=['south','east','west','north'].sort((a,b)=>worldPoint(s,{south:[0,0,1],north:[0,0,-1],east:[1,0,0],west:[-1,0,0]}[b],true)[2]-worldPoint(s,{south:[0,0,1],north:[0,0,-1],east:[1,0,0],west:[-1,0,0]}[a],true)[2]);
 for(const side of face?[face]:sides.slice(0,2)){
  const normal={south:[0,0,1],north:[0,0,-1],east:[1,0,0],west:[-1,0,0]}[side],nw=worldPoint(s,normal,true);if(!face&&nw[2]<.25)continue;
  const lateral=side==='east'||side==='west',center=lateral?room.cz:room.cx,span=lateral?room.d:room.w,holeWidth=config.routing==='straight'?width+2*THICKNESS:width+2*CELL+THICKNESS;
  if(span<holeWidth+.3||room.height<height+.1)continue;
  const existing=(a.openings?.[side]||[]).filter(o=>o.bottom===0).map(o=>o.u),step=Math.max(width+THICKNESS,.5),us=[...existing,center];for(let delta=step;delta<span/2;delta+=step)us.push(center+delta,center-delta);
  for(const u of [...new Set(us)]){
   if(Math.abs(u-center)>span/2-holeWidth/2-.1||used.some(p=>p.side===side&&Math.abs(p.u-u)<holeWidth+.15))continue;
   const p=lateral?[side==='east'?room.cx+room.w/2:room.cx-room.w/2,0,u]:[u,0,side==='south'?room.cz+room.d/2:room.cz-room.d/2];const inside=p.map((v,i)=>v-normal[i]*(width/2+.15)),world=worldPoint(s,p),pin=worldPoint(s,inside);const base={groups:worldGroups(config,assemblies)};
   const floors=surfaces(base,pin[0],pin[2]).sort((x,y)=>Math.abs(x-(a.spawn_hint?.y||0))-Math.abs(y-(a.spawn_hint?.y||0)));if(!floors.length)continue;const y=floors[0]-s.world_transform.position[1];p[1]=y;inside[1]=y;
   const cut=cutOpening(a,side,u,y,holeWidth,config.routing==='straight'?height+THICKNESS:height,'b1:'+index+':'+role),trial=assemblies.map((x,j)=>j===index?cut.assembly:x),w={groups:worldGroups(config,trial)},start=worldPoint(s,inside);
   if(blocked(w,start[0],start[1],start[2]))continue;
   options.push({index,canvas_id:s.canvas_id,role,side,u,local_position:p,world_position:worldPoint(s,p),normal:nw,inside:start,floor_elevation:start[1],width,height,adjustment:cut.adjustment,assembly:cut.assembly});if(options.length>=12)return options;
  }
 }return options;
}
function route(a,b,lane,width){
 // 先垂直穿过各自洞口，再转入外侧通行带；不能沿旋转墙法线无限延伸并撞入邻室。
 const stub=width/2+2*CELL+THICKNESS,extension=p=>[p.world_position[0]+p.normal[0]*stub,p.floor_elevation,p.world_position[2]+p.normal[2]*stub];
 const x=extension(a),y=extension(b);if(x[2]>=lane||y[2]>=lane)return null;
 return [a.inside,x,[x[0],x[1],lane],[y[0],y[1],lane],y,b.inside];
}
function samples(points,step=.07){const lengths=points.slice(1).map((p,i)=>Math.hypot(p[0]-points[i][0],p[2]-points[i][2])),total=lengths.reduce((a,b)=>a+b,0),out=[];let done=0;for(let i=0;i<lengths.length;i++){const n=Math.max(1,Math.ceil(lengths[i]/step));for(let j=0;j<=n;j++){const t=j/n,along=done+lengths[i]*t,grade=along/total;out.push([points[i][0]+(points[i+1][0]-points[i][0])*t,points[0][1]+(points.at(-1)[1]-points[0][1])*grade,points[i][2]+(points[i+1][2]-points[i][2])*t]);}done+=lengths[i];}return out;}
function approachClear(world,points,width){
 const path=samples(points,.12),rise=Math.abs(points[0][1]-points.at(-1)[1]),length=points.slice(1).reduce((n,p,i)=>n+Math.hypot(p[0]-points[i][0],p[2]-points[i][2]),0);if(rise>length*.25)return false;
 for(let i=0;i<path.length;i++){const p=path[i],q=path[Math.min(i+1,path.length-1)],dx=q[0]-p[0],dz=q[2]-p[2],n=Math.hypot(dx,dz)||1;for(const offset of [0,-width/2+.1,width/2-.1])if(blocked(world,p[0]-dz/n*offset,p[1],p[2]+dx/n*offset))return false;}return true;
}
function insideRoom(config,assemblies,x,z){return config.spaces.some((s,i)=>{const p=localPoint(s,[x,0,z]),r=assemblies[i].rooms[0];return Math.abs(p[0]-r.cx)<r.w/2-.03&&Math.abs(p[2]-r.cz)<r.d/2-.03;});}
export function applyOpenings(assembly,canvasId,layer){const a=copy(assembly);for(const cut of layer.opening_adjustments.filter(c=>c.canvas_id===canvasId)){a.boxes=a.boxes.filter(b=>!cut.suppressed_box_ids.includes(b.id));a.boxes.push(...copy(cut.replacement_boxes));}return a;}
export function generateCorridors(config,inputs){
 recipeCache.clear();sourceCache.clear();
 const originals=inputs.map(i=>i.architectural_assembly),assemblies=copy(originals),used=inputs.map(()=>[]),connections=[],adjustments=[];
 // 每次从原装配重新建立修复层，绝不叠加上一连接层的切口。
 if(config.routing==='straight')for(let i=0;i<assemblies.length;i++){const cuts=closeObsoleteEntries(assemblies[i],config.spaces[i].canvas_id);adjustments.push(...cuts);for(const cut of cuts)assemblies[i].boxes.push(...copy(cut.replacement_boxes));}
 const width=Math.max(1,Math.min(...config.spaces.flatMap(s=>Object.values(s.ports).map(p=>p.width).filter(Number.isFinite)))),height=Math.max(HEIGHT+.45,Math.min(...config.spaces.map(s=>Math.max(...Object.values(s.ports).map(p=>p.height).filter(Number.isFinite)))));
 const maxZ=Math.max(...config.spaces.map(s=>s.world_bounds.max[2]));
 for(let i=0;i<config.connections.length;i++){
  const link=config.connections[i],ia=config.spaces.findIndex(s=>s.canvas_id===link.from_canvas),ib=config.spaces.findIndex(s=>s.canvas_id===link.to_canvas);const straight=config.routing==='straight',aa=endpointCandidates(config,assemblies,ia,'exit',used[ia],width,height,straight?config.spaces[ia].ports.exit.side:null),bb=endpointCandidates(config,assemblies,ib,'entry',used[ib],width,height,straight?config.spaces[ib].ports.entry.side:null);let selected=null;
  for(const a of aa){for(const b of bb){const trial=assemblies.map((x,j)=>j===ia?a.assembly:j===ib?b.assembly:x),world={groups:worldGroups(config,trial)},points=straight?straightRoute(a,b,config.corridor_length):route(a,b,maxZ+(i+1)*(width+2*THICKNESS)+width,width);if(straight&&(Math.abs(a.u-config.spaces[ia].ports.exit.local_position[2])>.001||Math.abs(b.u-config.spaces[ib].ports.entry.local_position[2])>.001))continue;if(points&&approachClear(world,points,width)){selected={a,b,points,trial};break;}}if(selected)break;}
  if(!selected)throw Error('Incompatible connection '+(i+1)+': no clear supported portal/egress, or unsafe elevation change. Review openings or increase separation.');
  const {a,b,points,trial}=selected;assemblies.splice(0,assemblies.length,...trial);used[ia].push(a);used[ib].push(b);adjustments.push({canvas_id:a.canvas_id,...a.adjustment},{canvas_id:b.canvas_id,...b.adjustment});
  connections.push({connection_id:link.connection_id,from_canvas:a.canvas_id,to_canvas:b.canvas_id,interfaces:[strip(a),strip(b)],path:points,width,headroom:height,material_canvas:link.destination_material_canvas,material_origin:'verified adjacent fragment pixel patches; authored corridor surfaces',geometry_status:'physical_geometry',player_traversal_implemented:false});
 }
 const base={groups:worldGroups(config,assemblies)},cells=new Map();
 if(config.routing==='straight')return preciseStraightLayer(config,inputs,assemblies,connections,adjustments,width,height);
 // 路径按体素网格栅格化；相交通道合并成连续地板，内部不重复建墙。
 for(const [ci,c]of connections.entries())for(const p of samples(c.path,CELL/2)){
  const radius=c.width/2,ix=Math.floor(p[0]/CELL),iz=Math.floor(p[2]/CELL),r=Math.ceil(radius/CELL)+1;
  for(let x=ix-r;x<=ix+r;x++)for(let z=iz-r;z<=iz+r;z++){const wx=(x+.5)*CELL,wz=(z+.5)*CELL;if(Math.hypot(wx-p[0],wz-p[2])>radius+CELL*.2)continue;const key=x+','+z,y=Math.round(p[1]/.18)*.18,old=cells.get(key);if(old&&Math.abs(old.y-y)>.02)throw Error('Corridor intersection has conflicting floor elevations');if(!old)cells.set(key,{x,z,wx,wz,y,connection_index:ci});}
 }
 const boxes=[];for(const c of cells.values()){
  const id='corridor:'+c.x+':'+c.z,room=insideRoom(config,assemblies,c.wx,c.wz),existing=[[-.49,-.49],[.49,-.49],[-.49,.49],[.49,.49]].every(([x,z])=>surfaces(base,c.wx+x*CELL,c.wz+z*CELL).some(y=>Math.abs(y-c.y)<.02));
  const add=b=>boxes.push({...b,connection_index:c.connection_index});if(!existing)add(box(id+':floor',c.wx,c.y-.1,c.wz,CELL,.2,CELL,'support','floor'));
  if(!room)add(box(id+':roof',c.wx,c.y+height+.075,c.wz,CELL,.15,CELL,'barrier','ceiling'));
  for(const [dx,dz]of [[1,0],[-1,0],[0,1],[0,-1]])if(!cells.has((c.x+dx)+','+(c.z+dz))&&!insideRoom(config,assemblies,c.wx+dx*CELL/2,c.wz+dz*CELL/2))add(box(id+':wall:'+dx+':'+dz,c.wx+dx*(CELL-THICKNESS)/2,c.y+height/2,c.wz+dz*(CELL-THICKNESS)/2,dx?THICKNESS:CELL,height,dz?THICKNESS:CELL,'barrier','wall'));
 }
 // 网格转角只保留一根墙柱，避免重复共面几何。
 const seen=new Set(),unique=boxes.filter(b=>{const key=[b.x,b.y,b.z,b.w,b.h,b.d,b.material].join(',');if(seen.has(key))return false;seen.add(key);return true;});
 const collision={groups:[...base.groups,makeGroup('B1:corridors',{position:zero,rotation:zero},unique)]},checks=connections.map(c=>validateRoute(c,collision));
 if(checks.some(c=>!c.valid))throw Error('Corridor geometry clearance check failed: '+JSON.stringify(checks));
 return {schema:'fragments-of-cinema.corridors/1',configuration_id:config.configuration_id,configuration_revision:config.revision,project_id:config.project_id,source_geometry_hashes:config.spaces.map(s=>s.geometry_hash),cell_size:CELL,walking_profile:{radius:RADIUS,height:HEIGHT,step:STEP},connections,opening_adjustments:adjustments,collision_boxes:unique,validation:checks,player_traversal_implemented:false};
}
function strip(p){return {canvas_id:p.canvas_id,role:p.role,side:p.side,local_position:p.local_position,world_position:p.world_position,outward_normal:p.normal,floor_elevation:p.floor_elevation,width:p.width,height:p.height,origin:'resolved supported enclosure portal'};}
export function validateRoute(c,world){
 const path=samples(c.path,.03);let state={x:path[0][0],y:path[0][1],z:path[0][2],grounded:true,vy:0};let minimumHeadroom=c.headroom;
 for(const p of path){state=move(world,state,p[0]-state.x,p[2]-state.z);state=gravity(world,state,1/60);if(Math.hypot(state.x-p[0],state.z-p[2])>.08||!state.grounded||Math.abs(state.y-p[1])>.25)return {connection_id:c.connection_id,valid:false,reason:'Blocked/unsupported route',point:p,actual:state};}
 return {connection_id:c.connection_id,valid:true,samples:path.length,continuous_support:true,body_clearance:true,headroom:minimumHeadroom,elevation_from:c.path[0][1],elevation_to:c.path.at(-1)[1],method:'existing move/gravity solver; geometry-only validation, no player integration'};
}
// 重新载入时再次使用真实碰撞器检查独立连接层，避免只相信旧的成功标记。
export function validateLayer(config,inputs,layer){
 const assemblies=inputs.map((input,i)=>applyOpenings(input.architectural_assembly,config.spaces[i].canvas_id,layer));
 const world={groups:[...worldGroups(config,assemblies),makeGroup('B1:corridors',{position:zero,rotation:zero},layer.collision_boxes)]};return layer.connections.map(c=>validateRoute(c,world));
}
export async function drawCorridors(scene,layer,inputs,config){
 const root=new T.Group();root.name='B1:physical-corridors';const geo=new T.BoxGeometry(1,1,1),materials=[],groups=new Map();
 for(const b of layer.collision_boxes){const connection=layer.connections[b.connection_index],ci=config.spaces.findIndex(s=>s.canvas_id===connection.material_canvas),input=inputs[ci],available=Object.values(input.assets).filter(a=>a.texture_patch_url),recorded=connection.material_evidence?.[b.material]||(connection.material_evidence?.fragment_id?connection.material_evidence:null);
  // 优先复用相邻空间已绑定的建筑面材；其次使用已确认的拱/门/墙片段，避免把深色人物/家具误作默认墙面。
  const preferred=input.assets[input.architectural_assembly.materials[b.material]?.instance_id]||input.assets[input.architectural_assembly.materials.wall?.instance_id];
  const asset=recorded?available.find(a=>a.fragment_id===recorded.fragment_id):(preferred||[...available].sort((a,b)=>{const rank=['wall','floor','arch','window','doorway','door','column','cabinet','chair'];return rank.indexOf(a.rule)-rank.indexOf(b.rule);})[0]);if(recorded&&!asset)throw Error('Saved corridor material source is missing');const key=b.connection_index+':'+b.material;if(!groups.has(key))groups.set(key,{boxes:[],asset,role:b.material,connection});groups.get(key).boxes.push(b);}
 for(const g of groups.values()){const material=new T.MeshStandardMaterial({color:g.asset?'#d8d1c5':'#857868',roughness:.94});if(g.asset){const t=await new T.TextureLoader().loadAsync(g.asset.texture_patch_url);t.colorSpace=T.SRGBColorSpace;t.magFilter=t.minFilter=T.NearestFilter;t.generateMipmaps=false;material.map=t;g.connection.material_evidence??={};g.connection.material_evidence[g.role]={canvas_id:g.connection.material_canvas,source_id:g.asset.source_id,fragment_id:g.asset.fragment_id,texture_url:g.asset.texture_patch_url,usage:'source-derived pixel patch on authored corridor surface'};}materials.push(material);const mesh=new T.InstancedMesh(geo,material,g.boxes.length),dummy=new T.Object3D();g.boxes.forEach((b,i)=>{dummy.position.set(b.x,b.y,b.z);dummy.scale.set(b.w,b.h,b.d);dummy.updateMatrix();mesh.setMatrixAt(i,dummy.matrix);});mesh.userData.corridor_role=g.role;mesh.castShadow=mesh.receiveShadow=true;root.add(mesh);}
 scene.add(root);return {root,dispose(){root.removeFromParent();root.traverse(o=>{if(o.isInstancedMesh)o.dispose();});geo.dispose();materials.forEach(m=>{m.map?.dispose();m.dispose();});}};
}

// B2 渲染与行走共同使用相同洞口副本和父空间变换，原始装配不变。
export function connectedWorld(config,inputs,layer){
 const assemblies=inputs.map((v,i)=>applyOpenings(v.architectural_assembly,config.spaces[i].canvas_id,layer));
 const spawnHints=assemblies.map((a,i)=>{const h=a.spawn_hint||{x:0,y:0,z:0},p=worldPoint(config.spaces[i],[h.x,h.y,h.z]);return {x:p[0],y:p[1],z:p[2]};});
 return {groups:[...worldGroups(config,assemblies),makeGroup('B2:corridors',{position:zero,rotation:zero},layer.collision_boxes)],spawnHints};
}

// B2.2 只平移/旋转整个空间；相向接口之间不允许生成折线或移除室内物件。
function straightRoute(a,b,length){const delta=vec(b.world_position).sub(vec(a.world_position)),n=vec(a.normal),other=vec(b.normal);if(n.dot(other)>-.999||Math.abs(delta.dot(n)-length)>.01||delta.clone().addScaledVector(n,-length).length()>.01)return null;return [a.inside,b.inside];}
export function straightLayout(configuration,inputs,length){
 if(!Number.isFinite(length)||length<1||length>12)throw Error('Corridor Length must be 1–12 player-scale units');
 const config=copy(configuration);config.routing='straight';config.corridor_length=length;config.gap=length;const width=1.3,height=2.15,selected=[];
 // 对向东/西接口检查源空间自身的真实支撑和身体净空，避免其它空间影响候选测试。
 for(let i=0;i<inputs.length;i++){const s=config.spaces[i];s.world_transform={position:[0,0,0],rotation_y:0,scale:1};const local={spaces:[s]},a=inputs[i].architectural_assembly,entry=endpointCandidates(local,[a],0,'entry',[],width,height,'west'),exit=endpointCandidates(local,[a],0,'exit',[],width,height,'east');if((i>0&&!entry.length)||(i<inputs.length-1&&!exit.length))throw Error('Space '+(i+1)+': no clear opposite opening. Interior obstacles were preserved.');selected.push({entry:entry[0],exit:exit[0]});}
 for(let i=0;i<inputs.length;i++){const s=config.spaces[i],t=s.world_transform;if(i){const prev=selected[i-1].exit,next=selected[i].entry,from=worldPoint(config.spaces[i-1],prev.local_position);t.position=[from[0]+length-next.local_position[0],from[1]-next.local_position[1],from[2]-next.local_position[2]];}
  for(const role of ['entry','exit']){const p=selected[i][role];if(p)s.ports[role]={...strip(p),world_position:worldPoint(s,p.local_position),world_normal:p.normal};}
  const b=s.local_bounds,corners=[];for(const x of [b.min[0],b.max[0]])for(const y of [b.min[1],b.max[1]])for(const z of [b.min[2],b.max[2]])corners.push(worldPoint(s,[x,y,z]));s.world_bounds={min:[0,1,2].map(k=>Math.min(...corners.map(p=>p[k]))),max:[0,1,2].map(k=>Math.max(...corners.map(p=>p[k])))};
 }
 for(let i=0;i<config.spaces.length;i++)for(let j=0;j<i;j++){const a=config.spaces[i].world_bounds,b=config.spaces[j].world_bounds;if([0,2].every(k=>a.min[k]<b.max[k]&&b.min[k]<a.max[k]))throw Error('Space extents overlap at this corridor length; increase Corridor Length.');}
 // 先验证完整开口/体素地板和碰撞，再允许保存独立的新配置。
 generateCorridors(config,inputs);return config;
}

// 仅封闭明确标记为自动功能入口的旧接口；源图像门窗、用户开口均保持不变。
function closeObsoleteEntries(a,canvasId){
 const r=a.rooms[0],cuts=[];for(const [side,holes]of Object.entries(a.openings||{}))for(const h of holes){if(h.origin!=='procedural-functional-entry')continue;const lateral=side==='east'||side==='west',walls=a.boxes.filter(b=>(b.original_boundary_id||b.id).startsWith('auth:boundary:'+side+':')),sample=walls[0];if(!sample)throw Error('Cannot restore an obsolete interface without matching boundary evidence');const thickness=lateral?sample.w:sample.d,axis=side==='east'?r.cx+r.w/2:side==='west'?r.cx-r.w/2:side==='south'?r.cz+r.d/2:r.cz-r.d/2,id='closure:'+canvasId+':'+side+':'+h.id,patch={...sample,id,geometry_id:id,x:lateral?axis:h.u,y:(h.bottom||0)+h.height/2,z:lateral?h.u:axis,w:lateral?thickness:h.width,h:h.height,d:lateral?h.width:thickness,origin:'obsolete authored connection closure',original_boundary_id:'auth:boundary:'+side+':restored'};cuts.push({canvas_id:canvasId,kind:'obsolete-connection-closure',opening_id:h.id,source_opening_origin:h.origin,side,suppressed_box_ids:[],replacement_boxes:[patch],origin:'restore automatic functional entry; preserve source-informed/user openings'});}return cuts;
}
function junctionProfile(config,assemblies,p){
 const i=config.spaces.findIndex(s=>s.canvas_id===p.canvas_id),s=config.spaces[i],a=assemblies[i],east=p.side==='east',west=p.side==='west';if(!east&&!west)throw Error('Exact straight junction requires opposing east/west interfaces');const walls=a.boxes.filter(b=>(b.original_boundary_id||b.id).startsWith('auth:boundary:'+p.side+':')),thickness=Math.max(...walls.map(b=>b.w));if(!Number.isFinite(thickness)||thickness>.8)throw Error('Cannot resolve actual enclosure thickness');const local=p.local_position,sign=east?1:-1,floors=a.boxes.filter(b=>b.material==='floor'&&b.role==='support'&&Math.abs(b.y+b.h/2-local[1])<.02&&Math.abs(b.z-local[2])+p.width/2<=b.d/2+.001);if(!floors.length)throw Error('Junction has no continuous full-width floor');const extension=Math.max(...floors.map(b=>sign*(b.x+sign*b.w/2-local[0])));if(extension<0||extension>2)throw Error('Unsupported floor edge at corridor junction');return {canvas_id:p.canvas_id,side:p.side,wall_thickness:thickness,wall_inner:worldPoint(s,[local[0]-sign*thickness/2,local[1],local[2]]),floor_edge:worldPoint(s,[local[0]+sign*extension,local[1],local[2]]),floor_thickness:Math.max(...floors.map(b=>b.h)),clear_width:p.width,clear_height:p.height,opening_width:p.width+2*THICKNESS,opening_height:p.height+THICKNESS};
}
function preciseStraightLayer(config,inputs,assemblies,connections,adjustments,width,height){
 const boxes=[],junctions=[];
 // 精确端面上铺设同一尺寸的像素体素，末格收边，不向网格取整制造裂缝。
 const tile=(id,x0,x1,y,h,z0,z1,role,material,ci)=>{let n=0;for(let x=x0;x<x1-1e-7;x+=CELL)for(let z=z0;z<z1-1e-7;z+=CELL){const w=Math.min(CELL,x1-x),d=Math.min(CELL,z1-z);boxes.push({...box(id+':'+n++,x+w/2,y,z+d/2,w,h,d,role,material),connection_index:ci});}};
 for(const [ci,c]of connections.entries()){const [a,b]=c.interfaces,pa=junctionProfile(config,assemblies,a),pb=junctionProfile(config,assemblies,b),y=a.floor_elevation,z=a.world_position[2];if(Math.abs(y-b.floor_elevation)>.001||Math.abs(z-b.world_position[2])>.001)throw Error('Exact straight junction needs aligned floors and axes');const start=pa.wall_inner[0],end=pb.wall_inner[0],floorStart=pa.floor_edge[0],floorEnd=pb.floor_edge[0],outer=width/2+THICKNESS,depth=Math.max(pa.floor_thickness,pb.floor_thickness);if(floorEnd<=floorStart||end<=start)throw Error('Junction supports overlap: increase Corridor Length');tile('join:'+ci+':floor',floorStart,floorEnd,y-depth/2,depth,z-outer,z+outer,'support','floor',ci);tile('join:'+ci+':roof',start,end,y+height+THICKNESS/2,THICKNESS,z-outer,z+outer,'barrier','ceiling',ci);tile('join:'+ci+':left',start,end,y+height/2,height,z-outer,z-width/2,'barrier','wall',ci);tile('join:'+ci+':right',start,end,y+height/2,height,z+width/2,z+outer,'barrier','wall',ci);junctions.push({...pa,connection_index:ci,role:'exit'},{...pb,connection_index:ci,role:'entry'});}
 const world={groups:[...worldGroups(config,assemblies),makeGroup('precise:corridors',{position:zero,rotation:zero},boxes)]},validation=connections.map(c=>validateRoute(c,world));if(validation.some(v=>!v.valid))throw Error('Precise junction traversal failed: '+JSON.stringify(validation));
 const closure_validation=adjustments.filter(a=>a.kind==='obsolete-connection-closure').map(a=>{const s=config.spaces.find(s=>s.canvas_id===a.canvas_id),b=a.replacement_boxes[0],p=worldPoint(s,[b.x,b.y-b.h/2,b.z]),n=worldPoint(s,{east:[1,0,0],west:[-1,0,0],north:[0,0,-1],south:[0,0,1]}[a.side],true),start={x:p[0]-n[0]*.6,y:p[1],z:p[2]-n[2]*.6,grounded:true,vy:0},actual=move(world,start,n[0]*1.2,n[2]*1.2),side=(actual.x-p[0])*n[0]+(actual.z-p[2])*n[2],valid=blocked(world,p[0],p[1],p[2])&&!blocked(world,start.x,start.y,start.z)&&side<-.1;return {canvas_id:a.canvas_id,opening_id:a.opening_id,valid,start,actual,wall_side_distance:side,method:'actual move solver cannot cross restored wall from supported interior'};});if(closure_validation.some(v=>!v.valid))throw Error('Restored obsolete opening does not block player');
 return {schema:'fragments-of-cinema.corridors/1',configuration_id:config.configuration_id,configuration_revision:config.revision,project_id:config.project_id,source_geometry_hashes:config.spaces.map(s=>s.geometry_hash),cell_size:CELL,walking_profile:{radius:RADIUS,height:HEIGHT,step:STEP},connections,opening_adjustments:adjustments,collision_boxes:boxes,junctions,closure_validation,validation,geometry_version:'exact-junctions/1',player_traversal_implemented:true};
}
