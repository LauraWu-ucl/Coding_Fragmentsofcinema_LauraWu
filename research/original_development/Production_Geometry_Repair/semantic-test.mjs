// 椅子直接导入批准的 8895 代码；其余类别采用同样的语义部件体素方法。
import {buildChair,classify as chairClassify} from 'file:///Users/wudi/Desktop/skills/Fragments_of_Cinema/10_Experiments/Semantic_Voxel_Chair/chair.mjs';
export const SEMANTIC_TYPES=['chair','sofa','side_table','christmas_tree','cabinet','window','column','bollard','door','doorway','arch','wall','floor'];
function classify(type,x,y,z){
 const a=Math.abs(x),b=Math.abs(z);if(y<0||y>1||a>.5||b>.5)return null;
 // 家具为独立语义部件的实心体素，不把原掩膜空洞挤出到三维。
 if(type==='sofa'){
  if(y<.15&&a>.32&&a<.46&&b>.25&&b<.44)return 'feet';
  if(y>=.14&&y<.4&&a<.47&&b<.44)return 'base';
  if(y>=.39&&y<.54&&a<.37&&z>-.27&&z<.44)return 'seat';
  if(y>=.4&&y<.96&&a<.46&&z<-.25&&z>-.46)return 'backrest';
  if(y>=.38&&y<.79&&a>.36&&a<.49&&z>-.3&&z<.45)return 'armrests';
 }else if(type==='side_table'){
  if(y>.88&&a<.5&&b<.5)return 'tabletop';
  if(y>.64&&y<=.88&&a<.46&&b<.43)return z>.27?'drawer':'apron';
  if(y>.02&&y<=.65&&a>.29&&a<.46&&b>.27&&b<.44)return 'legs';
 }else if(type==='christmas_tree'){
  if(y<.16&&Math.hypot(x,z)<.075)return 'trunk';
  if(y>=.1&&y<.98){const tier=Math.floor((y-.1)/.18),base=.1+tier*.18,radius=(.98-y)*.52+.025+Math.max(0,.07-(y-base)*.4);if(Math.hypot(x,z)<radius)return y>.81?'crown':Math.floor(y*10)%2?'branches':'foliage';}
 }else if(type==='cabinet'){
  if(y<.09&&a>.29&&a<.44&&b>.24&&b<.39)return 'feet';
  if(y>=.08&&y<.17&&a<=.49&&b<=.45)return 'plinth';
  if(y>=.17&&y<=.97&&a<=.47&&b<=.43){
   if(y>.9||y<.21||a>.415)return 'carcass';
   if(z<-.32)return 'back';
   if(z>.30&&a>.018)return x<0?'left_door':'right_door';
   if(Math.abs(y-.43)<.025||Math.abs(y-.67)<.025)return 'shelf';
  }
  if(z>.43&&z<=.5&&y>.49&&y<.62&&a>.04&&a<.11)return x<0?'handle_left':'handle_right';
 }else if(type==='window'){
  if(y<.07&&a<=.5&&b<=.5)return 'sill';
  if((a>.39||y>.91)&&b<=.42)return 'frame';
  if(a<.035&&y>.07&&y<.92&&b<=.31)return 'mullion';
  if((Math.abs(y-.37)<.025||Math.abs(y-.68)<.025)&&a<.4&&b<=.31)return 'transom';
  if(a<.39&&y>.07&&y<.91&&z>=-.40&&z<=-.20)return x<0?'left_pane':'right_pane';
 }else if(type==='column'||type==='bollard'){
  const radius=Math.hypot(x,z);
  if(y<.075&&a<=.5&&b<=.5)return 'base';
  if(type==='bollard'){
   if(y>=.075&&y<.78&&radius<=.39)return 'shaft';
   if(y>=.76&&y<.82&&radius<=.49)return 'collar';
   if(y>=.8&&(x/.48)**2+(z/.48)**2+((y-.8)/.2)**2<=1)return 'cap';
  }else{
   if(y>=.075&&y<.9&&radius<=.34-.025*y)return 'shaft';
   if(y>=.9&&a<=.48&&b<=.48)return 'capital';
  }
 }else if(type==='door'||type==='doorway'){
  if(y<.04)return 'threshold';
  if((a>.40||y>.92)&&b<=.5)return 'frame';
  if(type==='door'){
   if(x>.22&&x<.35&&y>.46&&y<.57&&z>.30)return 'handle';
   if(a<.38&&y>.04&&y<.92&&z>=.04&&z<=.30){
    if(z>.20&&a<.30&&Math.abs(y-.48)>.035&&y>.13&&y<.84)return 'panels';
    return 'leaf';
   }
  }
 }else if(type==='arch'){
  if(y<.075&&a>.28)return 'base';
  if(y<.56&&a>.33)return 'pier';
  if(y>=.55&&(x/.5)**2+((y-.55)/.45)**2<=1&&(x/.33)**2+((y-.55)/.32)**2>=1){if(a<.07&&y>.87)return 'keystone';return 'arch_ring';}
 }else if(type==='wall'){
  if(y>.91)return 'coping';
  if(a>.41)return 'buttress';
  if(b<=.34)return 'wall_face';
 }else if(type==='floor'){
  if(y<.35)return 'base';
  if(a>.43||b>.43)return 'edge';
  return 'tile';
 }
 return null;
}
export function buildSemantic(node){
 const {width,height,depth}=node.dimensions,resolution=node.resolution??24,type=node.type;
 if(!SEMANTIC_TYPES.includes(type)||![16,24,32,40].includes(resolution)||![width,height,depth].every(v=>Number.isFinite(v)&&v>=.1&&v<=30))throw Error('Unsupported semantic parameters');
 // 标准范围完全复用批准的椅子函数，几何、部件及 UV 顺序逐项保持一致。
 if(type==='chair'&&[width,height,depth].every(v=>v>=.5&&v<=4))return buildChair({width,height,depth,resolution});
 const cell=Math.max(width,height,depth)/resolution,parts={};
 for(let iy=0;iy<Math.ceil(height/cell);iy++)for(let ix=0;ix<Math.ceil(width/cell);ix++)for(let iz=0;iz<Math.ceil(depth/cell);iz++){
  const x=(ix+.5)*cell-width/2,y=(iy+.5)*cell,z=(iz+.5)*cell-depth/2;
  const xn=x/width,yn=y/height,zn=z/depth;
  const part=type==='chair'?chairClassify(xn,yn,zn):classify(type,xn,yn,zn);if(!part)continue;
  let u=xn+.5,v=1-yn;
  if(type==='floor'){v=zn+.5;}
  if(type==='cabinet'&&part==='left_door')u=(xn+.415)/.415;
  if(type==='cabinet'&&part==='right_door')u=xn/.415;
  // 极端尺寸的椅子仍使用原分类器与原部件 UV，不替换成挤出轮廓。
  if(type==='chair'){
   if(part==='backrest'){u=(xn+.32)/.64;v=(.975-yn)/.635;}
   else if(part.endsWith('wing')){u=(Math.abs(xn)-.295)/.17;v=(.985-yn)/.505;}
   else if(part.endsWith('armrest')){u=(zn+.215)/.62;v=(.53-yn)/.265;}
   else if(part.startsWith('seat')){u=(xn+.414)/.828;v=(.39-zn)/.72;}
   else if(part.startsWith('leg')){u=Math.abs(xn)*2;v=(.255-yn)/.255;}
  }
  (parts[part]??=[]).push({x,y,z,cell,ix,iy,iz,u:Math.max(0,Math.min(.999,u)),v:Math.max(0,Math.min(.999,v))});
 }
 return {parts,cell,width,height,depth,resolution,count:Object.values(parts).reduce((s,c)=>s+c.length,0)};
}
