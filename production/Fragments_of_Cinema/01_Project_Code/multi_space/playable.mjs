// 隔离 B2 仅编排已有控制器：不复制运动物理，也不改变源空间。
import * as T from '/vendor/three.module.js';
import {PlayerController} from '/controller.mjs';
import {spawn,blocked,surfaces} from '/shared/navigation.mjs';
import {findSupportedPath} from '/world/shared-scene.mjs';
import {connectedWorld} from '/corridors.mjs';
const point=p=>({x:p[0],y:p[1],z:p[2],vy:0,grounded:true});
export class PlayableAssembly{
 constructor(scene,camera,canvas){Object.assign(this,{scene,camera,canvas});this.active=false;this.proxyResources=[];this.orbit={};for(const k of ['onpointerdown','onpointermove','onpointerup','onwheel'])this.orbit[k]=canvas[k];}
 prepare(config,inputs,layer,views){
  this.leave();this.config=config;this.inputs=inputs;this.layer=layer;this.world=connectedWorld(config,inputs,layer);this.key='foc:B2:'+config.configuration_id+':'+layer.connection_layer_id;
  this.proxyResources.forEach(x=>x.dispose());this.proxyResources=[];const proxies=[];
  // 虚拟镜头碰撞网格不在渲染根中；显式添加父变换，避免旋转空间镜头穿墙。
  views.forEach((v,i)=>{const root=new T.Group(),t=config.spaces[i].world_transform;root.position.fromArray(t.position);root.rotation.y=T.MathUtils.degToRad(t.rotation_y);for(const mesh of v.proxies){root.add(mesh.parent);proxies.push(mesh);}root.updateMatrixWorld(true);});
  // 相邻相同截面的盒仅为镜头合并，物理碰撞仍使用完整体素盒。
  let boxes=layer.collision_boxes.map(b=>({...b}));for(const axis of ['x','z']){const size=axis==='x'?'w':'d',other=axis==='x'?'z':'x',os=axis==='x'?'d':'w',groups=new Map();for(const b of boxes){const k=[b.y,b.h,b[other],b[os],b.role].map(v=>typeof v==='number'?v.toFixed(5):v).join('|');if(!groups.has(k))groups.set(k,[]);groups.get(k).push(b);}boxes=[];for(const list of groups.values()){list.sort((a,b)=>a[axis]-b[axis]);let prev;for(const b of list){if(prev&&Math.abs(prev[axis]+prev[size]/2-(b[axis]-b[size]/2))<.0001){const low=prev[axis]-prev[size]/2;prev[size]=b[axis]+b[size]/2-low;prev[axis]=low+prev[size]/2;}else{prev={...b};boxes.push(prev);}}}}
  const geo=new T.BoxGeometry(1,1,1),mat=new T.MeshBasicMaterial({side:T.DoubleSide});this.proxyResources=[geo,mat];for(const b of boxes){const mesh=new T.Mesh(geo,mat);mesh.position.set(b.x,b.y,b.z);mesh.scale.set(b.w,b.h,b.d);mesh.updateMatrixWorld(true);proxies.push(mesh);}
  const origin=spawn(this.world);if(!origin)throw Error('No supported, unobstructed player spawn');
  if(!this.controller){this.controller=new PlayerController({scene:this.scene,camera:this.camera,canvas:this.canvas,world:this.world,spawn:origin,proxies});this.playHandlers={};for(const k of ['onpointerdown','onpointermove','onpointerup'])this.playHandlers[k]=this.canvas[k];}
  Object.assign(this.controller,{world:this.world,proxies,start:origin});this.controller.onReset=()=>{if(this.journey)this.journey.error='Unexpected player reset';};this.controller.avatar.visible=false;Object.assign(this.canvas,this.orbit);
 }
 enter(restore=true){if(!this.controller)throw Error('Load a saved physical corridor layer first');this.active=true;Object.assign(this.canvas,this.playHandlers);this.canvas.onwheel=e=>e.preventDefault();this.controller.reset();if(restore){try{const p=JSON.parse(localStorage.getItem(this.key));if(p&&surfaces(this.world,p.x,p.z).some(y=>Math.abs(y-p.y)<.1)&&!blocked(this.world,p.x,p.y,p.z)){this.controller.player={...p,vy:0,grounded:true};this.controller.yaw=p.yaw||0;}}catch{}}this.canvas.focus();}
 leave(){this.active=false;if(this.controller){this.controller.keys.clear();this.controller.avatar.visible=false;}Object.assign(this.canvas,this.orbit);this.journey=null;}
 reset(){this.journey=null;this.controller.reset();}
 route(){
  const links=this.layer.connections,spaces=this.config.spaces,w=this.world,route=[{...this.controller.start}],append=(target,index)=>{const b=spaces[index].world_bounds,from=route.at(-1),p=findSupportedPath(w,from,target,[b.min[0]-.4,b.min[2]-.4,b.max[0]+.4,b.max[2]+.4]);if(!p)throw Error('No walkable interior route in '+spaces[index].title);route.push(...p.slice(1));};
  for(let i=0;i<links.length;i++){append(point(links[i].path[0]),i);route.push(...links[i].path.slice(1).map(point));}
  const end=spawn({groups:w.groups,spawnHints:[w.spawnHints.at(-1)]});append(end,spaces.length-1);return [...route,...route.slice(0,-1).reverse()];
 }
 verify(stairs=false){this.enter(false);let points=this.route();if(stairs){const a=this.inputs[0].architectural_assembly,r=a.stairs?.[0],space=this.config.spaces[0];if(!r)throw Error('First space has no saved staircase');const transform=p=>{const v=new T.Vector3(p.x,p.y,p.z).applyAxisAngle(new T.Vector3(0,1,0),space.world_transform.rotation_y*Math.PI/180).add(new T.Vector3(...space.world_transform.position));return {x:v.x,y:v.y,z:v.z};},b=space.world_bounds,entry=transform(r.entry),via=findSupportedPath(this.world,this.controller.start,entry,[b.min[0],b.min[2],b.max[0],b.max[2]]);if(!via)throw Error('Stair approach is not walkable');points=[...via,transform(r.exit),transform(r.landing),transform(r.exit),...via.slice().reverse()];}this.journey={points,index:1,samples:0,started:performance.now(),lastProgress:performance.now(),visited:new Set(),maxStep:0,maxElevation:this.controller.player.y};return points.length;}
 update(dt){if(!this.active)return;const c=this.controller,j=this.journey;if(j&&!j.done&&!j.error){let t=j.points[j.index],p=c.player;if(Math.hypot(t.x-p.x,t.z-p.z)<.095&&Math.abs(t.y-p.y)<.2){j.index++;j.lastProgress=performance.now();t=j.points[j.index];}if(!t){j.done=true;j.finished=performance.now();c.keys.clear();}else{c.yaw=Math.atan2(-(t.x-p.x),-(t.z-p.z));c.keys=new Set(['w','shift']);if(performance.now()-j.lastProgress>7000)j.error='Controller stalled at waypoint '+j.index;}}
  const before={...c.player},result=c.update(dt);if(j){j.samples++;j.maxElevation=Math.max(j.maxElevation,c.player.y);j.maxStep=Math.max(j.maxStep,Math.hypot(c.player.x-before.x,c.player.z-before.z));for(const s of this.config.spaces){const b=s.world_bounds,p=c.player;if(p.x>b.min[0]&&p.x<b.max[0]&&p.z>b.min[2]&&p.z<b.max[2])j.visited.add(s.canvas_id);}if(j.error)c.keys.clear();}
  if(performance.now()-(this.savedAt||0)>1000){localStorage.setItem(this.key,JSON.stringify({...c.player,yaw:c.yaw}));this.savedAt=performance.now();}
  return {...result,journey:j?{complete:!!j.done,error:j.error||null,waypoint:j.index,total:j.points.length,visited:j.visited.size,samples:j.samples,maxStep:j.maxStep,maxElevation:j.maxElevation,seconds:((j.finished||performance.now())-j.started)/1000}:null};
 }
}
