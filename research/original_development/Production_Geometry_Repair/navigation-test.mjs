// 复用 7875 的 .045 小步、.42 跨步、.18 半径和 1.1 身高；适配旋转实例并补充重力。
export const RADIUS=.18,HEIGHT=1.1,STEP=.42;
const EPS=.015;
export function voxelBoxes(cells,role){
 // 同一 X/Z 列连续体素合并，碰撞体仍覆盖实际占用像素，不用实心包围盒堵住门洞。
 const columns=new Map();for(const c of cells){const key=c.x+','+c.z;const a=columns.get(key)||[];a.push(c);columns.set(key,a);}
 const boxes=[];for(const column of columns.values()){
  column.sort((a,b)=>a.y-b.y);let run=null;
  for(const c of column){const lo=c.y-c.cell/2,hi=c.y+c.cell/2;
   if(run&&Math.abs(lo-run.top)<1e-5){run.top=hi;run.h=hi-run.bottom;run.y=(hi+run.bottom)/2;}
   else{run={x:c.x,y:c.y,z:c.z,w:c.cell,h:c.cell,d:c.cell,bottom:lo,top:hi,role};boxes.push(run);}
  }
 }return boxes;
}
export function makeGroup(identity,node,boxes){
 const angle=(node.rotation?.y||0)*Math.PI/180,p=node.position;let c=Math.cos(angle),s=Math.sin(angle);
 const upright=Math.abs(node.rotation?.x||0)<.1&&Math.abs(node.rotation?.z||0)<.1;
 // 倾斜构件仍显示，作为保守障碍；不声称其斜面可以行走。
 const rotate=point=>{let [x,y,z]=point;for(const [axis,key]of [[2,'z'],[1,'y'],[0,'x']]){const a=(node.rotation?.[key]||0)*Math.PI/180,co=Math.cos(a),si=Math.sin(a);[x,y,z]=axis===2?[co*x-si*y,si*x+co*y,z]:axis===1?[co*x+si*z,y,-si*x+co*z]:[x,co*y-si*z,si*y+co*z];}return [x,y,z];};
 const basis=[[1,0,0],[0,1,0],[0,0,1]].map(rotate);
 const localBoxes=boxes.map(b=>{if(upright)return {...b};const point=rotate([b.x,b.y,b.z]),size=[b.w,b.h,b.d],extent=[0,1,2].map(i=>basis.reduce((sum,column,j)=>sum+Math.abs(column[i])*size[j],0));return {...b,x:point[0],y:point[1],z:point[2],w:extent[0],h:extent[1],d:extent[2],role:'barrier'};});
 if(!upright){c=1;s=0;}
 const buckets=new Map(),large=[];
 for(const b of localBoxes){const x0=Math.floor((b.x-b.w/2)/.5),x1=Math.floor((b.x+b.w/2)/.5),z0=Math.floor((b.z-b.d/2)/.5),z1=Math.floor((b.z+b.d/2)/.5);
  if((x1-x0+1)*(z1-z0+1)>200){large.push(b);continue;}
  for(let x=x0;x<=x1;x++)for(let z=z0;z<=z1;z++){const key=x+','+z,a=buckets.get(key)||[];a.push(b);buckets.set(key,a);}
 }
 return {identity,position:{...p},c,s,upright,boxes:localBoxes,buckets,large};
}
function local(g,x,z){const dx=x-g.position.x,dz=z-g.position.z;return [g.c*dx-g.s*dz,g.s*dx+g.c*dz];}
export function toWorld(g,x,y,z){return {x:g.position.x+g.c*x+g.s*z,y:g.position.y+y,z:g.position.z-g.s*x+g.c*z};}
function nearby(g,x,z,r){
 const [u,v]=local(g,x,z),set=new Set(g.large);
 for(let i=Math.floor((u-r)/.5);i<=Math.floor((u+r)/.5);i++)for(let j=Math.floor((v-r)/.5);j<=Math.floor((v+r)/.5);j++)for(const b of g.buckets.get(i+','+j)||[])set.add(b);
 return [...set].filter(b=>Math.abs(b.x-u)<b.w/2+r&&Math.abs(b.z-v)<b.d/2+r).map(b=>({...b,y:b.y+g.position.y,group:g.identity}));
}
function query(world,x,z,r){return world.groups.flatMap(g=>nearby(g,x,z,r));}
export function surfaces(world,x,z){return query(world,x,z,EPS).filter(b=>b.role==='support').map(b=>b.y+b.h/2);}
export function blocked(world,x,y,z){return query(world,x,z,RADIUS).some(b=>!(b.role==='support'&&b.y+b.h/2<=y+STEP+.001)&&y+.04<b.y+b.h/2&&y+HEIGHT>b.y-b.h/2+.025);}
function walkTo(world,state,x,z){
 const heights=surfaces(world,x,z).filter(y=>y<=state.y+STEP+1e-6);const top=Math.max(...heights);
 const y=state.grounded&&top>=state.y-STEP?top:state.y;
 if(blocked(world,x,y,z))return state;
 return {...state,x,y,z,grounded:Number.isFinite(top)&&Math.abs(y-top)<.025};
}
export function move(world,state,dx,dz){
 // 保留原型分轴推进，墙角可滑动且大帧不会穿过窄墙。
 const steps=Math.max(1,Math.ceil(Math.hypot(dx,dz)/.045));
 for(let i=0;i<steps;i++){state=walkTo(world,state,state.x+dx/steps,state.z);state=walkTo(world,state,state.x,state.z+dz/steps);}return state;
}
export function gravity(world,state,dt){
 dt=Math.min(.045,Math.max(0,dt));const floors=surfaces(world,state.x,state.z);const contact=floors.find(y=>Math.abs(y-state.y)<.025);
 if(contact!==undefined&&!blocked(world,state.x,contact,state.z))return {...state,y:contact,vy:0,grounded:true};
 const vy=(state.vy||0)-12*dt,y=state.y+vy*dt;const hit=Math.max(...floors.filter(h=>h<=state.y+.025&&h>=y));
 if(Number.isFinite(hit))return {...state,y:hit,vy:0,grounded:true};
 return {...state,y,vy,grounded:false};
}
export function spawn(world){
 // 先选最低可达楼板；出生点检查完整身体净空，避开墙体和家具。
 for(const hint of world.spawnHints||[]){const floors=surfaces(world,hint.x,hint.z),y=floors.find(y=>Math.abs(y-hint.y)<.1);if(y!==undefined&&!blocked(world,hint.x,y,hint.z))return {...hint,y,vy:0,grounded:true};}
 const candidates=[];
 for(const g of world.groups)for(const b of g.boxes.filter(b=>b.role==='support')){
  const points=[[b.x,b.z]];if(b.w>.7&&b.d>.7){const nx=Math.min(22,Math.ceil(b.w/.5)),nz=Math.min(22,Math.ceil(b.d/.5));for(let i=0;i<nx;i++)for(let j=0;j<nz;j++)points.push([b.x-b.w/2+(i+.5)*b.w/nx,b.z-b.d/2+(j+.5)*b.d/nz]);}
  for(const [x,z]of points){const p=toWorld(g,x,b.y+b.h/2,z);if(!blocked(world,p.x,p.y,p.z))candidates.push({...p,vy:0,grounded:true});}
 }
 candidates.sort((a,b)=>a.y-b.y||Math.hypot(a.x,a.z)-Math.hypot(b.x,b.z)||a.x-b.x||a.z-b.z);
 return candidates[0]||null;
}
export function assess(world,origin){
 const warnings=[];if(!origin)return ['No safe walking surface with avatar headroom. Add a floor or enlarge clearances in Translate.'];
 if(world.groups.some(g=>!g.upright))warnings.push('Tilted instances are not walkable slopes. Use upright stairs/floors.');
 // 接触图只诊断楼板/踏步候选岛；视觉相交不代表已验证的通行。
 const supports=world.groups.flatMap(g=>g.boxes.filter(b=>b.role==='support').map(b=>{const p=toWorld(g,b.x,b.y,b.z);return {...p,w:Math.abs(g.c)*b.w+Math.abs(g.s)*b.d,d:Math.abs(g.s)*b.w+Math.abs(g.c)*b.d,top:p.y+b.h/2};}));
 const roots=supports.map((_,i)=>i),find=i=>roots[i]===i?i:(roots[i]=find(roots[i]));
 if(supports.length<=2500){for(let i=0;i<supports.length;i++)for(let j=i+1;j<supports.length;j++){const a=supports[i],b=supports[j];if(Math.abs(a.top-b.top)<=STEP+.025&&Math.abs(a.x-b.x)<(a.w+b.w)/2+.04&&Math.abs(a.z-b.z)<(a.d+b.d)/2+.04)roots[find(j)]=find(i);}
  const count=new Set(roots.map((_,i)=>find(i))).size;if(count>1)warnings.push(count+' disconnected support islands. Add explicit passages or stair/landing links in Translate.');
 }else warnings.push('Dense support set: full connectivity is unverified. Inspect connections in Translate.');
 warnings.push('Contact checks are local; support contact is not a guarantee of a clear route through every opening.');return warnings;
}
