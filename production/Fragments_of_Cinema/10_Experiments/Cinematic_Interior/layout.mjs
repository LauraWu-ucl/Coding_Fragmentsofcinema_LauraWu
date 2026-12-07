// 独立电影空间装配：尺寸、结构及家具摆位为作者规则，来源身份独立记录。
import {boxesFor} from '/shared/geometry.mjs';
export const FILM='BELLE DE JOUR';
export function makeLayout(){
 const boxes=[];const add=(id,x,y,z,w,h,d,material='wall',role='barrier')=>boxes.push({id,x,y,z,w,h,d,material,role});
 const wall=(id,x,z,w,d,h=3.25,y=0)=>add(id,x,y+h/2,z,w,h,d,'wall');
 // 两间完整围合的房间共享门洞；上层画廊由原型踏步连接，不生成跨电影走廊。
 add('salon-floor',0,-.14,2,10,.28,10,'floor','support');add('ante-floor',0,-.14,-6.5,10,.28,7,'floor','support');
 wall('west',-5, -1.5,.3,17);wall('east',5,-1.5,.3,17);wall('south',0,7,10,.3);
 wall('north',0,-10,10,.3,4.7);wall('ante-west-high',-5,-6.5,.3,7,1.45,3.25);wall('ante-east-high',5,-6.5,.3,7,1.45,3.25);
 wall('partition-left',-3.05,-3,3.9,.3);wall('partition-right',3.05,-3,3.9,.3);add('door-header',0,2.77,-3,2.2,.96,.3,'wall');
 add('salon-ceiling',0,3.35,2,10,.22,10,'ceiling');add('ante-ceiling',0,4.8,-6.5,10,.22,7,'ceiling');
 // 楼梯保持 7875 的台阶序列；去掉原型独立地台，改用本房间的真实楼板与落台。
 const stairs={type:'staircase',steps:10,density:0,dimensions:{width:1.7,height:1.6,depth:3.2},supports:{}};
 for(const b of boxesFor(stairs).filter(b=>/^stair_\d+$/.test(b.id))){
  add(b.id,b.x+2.8,b.y,b.z-6,b.w,b.h,b.d,'wood','support');
  // 两侧栏杆跟随每级标高，保留上下端的正面入口。
  for(const side of [-1,1]){add('stair-baluster-'+side+b.id,2.8+side*.95,b.h+.32,b.z-6,.055,.64,.055,'wood');add('stair-handrail-'+side+b.id,2.8+side*.95,b.h+.66,b.z-6,.07,.07,b.d+.035,'brass');}
 }
 add('gallery-landing',2.95,1.46,-9.3,3.8,.28,1.3,'wood','support');
 add('gallery-walk',-.7,1.46,-9.3,3.5,.28,1.3,'wood','support');
 // 画廊边缘保留楼梯入口，栏杆之间没有阻挡行走的隐藏碰撞箱。
 // 落台与外墙接齐；端栏和入口两侧栏杆防止角色落入边缘缝隙。
 add('gallery-end-rail',-2.48,2.03,-9.3,.07,.08,1.35,'brass');
 for(const [x,w]of [[1.45,.8],[4.3,1.1]]){add('landing-front-rail-'+x,x,2.2,-8.6,w,.08,.07,'brass');for(let u=x-w/2+.1;u<x+w/2;u+=.35)add('landing-front-post-'+x+'-'+u,u,1.92,-8.6,.055,.58,.055,'wood');}
 add('gallery-rail',-.6,2.05,-8.58,3.5,.08,.08,'brass');
 for(let x=-2.3;x<1.2;x+=.5)add('gallery-baluster-'+x,x,1.83,-8.58,.055,.46,.055,'wood');

 const furniture=[
  {id:'chair-01',kind:'chair',position:{x:-2.9,y:0,z:.5},rotation:{x:0,y:30,z:0},dimensions:{width:.88,height:1.02,depth:.82}},
  {id:'chair-02',kind:'chair',position:{x:-2.8,y:0,z:3.5},rotation:{x:0,y:140,z:0},dimensions:{width:.88,height:1.02,depth:.82}},
  {id:'chair-03',kind:'chair',position:{x:-3.4,y:0,z:-6.5},rotation:{x:0,y:65,z:0},dimensions:{width:.88,height:1.02,depth:.82}},
  {id:'cabinet-01',kind:'cabinet',position:{x:3.85,y:0,z:1},rotation:{x:0,y:-90,z:0},dimensions:{width:1.05,height:1.55,depth:.48}},
  {id:'cabinet-02',kind:'cabinet',position:{x:-3.2,y:0,z:-9.25},rotation:{x:0,y:0,z:0},dimensions:{width:1.05,height:1.55,depth:.48}}
 ];
 add('table-top',-2.7,.53,2,1.15,.12,.8,'wood');for(const x of [-3.13,-2.27])for(const z of [1.75,2.25])add('table-leg-'+x+z,x,.25,z,.07,.5,.07,'wood');
 return {boxes,furniture,spawn:{x:0,y:0,z:3.6,grounded:true,vy:0},zones:[{id:'salon',title:'The drawing room',bounds:[-5,-3,5,7]},{id:'ante',title:'The antechamber',bounds:[-5,-10,5,-3]},{id:'gallery',title:'The upper gallery',bounds:[-5,-10,5,-8.5],height:1.4}]};
}
