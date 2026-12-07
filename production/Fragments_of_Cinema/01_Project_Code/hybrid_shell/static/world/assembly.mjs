// 受保护的 8897 装配器保持只读；此薄适配只补上生产项目窗片与围护墙的真实开口。
import {assemble as approvedAssemble} from './approved-assembly.mjs';
import {assemble as placementAssemble} from './placement-planner.mjs';
import {wallCells} from '/translate/assembly.mjs';
export function assemble(input){
 const layout=(input.placement_plan?placementAssemble:approvedAssemble)(input),room=layout.rooms[0],portal=layout.routes.find(r=>r.kind==='doorway'),side=portal.point.x===0?1:-1,wallName=side===1?'east':'west';
 const windows=layout.instances.filter(n=>n.origin==='confirmed-film-fragment'&&n.type==='window');
 if(windows.length){
  const originalCenters=windows.map(n=>n.position.x),center=originalCenters.reduce((s,v)=>s+v,0)/windows.length,ordered=[...windows].sort((a,b)=>a.position.x-b.position.x||a.id.localeCompare(b.id));let edge=-room.d/2+.8;
  for(const n of ordered){
   const before={position:structuredClone(n.position),rotation:structuredClone(n.rotation)},w=n.dimensions.width;let u=Math.max(edge+w/2,n.position.x-center);u=Math.min(room.d/2-.7-w/2,u);edge=u+w/2+.25;
   n.position={x:room.cx+side*room.w/2,y:Math.max(.65,(n.original_translate?.position.y||0)*layout.manifest.normalization.scale),z:room.cz+u};n.rotation={x:0,y:90,z:0};
   if(n.position.y+n.dimensions.height>room.height-.3){n.position.y=Math.max(.2,room.height-.3-n.dimensions.height);}
   layout.manifest.adjustments.push({id:n.id,reason:'Source window embedded in an exterior wall, clear of the generated doorway; original pose retained',before,after:{position:structuredClone(n.position),rotation:structuredClone(n.rotation)}});
  }
  const sourceWall=layout.boxes.find(b=>b.id==='main:'+wallName+':full');if(!sourceWall)throw Error('No exterior wall available for confirmed windows');
  const holes=ordered.map(n=>({x:n.position.z-room.cz,y:n.position.y+n.dimensions.height/2-sourceWall.y,width:n.dimensions.width+.09,height:n.dimensions.height+.09}));
  // 墙体真正挖空，不在透明窗片后保留整面墙；材质、像素及 SAM 切片均不改变。
  const wallParts=wallCells({width:sourceWall.d,height:sourceWall.h,depth:sourceWall.w},holes).map((c,i)=>({...sourceWall,id:sourceWall.id+':opening-part:'+i,x:sourceWall.x,y:sourceWall.y+c.y,z:sourceWall.z+c.x,w:c.d,h:c.h,d:c.w}));
  layout.boxes=layout.boxes.flatMap(b=>b===sourceWall?wallParts:[b]);
  layout.decorations=layout.decorations.filter(b=>!b.id.startsWith('main:window'));
  layout.decorations=layout.decorations.flatMap(b=>{
   if(!b.id.startsWith('main:trim:'+wallName+':'))return [b];
   const localHoles=holes.map(h=>({...h,x:h.x+room.cz-b.z,y:h.y+sourceWall.y-b.y}));return wallCells({width:b.d,height:b.h,depth:b.w},localHoles).map((c,i)=>({...b,id:b.id+':cut:'+i,x:b.x,y:b.y+c.y,z:b.z+c.x,w:c.d,h:c.h,d:c.w}));
  });
  layout.manifest.window_assembly={source_instance_ids:ordered.map(n=>n.id),wall:'main:'+wallName,origin:'Explicit procedural placement of confirmed source windows; rectangle openings in authored wall'};
 }
 // 来源墙替代同一范围内的作者墙，保留上方及两侧填充，不叠放整面背景墙。
 for(const n of layout.instances.filter(n=>n.original_translate?.placement_intent==='Boundary'&&n.type==='wall'&&n.boundary_side)){
  const side=n.boundary_side,source=layout.boxes.find(b=>b.id==='main:'+side+':full');if(!source)continue;const lateral=side==='east'||side==='west';
  const holes=[{x:lateral?n.position.z-source.z:n.position.x-source.x,y:n.position.y+n.dimensions.height/2-source.y,width:n.dimensions.width,height:n.dimensions.height}];
  const cells=wallCells({width:lateral?source.d:source.w,height:source.h,depth:lateral?source.w:source.d},holes);
  layout.boxes=layout.boxes.flatMap(b=>b!==source?[b]:cells.map((c,i)=>({...b,id:b.id+':source-fill:'+i,x:source.x+(lateral?0:c.x),y:source.y+c.y,z:source.z+(lateral?c.x:0),w:lateral?c.d:c.w,h:c.h,d:lateral?c.w:c.d})));
 }
 // 先走入真正有楼板覆盖的落脚区，再横向走到平台中心，避免斜穿栏杆。
 for(const route of layout.routes.filter(r=>r.kind==='stair')){
  const dx=route.exit.x-route.entry.x,dz=route.exit.z-route.entry.z,length=Math.hypot(dx,dz);
  if(length){route.landing_approach={x:route.exit.x+dx/length*.38,y:route.exit.y,z:route.exit.z+dz/length*.38};}
 }
 layout.manifest.instances=layout.instances;return layout;
}

// 生产路线增加落脚点；原批准基准保持只读。
// 只验证生成器承诺的主通路，不把视觉连接或支撑面接触冒充全场寻路。
import {move,gravity,blocked} from '/shared/navigation.mjs';
export function checkRoutes(world,layout){
 const results=[];
 function follow(label,points){let p={...layout.spawn};const trace=[{...p}];let reason=null;
  for(const target of points){
   const distance=Math.hypot(target.x-p.x,target.z-p.z),steps=Math.max(1,Math.ceil(distance/.03)),dx=(target.x-p.x)/steps,dz=(target.z-p.z)/steps;
   for(let i=0;i<steps;i++){p=move(world,p,dx,dz);p=gravity(world,p,1/60);}trace.push({...p});
   if(Math.hypot(target.x-p.x,target.z-p.z)>.12||Math.abs((target.y??0)-p.y)>.15){reason='Blocked or unsupported segment toward '+JSON.stringify(target);break;}
  }
  results.push({label,valid:!reason,reason,trace});
 }
 if(blocked(world,layout.spawn.x,layout.spawn.y,layout.spawn.z))results.push({label:'spawn',valid:false,reason:'Spawn body clearance failed'});
 const door=layout.routes.find(r=>r.kind==='doorway'),annex=layout.rooms.find(r=>r.id==='annex');
 follow('Room-to-room opening',[door.point,{x:annex.cx,y:0,z:annex.cz}]);
 for(const stair of layout.routes.filter(r=>r.kind==='stair')){
  const node=layout.instances.find(n=>n.id===stair.instance_id),points=[];
  if(node.room_id==='annex'){
   points.push(door.point);
   // 先穿门，再在空出的中轴上抵达楼梯入口一侧。
   if(door.point.x===0)points.push({x:0,y:0,z:stair.entry.z});else points.push({x:stair.entry.x,y:0,z:door.point.z});
  }
  points.push(stair.entry,stair.exit,...(stair.landing_approach?[stair.landing_approach]:[]),stair.landing);follow('Stair / landing '+stair.instance_id,points);
 }
 return {valid:results.every(r=>r.valid),results,note:'Primary generated routes checked; no global route-planning guarantee'};
}
