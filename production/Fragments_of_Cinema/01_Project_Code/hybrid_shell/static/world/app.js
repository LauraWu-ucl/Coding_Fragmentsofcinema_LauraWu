// 单片电影实验：只读共享生成器与真实来源颜色，空间装配和灯光均为明确的作者设计。
import * as T from '/vendor/three.module.js';
import {buildSemantic} from '/shared/semantic.mjs';
import {makeGroup,voxelBoxes,blocked} from '/shared/navigation.mjs';
// 保持 8896 控制器与渲染技术，只将固定装配替换为同一输入驱动生成器。
// 装配与主通路检查共用生产适配器；受保护基准保持不变。
import {assemble,checkRoutes} from './assembly.mjs';

import {PlayerController} from './controller.mjs';
// 只保留未来交互的数据命名空间；E 继续由批准的来源证据控制器独占。
import {createWorldContext} from './interaction-contract.mjs';
const $=id=>document.getElementById(id),viewport=$('world');
// Explore 没有可写草稿；离开阶段仍回应主壳的标准保存握手。
const query=new URLSearchParams(location.search),projectId=query.get('project'),boundCanvas=query.get('canvas');let currentRevision=Number(query.get('revision'))||0;
window.addEventListener('message',event=>{
 if(event.origin!==location.origin||event.source!==parent||event.data?.type!=='workflow:flush')return;
 parent.postMessage({type:'workflow:flushed',request_id:event.data.request_id,project_id:projectId,canvas_id:boundCanvas,revision:currentRevision,error:null},location.origin);
});
$('return-edit').onclick=()=>parent.postMessage({type:'explore:return',project_id:projectId,canvas_id:boundCanvas},location.origin);
$('regenerate').onclick=()=>parent.postMessage({type:'world:reload',project_id:projectId,canvas_id:boundCanvas},location.origin);
$('evidence').disabled=true;$('export-layout').disabled=true;
async function start(){
 const response=await fetch('/world/api/input?project='+encodeURIComponent(projectId)+'&revision='+currentRevision+(boundCanvas?'&canvas='+encodeURIComponent(boundCanvas):'')),input=await response.json();if(!response.ok)throw Error(input.error||'Saved project unavailable');if(boundCanvas&&input.canvas_id!==boundCanvas)throw Error('World canvas identity mismatch; reload the current canvas.');viewport.dataset.canvasId=input.canvas_id;
 // 已保存新装配时直接渲染该版本；旧项目仅保留原兼容路径。
 if(input.architectural_assembly){const {startArchitecturalWorld}=await import('./architectural-runtime.mjs');return startArchitecturalWorld(input);}
 currentRevision=input.revision;const choice=projectId,layout=assemble(input),source=input,visited=new Set();layout.manifest.world_context=createWorldContext(input,layout);
 $('film-title').textContent='Current project world';$('source-film').textContent=input.film;$('lineage').textContent=input.instances.length+' confirmed instance(s) · saved revision '+input.revision;
 // Explore 明确使用最后一次生成状态；二维变更不会在进入游戏时暗中覆盖三维编辑。
 const generated=new Map((input.placement_plan?.compose_snapshot?.fragments||[]).map(v=>[v[0],v]));
 const montageChanged=!!input.placement_plan&&input.instances.some(i=>JSON.stringify(generated.get(i.instance_id))!==JSON.stringify([i.instance_id,i.compose.position,i.compose.scale,i.compose.rotation,i.compose.base_size]));
 $('integration-notes').textContent=(montageChanged?'Compose changed: this world uses the last generated Translate layout. Regenerate in Translate to apply Compose edits. ':'')+'Derived enclosure; Compose and Translate edits remain unchanged. '+[...input.warnings,...layout.manifest.warnings].filter((v,i,a)=>a.indexOf(v)===i).join(' ')+(input.placement_plan?' Placement intent applied; '+layout.manifest.adjustments.length+' explicit adjustment(s). Inspect Sources / rules for details.':'');
 const renderer=new T.WebGLRenderer({antialias:false,powerPreference:'high-performance'});renderer.setPixelRatio(1);renderer.shadowMap.enabled=true;renderer.shadowMap.type=T.PCFSoftShadowMap;renderer.outputColorSpace=T.SRGBColorSpace;renderer.toneMapping=T.ACESFilmicToneMapping;renderer.toneMappingExposure=1.25;viewport.prepend(renderer.domElement);
 const scene=new T.Scene();scene.background=new T.Color('#22252a');scene.fog=new T.FogExp2('#6e685e',.018);const camera=new T.PerspectiveCamera(56,1,.055,55);
 scene.add(new T.HemisphereLight('#c8d2d7','#5d503b',1.25));
 const fill=new T.DirectionalLight('#c4d5df',1.0);fill.position.set(4,4,5);scene.add(fill);
 const unit=new T.BoxGeometry(1,1,1),architecture=new T.Group();scene.add(architecture);const proxies=[],groups=[],decorationBoxes=[],loader=new T.TextureLoader();
 async function texture(url,repeat){const tex=await loader.loadAsync(url);tex.colorSpace=T.SRGBColorSpace;tex.magFilter=tex.minFilter=T.NearestFilter;tex.generateMipmaps=false;if(repeat){tex.wrapS=tex.wrapT=T.RepeatWrapping;tex.repeat.set(...repeat);}return tex;}
 const [wall,plaster,wood,floor]=await Promise.all(['wall','plaster','wood','floor'].map(k=>texture(source.surfaces[k].url,k==='floor'?[12,12]:k==='wall'?[1.5,1.5]:[2,2])));
 const mat=(color,map=null,extra={})=>new T.MeshStandardMaterial({color,map,roughness:.94,...extra});
 const materials={wall:mat('#e3e2dd',wall),floor:mat('#ded8cb',floor),ceiling:mat('#d1c7ae',plaster),plaster:mat('#e6d9bb',plaster),wood:mat('#d2b990',wood),brass:mat('#a48b56',null,{metalness:.45,roughness:.6}),ink:mat('#181a19'),rug:mat('#686653',floor),glass:mat('#afc8c5',null,{emissive:'#a4b8b1',emissiveIntensity:.45,roughness:.4}),bulb:mat('#e4ca96',null,{emissive:'#ffd49b',emissiveIntensity:1.8})};
 // 来源楼梯踏面精确使用原有 mask-interior 贴片，不混入另一影片的纹理。
 const sourceMaterials={};for(const [id,asset]of Object.entries(source.assets)){if(!asset.tread_url)continue;const t=await texture(asset.tread_url);const m=new T.MeshStandardMaterial({map:t,roughness:.9});sourceMaterials['source:'+id]=[materials.ink,materials.ink,m,materials.ink,materials.ink,materials.ink];}
 const proxyMaterial=new T.MeshBasicMaterial({side:T.DoubleSide});
 function proxy(box,pose={position:{x:0,y:0,z:0},rotation:{x:0,y:0,z:0}}){const p=new T.Mesh(unit,proxyMaterial);p.position.set(box.x,box.y,box.z);p.scale.set(box.w,box.h,box.d);const g=new T.Group();g.position.set(pose.position.x,pose.position.y,pose.position.z);g.rotation.set(...['x','y','z'].map(a=>T.MathUtils.degToRad(pose.rotation[a])));g.add(p);g.updateMatrixWorld(true);proxies.push(p);}
 function box(b,collide=false){const mesh=new T.Mesh(unit,sourceMaterials[b.material]||materials[b.material]||materials.plaster);mesh.position.set(b.x,b.y,b.z);mesh.scale.set(b.w,b.h,b.d);mesh.castShadow=mesh.receiveShadow=true;architecture.add(mesh);if(collide)proxy(b);return mesh;}
 for(const b of layout.boxes)box(b,true);groups.push(makeGroup('authored-room-shell',{position:{x:0,y:0,z:0},rotation:{x:0,y:0,z:0}},layout.boxes));
 const decorate=(id,x,y,z,w,h,d,material='plaster')=>{
  const b={id,x,y,z,w,h,d,material,role:'barrier'},solid=!id.includes('rug');
  // 可见凸起与镜头/角色使用同一几何，地毯仅作表面视觉层。
  if(solid)decorationBoxes.push(b);return box(b,solid);
 };
 for(const b of layout.decorations)decorate(b.id,b.x,b.y,b.z,b.w,b.h,b.d,b.material);
 const firstAsset=Object.values(source.assets)[0],evidenceTexture=await texture(firstAsset.urls.source);
 function painting(x,y,z,w,rotateY){
  const backing=new T.Mesh(unit,materials.wood);backing.position.set(x,y,z);backing.scale.set(w+.16,w*.6+.16,.09);backing.rotation.y=rotateY;architecture.add(backing);
  const image=new T.Mesh(new T.PlaneGeometry(w,w*.6),new T.MeshBasicMaterial({map:evidenceTexture}));image.position.set(x+Math.sin(rotateY)*.055,y,z+Math.cos(rotateY)*.055);image.rotation.y=rotateY;architecture.add(image);
  const b={x,y,z,w:Math.abs(Math.cos(rotateY))*(w+.16)+Math.abs(Math.sin(rotateY))*.11,h:w*.6+.16,d:Math.abs(Math.sin(rotateY))*(w+.16)+Math.abs(Math.cos(rotateY))*.11,role:'barrier'};decorationBoxes.push(b);proxy(b);
 }
 for(const art of layout.artworks)painting(art.x,art.y,art.z,art.width,art.rotation);
 // 真实透明片段的颜色仍按批准的部件 UV 逐点取样；不使用整张照片拉伸代替立体家具。
 const furnitureGroups=[];
 for(const f of layout.instances.filter(n=>n.origin==='confirmed-film-fragment'&&n.type!=='staircase')){
  const node={...f,type:f.kind,resolution:32},volume=buildSemantic(node),group=new T.Group(),palette=source.assets[f.id].palettes;group.position.set(f.position.x,f.position.y,f.position.z);group.rotation.set(...['x','y','z'].map(a=>T.MathUtils.degToRad(f.rotation[a]||0)));architecture.add(group);const collisions=[],dummy=new T.Object3D(),color=new T.Color();
  for(const [part,cells]of Object.entries(volume.parts)){if(!cells.length)continue;const colors=palette[part];if(!colors)throw Error('Missing source palette: '+part);const mesh=new T.InstancedMesh(unit,new T.MeshStandardMaterial({color:'#fff',roughness:.9}),cells.length);mesh.castShadow=mesh.receiveShadow=true;
   for(const [i,c]of cells.entries()){dummy.position.set(c.x,c.y,c.z);dummy.scale.setScalar(c.cell);dummy.updateMatrix();mesh.setMatrixAt(i,dummy.matrix);const rgb=colors.rgb[Math.floor(c.v*colors.size)*colors.size+Math.floor(c.u*colors.size)];color.setRGB(...rgb.map(v=>v/255),T.SRGBColorSpace);mesh.setColorAt(i,color);}mesh.instanceMatrix.needsUpdate=true;mesh.instanceColor.needsUpdate=true;mesh.computeBoundingSphere();group.add(mesh);collisions.push(...voxelBoxes(cells,f.type==='floor'||f.type==='doorway'&&part==='threshold'?'support':'barrier'));
  }
  groups.push(makeGroup(f.id,node,collisions));proxy({x:0,y:f.dimensions.height/2,z:0,w:f.dimensions.width,h:f.dimensions.height,d:f.dimensions.depth},node);furnitureGroups.push({data:f,group});
 }
 // 暖局部照明与冷环境色形成纵深；两个主灯使用实时阴影，避免依赖后处理插件。
 function spot(x,y,z,tx,ty,tz,intensity,color,angle=.9){const light=new T.SpotLight(color,intensity,15,angle,.6,1.8);light.position.set(x,y,z);light.target.position.set(tx,ty,tz);light.castShadow=true;light.shadow.mapSize.set(1024,1024);light.shadow.bias=-.0003;light.shadow.normalBias=.025;scene.add(light,light.target);return light;}
 for(const item of layout.lights)spot(...item.position,...item.target,item.intensity,item.color,item.angle);
 for(const room of layout.rooms){const glow=new T.PointLight('#cfac76',8,6,1.8);glow.position.set(room.cx,room.height-.8,room.cz-room.d*.2);scene.add(glow);}
 groups.push(makeGroup('authored-trim',{position:{x:0,y:0,z:0},rotation:{x:0,y:0,z:0}},decorationBoxes));
 const world={groups};layout.manifest.route_validation=checkRoutes(world,layout);if(!layout.manifest.route_validation.valid)throw Error('Generated route blocked: '+layout.manifest.route_validation.results.filter(r=>!r.valid).map(r=>r.reason).join(' · '));const controller=new PlayerController({scene,camera,canvas:renderer.domElement,world,spawn:layout.spawn,proxies});if(blocked(world,layout.spawn.x,layout.spawn.y,layout.spawn.z))throw Error('Authored spawn is obstructed');
 const openEvidence=()=>{$('source-panel').hidden=false;renderer.domElement.blur();};$('evidence').onclick=openEvidence;$('close').onclick=()=>{$('source-panel').hidden=true;renderer.domElement.focus({preventScroll:true});};$('reset').onclick=()=>controller.reset();controller.onReset=()=>visited.clear();controller.inspect=openEvidence;window.addEventListener('keydown',e=>{if(e.key==='Escape'&&!$('source-panel').hidden){$('source-panel').hidden=true;renderer.domElement.focus({preventScroll:true});}});
 // 面板显示真实实例、原始姿态、调整原因和程序生成结构，导出不写回生产项目。
 $('source-still').src=firstAsset.urls.source;const list=$('fragment-list');
 for(const [identity,asset]of Object.entries(source.assets)){const figure=document.createElement('figure'),image=document.createElement('img'),caption=document.createElement('figcaption');image.src=asset.urls.cutout;image.alt='Confirmed SAM '+asset.name;caption.textContent=asset.name+' · '+identity+' · source '+asset.source_id;figure.append(image,caption);list.append(figure);}
 $('evidence').disabled=false;$('export-layout').disabled=false;
 $('source-details').textContent=layout.manifest.mapping+' Normalization ×'+layout.manifest.normalization.scale.toFixed(3)+'. '+layout.manifest.adjustments.length+' explicit placement adjustment(s).';
 $('adjustments').textContent=JSON.stringify({adjustments:layout.manifest.adjustments,warnings:layout.manifest.warnings,instances:layout.instances.map(n=>({id:n.id,source_id:n.source_id||null,fragment_id:n.fragment_id||null,origin:n.origin,position:n.position,rotation:n.rotation,dimensions:n.dimensions,original_translate:n.original_translate}))},null,2);
 $('export-layout').onclick=()=>{const data={...layout.manifest,boxes:layout.boxes,decorations:layout.decorations,source_provenance:Object.fromEntries(Object.entries(source.assets).map(([id,a])=>[id,{fragment_id:a.fragment_id,source_id:a.source_id,hashes:a.hashes,provenance:a.provenance}])),surface_samples:source.surfaces};const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download='generated-'+choice+'-world.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);};
 new ResizeObserver(()=>{const w=viewport.clientWidth,h=viewport.clientHeight;renderer.setSize(Math.round(w*.85),Math.round(h*.85),false);camera.aspect=w/h;camera.updateProjectionMatrix();}).observe(viewport);
 $('loading').hidden=true;let previous,frames=0,elapsed=0;
 function render(now){const dt=previous===undefined?0:Math.min(.045,(now-previous)/1000);previous=now;const state=controller.update(dt),p=state.player;const eligible=layout.zones.filter(z=>p.x>=z.bounds[0]&&p.x<=z.bounds[2]&&p.z>=z.bounds[1]&&p.z<=z.bounds[3]&&Math.abs(p.y-z.level)<.25).sort((a,b)=>b.level-a.level);const current=eligible[0]||layout.zones[0],zone=current.id;visited.add(zone);$('zone').textContent=current.title.toUpperCase();$('progress').textContent=visited.size+' / '+layout.zones.length+' SPACES';$('hint').textContent=state.focused?'Walk freely · E to inspect the film evidence':'Click the scene to begin walking';
  const nearest=layout.instances.filter(n=>n.origin==='confirmed-film-fragment').reduce((best,f)=>{const distance=Math.hypot(p.x-f.position.x,p.z-f.position.z);return distance<best.distance?{distance,name:f.name}:best;},{distance:Infinity});$('nearby').textContent=nearest.distance<1.6?'E · '+nearest.name+' / '+input.film:'';
  viewport.dataset.player=[p.x,p.y,p.z].map(v=>v.toFixed(3)).join(',');viewport.dataset.cameraDistance=state.cameraDistance.toFixed(3);viewport.dataset.zone=zone;viewport.dataset.inputSha=input.input_sha256;viewport.dataset.sourceCount=input.instances.length;viewport.dataset.colliders=groups.reduce((s,g)=>s+g.boxes.length,0);$('status').textContent='X '+p.x.toFixed(2)+' / Y '+p.y.toFixed(2)+' / Z '+p.z.toFixed(2)+' · '+(p.grounded?'ON SURFACE':'FALLING')+' · 1 unit ≈ 1.5 m · '+input.instances.length+' source instances / '+layout.boxes.length+' generated + source-linked structures';
  renderer.render(scene,camera);frames++;elapsed+=dt;if(elapsed>1){$('performance').textContent=Math.round(frames/elapsed)+' FPS · '+renderer.info.render.calls+' draw calls';frames=0;elapsed=0;}requestAnimationFrame(render);
 }
 requestAnimationFrame(render);
}
start().catch(e=>{$('loading').textContent='Preview unavailable: '+e.message;console.error(e);});
