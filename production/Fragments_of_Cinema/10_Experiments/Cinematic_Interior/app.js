// 单片电影实验：只读共享生成器与真实来源颜色，空间装配和灯光均为明确的作者设计。
import * as T from '/vendor/three.module.js';
import {buildSemantic} from '/shared/semantic.mjs';
import {makeGroup,voxelBoxes,blocked} from '/shared/navigation.mjs';
import {makeLayout} from './layout.mjs';
import {PlayerController} from './controller.mjs';
const $=id=>document.getElementById(id),viewport=$('world');
async function start(){
 const response=await fetch('/api/source');if(!response.ok)throw Error('Verified film evidence unavailable');const source=await response.json(),layout=makeLayout(),visited=new Set();
 const renderer=new T.WebGLRenderer({antialias:false,powerPreference:'high-performance'});renderer.setPixelRatio(1);renderer.shadowMap.enabled=true;renderer.shadowMap.type=T.PCFSoftShadowMap;renderer.outputColorSpace=T.SRGBColorSpace;renderer.toneMapping=T.ACESFilmicToneMapping;renderer.toneMappingExposure=1.25;viewport.prepend(renderer.domElement);
 const scene=new T.Scene();scene.background=new T.Color('#22252a');scene.fog=new T.FogExp2('#6e685e',.018);const camera=new T.PerspectiveCamera(56,1,.055,55);
 scene.add(new T.HemisphereLight('#c8d2d7','#5d503b',1.25));
 const fill=new T.DirectionalLight('#c4d5df',1.0);fill.position.set(4,4,5);scene.add(fill);
 const unit=new T.BoxGeometry(1,1,1),architecture=new T.Group();scene.add(architecture);const proxies=[],groups=[],decorationBoxes=[],loader=new T.TextureLoader();
 async function texture(url,repeat){const tex=await loader.loadAsync(url);tex.colorSpace=T.SRGBColorSpace;tex.magFilter=tex.minFilter=T.NearestFilter;tex.generateMipmaps=false;if(repeat){tex.wrapS=tex.wrapT=T.RepeatWrapping;tex.repeat.set(...repeat);}return tex;}
 const [wall,plaster,wood,floor]=await Promise.all(['wall','plaster','wood','floor'].map(k=>texture('/texture/'+k,k==='floor'?[12,12]:k==='wall'?[1.5,1.5]:[2,2])));
 const mat=(color,map=null,extra={})=>new T.MeshStandardMaterial({color,map,roughness:.94,...extra});
 const materials={wall:mat('#e3e2dd',wall),floor:mat('#ded8cb',floor),ceiling:mat('#d1c7ae',plaster),plaster:mat('#e6d9bb',plaster),wood:mat('#d2b990',wood),brass:mat('#a48b56',null,{metalness:.45,roughness:.6}),ink:mat('#181a19'),rug:mat('#686653',floor),glass:mat('#afc8c5',null,{emissive:'#a4b8b1',emissiveIntensity:.45,roughness:.4}),bulb:mat('#e4ca96',null,{emissive:'#ffd49b',emissiveIntensity:1.8})};
 const proxyMaterial=new T.MeshBasicMaterial({side:T.DoubleSide});
 function proxy(box,pose={position:{x:0,y:0,z:0},rotation:{x:0,y:0,z:0}}){const p=new T.Mesh(unit,proxyMaterial);p.position.set(box.x,box.y,box.z);p.scale.set(box.w,box.h,box.d);const g=new T.Group();g.position.set(pose.position.x,pose.position.y,pose.position.z);g.rotation.set(...['x','y','z'].map(a=>T.MathUtils.degToRad(pose.rotation[a])));g.add(p);g.updateMatrixWorld(true);proxies.push(p);}
 function box(b,collide=false){const mesh=new T.Mesh(unit,materials[b.material]||materials.plaster);mesh.position.set(b.x,b.y,b.z);mesh.scale.set(b.w,b.h,b.d);mesh.castShadow=mesh.receiveShadow=true;architecture.add(mesh);if(collide)proxy(b);return mesh;}
 for(const b of layout.boxes)box(b,true);groups.push(makeGroup('authored-room-shell',{position:{x:0,y:0,z:0},rotation:{x:0,y:0,z:0}},layout.boxes));
 const decorate=(id,x,y,z,w,h,d,material='plaster')=>{
  const b={id,x,y,z,w,h,d,material,role:'barrier'},solid=!id.includes('rug');
  // 可见凸起与镜头/角色使用同一几何，地毯仅作表面视觉层。
  if(solid)decorationBoxes.push(b);return box(b,solid);
 };
 // 踢脚线、护墙板和檐口提供完整室内尺度；不会生成跨门洞的隐藏装饰碰撞。
 for(const x of [-4.8,4.8]){
  decorate('skirting',x,.12,-1.5,.1,.24,16.7);decorate('dado',x,.72,-1.5,.09,.07,16.7);decorate('cornice',x,3.12,2,.17,.16,9.8);
  for(let z=-9.2;z<6.9;z+=1.4){decorate('panel',x,.41,z,.06,.42,1.15);decorate('panel-inset',x+(x<0?.035:-.035),.41,z,.035,.31,1.01,'wall');}
 }
 for(const z of [-10,7]){decorate('base',0,.12,z+(z<0?.18:-.18),9.7,.24,.1);decorate('dado',0,.72,z+(z<0?.18:-.18),9.7,.07,.1);}
 for(const x of [-1.14,1.14])decorate('door-jamb',x,1.15,-2.82,.14,2.3,.18);decorate('door-crown',0,2.33,-2.82,2.48,.16,.22);decorate('door-trim',0,2.48,-2.83,2.7,.06,.25);
 // 门洞对应可走的中空结构，地毯及线脚只是视觉层，不改变碰撞表面。
 decorate('salon-rug',-2.55,.008,2,3.35,.012,4.7,'wood');decorate('salon-rug-inset',-2.55,.018,2,3.18,.01,4.52,'rug');
 decorate('ante-rug',-1.9,.008,-6.15,3.3,.012,3.8,'rug');
 // 非电影检测的作者采光窗；它们是封闭外墙上的光面，不宣称可穿越。
 for(const z of [2.7,5.25]){
  decorate('window-recess',4.79,1.91,z,.12,1.98,1.48,'wood');decorate('daylight',4.70,1.91,z,.05,1.75,1.23,'glass');
  for(const zz of [z-.65,z+.65,z])decorate('window-frame',4.65,1.91,zz,.12,1.9,.055);decorate('window-crossbar',4.65,1.84,z,.12,.06,1.34);decorate('window-sill',4.58,.91,z,.35,.09,1.6);
 }
 const evidenceTexture=await texture('/source.jpg');
 function painting(x,y,z,w,rotateY){
  const backing=new T.Mesh(unit,materials.wood);backing.position.set(x,y,z);backing.scale.set(w+.16,w*.6+.16,.09);backing.rotation.y=rotateY;architecture.add(backing);
  const image=new T.Mesh(new T.PlaneGeometry(w,w*.6),new T.MeshBasicMaterial({map:evidenceTexture}));image.position.set(x+Math.sin(rotateY)*.055,y,z+Math.cos(rotateY)*.055);image.rotation.y=rotateY;architecture.add(image);
  const b={x,y,z,w:Math.abs(Math.cos(rotateY))*(w+.16)+Math.abs(Math.sin(rotateY))*.11,h:w*.6+.16,d:Math.abs(Math.sin(rotateY))*(w+.16)+Math.abs(Math.cos(rotateY))*.11,role:'barrier'};decorationBoxes.push(b);proxy(b);
 }
 painting(-4.78,1.8,3.9,1.35,Math.PI/2);painting(-.6,2.65,-9.79,1.8,0);painting(2.8,2.65,-9.79,1.2,0);
 // 真实透明片段的颜色仍按批准的部件 UV 逐点取样；不使用整张照片拉伸代替立体家具。
 const furnitureGroups=[];
 for(const f of layout.furniture){
  const node={...f,type:f.kind,resolution:32},volume=buildSemantic(node),group=new T.Group(),palette=source.assets[f.kind].palettes;group.position.set(f.position.x,f.position.y,f.position.z);group.rotation.y=T.MathUtils.degToRad(f.rotation.y);architecture.add(group);const collisions=[],dummy=new T.Object3D(),color=new T.Color();
  for(const [part,cells]of Object.entries(volume.parts)){if(!cells.length)continue;const colors=palette[part];if(!colors)throw Error('Missing source palette: '+part);const mesh=new T.InstancedMesh(unit,new T.MeshStandardMaterial({color:'#fff',roughness:.9}),cells.length);mesh.castShadow=mesh.receiveShadow=true;
   for(const [i,c]of cells.entries()){dummy.position.set(c.x,c.y,c.z);dummy.scale.setScalar(c.cell);dummy.updateMatrix();mesh.setMatrixAt(i,dummy.matrix);const rgb=colors.rgb[Math.floor(c.v*colors.size)*colors.size+Math.floor(c.u*colors.size)];color.setRGB(...rgb.map(v=>v/255),T.SRGBColorSpace);mesh.setColorAt(i,color);}mesh.instanceMatrix.needsUpdate=true;mesh.instanceColor.needsUpdate=true;mesh.computeBoundingSphere();group.add(mesh);collisions.push(...voxelBoxes(cells,'barrier'));
  }
  groups.push(makeGroup(f.id,node,collisions));proxy({x:0,y:f.dimensions.height/2,z:0,w:f.dimensions.width,h:f.dimensions.height,d:f.dimensions.depth},node);furnitureGroups.push({data:f,group});
 }
 // 暖局部照明与冷环境色形成纵深；两个主灯使用实时阴影，避免依赖后处理插件。
 function spot(x,y,z,tx,ty,tz,intensity,color,angle=.9){const light=new T.SpotLight(color,intensity,15,angle,.6,1.8);light.position.set(x,y,z);light.target.position.set(tx,ty,tz);light.castShadow=true;light.shadow.mapSize.set(1024,1024);light.shadow.bias=-.0003;light.shadow.normalBias=.025;scene.add(light,light.target);return light;}
 spot(2.8,2.9,4,-2,0,1,46,'#d4dfec',1.05);spot(-1,4.25,-6.7,2,0,-7,48,'#e7c8a2',1.05);
 function lamp(x,z){decorate('lamp-base',x,.68,z,.25,.06,.25,'brass');decorate('lamp-stem',x,.91,z,.045,.45,.045,'brass');const shade=new T.Mesh(new T.CylinderGeometry(.21,.3,.32,8),materials.wood);shade.position.set(x,1.21,z);architecture.add(shade);const bulb=decorate('lamp-glow',x,1.15,z,.22,.1,.22,'bulb');bulb.castShadow=false;const light=new T.PointLight('#e8bd79',6,5,1.8);light.position.set(x,1.18,z);scene.add(light);}
 lamp(-2.7,2);const glow=new T.PointLight('#cfac76',12,6,1.8);glow.position.set(-.8,2.5,-9.05);scene.add(glow);
 for(const z of [1.6,-6.1]){decorate('ceiling-chain',0,z>0?2.98:4.3,z,.04,.5,.04,'brass');decorate('ceiling-fixture',0,z>0?2.72:4.04,z,.7,.08,.7,'brass');for(const x of [-.25,.25])for(const dz of [-.25,.25])decorate('ceiling-light',x,z>0?2.65:3.97,z+dz,.13,.14,.13,'bulb');}
 // 栏杆立柱与楼梯墙边以低多边形结构完成装配，仍保留可行走的入口和落台。

 groups.push(makeGroup('authored-trim',{position:{x:0,y:0,z:0},rotation:{x:0,y:0,z:0}},decorationBoxes));
 const world={groups},controller=new PlayerController({scene,camera,canvas:renderer.domElement,world,spawn:layout.spawn,proxies});if(blocked(world,layout.spawn.x,layout.spawn.y,layout.spawn.z))throw Error('Authored spawn is obstructed');
 const openEvidence=()=>{$('source-panel').hidden=false;renderer.domElement.blur();};$('evidence').onclick=openEvidence;$('close').onclick=()=>{$('source-panel').hidden=true;renderer.domElement.focus({preventScroll:true});};$('reset').onclick=()=>controller.reset();controller.onReset=()=>visited.clear();controller.inspect=openEvidence;window.addEventListener('keydown',e=>{if(e.key==='Escape'&&!$('source-panel').hidden){$('source-panel').hidden=true;renderer.domElement.focus({preventScroll:true});}});
 $('source-details').textContent='Source '+source.assets.chair.source_id+' · chair '+source.assets.chair.fragment_id+' · cabinet '+source.assets.cabinet.fragment_id+'. Original masks and film pixels were hash-verified on startup.';
 new ResizeObserver(()=>{const w=viewport.clientWidth,h=viewport.clientHeight;renderer.setSize(Math.round(w*.85),Math.round(h*.85),false);camera.aspect=w/h;camera.updateProjectionMatrix();}).observe(viewport);
 $('loading').hidden=true;let previous,frames=0,elapsed=0;
 function render(now){const dt=previous===undefined?0:Math.min(.045,(now-previous)/1000);previous=now;const state=controller.update(dt),p=state.player;let zone=p.y>1.35?'gallery':p.z<-3?'ante':'salon';visited.add(zone);$('zone').textContent=layout.zones.find(z=>z.id===zone).title.toUpperCase();$('progress').textContent=visited.size+' / 3 SPACES'+(visited.size===3?' · STUDY COMPLETE':'');$('hint').textContent=state.focused?'Walk freely · E to inspect the film evidence':'Click the scene to begin walking';
  const nearest=layout.furniture.reduce((best,f)=>{const distance=Math.hypot(p.x-f.position.x,p.z-f.position.z);return distance<best.distance?{distance,kind:f.kind}:best;},{distance:Infinity});$('nearby').textContent=nearest.distance<1.6?'E · '+(nearest.kind==='chair'?'Reviewed wingback chair':'Reviewed ornamental cabinet')+' / BELLE DE JOUR':'';
  viewport.dataset.player=[p.x,p.y,p.z].map(v=>v.toFixed(3)).join(',');viewport.dataset.cameraDistance=state.cameraDistance.toFixed(3);viewport.dataset.zone=zone;viewport.dataset.colliders=groups.reduce((s,g)=>s+g.boxes.length,0);$('status').textContent='X '+p.x.toFixed(2)+' / Y '+p.y.toFixed(2)+' / Z '+p.z.toFixed(2)+' · '+(p.grounded?'ON SURFACE':'FALLING')+' · 1 unit ≈ 1.5 m · Authored space, source-derived furniture';
  renderer.render(scene,camera);frames++;elapsed+=dt;if(elapsed>1){$('performance').textContent=Math.round(frames/elapsed)+' FPS · '+renderer.info.render.calls+' draw calls';frames=0;elapsed=0;}requestAnimationFrame(render);
 }
 requestAnimationFrame(render);
}
start().catch(e=>{$('loading').textContent='Preview unavailable: '+e.message;console.error(e);});
