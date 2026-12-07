// 运动沿用 Explore 的碰撞、重力与 7875 小步行走；这里只改善输入、转身、动画与第三人称镜头。
import * as T from '/vendor/three.module.js';
import {move,gravity} from '/shared/navigation.mjs';
export class PlayerController{
 constructor({scene,camera,canvas,world,spawn,proxies}){
  Object.assign(this,{camera,canvas,world,proxies});this.start={...spawn};this.player={...spawn};this.keys=new Set();this.velocity=new T.Vector2();this.yaw=0;this.pitch=.22;this.distance=3.4;this.armDistance=3.4;this.walkClock=0;this.focused=false;
  this.avatar=new T.Group();this.avatar.rotation.y=Math.PI;scene.add(this.avatar);const cube=new T.BoxGeometry(1,1,1);this.materials=[];
  const mat=c=>{const m=new T.MeshStandardMaterial({color:c,roughness:1});this.materials.push(m);return m;};const coat=mat('#a29372'),skin=mat('#d9b795'),dark=mat('#35332e');
  const part=(m,x,y,z,w,h,d)=>{const p=new T.Mesh(cube,m);p.position.set(x,y,z);p.scale.set(w,h,d);p.castShadow=p.receiveShadow=true;this.avatar.add(p);return p;};
  part(coat,0,.62,0,.31,.42,.22);part(skin,0,.96,0,.23,.26,.23);part(dark,0,1.09,-.01,.25,.055,.25);part(dark,0,.99,-.09,.235,.18,.065);part(skin,0,.81,0,.11,.07,.11);part(dark,0,.69,.12,.035,.21,.018);for(const sign of [-1,1])part(dark,sign*.055,1.0,.12,.025,.025,.012);
  this.legs=[];this.arms=[];
  // 肢体围绕髋部/肩部转动，保留方块人比例与脚底锚点。
  for(const sign of [-1,1]){const hip=new T.Group();hip.position.set(sign*.085,.43,0);this.avatar.add(hip);const leg=new T.Mesh(cube,dark);leg.position.y=-.21;leg.scale.set(.13,.42,.16);leg.castShadow=true;hip.add(leg);this.legs.push(hip);const shoulder=new T.Group();shoulder.position.set(sign*.21,.78,0);this.avatar.add(shoulder);const arm=new T.Mesh(cube,coat);arm.position.y=-.17;arm.scale.set(.11,.34,.15);arm.castShadow=true;shoulder.add(arm);this.arms.push(shoulder);}
  this.ray=new T.Raycaster();this.target=new T.Vector3(spawn.x,spawn.y+.88,spawn.z);this.visualY=spawn.y;
  canvas.tabIndex=0;canvas.addEventListener('keydown',e=>{const k=e.key.toLowerCase();if(['w','a','s','d','arrowup','arrowdown','arrowleft','arrowright','shift','r','e'].includes(k)){e.preventDefault();this.keys.add(k);if(k==='r')this.reset();if(k==='e'&&!e.repeat)this.inspect?.();}});
  window.addEventListener('keyup',e=>this.keys.delete(e.key.toLowerCase()));window.addEventListener('blur',()=>this.keys.clear());canvas.addEventListener('blur',()=>{this.keys.clear();this.focused=false;});canvas.addEventListener('focus',()=>this.focused=true);
  let drag=null;canvas.onpointerdown=e=>{canvas.focus({preventScroll:true});canvas.setPointerCapture(e.pointerId);drag={x:e.clientX,y:e.clientY};};canvas.onpointermove=e=>{if(!drag)return;this.yaw-=(e.clientX-drag.x)*.005;this.pitch=T.MathUtils.clamp(this.pitch+(e.clientY-drag.y)*.004,-.1,.9);drag={x:e.clientX,y:e.clientY};};canvas.onpointerup=canvas.onpointercancel=()=>drag=null;
  canvas.addEventListener('wheel',e=>{e.preventDefault();this.distance=T.MathUtils.clamp(this.distance+Math.sign(e.deltaY)*.3,1.4,4.5);},{passive:false});
 }
 reset(){this.player={...this.start};this.velocity.set(0,0);this.visualY=this.start.y;this.target.set(this.start.x,this.start.y+.88,this.start.z);this.yaw=0;this.pitch=.22;this.armDistance=this.distance;this.cameraPitch=this.pitch;this.avatar.rotation.y=Math.PI;this.onReset?.();this.canvas.focus({preventScroll:true});}
 safeDistance(target,desired){
  // 中心与四个近裁剪面偏移探针防止镜头穿墙、门框或天花板；近墙立即收臂，远离时平滑恢复。
  const delta=desired.clone().sub(target),length=delta.length(),direction=delta.normalize(),right=new T.Vector3().crossVectors(direction,new T.Vector3(0,1,0)).normalize();let distance=length;
  for(const offset of [new T.Vector3(),right.clone().multiplyScalar(.12),right.clone().multiplyScalar(-.12),new T.Vector3(0,.1,0),new T.Vector3(0,-.1,0)]){this.ray.set(target.clone().add(offset),direction);this.ray.near=.025;this.ray.far=length+.16;const hit=this.ray.intersectObjects(this.proxies,false)[0];if(hit)distance=Math.min(distance,Math.max(.06,hit.distance-.16));}
  return distance;
 }
 update(dt){
  dt=Math.min(.045,dt);const held=k=>Number(this.keys.has(k)),forward=held('w')+held('arrowup')-held('s')-held('arrowdown'),side=held('d')+held('arrowright')-held('a')-held('arrowleft');const input=new T.Vector2(side,forward);if(input.length()>1)input.normalize();const speed=held('shift')?3.5:2.15;
  const desired=new T.Vector2((input.x*Math.cos(this.yaw)-input.y*Math.sin(this.yaw))*speed,(-input.x*Math.sin(this.yaw)-input.y*Math.cos(this.yaw))*speed);this.velocity.lerp(desired,1-Math.exp(-(input.length()?19:25)*dt));
  const old=this.player;this.player=move(this.world,this.player,this.velocity.x*dt,this.velocity.y*dt);this.player=gravity(this.world,this.player,dt);if(this.player.y<-4)this.reset();
  const travelled=Math.hypot(this.player.x-old.x,this.player.z-old.z);if(travelled>.0001){const facing=Math.atan2(this.velocity.x,this.velocity.y),angle=Math.atan2(Math.sin(facing-this.avatar.rotation.y),Math.cos(facing-this.avatar.rotation.y));this.avatar.rotation.y+=angle*(1-Math.exp(-14*dt));this.walkClock+=travelled*10;}
  const stride=travelled>.001?Math.sin(this.walkClock)*.45:0;this.legs.forEach((p,i)=>p.rotation.x=stride*(i?1:-1));this.arms.forEach((p,i)=>p.rotation.x=stride*(i?-1:1));this.visualY=T.MathUtils.lerp(this.visualY,this.player.y,1-Math.exp(-25*dt));this.avatar.position.set(this.player.x,this.visualY,this.player.z);
  const focus=new T.Vector3(this.player.x,this.visualY+.88,this.player.z);this.target.lerp(focus,1-Math.exp(-16*dt));let direction=new T.Vector3(Math.sin(this.yaw)*Math.cos(this.pitch),Math.sin(this.pitch),Math.cos(this.yaw)*Math.cos(this.pitch));
  // 低天花板附近优先平缓降低俯角，避免镜头突然退进角色头部。
  let effectivePitch=this.pitch;const normalReach=this.safeDistance(this.target,this.target.clone().addScaledVector(direction,this.distance));
  if(normalReach<this.distance*.72){const flat=new T.Vector3(Math.sin(this.yaw),0,Math.cos(this.yaw));if(this.safeDistance(this.target,this.target.clone().addScaledVector(flat,this.distance))>normalReach+.5)effectivePitch=0;}
  this.cameraPitch=T.MathUtils.lerp(this.cameraPitch??this.pitch,effectivePitch,1-Math.exp(-10*dt));direction.set(Math.sin(this.yaw)*Math.cos(this.cameraPitch),Math.sin(this.cameraPitch),Math.cos(this.yaw)*Math.cos(this.cameraPitch));
  const available=this.safeDistance(this.target,this.target.clone().addScaledVector(direction,this.distance));this.armDistance=available<this.armDistance?available:T.MathUtils.lerp(this.armDistance,available,1-Math.exp(-5*dt));const candidate=this.target.clone().addScaledVector(direction,this.armDistance);this.camera.position.copy(candidate);this.camera.lookAt(this.target);
  const opacity=this.armDistance<.5?0:T.MathUtils.clamp((this.armDistance-.5)/.85,.15,1);this.materials.forEach(m=>{m.transparent=opacity<1;m.opacity=opacity;});this.avatar.visible=opacity>0;
  return {player:this.player,cameraDistance:this.armDistance,speed:travelled/Math.max(dt,.001),focused:this.focused};
 }
}
