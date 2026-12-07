// 直接复用 7875 的踏步生成逻辑，其他构件沿用其低多边形盒体表达。
import {buildWorld} from 'file:///Users/wudi/Documents/Codex/2026-11-03/referenced-chatgpt-conversation-this-is-an/outputs/Fragments_of_Cinema_Playable/dist/world.mjs';
export function boxesFor(node){
 const {width:w,height:h,depth:d}=node.dimensions,boxes=[];
 const add=(id,x,y,z,bw,bh,bd)=>boxes.push({id,x,y,z,w:bw,h:bh,d:bd,material:node.type==='floor'?'floor':'wall',role:node.type==='floor'?'support':'barrier'});
 if(node.type==='staircase'){
  // 完整复用楼梯、地台、落台、走廊、侧墙、柱列和过梁；同一构件仅生成一次。
  const original=buildWorld({source_aspect:w/3,scale:[1]},node.steps,node.density??3);
  for(const b of original.boxes){
   // 只裁剪新楼梯的可选原型外围走廊；踏步算法和原始基准不变。
   if(node.assembly_profile==='compact'&&!/^stair_(?:\d+|wall_-?1)$/.test(b.id)&&!b.id.startsWith('column_')&&!b.id.startsWith('passage_wall_')&&b.id!=='landing')continue;
   const next={...b,y:b.y*h/3,z:b.z*d/6,h:b.h*h/3,d:b.d*d/6};
   // 宽楼梯保持落台不窄于梯段；标准 7875 参数逐项不变。
   if(b.id==='landing'){next.w=Math.max(b.w,w+.8);if(node.assembly_profile==='compact')Object.assign(next,{w:Math.max(3,w+.6),d:2.4,z:-5*d/6-1.2});}
   // 复用原柱列与侧墙 ID 作为紧凑落台栏杆，密度仍控制立柱数量。
   if(node.assembly_profile==='compact'&&b.id.startsWith('column_')){const [,side,index]=b.id.split('_').map((v,i)=>i?Number(v):v);Object.assign(next,{x:side*(w/2+.22),y:h+.45,z:-5*d/6-.15-(index+.5)*2.1/Math.max(1,node.density??3),w:.14,h:.9,d:.14});}
   if(node.assembly_profile==='compact'&&b.id.startsWith('passage_wall_')){if(!(node.density??3))continue;Object.assign(next,{x:Math.sign(b.x)*(w/2+.22),y:h+.95,z:-5*d/6-1.2,w:.14,h:.12,d:2.4});}
   if(b.id.startsWith('stair_')&&!b.id.startsWith('stair_wall'))next.w=w;
   if(b.id.startsWith('stair_wall'))next.x=Math.sign(b.x)*(w/2+.14);
   boxes.push(next);
  }
  const unique=new Map(boxes.map(b=>[b.id,b]));
  for(const [id,override]of Object.entries(node.supports||{})){
   const box=unique.get(id);if(!box)continue;
   if(override.enabled===false){unique.delete(id);continue;}
   Object.assign(box,override);delete box.enabled;
  }
  return [...unique.values()];
 }else if(node.type==='column')add('column',0,h/2,0,w,h,d);
 else if(node.type==='wall')add('wall',0,h/2,0,w,h,d);
 else if(node.type==='floor')add('floor',0,h/2,0,w,h,d);
 else if(node.type==='doorway'||node.type==='arch'){
  // 门柱与过梁重叠接合；拱柱保留拱肩高度，避免悬空的构件。
  const t=w*.18,post=node.type==='doorway'?h*.88:h*.64;add('left-pier',-(w-t)/2,post/2,0,t,post,d);add('right-pier',(w-t)/2,post/2,0,t,post,d);
  if(node.type==='doorway')add('lintel',0,h*.88,0,w,h*.24,d);
  else{
   // 拱券使用分段体块，保留原型的体素感；曲率是人工规则。
   for(let i=0;i<9;i++){const angle=(i+.5)*Math.PI/9;add('arch-'+i,Math.cos(angle)*(w-t)/2,h*.64+Math.sin(angle)*h*.25,0,w/7,h*.18,d);}
  }
 }
 return boxes;
}
