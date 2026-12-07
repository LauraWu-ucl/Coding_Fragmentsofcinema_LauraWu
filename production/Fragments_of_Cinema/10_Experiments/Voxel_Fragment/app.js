// 复用 7875 的 Three.js、暖色光照、盒体和轨道镜头；该页不连接主项目写入接口。
import * as T from './vendor/three.module.js';
const $=id=>document.getElementById(id),viewport=$('viewport');
let renderer,scene,camera,model,grid,mesh,yaw=.55,pitch=.22,zoom=8.5,pointer,serial=0;
// 实例颜色由 instanceColor 提供；盒体没有顶点颜色属性，不能额外启用 vertexColors。
const unit=new T.BoxGeometry(1,1,1),material=new T.MeshLambertMaterial({color:'#ffffff'});
function build(){
 if(!grid)return;const depth=Number($('depth').value),scale=5/Math.max(grid.width,grid.height),pitchZ=grid.block*scale,layers=Math.ceil(depth/pitchZ),count=grid.cells.length*layers;
 if(mesh){model.remove(mesh);mesh.dispose();}
 mesh=new T.InstancedMesh(unit,material,count);const dummy=new T.Object3D(),color=new T.Color();let index=0;
 // 每个前景格沿 Z 填满连续立方体层，不使用图片平面或透明贴图。
 for(const cell of grid.cells){
  color.setRGB(cell.rgb[0]/255,cell.rgb[1]/255,cell.rgb[2]/255,T.SRGBColorSpace);
  for(let z=0;z<layers;z++){
   const thickness=Math.min(pitchZ,depth-z*pitchZ);
   dummy.position.set((cell.x+cell.w/2-grid.width/2)*scale,(grid.height-cell.y-cell.h/2)*scale,-depth/2+z*pitchZ+thickness/2);
   dummy.scale.set(cell.w*scale,cell.h*scale,thickness);dummy.updateMatrix();mesh.setMatrixAt(index,dummy.matrix);mesh.setColorAt(index,color);index++;
  }
 }
 mesh.instanceMatrix.needsUpdate=true;mesh.instanceColor.needsUpdate=true;mesh.computeBoundingSphere();model.add(mesh);
 viewport.dataset.voxels=count;viewport.dataset.depth=depth;viewport.dataset.resolution=grid.resolution;
 $('depth-label').textContent=depth.toFixed(1);$('status').textContent=`${grid.cells.length.toLocaleString()} foreground cells · ${layers} solid depth layers · ${count.toLocaleString()} voxels · front grid/mask overlap ${(grid.silhouette_iou*100).toFixed(1)}%`;
}
async function load(){const number=++serial;$('status').textContent='Building from verified source pixels…';
 try{const r=await fetch('/api/voxels?resolution='+$('resolution').value);const data=await r.json();if(!r.ok)throw Error(data.error);if(number!==serial)return;grid=data;build();$('provenance').textContent=`${grid.film} · source ${grid.source_id} · fragment ${grid.fragment_id} · SAM mask ${grid.mask_sha256} · Colours: ${grid.sampling}.`;}
 catch(e){$('status').textContent='Experiment unavailable: '+e.message;}
}
function start(){
 renderer=new T.WebGLRenderer({antialias:true});renderer.setPixelRatio(Math.min(devicePixelRatio,1.75));viewport.append(renderer.domElement);
 scene=new T.Scene();scene.background=new T.Color('#242321');scene.fog=new T.Fog('#242321',26,65);camera=new T.PerspectiveCamera(48,1,.1,90);
 scene.add(new T.HemisphereLight('#fff1da','#444850',2.1));const light=new T.DirectionalLight('#ffd9b1',2.15);light.position.set(-5,10,7);scene.add(light);
 model=new T.Group();scene.add(model);const floorGrid=new T.GridHelper(20,20,0x4d4840,0x34322e);floorGrid.position.y=-.02;scene.add(floorGrid);
 $('resolution').onchange=load;$('depth').oninput=build;$('front').onclick=()=>{yaw=0;pitch=0;zoom=8.5;};$('orbit').onclick=()=>{yaw=.55;pitch=.22;zoom=8.5;};
 const canvas=renderer.domElement;canvas.onpointerdown=e=>{canvas.setPointerCapture(e.pointerId);pointer={x:e.clientX,y:e.clientY};};
 canvas.onpointermove=e=>{if(!pointer)return;yaw-=(e.clientX-pointer.x)*.008;pitch+=(e.clientY-pointer.y)*.006;pointer={x:e.clientX,y:e.clientY};};canvas.onpointerup=canvas.onpointercancel=()=>pointer=null;
 canvas.addEventListener('wheel',e=>{e.preventDefault();zoom+=Math.sign(e.deltaY)*.5;},{passive:false});
 new ResizeObserver(()=>{const w=viewport.clientWidth,h=viewport.clientHeight;renderer.setSize(w,h,false);camera.aspect=w/h;camera.updateProjectionMatrix();}).observe(viewport);
 function render(){pitch=T.MathUtils.clamp(pitch,-1.3,1.3);zoom=T.MathUtils.clamp(zoom,4,18);const target=new T.Vector3(0,2.4,0);camera.position.set(zoom*Math.sin(yaw)*Math.cos(pitch),target.y+zoom*Math.sin(pitch),zoom*Math.cos(yaw)*Math.cos(pitch));camera.lookAt(target);renderer.render(scene,camera);requestAnimationFrame(render);}render();load();
}
try{start();}catch(e){$('status').textContent='WebGL rendering unavailable: '+e.message;}
