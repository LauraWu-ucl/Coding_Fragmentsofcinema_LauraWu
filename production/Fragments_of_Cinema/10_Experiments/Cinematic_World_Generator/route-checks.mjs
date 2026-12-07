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
  points.push(stair.entry,stair.exit,stair.landing);follow('Stair / landing '+stair.instance_id,points);
 }
 return {valid:results.every(r=>r.valid),results,note:'Primary generated routes checked; no global route-planning guarantee'};
}
