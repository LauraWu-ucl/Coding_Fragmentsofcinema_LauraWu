// 轻量三轴手柄复用已安装的 Three.js；不引入依赖或改变源几何生成器。
import * as T from '/reference-world/vendor/three.module.js';
export class Gizmo{
 constructor(scene,camera,canvas,getEntity,onChange,onSelect){
  Object.assign(this,{scene,camera,canvas,getEntity,onChange,onSelect});this.root=new T.Group();scene.add(this.root);this.mode='orbit';this.ray=new T.Raycaster();this.box=new T.Box3Helper(new T.Box3(),0xc5a47e);this.box.visible=false;scene.add(this.box);
 }
 select(group){this.group=group;this.build();}
 setMode(mode){this.mode=mode;this.build();}
 build(){
  this.root.children.forEach(m=>{m.geometry.dispose();m.material.dispose();});this.root.clear();this.root.visible=!!this.group&&this.mode!=='orbit';this.box.visible=!!this.group;
  if(!this.root.visible)return;
  for(const [i,axis]of ['x','y','z'].entries()){
   const mat=new T.MeshBasicMaterial({color:[0xc5a47e,0xe1d5bc,0x929ba8][i],depthTest:false,transparent:true,opacity:.95});let geometry,mesh;
   if(this.mode==='rotate'){
    geometry=new T.TorusGeometry(1,.035,6,48);mesh=new T.Mesh(geometry,mat);if(axis==='x')mesh.rotation.y=Math.PI/2;if(axis==='y')mesh.rotation.x=Math.PI/2;
   }else{
    geometry=new T.BoxGeometry(...['x','y','z'].map(a=>a===axis?1.15:.065));mesh=new T.Mesh(geometry,mat);mesh.position[axis]=.7;
   }
   mesh.renderOrder=100;mesh.userData.axis=axis;this.root.add(mesh);
  }
 }
 update(){if(!this.group)return;this.group.updateMatrixWorld(true);this.box.box.setFromObject(this.group);this.root.position.copy(this.group.position);this.root.scale.setScalar(Math.max(.65,this.camera.position.distanceTo(this.root.position)*.11));}
 down(e){
  if(!this.root.visible)return false;this.update();const r=this.canvas.getBoundingClientRect();this.ray.setFromCamera(new T.Vector2((e.clientX-r.left)*2/r.width-1,1-(e.clientY-r.top)*2/r.height),this.camera);const hit=this.ray.intersectObjects(this.root.children)[0];if(!hit)return false;
  const entity=this.getEntity();if(!entity)return false;
  const axis=hit.object.userData.axis,origin=this.root.position.clone(),end=origin.clone();end[axis]+=1;const a=origin.project(this.camera),b=end.project(this.camera);const vx=(b.x-a.x)*r.width/2,vy=-(b.y-a.y)*r.height/2,pixels=Math.hypot(vx,vy);
  this.drag={axis,x:e.clientX,y:e.clientY,initial:structuredClone(entity),vx: vx/Math.max(pixels,1),vy:vy/Math.max(pixels,1),pixels:Math.max(pixels,8)};return true;
 }
 move(e){
  if(!this.drag)return false;const d=this.drag,n=this.getEntity(),dx=e.clientX-d.x,dy=e.clientY-d.y,amount=(dx*d.vx+dy*d.vy)/d.pixels;
  const key={x:'width',y:'height',z:'depth'}[d.axis];
  if(this.mode==='move'){n.position[d.axis]=T.MathUtils.clamp(d.initial.position[d.axis]+amount,-100,100);this.group.position[d.axis]=n.position[d.axis];}
  else if(this.mode==='rotate'){n.rotation[d.axis]=T.MathUtils.clamp(d.initial.rotation[d.axis]+(dx-dy)*.65,-360,360);this.group.rotation[d.axis]=T.MathUtils.degToRad(n.rotation[d.axis]);}
  else if(this.mode==='scale'){n.dimensions[key]=T.MathUtils.clamp(d.initial.dimensions[key]+amount,.1,n.support_id?100:30);this.group.scale[d.axis]=n.dimensions[key]/d.initial.dimensions[key];}
  this.update();return true;
 }
 up(){if(!this.drag)return false;this.drag=null;this.onChange();return true;}
}
