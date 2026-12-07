// 复用 7875 的 Three.js、暖色光照、盒体和轨道镜头；该页不连接主项目写入接口。
import * as T from './vendor/three.module.js';
// 同一体素格中的人工语义部件，独立于 8894 的轮廓挤出算法。
import {buildChair} from './chair.mjs';
const $=id=>document.getElementById(id),viewport=$('viewport');
let renderer,scene,camera,model,palettes,body,yaw=.6,pitch=.20,zoom=4,pointer;
// 与 8894 相同的盒体、实例颜色与 Lambert 材质，不加载新依赖。
const unit=new T.BoxGeometry(1,1,1),material=new T.MeshLambertMaterial({color:'#ffffff'});
function build(){
 if(!palettes)return;
 try{
 const parameters={width:Number($('width').value),height:Number($('height').value),depth:Number($('depth').value),resolution:Number($('resolution').value)};
 for(const id of ['width','height','depth'])if(!$(id).checkValidity()){$(id).reportValidity();return;}
 body=buildChair(parameters);
 for(const mesh of [...model.children]){model.remove(mesh);mesh.dispose();}
 const dummy=new T.Object3D(),color=new T.Color();
 for(const [part,cells]of Object.entries(body.parts)){
  if(!cells.length)continue;const palette=palettes.palettes[part],mesh=new T.InstancedMesh(unit,material,cells.length);mesh.name=part;
  for(const [index,cell]of cells.entries()){
   const u=Math.floor(cell.u*palette.size),v=Math.floor(cell.v*palette.size),rgb=palette.rgb[v*palette.size+u];
   color.setRGB(rgb[0]/255,rgb[1]/255,rgb[2]/255,T.SRGBColorSpace);
   dummy.position.set(cell.x,cell.y,cell.z);dummy.scale.setScalar(cell.cell);dummy.updateMatrix();mesh.setMatrixAt(index,dummy.matrix);mesh.setColorAt(index,color);
  }
  mesh.instanceMatrix.needsUpdate=true;mesh.instanceColor.needsUpdate=true;mesh.computeBoundingSphere();model.add(mesh);
 }
 viewport.dataset.voxels=body.count;viewport.dataset.resolution=body.resolution;viewport.dataset.parts=model.children.length;
 const missing=Object.entries(body.parts).filter(([,cells])=>!cells.length).map(([name])=>name);
 $('status').textContent=`${body.count.toLocaleString()} solid voxels · ${model.children.length} semantic parts · ${body.width} W × ${body.height} H × ${body.depth} D authored units`+(missing.length?' · Too coarse for: '+missing.join(', '):' · seat, back, wings, arms and four distinct legs');
 }catch(e){$('status').textContent='Model unavailable: '+e.message;}
}
async function load(){
 try{const response=await fetch('/api/palettes');palettes=await response.json();if(!response.ok)throw Error(palettes.error);build();$('provenance').textContent=`${palettes.film} · source ${palettes.source_id} · fragment ${palettes.fragment_id} · SAM mask ${palettes.mask_sha256}. Colour regions are authored correspondences. Rear legs reuse visible leg colours; hidden geometry is assumed.`;}
 catch(e){$('status').textContent='Source unavailable: '+e.message;}
}
function start(){
 renderer=new T.WebGLRenderer({antialias:true});renderer.setPixelRatio(Math.min(devicePixelRatio,1.75));viewport.append(renderer.domElement);
 scene=new T.Scene();scene.background=new T.Color('#242321');scene.fog=new T.Fog('#242321',26,65);camera=new T.PerspectiveCamera(48,1,.1,90);
 scene.add(new T.HemisphereLight('#fff1da','#444850',2.1));const light=new T.DirectionalLight('#ffd9b1',2.15);light.position.set(-5,10,7);scene.add(light);
 model=new T.Group();scene.add(model);const floorGrid=new T.GridHelper(20,20,0x4d4840,0x34322e);floorGrid.position.y=-.02;scene.add(floorGrid);
 // 尺寸与体素分辨率只重建本实验的部件，不写入主项目。
 for(const id of ['width','height','depth','resolution'])$(id).onchange=build;
 $('front').onclick=()=>{yaw=0;pitch=0;zoom=Math.max(body.width,body.height,body.depth)*2.1;};$('orbit').onclick=()=>{yaw=.6;pitch=.2;zoom=Math.max(body.width,body.height,body.depth)*2.1;};
 const canvas=renderer.domElement;canvas.onpointerdown=e=>{canvas.setPointerCapture(e.pointerId);pointer={x:e.clientX,y:e.clientY};};
 canvas.onpointermove=e=>{if(!pointer)return;yaw-=(e.clientX-pointer.x)*.008;pitch+=(e.clientY-pointer.y)*.006;pointer={x:e.clientX,y:e.clientY};};canvas.onpointerup=canvas.onpointercancel=()=>pointer=null;
 canvas.addEventListener('wheel',e=>{e.preventDefault();zoom+=Math.sign(e.deltaY)*.2;},{passive:false});
 new ResizeObserver(()=>{const w=viewport.clientWidth,h=viewport.clientHeight;renderer.setSize(w,h,false);camera.aspect=w/h;camera.updateProjectionMatrix();}).observe(viewport);
 function render(){pitch=T.MathUtils.clamp(pitch,-1.3,1.3);zoom=T.MathUtils.clamp(zoom,1.5,15);const target=new T.Vector3(0,(body?.height||1.9)*.5,0);camera.position.set(zoom*Math.sin(yaw)*Math.cos(pitch),target.y+zoom*Math.sin(pitch),zoom*Math.cos(yaw)*Math.cos(pitch));camera.lookAt(target);renderer.render(scene,camera);requestAnimationFrame(render);}render();load();
}
try{start();}catch(e){$('status').textContent='WebGL rendering unavailable: '+e.message;}
