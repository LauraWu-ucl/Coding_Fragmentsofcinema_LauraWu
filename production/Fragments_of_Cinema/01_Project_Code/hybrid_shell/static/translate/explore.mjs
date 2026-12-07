// Avatar、相机跟随、按键状态与帧步长直接沿用 7875 main.js；几何读取当前 Translate 场景。
import * as T from '/reference-world/vendor/three.module.js';
import {spawn as referenceSpawn} from '/reference-world/world.mjs';
import {makeGroup,spawn,move,gravity,assess,toWorld} from './navigation.mjs';
export class Explorer{
 constructor({scene,camera,unit,viewport,projectId,revision,returnToEdit}){
  Object.assign(this,{scene,camera,viewport,projectId});this.keys=new Set();this.yaw=.68;this.pitch=.43;this.zoom=10.5;
  this.avatar=new T.Group();scene.add(this.avatar);
  const material=color=>new T.MeshLambertMaterial({color}),body=material('#dba26f'),head=material('#ffe8ca'),legs=material('#403c44');
  for(const [m,x,y,z,w,h,d]of [[body,0,.56,0,.48,.48,.32],[head,0,.94,0,.35,.29,.35],[legs,-.125,.18,0,.17,.36,.22],[legs,.125,.18,0,.17,.36,.22]]){const p=new T.Mesh(unit,m);p.position.set(x,y,z);p.scale.set(w,h,d);this.avatar.add(p);}
  const controls=document.createElement('div');controls.className='controls';const reset=document.createElement('button');reset.textContent='Reset Position';reset.onclick=()=>this.reset();const back=document.createElement('button');back.textContent='Return to Translate';back.onclick=returnToEdit;
  this.position=document.createElement('p');this.position.id='player-position';this.position.setAttribute('aria-live','off');this.warning=document.createElement('p');this.warning.id='navigation-warnings';this.warning.setAttribute('role','status');
  controls.append(reset,back);const caption=document.createElement('p');caption.textContent='SAVED PROJECT · revision '+revision+' · Click the world to focus. WASD / arrow keys: move on world X/Z · drag: orbit · wheel: zoom. Walk near a stair to climb. Geometry is authored; textures retain source pixels.';
  viewport.before(controls,caption);viewport.after(this.position,this.warning);
  viewport.onkeydown=e=>{const k=e.key.toLowerCase();if(['w','a','s','d','arrowup','arrowdown','arrowleft','arrowright'].includes(k)){e.preventDefault();this.keys.add(k);}};
  window.addEventListener('keyup',e=>this.keys.delete(e.key.toLowerCase()));window.addEventListener('blur',()=>this.keys.clear());viewport.onblur=()=>this.keys.clear();
 }
 load(groups,nodes,warnings=[]){
  // 每个碰撞组与可见构件共用实际矩阵，重复实例保留独立身份。
  this.world={groups,spawnHints:[]};for(const n of Object.values(nodes)){if(n.type!=='staircase')continue;const g=groups.find(g=>g.identity===n.instance_id);if(!g||!g.upright)continue;const p=referenceSpawn();this.world.spawnHints.push(toWorld(g,p.x,p.y,p.z*n.dimensions.depth/6));}
  this.spawn=spawn(this.world);this.player=this.spawn?{...this.spawn}:null;this.avatar.visible=!!this.player;this.minY=Math.min(0,...groups.flatMap(g=>g.boxes.map(b=>b.y+g.position.y-b.h/2)));
  this.warning.textContent=[...warnings,...assess(this.world,this.spawn)].join(' · ');this.viewport.dataset.walkable=String(!!this.player);this.viewport.dataset.colliders=groups.reduce((sum,g)=>sum+g.boxes.length,0);
 }
 reset(){if(this.spawn){this.player={...this.spawn};this.yaw=.68;this.pitch=.43;this.zoom=10.5;}this.keys.clear();this.viewport.focus({preventScroll:true});}
 drag(dx,dy){this.yaw-=dx*.008;this.pitch+=dy*.006;}
 wheel(sign){this.zoom+=sign*.8;}
 frame(now){
  const dt=Math.min(.045,this.previous===undefined?0:(now-this.previous)/1000);this.previous=now;if(!this.player)return;
  const held=k=>Number(this.keys.has(k));let dx=held('d')+held('arrowright')-held('a')-held('arrowleft'),dz=held('s')+held('arrowdown')-held('w')-held('arrowup');
  if(dx||dz){const length=Math.hypot(dx,dz);dx/=length;dz/=length;this.player=move(this.world,this.player,dx*4.3*dt,dz*4.3*dt);this.avatar.rotation.y=Math.atan2(dx,dz);}
  this.player=gravity(this.world,this.player,dt);if(this.player.y<this.minY-8){this.reset();this.warning.textContent='Fell outside walking surfaces. Position reset. '+this.warning.textContent.replace(/^Fell outside walking surfaces. Position reset. /,'');}
  this.pitch=T.MathUtils.clamp(this.pitch,.18,1.35);this.zoom=T.MathUtils.clamp(this.zoom,3,60);this.avatar.position.set(this.player.x,this.player.y,this.player.z);
  const target=new T.Vector3(this.player.x,this.player.y+.7,this.player.z-1.65);this.camera.position.set(target.x+this.zoom*Math.sin(this.yaw)*Math.cos(this.pitch),target.y+this.zoom*Math.sin(this.pitch),target.z+this.zoom*Math.cos(this.yaw)*Math.cos(this.pitch));this.camera.lookAt(target);
  const p=this.player;this.position.textContent='X '+p.x.toFixed(2)+' / Y '+p.y.toFixed(2)+' / Z '+p.z.toFixed(2)+' · '+(p.grounded?'ON SURFACE':'FALLING');this.viewport.dataset.player=[p.x,p.y,p.z].map(v=>v.toFixed(4)).join(',');this.viewport.dataset.camera=[this.yaw,this.pitch,this.zoom].map(v=>v.toFixed(2)).join(',');
 }
}
