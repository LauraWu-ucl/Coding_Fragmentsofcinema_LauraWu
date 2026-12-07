// 复用 7875 的 Three.js、体块渲染、光照、最近邻纹理和镜头控制；仅改变项目数据适配。
import * as T from '/reference-world/vendor/three.module.js';
import {boxesFor} from './geometry.mjs';
// 空间组装与变换工具独立于已批准的语义体素规则。
import {wallCells,outsideOpenings} from './assembly.mjs';
import {Gizmo} from './gizmo.mjs';
// 可选提案有独立生命周期，不替换手工编辑或自动保存机制。
import {initSpatialIntent} from './intent.mjs';
let intentUI=null;
// Explore 复用同一渲染路径，只接入原型角色与行走控制。
import {Explorer} from './explore.mjs';
import {makeGroup,voxelBoxes} from './navigation.mjs';
const exploring=new URLSearchParams(location.search).get('mode')==='explore';
let explorer;
// 语义实体使用批准的椅子体素流程，建筑楼梯仍使用完整 7875 方法。
import {buildSemantic,SEMANTIC_TYPES} from './semantic.mjs';
const query=new URLSearchParams(location.search),$=id=>document.getElementById(id),viewport=$('viewport'),id=query.get('project');
// 初始只读响应最多绑定一次；之后的读取、材质、预览和保存永不跟随全局活动值漂移。
let boundCanvas=query.get('canvas'),startup;const canvasOf=p=>p.state.active_canvas_id||p.state.active_world_id||'single:'+p.project_id;
function assertCanvas(p){if(p.project_id!==id||boundCanvas&&canvasOf(p)!==boundCanvas)throw Error('Canvas binding changed. Reload the intended editing space.');return p;}
const notify=type=>parent.postMessage({type,project_id:id,canvas_id:boundCanvas,revision:project?.revision},location.origin);
let project,nodes,selected,fragments,meshes=[],dirty=new Set(),ready=false,assemblyState={schema_version:1,supports:{},relationships:{},mapping:null},assemblyDirty=false,hints={openings:{},suppressed:{},derived_supports:[],warnings:[],statuses:{}};
const types=['staircase',...SEMANTIC_TYPES];
const colorCache=new Map(),voxelMaterial=new T.MeshLambertMaterial({color:'#ffffff'});
const labels={x:'X',y:'Y',z:'Z',width:'Width',height:'Height',depth:'Depth'};
async function api(path,data){const url=new URL(path,location.origin);if(!data&&boundCanvas&&(url.pathname.startsWith('/api/project/')||url.pathname==='/world/api/input'))url.searchParams.set('canvas',boundCanvas);if(data)data={...data,canvas_id:boundCanvas};const r=await fetch(url.pathname+url.search,data?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)}:{});const d=await r.json();if(!r.ok)throw Error(d.error);if(d.project_id&&d.state)assertCanvas(d);if(d.canvas_id&&d.canvas_id!==boundCanvas)throw Error('World response belongs to another canvas.');return d;}
const renderer=new T.WebGLRenderer({antialias:true});renderer.setPixelRatio(Math.min(devicePixelRatio,1.75));viewport.append(renderer.domElement);
const scene=new T.Scene();scene.background=new T.Color('#242321');scene.fog=new T.Fog('#242321',26,65);
const camera=new T.PerspectiveCamera(48,1,.1,1200);scene.add(new T.HemisphereLight('#fff1da','#444850',2.1));
const light=new T.DirectionalLight('#ffd9b1',2.15);light.position.set(-5,10,7);scene.add(light);
const grid=new T.GridHelper(76,76,0x4d4840,0x34322e);grid.position.y=-.49;scene.add(grid);
// 恢复原型的地面、墙、深色边缘三种独立材质。
const architecture=new T.Group();scene.add(architecture);const unit=new T.BoxGeometry(1,1,1),textures=new Map();
const materials={floor:new T.MeshLambertMaterial({color:'#66594a'}),wall:new T.MeshLambertMaterial({color:'#82735f'}),edge:new T.MeshLambertMaterial({color:'#483f36'})};
let yaw=.68,pitch=.55,zoom=22,target=new T.Vector3(0,1,0),pointer;
const ray=new T.Raycaster();
const gizmo=new Gizmo(scene,camera,renderer.domElement,()=>nodes?.[selected]||assemblyState.supports[selected],()=>{change();select(selected);});
function asset(url){return url.startsWith('/api/')||url.startsWith('/fixtures/')?'/studio'+url:url;}
async function material(fragment){
 // 后端用原图和全幅蒙版核验内部贴片，PNG 已按 NEAREST 缩为 16×32。
 const key=fragment.assets.source.sha256+fragment.assets.mask.sha256;if(textures.has(key))return textures.get(key);
 const texture=await new T.TextureLoader().loadAsync('/api/project/'+encodeURIComponent(id)+'/texture/'+encodeURIComponent(fragment.fragment_id));
 texture.colorSpace=T.SRGBColorSpace;texture.magFilter=texture.minFilter=T.NearestFilter;texture.generateMipmaps=false;
 const m=new T.MeshLambertMaterial({color:'#ffffff',map:texture});textures.set(key,m);return m;
}
function active(){return fragments.filter(f=>!f.deleted&&nodes[f.fragment_id]);}
let build=0,sharedView=null;
// 新装配使用与游戏完全相同的渲染器；原编辑交互和旧项目路径保留。
async function sharedPreview(preview,version){
 delete viewport.dataset.preview;
 const input=await api('/world/api/input?project='+encodeURIComponent(id)+'&revision='+project.revision);if(version!==build)return;
 // 手动换规则的未保存预览同样取该来源的新部件调色，不借用旧规则材质。
 for(const item of preview.architectural_assembly.instances){const asset=input.assets[item.instance_id],saved=input.instances.find(n=>n.instance_id===item.instance_id);if(!asset||!item.node.type||saved?.type===item.node.type)continue;
  if(item.node.type==='staircase')asset.tread_url='/api/project/'+encodeURIComponent(id)+'/texture/'+encodeURIComponent(item.instance_id);
  else Object.assign(asset,await api('/api/project/'+encodeURIComponent(id)+'/semantic-colors/'+encodeURIComponent(item.instance_id)+'?rule='+item.node.type));
 }
 const {renderAssembly}=await import('/world/shared-scene.mjs');if(version!==build)return;
 for(const child of scene.children)if(child.isLight)child.visible=false;grid.visible=false;renderer.setPixelRatio(1);renderer.shadowMap.enabled=true;renderer.shadowMap.type=T.PCFSoftShadowMap;renderer.outputColorSpace=T.SRGBColorSpace;renderer.toneMapping=T.ACESFilmicToneMapping;renderer.toneMappingExposure=1.25;
 // 在临时场景完成所有贴图后原子接管，旧请求不能移除或覆盖新几何。
 const rendered=await renderAssembly(new T.Scene(),input,preview.architectural_assembly);if(version!==build){rendered.dispose();return;}if(sharedView)sharedView.dispose();architecture.clear();sharedView=rendered;architecture.add(...sharedView.root.children);sharedView.root.removeFromParent();if(document.getElementById('cutaway-preview')?.checked)for(const child of architecture.children)if(child.userData.support_id?.startsWith('auth:boundary:south')||child.userData.support_id==='auth:ceiling'||child.userData.support_id?.startsWith('intent:ceiling')||child.userData.support_id?.startsWith('intent:partition:'))child.visible=false;meshes=architecture.children;viewport.dataset.assemblyId=preview.architectural_assembly.assembly_id;viewport.dataset.geometryHash=preview.architectural_assembly.geometry_hash;viewport.dataset.canvasId=boundCanvas;viewport.dataset.instanceIds=JSON.stringify(sharedView.sources.map(i=>i.instance_id));viewport.dataset.instances=sharedView.sources.length;gizmo.select(architecture.children.find(g=>g.userData.instance_id===selected));
 const a=preview.architectural_assembly;showUnsupported([...a.unsupported,...a.instances.filter(i=>i.active!==false&&!i.node.type).map(i=>({...i,reason:'Rule unassigned'}))]);$('assembly-warnings').textContent=[...(a.constraints.generation_conflicts||[]),...(a.constraints.edit_validation?.errors||[]),...(a.constraints.edit_validation?.warnings||[])].join(' · ')||'Saved architectural assembly: no placement conflicts.';$('links').textContent=a.adjustments.map(i=>i.reason).join(' · ')||'No placement adjustments';
}

async function rebuild(){
 const version=++build;const pending=[],collisionGroups=[];let staleNotice='';
 try{
 // 只做有界本地几何检查，不触发图像推理或项目写入。
 const preview=await api('/api/assembly/preview',{project_id:id,revision:project.revision,edits:active().map(f=>({instance_id:f.fragment_id,parameters:nodes[f.fragment_id]})),assembly:assemblyState});
 if(version!==build)return;hints=preview.geometry;if(preview.architectural_assembly){
  const expected=active().filter(f=>nodes[f.fragment_id]?.type).map(f=>f.fragment_id).sort(),present=preview.architectural_assembly.instances.filter(i=>i.active!==false&&i.node.type).map(i=>i.instance_id).sort();
  if(JSON.stringify(expected)===JSON.stringify(present))return sharedPreview(preview,version);
  // 旧装配缺少新实例时显示当前来源预览，不把空围护当作成功更新的建筑。
  if(sharedView){sharedView.dispose();sharedView=null;}for(const child of scene.children)if(child.isLight)child.visible=true;grid.visible=true;
  delete viewport.dataset.geometryHash;delete viewport.dataset.assemblyId;viewport.dataset.preview='unassembled-current-instances';
  staleNotice='Assembly out of date: '+expected.filter(id=>!present.includes(id)).length+' supported layer(s) missing. Generate layout from montage to update; saved authored geometry is unchanged.';
 }
 for(const f of active()){
  const node=nodes[f.fragment_id];if(!node.type||!f.assets.mask)continue;const collisionBoxes=[];
  const group=new T.Group();group.userData.instance_id=f.fragment_id;
  group.position.set(node.position.x,node.position.y,node.position.z);
  group.rotation.set(...['x','y','z'].map(a=>T.MathUtils.degToRad(node.rotation[a])));
  if(node.type==='staircase'){
   // 完整保留 7875 的踏面贴片及地面、墙、边缘材质角色。
   const source=await material(f),stairMaterials=[materials.edge,materials.edge,source,materials.edge,materials.edge,materials.edge];
   const effective=structuredClone(node);for(const part of hints.suppressed[f.fragment_id]||[]){effective.supports??={};effective.supports[part]={...effective.supports[part],enabled:false};}
   for(const box of boxesFor(effective)){if(exploring)collisionBoxes.push(box);const mesh=new T.Mesh(unit,box.material==='source'?stairMaterials:materials[box.material]);mesh.position.set(box.x,box.y,box.z);mesh.scale.set(box.w,box.h,box.d);mesh.userData.instance_id=f.fragment_id;group.add(mesh);}
  }else{
   const key=f.assets.cutout.sha256+'|'+node.type;
   if(!colorCache.has(key))colorCache.set(key,api('/api/project/'+encodeURIComponent(id)+'/semantic-colors/'+encodeURIComponent(f.fragment_id)+'?rule='+node.type).catch(error=>{colorCache.delete(key);throw error;}));
   const colors=await colorCache.get(key),volume=buildSemantic(node),dummy=new T.Object3D(),color=new T.Color();
   // 分辨率不足时明确提示，不能把空几何当作成功生成。
   if(!volume.count)throw Error(f.authored.name+': no occupied voxels. Increase voxel resolution or minimum thickness.');
   group.userData.voxels=volume.count;group.userData.parts=Object.keys(volume.parts).length;
   group.userData.colorFallback=colors.fallback_parts;
   for(const [part,originalCells]of Object.entries(volume.parts)){
    const cells=node.type==='wall'?originalCells.filter(c=>outsideOpenings(c,hints.openings[f.fragment_id]||[])):originalCells;
    if(!cells.length)continue;if(exploring)collisionBoxes.push(...voxelBoxes(cells,node.type==='floor'||node.type==='doorway'&&part==='threshold'?'support':'barrier'));const palette=colors.palettes[part];if(!palette)throw Error('No verified colour region for '+part);
    const mesh=new T.InstancedMesh(unit,voxelMaterial,cells.length);mesh.userData.instance_id=f.fragment_id;mesh.name=part;
    for(const [index,cell]of cells.entries()){
     const rgb=palette.rgb[Math.floor(cell.v*palette.size)*palette.size+Math.floor(cell.u*palette.size)];color.setRGB(rgb[0]/255,rgb[1]/255,rgb[2]/255,T.SRGBColorSpace);
     dummy.position.set(cell.x,cell.y,cell.z);dummy.scale.setScalar(cell.cell);dummy.updateMatrix();mesh.setMatrixAt(index,dummy.matrix);mesh.setColorAt(index,color);
    }
    mesh.instanceMatrix.needsUpdate=true;mesh.instanceColor.needsUpdate=true;mesh.computeBoundingSphere();group.add(mesh);
   }
  }
  pending.push(group);if(exploring)collisionGroups.push(makeGroup(f.fragment_id,node,collisionBoxes));
 }
 // 作者结构采用中心锚点；原始语义实例继续使用底部锚点。
 for(const support of [...Object.values(assemblyState.supports),...hints.derived_supports.filter(s=>!assemblyState.supports[s.support_id])]){
  if(support.removed||support.relationship_id&&!assemblyState.relationships[support.relationship_id]?.enabled)continue;const group=new T.Group();group.userData.instance_id=support.support_id;group.userData.authored=true;
  group.position.set(...['x','y','z'].map(a=>support.position[a]));group.rotation.set(...['x','y','z'].map(a=>T.MathUtils.degToRad(support.rotation[a])));
  const cells=support.kind==='wall'?wallCells(support.dimensions,hints.openings[support.support_id]||[]):[{x:0,y:0,z:0,w:support.dimensions.width,h:support.dimensions.height,d:support.dimensions.depth}];
  for(const box of cells){const mesh=new T.Mesh(unit,support.kind==='wall'?materials.wall:materials.floor);mesh.position.set(box.x,box.y,box.z);mesh.scale.set(box.w,box.h,box.d);mesh.userData.instance_id=support.support_id;group.add(mesh);}pending.push(group);if(exploring)collisionGroups.push(makeGroup(support.support_id,support,cells.map(b=>({...b,role:support.kind==='wall'?'barrier':'support'}))));
 }
 // 仅释放当前实例缓冲，不修改公共几何、颜色缓存或任何原始素材。
 if(version!==build){pending.forEach(g=>g.children.forEach(m=>{if(m.isInstancedMesh)m.dispose();}));return;}
 architecture.children.forEach(g=>g.children.forEach(m=>{if(m.isInstancedMesh)m.dispose();}));
 architecture.clear();if(pending.length)architecture.add(...pending);meshes=pending;gizmo.select(exploring?null:pending.find(g=>g.userData.instance_id===selected));
 if(exploring)explorer.load(collisionGroups,nodes,[...hints.warnings,...active().filter(f=>!nodes[f.fragment_id].type).map(f=>'Unsupported: '+f.authored.name)]);
 viewport.dataset.instances=pending.length;viewport.dataset.voxels=pending.reduce((sum,g)=>sum+(g.userData.voxels||0),0);
 showUnsupported(active().filter(f=>!nodes[f.fragment_id].type).map(f=>({instance_id:f.fragment_id,name:f.authored.name,reason:'Unassigned '+f.architectural_category+'; choose an authored rule'})));
 $('links').textContent=Object.entries(hints.statuses).map(([key,value])=>key+' · '+value).join(' | ')||'No architectural relationships. Visual overlap never creates a connection.';
 $('assembly-warnings').textContent=[staleNotice,...hints.warnings].filter(Boolean).join(' · ')||'No relationship or body-intersection warnings.';syncRelations();
 }catch(e){if(version!==build)return;const error=Error('Verified interior texture or geometry unavailable. '+(e.message||''));$('message').textContent=error.message;throw error;}
}
// 根据视锥与场景包围球适配镜头，不改变任何构件位置。
function frame(){const b=new T.Box3().setFromObject(architecture);if(!b.isEmpty()){b.getCenter(target);const radius=b.getSize(new T.Vector3()).length()/2;zoom=Math.max(3,radius/Math.sin(Math.min(camera.fov*Math.PI/360,Math.atan(Math.tan(camera.fov*Math.PI/360)*camera.aspect)))*1.12);scene.fog.near=zoom+radius;scene.fog.far=zoom+radius*4+40;}}
// 未支持对象始终列出，并提供直达规则分配的操作；不伪造物体识别。
function showUnsupported(items){
 const target=$('unsupported');target.replaceChildren();
 if(!items.length){target.textContent='Unsupported / unassigned: none';return;}
 target.append(document.createTextNode('Not generated until assigned: '));
 for(const item of items){const text=document.createElement('span');text.textContent=item.name+' — '+item.reason+' ';target.append(text);const button=document.createElement('button');button.textContent='Assign rule: '+item.name;button.onclick=()=>{select(item.instance_id);$('fields').querySelector('select')?.focus();};target.append(button);}
}
function select(identity){
 if(exploring){selected=identity;const f=fragments.find(f=>f.fragment_id===identity);if(f){$('source').hidden=false;$('source').src=asset(f.assets.cutout.url);$('provenance').textContent=f.authored.name+(!f.assets.mask?' · Segmentation pending':!nodes[f.fragment_id]?.type?' · Rule unassigned':'')+' · '+f.source_derived.film_provenance.film_title+' · source '+f.source_scene_id+' · instance '+identity;}else{$('source').hidden=true;$('provenance').textContent='Authored support · '+identity;}return;}
 if(!nodes[identity]){
  const pending=fragments.find(f=>!f.deleted&&f.fragment_id===identity);
  if(pending){selected=identity;$('fields').replaceChildren();$('fields').textContent='Segmentation pending. Confirm a SAM fragment in Extract before assigning geometry.';$('provenance').textContent=pending.authored.name+' · '+pending.source_scene_id;return;}
  selectSupport(identity);return;
 }
 selected=identity;viewport.dataset.selectedInstance=identity;gizmo.select(architecture.children.find(g=>g.userData.instance_id===identity));$('instance').value=identity;$('fields').replaceChildren();const n=nodes[identity],f=fragments.find(f=>f.fragment_id===identity);
 const kind=document.createElement('select');kind.setAttribute('aria-label','Authored geometry rule');kind.add(new Option('Unsupported / unassigned',''));types.forEach(t=>kind.add(new Option(t,t)));kind.value=n.type||'';
 const label=document.createElement('label');label.textContent='Authored geometry rule';label.append(kind);$('fields').append(label);
 kind.onchange=()=>{n.type=kind.value||null;n.rule_mode='manual';change();select(selected);};
 // 未知家具显式使用批准的柜体体量；规则、尺寸和颜色来源仍可人工覆盖。
 if(!n.type&&/furniture/i.test(f.authored.architectural_category||f.architectural_category||'')){
  const fallback=document.createElement('button');fallback.textContent='Use box-like furniture volume (cabinet rule)';
  fallback.onclick=()=>{n.type='cabinet';n.rule_mode='manual';n.dimensions={width:Math.max(.8,Math.min(3,1.2*f.base_size[0]/f.base_size[1])),height:1.2,depth:.9};change();select(selected);};$('fields').append(fallback);
  $('fields').append(Object.assign(document.createElement('p'),{textContent:'Uses the approved cabinet voxel volume and this fragment’s source colours. Edit width, height and depth below. This is an authored proxy for box-like furniture or appliances, not recovered 3D geometry.'}));
 }

 // 放置意图是作者约束；锁定与手动变换在显式再生时仍保留。
 const intentLabel=document.createElement('label');intentLabel.textContent='Placement intent';const intent=document.createElement('select');intent.setAttribute('aria-label','Placement intent');['Wall-bound','Freestanding','Boundary'].forEach(v=>intent.add(new Option(v,v)));intent.value=n.placement_intent||'Freestanding';intent.onchange=()=>{n.placement_intent=intent.value;change();};intentLabel.append(intent);$('fields').append(intentLabel);
 const lockLabel=document.createElement('label');lockLabel.textContent='Lock 3D transform';const lock=document.createElement('input');lock.type='checkbox';lock.setAttribute('aria-label','Lock 3D transform');lock.checked=n.transform_locked===true;lock.onchange=()=>{n.transform_locked=lock.checked;change();};lockLabel.append(lock);$('fields').append(lockLabel);
 if(n.manual_transform){const reset=document.createElement('button');reset.textContent='Allow montage regeneration for this instance';reset.onclick=()=>{n.manual_transform=false;change();select(selected);};$('fields').append(reset);}
 const mapping=document.createElement('p');mapping.textContent='Suggested from confirmed category/name: '+(n.recommended_type||'unsupported')+' · '+(n.rule_mode||'manual')+' rule. Geometry and depth remain authored. Saved dimensions are retained; source proportions are opt-in.';$('fields').append(mapping);
 if(n.recommended_type&&n.type!==n.recommended_type){const use=document.createElement('button');use.textContent='Use suggested '+n.recommended_type+' rule';use.onclick=()=>{n.type=n.recommended_type;n.rule_mode='auto';change();select(selected);};$('fields').append(use);}
 // 比例预设是明确的作者操作，绝不在加载时覆盖历史尺寸。
 if(n.suggested_dimensions&&n.recommended_type===n.type){const proportion=document.createElement('button');proportion.textContent='Use source proportions';proportion.onclick=()=>{n.dimensions=structuredClone(n.suggested_dimensions);change();select(selected);};$('fields').append(proportion);}
 if(n.type!=='staircase'){
  const label=document.createElement('label');label.textContent='Voxel resolution';const resolution=document.createElement('select');resolution.setAttribute('aria-label','Voxel resolution');[16,24,32,40].forEach(v=>resolution.add(new Option(v,v)));resolution.value=n.resolution??24;
  resolution.onchange=()=>{n.resolution=Number(resolution.value);change();};label.append(resolution);$('fields').append(label);
 }
 for(const [group,axes]of [['position',['x','y','z']],['rotation',['x','y','z']],['dimensions',['width','height','depth']]]){
  for(const axis of axes){const l=document.createElement('label'),input=document.createElement('input');l.textContent=group+' '+labels[axis];input.type='number';input.step='any';input.min=group==='dimensions'?'.1':group==='rotation'?'-360':'-100';input.max=group==='dimensions'?'30':group==='rotation'?'360':'100';input.value=n[group][axis];input.setAttribute('aria-label',l.textContent);input.onchange=()=>{if(!input.checkValidity()||!Number.isFinite(input.valueAsNumber)){input.reportValidity();return;}n[group][axis]=input.valueAsNumber;change();};l.append(input);$('fields').append(l);}
 }
 const l=document.createElement('label');l.textContent='Stair steps';const steps=document.createElement('input');steps.type='number';steps.min=4;steps.max=32;steps.value=n.steps;steps.setAttribute('aria-label','Stair steps');steps.onchange=()=>{if(steps.checkValidity()){n.steps=Number(steps.value);change();}};l.append(steps);$('fields').append(l);
 if(n.type==='staircase'){
  // 密度和支撑构件增量保存；原有位置、旋转和尺寸不被重置。
  const dl=document.createElement('label');dl.textContent='Spatial density';const density=document.createElement('input');density.type='number';density.min=0;density.max=5;density.step=1;density.value=n.density??3;density.setAttribute('aria-label','Spatial density');density.onchange=()=>{if(density.checkValidity()){n.density=density.valueAsNumber;change();select(selected);}};dl.append(density);$('fields').append(dl);
  const partLabel=document.createElement('label');partLabel.textContent='Supporting structure';const parts=document.createElement('select');parts.setAttribute('aria-label','Supporting structure');parts.add(new Option('Select a part to edit',''));
  const bases=boxesFor({...n,supports:{}}).filter(b=>!/^stair_[0-9]+$/.test(b.id));bases.forEach(b=>parts.add(new Option(b.id,b.id)));partLabel.append(parts);$('fields').append(partLabel);
  const partFields=document.createElement('div');partFields.className='controls';$('fields').append(partFields);
  parts.onchange=()=>{partFields.replaceChildren();const base=bases.find(b=>b.id===parts.value);if(!base)return;
   const values={...base,...n.supports?.[base.id]};
   const store=(axis,value)=>{n.supports??={};n.supports[base.id]??={};n.supports[base.id][axis]=value;change();};
   const enabled=document.createElement('input');enabled.type='checkbox';enabled.checked=values.enabled!==false;enabled.setAttribute('aria-label','Support enabled');enabled.onchange=()=>store('enabled',enabled.checked);const label=document.createElement('label');label.textContent='Support enabled';label.append(enabled);partFields.append(label);
   for(const axis of ['x','y','z','w','h','d']){const label=document.createElement('label');label.textContent='Part '+axis;const input=document.createElement('input');input.type='number';input.step='any';input.min=['w','h','d'].includes(axis)?'.01':'-100';input.max=100;input.value=values[axis];input.setAttribute('aria-label','Part '+axis);input.onchange=()=>{if(input.checkValidity()&&Number.isFinite(input.valueAsNumber))store(axis,input.valueAsNumber);};label.append(input);partFields.append(label);}
  };
 }

 $('source').src=asset(f.assets.cutout.url);$('provenance').textContent=f.authored.name+' · '+f.source_derived.film_provenance.film_title+' · source '+f.source_scene_id+' · instance '+identity+' · fragment '+n.library_fragment_id+' · '+(n.rule_assignment_evidence||'')+'. Geometry, scale, position and rotation are authored. Texture pixels and mask provenance come from the film. Semantic part-colour regions are authored; empty regions reuse only this same fragment’s foreground.';
}
function change(){if(nodes[selected])dirty.add(selected);else assemblyDirty=true;intentUI?.invalidate();$('message').textContent='Unsaved 3D preview · '+dirty.size+' modified instance(s). 2D composition is unchanged.';rebuild().catch(e=>$('message').textContent=e.message);}
// 与主导航的保存握手共用同一提交，防止离开页面丢失参数。
async function commitChanges(){
 if(exploring)return;
 if(!dirty.size&&!assemblyDirty){$('message').textContent='No unsaved 3D changes.';return;}$('save').disabled=true;
 try{project=await api('/api/update',{project_id:id,revision:project.revision,action:'edit_translation',payload:{edits:[...dirty].map(identity=>({instance_id:identity,parameters:nodes[identity]})),assembly:assemblyState}});dirty.clear();assemblyDirty=false;$('message').textContent='Saved 3D parameters · revision '+project.revision+'. 2D layers preserved.';notify('translation:saved');}
 catch(e){$('message').textContent=e.message+' Draft retained. Reload the project before reconciling a conflict.';throw e;}finally{$('save').disabled=false;}
};
let saving=null;
function saveChanges(){if(!saving)saving=commitChanges().finally(()=>saving=null);return saving;}
$('save').onclick=()=>saveChanges().catch(()=>{});
window.addEventListener('message',async event=>{
 if(event.origin!==location.origin||event.source!==parent||event.data?.type!=='workflow:flush')return;
 let error=null;
 try{await startup;if(!ready)throw Error('Translate is still loading. Please wait.');await intentUI?.waitForIdle();await saveChanges();}catch(e){error=e.message;}
 parent.postMessage({type:'workflow:flushed',request_id:event.data.request_id,project_id:id,canvas_id:boundCanvas,revision:project?.revision,error},location.origin);
});
$('reset').onclick=frame;
// 聚焦只改变镜头，不挪动空间坐标；远距离的独立实例也能逐个检查。
function focusSelected(){const group=architecture.children.find(g=>g.userData.instance_id===selected);if(!group)return;const bounds=new T.Box3().setFromObject(group);bounds.getCenter(target);zoom=Math.max(3,bounds.getSize(new T.Vector3()).length()*1.5);}
$('focus-selected').onclick=focusSelected;
// 单个楼梯的比较视角与 7875 初始镜头一致，不改变任何项目参数。
function staircaseView(){const n=nodes?.[selected];if(n?.type!=='staircase'){$('message').textContent='Select a staircase instance for the original view.';return;}
 target.set(0,.7*n.dimensions.height/3,5.75*n.dimensions.depth/6).applyEuler(new T.Euler(...['x','y','z'].map(a=>T.MathUtils.degToRad(n.rotation[a])))).add(new T.Vector3(n.position.x,n.position.y,n.position.z));yaw=.68+T.MathUtils.degToRad(n.rotation.y);pitch=.43;zoom=10.5;scene.fog.near=26;scene.fog.far=65;}
$('stair-view').onclick=staircaseView;
// 原型的拖拽、滚轮和镜头数学保持不变；点击构件显示真实实例来源。
const canvas=renderer.domElement;canvas.onpointerdown=e=>{viewport.focus({preventScroll:true});canvas.setPointerCapture(e.pointerId);pointer={x:e.clientX,y:e.clientY,travel:0};if(gizmo.down(e))pointer.gizmo=true;};
canvas.onpointermove=e=>{if(!pointer)return;if(pointer.gizmo){gizmo.move(e);return;}const dx=e.clientX-pointer.x,dy=e.clientY-pointer.y;pointer={x:e.clientX,y:e.clientY,travel:pointer.travel+Math.hypot(dx,dy)};if(exploring)explorer.drag(dx,dy);else{yaw-=dx*.008;pitch+=dy*.006;}};
canvas.onpointerup=e=>{if(pointer?.gizmo){gizmo.up();pointer=null;return;}if(pointer&&pointer.travel<5){const r=canvas.getBoundingClientRect();ray.setFromCamera(new T.Vector2((e.clientX-r.left)*2/r.width-1,1-(e.clientY-r.top)*2/r.height),camera);const hit=ray.intersectObjects(architecture.children,true)[0];if(hit)select(hit.object.userData.instance_id);}pointer=null;};canvas.onpointercancel=()=>{if(pointer?.gizmo)gizmo.up();pointer=null;};
canvas.addEventListener('wheel',e=>{e.preventDefault();if(exploring)explorer.wheel(Math.sign(e.deltaY));else zoom+=Math.sign(e.deltaY)*.8;},{passive:false});
new ResizeObserver(()=>{const w=viewport.clientWidth,h=viewport.clientHeight;if(w&&h){renderer.setSize(w,h,false);camera.aspect=w/h;camera.updateProjectionMatrix();}}).observe(viewport);
function render(now){if(exploring&&explorer){explorer.frame(now);renderer.render(scene,camera);requestAnimationFrame(render);return;}pitch=T.MathUtils.clamp(pitch,.12,1.5);zoom=T.MathUtils.clamp(zoom,3,600);camera.position.set(target.x+zoom*Math.sin(yaw)*Math.cos(pitch),target.y+zoom*Math.sin(pitch),target.z+zoom*Math.cos(yaw)*Math.cos(pitch));camera.lookAt(target);gizmo.update();renderer.render(scene,camera);requestAnimationFrame(render);}render();
async function start(){
 project=await api('/api/project/'+encodeURIComponent(id));boundCanvas=boundCanvas||canvasOf(project);assertCanvas(project);document.body.dataset.canvasId=boundCanvas;viewport.dataset.canvasId=boundCanvas;if(!exploring)project=await api('/api/update',{project_id:id,revision:project.revision,action:'prepare_translation',payload:{}});
 notify('translation:saved');
 loadProject();
 if(!exploring)intentUI=initSpatialIntent({getProject:()=>project,hasDraft:()=>!ready||dirty.size>0||assemblyDirty,adoptProject:async document=>{assertCanvas(document);project=document;dirty.clear();assemblyDirty=false;loadProject();selected=nodes[selected]?selected:active()[0]?.fragment_id;await rebuild();if(selected)select(selected);frame();notify('translation:saved');}});else $('spatial-intent').hidden=true;
 if(exploring){
  $('source').hidden=true;
  // Explore 为只读运行会话，不写角色位置，也不会重生成或覆盖手动三维布局。
  for(const element of [$('instance'),$('fields'),$('generate-layout').parentElement,$('save').parentElement,document.querySelector('details')])element.hidden=true;
  $('generate-layout').parentElement.nextElementSibling.hidden=true;viewport.nextElementSibling.hidden=true;
  explorer=new Explorer({scene,camera,unit,viewport,projectId:id,revision:project.revision,returnToEdit:()=>parent.postMessage({type:'explore:return',project_id:id},location.origin)});
 }
 if(!active().length&&!exploring){$('message').textContent='Add confirmed SAM cutouts as layers in Compose first. Full frames and unrelated samples are not translated.';$('save').disabled=true;ready=true;return;}
 $('instance').onchange=()=>select($('instance').value);if(active().length)select(active()[0].fragment_id);await rebuild();if(exploring){ready=true;$('message').textContent='Current saved Translate geometry loaded · revision '+project.revision+'. Return to Translate to edit; re-enter Explore to reload.';return;}if(active().length===1&&nodes[selected].type==='staircase')staircaseView();else frame();ready=true;$('message').textContent='Loaded saved project parameters. Choose a rule for unsupported categories; no 3D reconstruction is claimed.';
}
startup=start().catch(e=>{ready=true;$('message').textContent='Translate unavailable: '+e.message;$('save').disabled=true;});

// 同一项目状态用于显式组装操作；主导航仍使用既有修订握手。
function montageSnapshot(){const m=project.state.montage||{};return {fragments:[...(m.fragments||[])].filter(f=>!f.deleted).sort((a,b)=>a.fragment_id.localeCompare(b.fragment_id)).map(f=>[f.fragment_id,f.position,f.scale,f.rotation,f.base_size]),connections:m.connections||[]};}
function placementStatus(){let p=document.getElementById('placement-status');if(!p){p=document.createElement('p');p.id='placement-status';p.setAttribute('role','status');$('generate-layout').parentElement.after(p);}const snapshot=project.state.translation?.generation?.compose_snapshot;p.textContent=!snapshot?'No montage-derived layout generated yet. Explicit regeneration preserves manual / locked transforms.':JSON.stringify(snapshot)!==JSON.stringify(montageSnapshot())?'Compose changed since last layout generation. Generate layout from montage to apply it; manual / locked transforms stay protected.':'Layout is up to date with Compose. Manual / locked transforms remain protected.';}
function loadProject(){
 placementStatus();configureArchitectureControls();
 nodes=structuredClone(project.state.translation?.nodes||{});fragments=project.state.montage?.fragments||[];assemblyState=structuredClone(project.state.translation.assembly||{schema_version:1,supports:{},relationships:{},mapping:null});refreshChoices();
}
function refreshChoices(){
 // 下拉框仅展示名称和电影；稳定实例标识仍作为 option 值并保留在技术详情。
 $('instance').replaceChildren();for(const f of fragments.filter(f=>!f.deleted))$('instance').add(new Option(f.authored.name+' ['+(nodes[f.fragment_id]?.type||'unassigned')+'] · '+f.source_derived.film_provenance.film_title,f.fragment_id));
 for(const a of Object.values(assemblyState.supports))$('instance').add(new Option(a.name+' · AUTHORED'+(a.removed?' · removed':''),a.support_id));
 for(const a of hints.derived_supports||[])if(!assemblyState.supports[a.support_id])$('instance').add(new Option(a.name+' · AUTHORED',a.support_id));
 for(const b of project.state.translation?.architectural_assembly?.boxes||[])if(!assemblyState.supports[b.id])$('instance').add(new Option('Authored '+b.id.replace(/^auth:/,'').replaceAll(':',' · '),b.id));
 $('instance').value=selected||active()[0]?.fragment_id||'';syncRelations();
}
function selectSupport(identity){
 // 共享建筑体块沿用既有作者结构编辑器，改动记录为同 ID 的覆盖，而非新增副本。
 const generated=project.state.translation?.architectural_assembly?.boxes.find(b=>b.id===identity);
 if(generated&&!assemblyState.supports[identity])assemblyState.supports[identity]={support_id:identity,kind:generated.role==='support'?'floor':'wall',name:identity,position:{x:generated.x,y:generated.y,z:generated.z},rotation:{x:0,y:0,z:0},dimensions:{width:generated.w,height:generated.h,depth:generated.d},removed:generated.disabled===true,origin:'authored',generated_by:'architectural-engine-v1'};
 // 关系生成的连接地板在第一次编辑时保存成独立作者构件，不复制原始图像。
 let n=assemblyState.supports[identity];if(!n){const derived=hints.derived_supports.find(s=>s.support_id===identity);if(!derived)return;n=assemblyState.supports[identity]=structuredClone(derived);assemblyDirty=true;}
 selected=identity;viewport.dataset.selectedInstance=identity;$('instance').value=identity;$('fields').replaceChildren();gizmo.select(architecture.children.find(g=>g.userData.instance_id===identity));
 const heading=document.createElement('p');heading.textContent=n.name+' · AUTHORED '+n.kind+' · centre anchor. Independent editable structure, not reconstructed from film.';$('fields').append(heading);
 for(const [group,axes]of [['position',['x','y','z']],['rotation',['x','y','z']],['dimensions',['width','height','depth']]])for(const axis of axes){const l=document.createElement('label'),input=document.createElement('input');l.textContent=group+' '+labels[axis];input.type='number';input.step='any';input.min=group==='dimensions'?'.05':group==='rotation'?'-360':'-150';input.max=group==='dimensions'?'100':group==='rotation'?'360':'150';input.value=n[group][axis];input.setAttribute('aria-label',l.textContent);input.onchange=()=>{if(input.checkValidity()&&Number.isFinite(input.valueAsNumber)){n[group][axis]=input.valueAsNumber;change();}};l.append(input);$('fields').append(l);}
 const remove=document.createElement('button');remove.textContent=n.removed?'Restore structure':'Remove structure';remove.onclick=()=>{n.removed=!n.removed;assemblyDirty=true;refreshChoices();select(identity);change();};$('fields').append(remove);
 $('source').removeAttribute('src');$('source').hidden=true;$('provenance').textContent=n.origin+' · '+n.generated_by+' · '+identity+(n.replaces?' · replaces native '+n.replaces.part+' of '+n.replaces.owner:'');
}
// 源片段与作者构件共用选择工具，但来源信息保持区分。
const oldSelect=select;
select=function(identity){$('source').hidden=!nodes[identity];oldSelect(identity);};
async function assemblyAction(action,payload){
 await saveChanges();project=await api('/api/update',{project_id:id,revision:project.revision,action,payload});loadProject();dirty.clear();assemblyDirty=false;selected=nodes[selected]||assemblyState.supports[selected]?selected:active()[0]?.fragment_id;await rebuild();refreshChoices();if(selected)select(selected);notify('translation:saved');$('message').textContent='Saved assembly · revision '+project.revision+'. Compose remains unchanged.';
}
let architectureControlsReady=false;
function architectureSettings(){const t=project.state.translation.architecture_settings||{};return {archetype:document.getElementById('archetype')?.value||t.archetype||'auto',clearance:Number(document.getElementById('clearance')?.value||t.clearance||.8),room_height:Number(document.getElementById('room-height')?.value||t.room_height||3),intentional_overlap:document.getElementById('intentional-overlap')?.checked||false};}
function configureArchitectureControls(){if(architectureControlsReady)return;architectureControlsReady=true;const panel=document.createElement('div');panel.className='controls';const t=project.state.translation.architecture_settings||{};
 for(const [id,label,values]of [['archetype','Spatial archetype',[['auto','Rule-based suggestion'],['kitchen','Kitchen / workroom'],['domestic','Domestic interior'],['vertical','Vertical circulation'],['custom','Unknown / custom']]]]){const l=document.createElement('label');l.textContent=label;const field=document.createElement('select');field.id=id;field.setAttribute('aria-label',label);values.forEach(([v,text])=>field.add(new Option(text,v)));field.value=t.archetype||'auto';l.append(field);panel.append(l);}
 for(const [id,label,value,min,max]of [['clearance','Minimum clearance',t.clearance||.8,.55,2],['room-height','Completion height',t.room_height||3,2,8]]){const l=document.createElement('label');l.textContent=label;const field=document.createElement('input');Object.assign(field,{id,type:'number',value,min,max,step:.1});field.setAttribute('aria-label',label);l.append(field);panel.append(l);}
 const cutLabel=document.createElement('label');cutLabel.textContent='Cutaway preview (view only)';const cut=document.createElement('input');cut.type='checkbox';cut.id='cutaway-preview';cut.checked=true;cut.onchange=()=>{if(sharedView)for(const child of architecture.children)if(child.userData.support_id?.startsWith('auth:boundary:south')||child.userData.support_id==='auth:ceiling'||child.userData.support_id?.startsWith('intent:ceiling')||child.userData.support_id?.startsWith('intent:partition:'))child.visible=!cut.checked;};cutLabel.append(cut);panel.append(cutLabel);
 const l=document.createElement('label');l.textContent='Allow intentional overlap (collision remains active)';const check=document.createElement('input');check.type='checkbox';check.id='intentional-overlap';check.checked=t.intentional_overlap===true;l.append(check);panel.append(l);$('generate-layout').parentElement.after(panel);}
$('generate-layout').onclick=async()=>{try{await assemblyAction('generate_assembly',{replace_manual:true,settings:architectureSettings()});frame();}catch(error){$('message').textContent=error.message;}};
$('transform-mode').onchange=()=>gizmo.setMode($('transform-mode').value);
$('add-support').onclick=()=>{
 const kind=$('support-kind').value,identity='auth:'+crypto.randomUUID(),origin=nodes[selected]?.position||{x:0,y:0,z:0};assemblyState.supports[identity]={support_id:identity,kind,name:'Authored '+kind,origin:'authored',generated_by:'manual',removed:false,position:{x:origin.x,y:kind==='wall'?1.5:-.15,z:origin.z},rotation:{x:0,y:0,z:0},dimensions:kind==='wall'?{width:5,height:3,depth:.3}:{width:5,height:.3,depth:5}};assemblyDirty=true;refreshChoices();select(identity);change();
};
$('add-landing').onclick=()=>assemblyAction('assembly_landing',{instance_id:selected}).catch(error=>$('message').textContent=error.message);
function syncRelations(){
 const choices=[...active().map(f=>[f.fragment_id,f.authored.name+' · '+f.fragment_id]),...Object.values(assemblyState.supports).filter(s=>!s.removed).map(s=>[s.support_id,s.name+' · AUTHORED'])];
 for(const key of ['relation-from','relation-to']){const value=$(key).value;$(key).replaceChildren();choices.forEach(([id,name])=>$(key).add(new Option(name,id)));if(choices.some(c=>c[0]===value))$(key).value=value;}
 const old=$('relationship').value;$('relationship').replaceChildren(new Option('New relationship',''));for(const r of Object.values(assemblyState.relationships))$('relationship').add(new Option(r.kind+' · '+r.id+' · '+(hints.statuses[r.id]||'unchecked'),r.id));if(assemblyState.relationships[old])$('relationship').value=old;
}
$('relationship').onchange=()=>{const r=assemblyState.relationships[$('relationship').value];if(!r)return;$('relation-kind').value=r.kind;$('relation-from').value=r.from;$('relation-to').value=r.to;$('relation-width').value=r.parameters.width??1.4;$('relation-headroom').value=r.parameters.headroom??2.3;$('relation-sill').value=r.parameters.sill_height??.9;$('relation-offset').value=r.parameters.offset_u??0;};
$('apply-relation').onclick=()=>{
 const kind=$('relation-kind').value,parameters=kind==='window_in_wall'?{sill_height:Number($('relation-sill').value),offset_u:Number($('relation-offset').value)}:kind==='passage'?{width:Number($('relation-width').value),headroom:Number($('relation-headroom').value)}:{};
 const relationship={id:$('relationship').value||'rel:'+crypto.randomUUID(),kind,from:$('relation-from').value,to:$('relation-to').value,enabled:true,parameters,origin:'authored'};assemblyAction('assembly_relation',{relationship}).catch(error=>$('message').textContent=error.message);
};
$('disable-relation').onclick=()=>{const r=assemblyState.relationships[$('relationship').value];if(!r){$('message').textContent='Select an existing relationship.';return;}r.enabled=!r.enabled;assemblyDirty=true;$('message').textContent='Unsaved relationship change.';rebuild().catch(error=>$('message').textContent=error.message);};
