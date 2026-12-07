// 同一入口承载现有模块；阶段切换先完成子模块保存，再读取当前项目。
const $=id=>document.getElementById(id);
let films=[],project,config,busy=false,extractSource=null,extractFragment=null;
const stages=['discover','extract','compose','translate','explore'];
// 旧项目保持原样；只有新建画布项目使用共享素材和独立空间所有权。
const canvasProject=()=>project?.state.canvas_schema==='fragments-of-cinema.canvases/1';
let requestedCanvasId=null,switchingCanvas=false;
let navigating=false,mountNumber=0,mountedStage='discover',extractionController=null;let confirmAssemblyResolve=null;const flushRequests=new Map();
// 画布身份只使用稳定 ID；每次挂载递增令牌，拒绝过期异步响应。
const canvasIdentity=p=>p?.state.active_canvas_id||p?.state.active_world_id||('single:'+p?.project_id);
const captureScope=()=>({project_id:project.project_id,canvas_id:canvasIdentity(project),mount:mountNumber});
const scopeCurrent=s=>!!project&&s.project_id===project.project_id&&s.canvas_id===canvasIdentity(project)&&s.mount===mountNumber;
function acceptSnapshot(value,scope){return scopeCurrent(scope)&&value.project_id===scope.project_id&&canvasIdentity(value)===scope.canvas_id&&value.revision>=project.revision;}
function bindFrame(frame){frame.dataset.canvasId=canvasIdentity(project);frame.dataset.mount=String(mountNumber);frame.dataset.loading='true';frame.addEventListener('load',()=>{frame.dataset.loading='false';});return frame;}
// 内部开发名称只作为历史项目数据保留，不作为生产品牌或默认展示名称。
function setFrameSource(frame,url){frame.dataset.loading='true';frame.src=url;}
function projectName(title){return /^B3 acceptance\b|^UI rollout validation\b|^Hybrid test\b|^QA \b/i.test(title)?'Cinematic project':title;}
function requestCanvasSwitch(identity){if(!project||!identity)return;requestedCanvasId=identity;renderChrome();drainCanvasSwitch();}
async function drainCanvasSwitch(){if(switchingCanvas||busy||navigating||!requestedCanvasId)return;switchingCanvas=true;try{while(requestedCanvasId){const target=requestedCanvasId;requestedCanvasId=null;if(target!==canvasIdentity(project))await update(canvasProject()?'switch_canvas':'switch_world',canvasProject()?{canvas_id:target}:{world_id:target});}}finally{switchingCanvas=false;}}
function node(tag,text,className){const el=document.createElement(tag);if(text!==undefined)el.textContent=text;if(className)el.className=className;return el;}
// 状态只显示简洁结果；错误和需处理的提示完整保留，原始消息可在项目详情查看。
function status(message,error=false){$('detail-status').textContent=message;const warning=error||/could not|unavailable|cancelled|failed|conflict|permission|needs attention/i.test(message);$('status').textContent=warning?message:/saving/i.test(message)?'Saving…':/loading|opening/i.test(message)?'Loading…':'Saved';$('status').classList.toggle('error',warning);}

async function api(path,value){
  const response=await fetch(path,value===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(value)});
  const data=await response.json();
  if(!response.ok)throw Error(data.error||'Local request failed');
  return data;
}
function action(label,fn,disabled=false){const button=node('button',label);button.disabled=disabled;button.onclick=fn;return button;}
function link(label,url,primary=false){const a=node('a',label,'button'+(primary?' primary':''));a.href=url;a.target='_blank';a.rel='noopener';return a;}
function download(label,mode){const a=node('a',label,'button');a.href='/api/project/'+project.project_id+'/'+mode;a.download='';return a;}
async function update(actionName,payload={}){
  if(busy||navigating)return;
  busy=true;setStageBusy(true);status('Saving project…');
  try{
    const origin=captureScope();await flushModule();
    if(!scopeCurrent(origin))throw Error('Editing canvas changed before save; no new action was submitted.');
    project=await api('/api/update',{project_id:origin.project_id,revision:project.revision,canvas_id:origin.canvas_id,action:actionName,payload});
    render();await refreshProjects();status('Saved revision '+project.revision+'.');
  }catch(error){renderChrome();status(error.message,true);}
  finally{busy=false;setStageBusy(false);drainCanvasSwitch();}
}
// 子模块必须确认保存完成；冲突或错误时保持当前页面和草稿。
async function flushModule(){
  if(extractionController)await extractionController.flush();
  const frame=$('workflow-module')||$('translation-frame');if(!frame||frame.hidden||frame.getAttribute('src')==='about:blank')return;
  // 新 iframe 的监听器可能尚未注册，先等文档加载；Translate 自己再等待启动完成。
  if(frame.dataset.loading==='true')await new Promise((resolve,reject)=>{const timeout=setTimeout(()=>reject(Error('The current canvas is still loading. Please retry.')),30000);frame.addEventListener('load',()=>{clearTimeout(timeout);resolve();},{once:true});});
  const origin=captureScope(),request_id=crypto.randomUUID();
  const acknowledgement=await new Promise((resolve,reject)=>{
    const timer=setTimeout(()=>{flushRequests.delete(request_id);reject(Error('The editor is still loading or saving. Please wait and try again.'));},30000);
    flushRequests.set(request_id,{resolve:value=>{clearTimeout(timer);resolve(value);},reject:error=>{clearTimeout(timer);reject(error);}});
    frame.contentWindow.postMessage({type:'workflow:flush',request_id},location.origin);
  });
  if(acknowledgement.revision>project.revision){const latest=await api('/api/project/'+origin.project_id);if(acceptSnapshot(latest,origin)){project=latest;renderChrome();}else if(scopeCurrent(origin))throw Error('The active canvas changed in another session. Reload before saving or switching.');}
}
// 全部阶段共用持久化握手；页脚完成步骤与顶栏浏览明确区分。
function setStageBusy(value){
 document.body.toggleAttribute('data-transitioning',value);for(const id of ['canvas-name','stage-continue','stage-world','stage-next-world','film-world','add-world','remove-world','world-earlier','world-later','projects','new-project','undo','redo']){const e=$(id);if(e){if(value){if(e.dataset.beforeDisabled===undefined)e.dataset.beforeDisabled=String(e.disabled);e.disabled=true;}else if(e.dataset.beforeDisabled!==undefined){e.disabled=e.dataset.beforeDisabled==='true';delete e.dataset.beforeDisabled;}}}
 // 解锁后按最新世界重新计算管理按钮，不能恢复切换前的禁用状态。
 if(!value&&project){const worlds=project.state.film_worlds||[],index=worlds.findIndex(w=>w.world_id===project.state.active_world_id);$('world-earlier').disabled=index<=0;$('world-later').disabled=index<0||index===worlds.length-1;$('remove-world').disabled=!worlds.length||(canvasProject()&&worlds.length<2);$('film-world').disabled=!worlds.length;$('film-world').removeAttribute('title');$('undo').disabled=!project.undo_stack?.length;$('redo').disabled=!project.redo_stack?.length;if($('stage-next-world'))$('stage-next-world').disabled=(canvasProject()?worlds:worlds.filter(w=>w.state.selection.length)).length<2;}
}
function confirmAssemblyUpdate(){return new Promise(resolve=>{confirmAssemblyResolve=resolve;$('assembly-confirmation').showModal();});}
// 确认已保存的电影归属；取消只停止导航，不删除旧世界或素材。
function confirmSelectionPlan(plan){return new Promise(resolve=>{
 const dialog=document.createElement('dialog');dialog.className='selection-assignment';
 const title=document.createElement('h2');title.textContent='Selected frames → Film worlds';dialog.append(title);
 const note=document.createElement('p');note.textContent=plan.selected_count+' saved frames. Confirm their film-world assignments. Existing fragments, compositions and architecture are retained.';dialog.append(note);
 const list=document.createElement('ul');for(const group of plan.groups){const item=document.createElement('li');item.textContent=group.film_title+' · '+group.frame_ids.length+' frames · '+group.action+' world · Film ID: '+(group.film_id||group.film_key);list.append(item);}dialog.append(list);
 if(plan.retained_worlds.length){const retained=document.createElement('p');retained.textContent='Retained without selected frames: '+plan.retained_worlds.join(', ');dialog.append(retained);}
 const label=document.createElement('label');label.textContent='World to extract first ';const select=document.createElement('select');select.setAttribute('aria-label','World to extract first');for(const group of plan.groups){const option=document.createElement('option');option.value=group.world_id;option.textContent=group.film_title+' · '+group.frame_ids.length+' frames';select.append(option);}select.value=plan.activate_world_id;label.append(select);dialog.append(label);
 const cancel=document.createElement('button');cancel.textContent='Cancel';const confirm=document.createElement('button');confirm.textContent='Confirm and Continue to Extract';dialog.append(cancel,confirm);
 const finish=value=>{dialog.close();dialog.remove();resolve(value);};cancel.onclick=()=>finish(null);confirm.onclick=()=>finish({signature:plan.signature,activate_world_id:select.value});dialog.addEventListener('cancel',event=>{event.preventDefault();finish(null);});document.body.append(dialog);dialog.showModal();
});}
async function navigate(target,fromHash=false,completeStep=false){
 if(navigating||busy||!stages.includes(target))return;navigating=true;const previous=mountedStage,origin=captureScope(),world=project.state.active_world_id;setStageBusy(true);status('Saving current stage…');
 try{
  await flushModule();const latest=await api('/api/project/'+origin.project_id);
  if(!scopeCurrent(origin)||canvasIdentity(latest)!==origin.canvas_id)throw Error('The active editing space changed in another session. Reload the project and choose the intended canvas.');
  project=latest;
  if(completeStep){
   let confirm_update=false,assignment=null;
   if(target==='extract'){const plan=await api('/api/project/'+project.project_id+'/selection-plan');assignment=plan.mode==='canvas'?{signature:plan.signature,activate_world_id:plan.activate_world_id}:await confirmSelectionPlan(plan);if(!assignment){status('World assignment cancelled. Saved selections and existing work are retained.');return;}}
   if(target==='translate'){const report=await api('/api/project/'+project.project_id+'/workflow');if(report.has_assembly&&report.needs_update){confirm_update=await confirmAssemblyUpdate();if(!confirm_update){status('Update cancelled. Saved architecture is unchanged.');return;}}}
   project=await api('/api/update',{project_id:project.project_id,revision:project.revision,action:'complete_stage',payload:{target,world_id:world,confirm_update,assignment}});
  }else if(target==='compose')project=await api('/api/update',{project_id:project.project_id,revision:project.revision,action:'prepare_compose',payload:{}});
  history.replaceState(null,'','/?project='+project.project_id+'#'+target);render();await refreshProjects();status('Opened '+target+' · saved revision '+project.revision+'.');
 }catch(error){history.replaceState(null,'','/?project='+project.project_id+'#'+previous);status(error.message,true);$('stage-guidance').textContent=error.message;}
 finally{navigating=false;setStageBusy(false);drainCanvasSwitch();}
}
async function openStudio(){await navigate('compose');}
function moduleFrame(kind){
  const frame=document.createElement('iframe');frame.id='workflow-module';frame.className='workflow-module';frame.title=kind==='archive'?'Discover cinematic archive':'Compose Montage Studio';
  bindFrame(frame);const mount=mountNumber,id=project.project_id,cid=canvasIdentity(project);
  if(kind==='archive')setFrameSource(frame,'/archive/?embedded=1&project='+id);
  else{
    setFrameSource(frame,'about:blank');
    api('/api/studio/open',{project_id:id,revision:project.revision}).then(value=>{
      if(mount!==mountNumber||project.project_id!==id||canvasIdentity(project)!==cid||!frame.isConnected)return;
      setFrameSource(frame,'/studio/?embedded=1&project='+id+'&canvas='+encodeURIComponent(cid)+new URL(value.url).hash);
    }).catch(error=>{if(mount===mountNumber&&project.project_id===id&&canvasIdentity(project)===cid)status(error.message,true);});
  }
  return frame;
}
window.addEventListener('message',async event=>{
  const frame=$('workflow-module')||$('translation-frame');
  if(event.origin!==location.origin||!frame||event.source!==frame.contentWindow)return;
  const value=event.data||{};
  if(value.project_id!==project.project_id)return;
  if(value.type==='workflow:flushed'){
    const request=flushRequests.get(value.request_id);if(!request)return;flushRequests.delete(value.request_id);
    if(value.error)request.reject(Error(value.error));else request.resolve(value);return;
  }
  if(value.type==='archive:selection'||value.type==='studio:saved'){
    try{const origin=captureScope(),latest=await api('/api/project/'+origin.project_id);if(!acceptSnapshot(latest,origin)||event.source!==($('workflow-module')||$('translation-frame'))?.contentWindow)return;project=latest;renderChrome();await refreshProjects();status('Saved revision '+project.revision+'.');}catch(error){status(error.message,true);}
  }
  if(value.type==='module:navigate')await navigate(value.stage);
});
function currentStage(){const stage=location.hash.slice(1);return stages.includes(stage)?stage:'discover';}
function sceneCards(){
  const container=node('div',undefined,'scenes');
  const montage=project.state.montage;
  const identities=currentStage()==='compose'&&montage?
    [...new Set(montage.fragments.filter(f=>!f.deleted).map(f=>f.source_scene_id))]:
    project.state.selection.length?project.state.selection:Object.keys(project.state.scenes);
  for(const id of identities.slice(0,12)){
    const scene=project.state.scenes[id];if(!scene)continue;
    const card=node('article',undefined,'scene');
    const image=document.createElement('img');
    image.src=scene.image_reference.image_path?'/media/'+encodeURIComponent(id):config.studio+scene.image_reference.url;
    image.alt=scene.metadata.film_title||id;
    image.onerror=()=>image.replaceWith(node('p','Source image unavailable. Open its original module.'));
    const caption=node('p',scene.metadata.film_title||id);caption.append(node('small',id));
    card.append(image,caption);container.append(card);
  }
  return container;
}
function renderChrome(){
  // 初始读取完成后恢复阶段导航，不改变既有保存与切换流程。
  const stageNav=document.querySelector('.stages');stageNav.removeAttribute('inert');stageNav.removeAttribute('aria-busy');
  const state=project.state;
  $('title').value=projectName(state.title);$('title').removeAttribute('title');requestAnimationFrame(()=>{$('title').style.height='auto';$('title').style.height=$('title').scrollHeight+'px';});$('revision').textContent='Revision '+project.revision;
  $('undo').disabled=!project.undo_stack.length;$('redo').disabled=!project.redo_stack.length;
  $('export').href='/api/project/'+project.project_id+'/export';
  const stage=currentStage();document.body.dataset.stage=stage;
  for(const a of document.querySelectorAll('.stages a')){if(a.hash==='#'+stage)a.setAttribute('aria-current','step');else a.removeAttribute('aria-current');}
  try{localStorage.setItem('fragments-hybrid-project',project.project_id);}catch{status('Project is saved on disk. Browser project preference could not be stored.');}
  const list=$('summary');list.replaceChildren();
  for(const [label,value] of [[canvasProject()?'Selected frames · whole project':'Source frames · current world',state.selection.length],
    ['Active montage elements',state.montage?.fragments.filter(f=>!f.deleted).length||0],
    ['Explicit montage connections',state.montage?.connections.length||0],
    ['3D geometry',(Object.values(state.translation?.nodes||{}).some(n=>n.type)?'authored 3D preview':state.derivatives.geometry.status).replaceAll('_',' ')],
    ['Saved revisions',project.revision_history.length]]){
      list.append(node('dt',label),node('dd',String(value)));
  }
  // 同一世界选择器覆盖全部五阶段；没有背景切换或演示素材替换。
  const worlds=state.film_worlds||[];
  $('film-world').replaceChildren(...worlds.map(w=>new Option(w.film_title,w.world_id)));
  if(!worlds.length)$('film-world').append(new Option('Single world · current sources',''));
  $('film-world').value=state.active_world_id||'';$('film-world').disabled=!worlds.length;$('film-world').removeAttribute('title');
  $('enable-worlds').hidden=canvasProject()||!!worlds.length;
  $('world-label').textContent=canvasProject()?'Spatial canvas':'Legacy film world';$('film-world').setAttribute('aria-label',canvasProject()?'Spatial canvas':'Film world');
  $('add-film').hidden=canvasProject();$('canvas-name').hidden=!canvasProject();$('canvas-name').placeholder='Canvas '+(worlds.length+1);$('add-world').textContent=canvasProject()?'Add canvas':'Add film world';$('remove-world').textContent=canvasProject()?'Remove canvas…':'Remove world…';
  const wi=worlds.findIndex(w=>w.world_id===state.active_world_id);
  $('world-earlier').disabled=wi<=0;$('world-later').disabled=wi<0||wi===worlds.length-1;
  const frameCount=worlds.length?worlds.reduce((n,w)=>n+w.state.selection.length,0):state.selection.length;
  const generated=worlds.filter(w=>w.state.translation?.architectural_assembly?.instances?.some(i=>i.active!==false)).length;
  $('world-note').textContent='';$('world-note').hidden=true;
  $('remove-world').disabled=!worlds.length||(canvasProject()&&worlds.length<2);
  const pick=$('add-film'),previous=pick.value;pick.replaceChildren(...films.map(f=>new Option(f.title,f.source_id)));if([...pick.options].some(o=>o.value===previous))pick.value=previous;
  $('add-world').disabled=canvasProject()?false:!films.length;
  $('last-update').textContent=project.revision_history.at(-1).action.replaceAll('_',' ');
  renderStageContext(currentStage());if(busy||navigating)setStageBusy(true);
}
// Explore 仅编排界面状态：原保存握手、空间身份和子模块继续复用。
function setExplorePlaying(playing){
 document.body.classList.toggle('explore-playing',playing);const panel=$('characters-panel');if(playing&&panel)panel.open=false;
 const exit=$('exit-world');if(exit)exit.hidden=!playing;if(!playing&&$('enter-world'))$('enter-world').disabled=$('translation-frame')?.dataset.exploreReady!=='true';
 if(playing)window.scrollTo({top:0,behavior:'instant'});
}
async function refreshCharacterSummary(){
 const holder=$('invited-character');if(!holder||!project)return;const pid=project.project_id;
 try{const data=await api('/characters/api/library?project='+encodeURIComponent(pid));if(!holder.isConnected||project.project_id!==pid||data.npc.npc_revision<Number(holder.dataset.npcRevision||-1))return;holder.dataset.npcRevision=data.npc.npc_revision;holder.replaceChildren();const npc=data.npc.active;
  if(!npc){holder.textContent='Explore alone, or invite one saved character.';return;}
  const saved=data.characters.find(c=>c.character_id===npc.character_id),image=document.createElement('img'),text=document.createElement('div');image.alt=npc.character_name;image.src=saved?.preview_url||npc.asset.source.preview_url;image.onerror=()=>image.remove();text.append(node('strong',npc.character_name),node('span',data.npc.current_context?.canvas_name||npc.space.context.canvas_name));holder.append(image,text);
 }catch{if(holder.isConnected)holder.textContent='Character service unavailable. You can still explore.';}
}
function renderExplore(view,state){
 const setup=node('div',undefined,'explore-setup');setup.id='explore-setup';
 const worldStep=node('section',undefined,'explore-step');worldStep.append(node('span','01','explore-number'),node('h2','Choose Your World'));
 const key='foc:explore-mode:'+project.project_id,mode=document.createElement('select');mode.setAttribute('aria-label','Exploration mode');mode.add(new Option('Single space','single'));mode.add(new Option('Connected world','connected'));mode.value=localStorage.getItem(key)||'single';const modeNote=node('p','','muted');worldStep.append(mode,modeNote);
 const characterStep=node('section',undefined,'explore-step');characterStep.append(node('span','02 · OPTIONAL','explore-number'),node('h2','Invite a Character'));const summary=node('div','Loading saved invitation…','invited-character');summary.id='invited-character';characterStep.append(summary);
 const panel=document.createElement('details');panel.id='characters-panel';panel.append(node('summary','Character Library'));characterStep.append(panel);panel.ontoggle=()=>{if(!panel.open||panel.querySelector('iframe'))return;const lib=document.createElement('iframe');lib.id='character-library-frame';lib.title='Reusable character library';lib.style.cssText='width:100%;height:350px!important;min-height:0!important;border:0';lib.src='/characters/?project='+encodeURIComponent(project.project_id)+'&canvas='+encodeURIComponent(canvasIdentity(project));panel.append(lib);};
 const enterStep=node('section',undefined,'explore-step');enterStep.append(node('span','03','explore-number'),node('h2','Enter World'));const enter=node('button','Enter World','primary');enter.id='enter-world';enter.disabled=true;const feedback=node('p','Loading saved world…','muted');feedback.id='explore-feedback';feedback.setAttribute('role','status');enterStep.append(enter,feedback);setup.append(worldStep,characterStep,enterStep);view.append(setup);
 const bar=node('div',undefined,'explore-playbar');bar.innerHTML='<span class="play-brand">Fragments of <em>Cinema.</em></span>';const exit=node('button','Exit World');exit.id='exit-world';exit.hidden=true;bar.append(exit);view.append(bar);
 const frame=bindFrame(document.createElement('iframe'));frame.id='translation-frame';frame.title='Explore current project architecture';frame.className='explore-world-frame';view.append(frame);const prerequisite=node('p','No saved architectural assembly for this canvas. Generate and save it in Translate.','notice');view.append(prerequisite);
 const send=type=>frame.contentWindow.postMessage({type,project_id:project.project_id,canvas_id:canvasIdentity(project),view_token:frame.dataset.exploreToken},location.origin);
 enter.onclick=async()=>{if(enter.disabled)return;enter.disabled=true;try{await flushModule();if(!frame.isConnected)return;send('explore:enter');}catch(error){feedback.textContent=error.message;enter.disabled=frame.dataset.exploreReady!=='true';}};
 exit.onclick=()=>{send('explore:exit');setExplorePlaying(false);enter.focus({preventScroll:true});};
 const show=()=>{setExplorePlaying(false);const connected=mode.value==='connected',missing=!connected&&!state.translation?.architectural_assembly;modeNote.textContent=connected?'Order spaces and adjust corridors in World Settings below.':'Current canvas: '+(state.canvases?.find(c=>c.canvas_id===canvasIdentity(project))?.title||state.title)+'. Details in World Settings below.';prerequisite.hidden=!missing;frame.hidden=missing;enter.disabled=true;frame.dataset.exploreReady='false';frame.dataset.exploreToken=crypto.randomUUID();feedback.textContent=missing?'Save an assembly in Translate first.':'Loading saved world…';localStorage.setItem(key,mode.value);const src=connected?'/connected/?project='+encodeURIComponent(project.project_id):'/world/?project='+encodeURIComponent(project.project_id)+'&canvas='+encodeURIComponent(canvasIdentity(project))+'&revision='+project.revision;setFrameSource(frame,missing?'about:blank':src+'&view_token='+frame.dataset.exploreToken);};
 let shown=mode.value;mode.onchange=async()=>{const scope=captureScope(),requested=mode.value;mode.value=shown;mode.disabled=true;try{await flushModule();if(!scopeCurrent(scope))return;mode.value=requested;show();shown=requested;}catch(error){feedback.textContent=error.message;}finally{mode.disabled=false;}};show();refreshCharacterSummary();
}
function render(){
  if(!project)return;
  ++mountNumber; // 让前一阶段或前一画布的迟到响应失效。
  const state=project.state;
  extractionController=null;renderChrome();
  const stage=currentStage();mountedStage=stage;renderStageContext(stage);document.body.classList.remove('explore-playing');document.body.classList.toggle('explore-stage',stage==='explore');
  document.body.classList.toggle('module-stage',stage==='discover'||stage==='compose');
  const view=$('stage-content');view.replaceChildren();
  const badge={discover:'AVAILABLE · EXISTING ARCHIVE',extract:'AVAILABLE · INTERACTIVE SAM EXTRACTION',compose:'AVAILABLE · EXISTING MONTAGE STUDIO',translate:'AVAILABLE · AUTHORED 3D RULES',explore:'AVAILABLE · CURRENT PROJECT WORLD'};
  const titles={discover:'Discover cinematic spaces',extract:'Choose your fragments',compose:'Compose and connect',translate:'Translate relationships into space',explore:'Explore'};
  if(stage!=='discover'&&stage!=='compose')view.append(node('span',badge[stage],'badge'),node('h1',titles[stage]));
  const actions=node('div',undefined,'actions');
  if(stage==='discover'){
    view.append(moduleFrame('archive'));
  }else if(stage==='extract'){
    // 真正的交互 SAM 使用独立提取状态，不改动蒙太奇图层或空间图。
    extractionController=SAMExtraction.render(view,project,api,async document=>{
      // 异步保存返回时若用户已经切换项目，不覆盖新项目的页面状态。
      if(project.project_id!==document.project_id||canvasIdentity(project)!==canvasIdentity(document)||document.revision<project.revision)return;
      project=document;renderChrome();await refreshProjects();
    });
    actions.append(action('Prepare selection as full frames',()=>update('compose_fullframes'),!state.selection.length));
    view.append(actions,node('p','Confirmed cutouts appear automatically in Compose’s Fragment Library. Add them as independent layers; existing layers stay unchanged. Full frames remain available. Full-frame preparation replaces the montage and can be undone.','library-note'));
  }else if(stage==='compose'){
    if(state.montage)view.append(moduleFrame('studio'));
    else view.append(node('p','Select scenes in Discover to begin composing. No sample assets are loaded.','notice'),action('Discover scenes',()=>navigate('discover')));
  }else if(stage==='translate'){
    // 嵌入当前项目的三维编辑器；保留原二维编辑模块和导航。
    const frame=bindFrame(document.createElement('iframe'));frame.id='translation-frame';frame.title='Current project architectural translation';
    setFrameSource(frame,'/translate/?project='+encodeURIComponent(project.project_id)+'&canvas='+encodeURIComponent(canvasIdentity(project)));frame.style.cssText='width:100%;height:820px;border:1px solid #343434';view.append(frame);
  }else{
    renderExplore(view,state);
  }
}
async function refreshProjects(){
  const origin=captureScope(),options=await api('/api/projects');if(!scopeCurrent(origin))return;
  $('projects').replaceChildren(...options.map(p=>new Option(projectName(p.title),p.project_id)));
  $('projects').value=project.project_id;
}
$('import').onclick=()=>$('file').click();
$('file').onchange=async()=>{
  const file=$('file').files[0];if(!file)return;
  try{
    if(file.size>32*1024*1024)throw Error('JSON exceeds the local 32 MB limit.');
    const value=JSON.parse(await file.text());
    const kind=value.schema_version==='fragments-of-cinema.project/1.0'?'import_project':
      typeof value.schema_version==='string'&&value.schema_version.startsWith('fragments-of-cinema.montage/')?'import_montage':'import_selection';
    await update(kind,value);
  }catch(error){status('Import failed. '+error.message,true);}
  finally{$('file').value='';}
};
$('new-project').onclick=async()=>{try{await flushModule();project=await api('/api/projects',{canvas_model:true});history.replaceState(null,'','/?project='+project.project_id+'#discover');await refreshProjects();render();status('New project saved.');}catch(error){status(error.message,true);}};
$('projects').onchange=async()=>{const id=$('projects').value;try{await flushModule();project=await api('/api/project/'+id);history.replaceState(null,'','/?project='+id+'#discover');render();}catch(error){status(error.message,true);}};
$('title').onchange=()=>update('rename',{title:$('title').value});
$('undo').onclick=()=>update('undo');
$('redo').onclick=()=>update('redo');
$('reload').onclick=async()=>{try{project=await api('/api/project/'+project.project_id);render();status('Loaded saved revision '+project.revision+'.');}catch(error){status(error.message,true);}};
document.querySelectorAll('.stages a').forEach(a=>a.onclick=e=>{e.preventDefault();navigate(a.hash.slice(1));});
window.onhashchange=()=>navigate(currentStage(),true);
async function boot(){
  try{
    films=await api('/api/films');config=await api('/api/config');config.archive='/archive';config.studio='/studio';
    const projects=await api('/api/projects');
    let saved;try{saved=localStorage.getItem('fragments-hybrid-project');}catch{}
    const requested=new URLSearchParams(location.search).get('project');
    // 测试项目只允许显式打开，不把上次验证会话当作用户的新工作区。
    const known=projects.find(p=>p.project_id===(requested||saved)&& (requested||!/^UI rollout validation|^Hybrid test|^QA /i.test(p.title)));
    project=known?await api('/api/project/'+known.project_id):await api('/api/projects',{canvas_model:true});
    history.replaceState(null,'','/?project='+project.project_id+'#'+currentStage());
    if(currentStage()==='compose')project=await api('/api/update',{project_id:project.project_id,revision:project.revision,action:'prepare_compose',payload:{}});
    await refreshProjects();render();status('Project saved locally. Selection and editing stay in this application.');
  }catch(error){status('Could not load the workflow. '+error.message,true);}
}
boot();

// 三维保存仅同步主界面的修订信息，不替换二维画布。
window.addEventListener('message',async event=>{
  if(event.origin!==location.origin||event.source!==$('translation-frame')?.contentWindow||event.data?.type!=='translation:saved'||event.data.project_id!==project?.project_id)return;
  const scope=captureScope(),frame=$('translation-frame');if(event.data.canvas_id&&event.data.canvas_id!==scope.canvas_id)return;
  const latest=await api('/api/project/'+scope.project_id);if(!acceptSnapshot(latest,scope)||frame!==$('translation-frame')||event.source!==frame?.contentWindow)return;project=latest;renderChrome();await refreshProjects();
});

// 子世界仅请求同页返回编辑；导航仍走原有保存握手与修订保护。
window.addEventListener('message',event=>{
 if(event.origin===location.origin&&event.source===$('translation-frame')?.contentWindow&&event.data?.type==='explore:return'&&event.data.project_id===project?.project_id)navigate('translate');
});

// 重新读取最新保存的项目，不由世界预览覆盖编辑器参数。
window.addEventListener('message',event=>{
 if(event.origin===location.origin&&event.source===$('translation-frame')?.contentWindow&&event.data?.type==='world:reload'&&event.data.project_id===project?.project_id)navigate('explore');
});

// 切换世界使用项目修订与现有保存握手，旧 Studio 会话会被拒绝。
$('film-world').onchange=()=>requestCanvasSwitch($('film-world').value);
$('enable-worlds').onclick=()=>update('enable_film_worlds');
async function reorderWorld(delta){const ids=project.state.film_worlds.map(w=>w.world_id),i=ids.indexOf(project.state.active_world_id),j=i+delta;if(j<0||j>=ids.length)return;[ids[i],ids[j]]=[ids[j],ids[i]];await update(canvasProject()?'reorder_canvases':'reorder_worlds',canvasProject()?{canvas_ids:ids}:{world_ids:ids});}
$('world-earlier').onclick=()=>reorderWorld(-1);$('world-later').onclick=()=>reorderWorld(1);

// 新建只登记电影世界；移除前说明范围，并保留项目撤销与修订备份。
$('add-world').onclick=()=>canvasProject()?update('add_canvas',{title:$('canvas-name').value.trim()||$('canvas-name').placeholder}):update('add_world',{source_id:$('add-film').value});
// 确认绑定打开时的世界 ID；确认期间若版本冲突，仍由既有保存保护拒绝写入。
let removalWorld=null;
$('remove-world').onclick=()=>{removalWorld=project.state.film_worlds.find(w=>w.world_id===project.state.active_world_id);if(!removalWorld)return;$('world-removal-title').textContent=canvasProject()?'Remove spatial canvas?':'Remove film world?';$('world-removal-description').textContent=removalWorld.film_title+(canvasProject()?': remove this canvas’s composition and architecture? Project selections and the shared fragment library are retained.':': remove its source selection, montage and 3D assembly from the current project revision?');$('world-removal').showModal();};
$('cancel-world-removal').onclick=()=>{$('world-removal').close();removalWorld=null;};
$('confirm-world-removal').onclick=()=>{const w=removalWorld;$('world-removal').close();removalWorld=null;if(w)update(canvasProject()?'remove_canvas':'remove_world',canvasProject()?{canvas_id:w.world_id,confirm_canvas_id:w.world_id}:{world_id:w.world_id,confirm_world_id:w.world_id});};

// 紧邻阶段内容的世界导航说明总选择与当前电影帧数，避免把多世界误看成丢帧。
function renderStageContext(stage){
 const state=project.state,worlds=state.film_worlds||[],current=worlds.find(w=>w.world_id===state.active_world_id),total=worlds.length?worlds.reduce((n,w)=>n+w.state.selection.length,0):state.selection.length;
 const region=$('stage-context');region.replaceChildren();$('canvas-context-detail').replaceChildren();region.append(node('p',canvasProject()?'Project: '+state.selection.length+' selected frames across films · '+Object.keys(state.extraction?.fragments||{}).length+' shared confirmed fragments. Active canvas: '+current.film_title+'.':'Project: '+total+' selected frames across '+worlds.length+' worlds. Working in '+(current?.film_title||'single world')+': '+state.selection.length+' selected frame(s).'));
 if(stage==='translate'||stage==='explore'){
  const active=(state.montage?.fragments||[]).filter(f=>!f.deleted),nodes=state.translation?.nodes||{},unresolved=active.filter(f=>!f.assets.mask||!nodes[f.fragment_id]?.type);
  region.append(node('p',active.length+' active 2D layers · '+(active.length-unresolved.length)+' assigned 3D rules'+(unresolved.length?' · Needs attention: '+unresolved.map(f=>f.authored.name+' — '+(f.assets.mask?'assign a geometry rule':'segmentation pending')).join('; '):' · All active layers have geometry rules.')));
 }
 if(worlds.length){const label=node('label',canvasProject()?'Active spatial canvas ':'Working film world '),select=node('select');select.id='stage-world';select.setAttribute('aria-label',canvasProject()?'Active spatial canvas':'Working film world');for(const w of worlds)select.add(new Option(canvasProject()?w.film_title:w.film_title+' · '+w.state.selection.length+' frames · '+Object.keys(w.state.extraction?.fragments||{}).length+' fragments',w.world_id));select.value=state.active_world_id;select.onchange=()=>requestCanvasSwitch(select.value);label.append(select);region.append(label);
 const next=canvasProject()?worlds:worlds.filter(w=>w.state.selection.length),index=next.findIndex(w=>w.world_id===state.active_world_id),button=action(canvasProject()?'Next canvas':'Next selected world',()=>canvasProject()?update('switch_canvas',{canvas_id:next[(index+1)%next.length].world_id}):update('switch_world',{world_id:next[(index+1)%next.length].world_id}),next.length<2);button.id='stage-next-world';region.append(button);}
 $('canvas-context-detail').append(...region.childNodes);
 const config={discover:['Continue to Extract','extract','Saved selections are project-wide. Extract shows the working film only; switch worlds here to access every selected frame.'],extract:['Continue to Compose','compose','Waits for SAM saves. Confirm the preview first; confirmed fragments stay in this world’s Compose library.'],compose:['Continue to Translate','translate','Saves the latest montage and generates supported 3D instances. Existing assembly updates require confirmation; unresolved layers are listed in Translate.'],translate:['Continue to Explore','explore','Saves 3D edits and validates that every supported active instance is in the saved assembly. Use Generate layout from montage when it is out of date.'],explore:['Return to Edit','translate','Explore reads the exact saved assembly. Return to Translate to edit this world.']};
 const [label,target,legacyNote]=config[stage];const note=canvasProject()?({discover:'All selected films are available in Extract. Source provenance does not assign a spatial canvas.',extract:'Confirm SAM cutouts into the shared project library. Compose can combine different films on the active canvas.',explore:'Explore reads this canvas’s exact saved assembly. Return to Translate to edit it.'}[stage]||legacyNote):legacyNote;$('stage-continue').textContent=label;$('stage-guidance').textContent=note;$('stage-continue').onclick=event=>{if(event.detail>1)return;navigate(target,false,stage!=='explore');};
}
$('cancel-assembly-update').onclick=()=>{$('assembly-confirmation').close();const r=confirmAssemblyResolve;confirmAssemblyResolve=null;r?.(false);};
$('confirm-assembly-update').onclick=()=>{$('assembly-confirmation').close();const r=confirmAssemblyResolve;confirmAssemblyResolve=null;r?.(true);};
$('assembly-confirmation').addEventListener('cancel',()=>{const r=confirmAssemblyResolve;confirmAssemblyResolve=null;r?.(false);});

// 标题自适应换行，仅调整显示尺寸；保存仍由既有 change 处理。
$('title').addEventListener('input',()=>{$('title').style.height='auto';$('title').style.height=$('title').scrollHeight+'px';});$('title').addEventListener('keydown',e=>{if(e.key==='Enter'&&!e.isComposing){e.preventDefault();$('title').blur();}});

// 只接受当前项目、当前嵌入窗口的角色通知；不允许旧画布响应改变新项目。
window.addEventListener('message',event=>{if(event.origin!==location.origin||event.data?.project_id!==project?.project_id)return;const library=$('character-library-frame'),world=$('translation-frame'),panel=$('characters-panel');if(event.source===world?.contentWindow&&event.data.type==='characters:open-library'){if(panel){panel.open=true;panel.scrollIntoView({block:'start'});}return;}if(event.source===library?.contentWindow&&event.data.type==='characters:height'){library.style.setProperty('height',Math.max(280,Math.min(12000,Number(event.data.height)||350))+'px','important');return;}if(event.source===library?.contentWindow&&event.data.type==='characters:changed'){world?.contentWindow.postMessage(event.data,location.origin);if(panel&&event.data.action!=='remove')panel.open=false;refreshCharacterSummary();if(event.data.action!=='remove')$('enter-world')?.scrollIntoView({block:'nearest',behavior:'instant'});}if(event.source===world?.contentWindow&&event.data.type==='characters:placed')library?.contentWindow.postMessage({type:'characters:refresh',project_id:project.project_id},location.origin);});

// 每次展示令牌隔离旧画布/旧模式的消息；名称与显示顺序不参与身份校验。
window.addEventListener('message',event=>{const frame=$('translation-frame'),v=event.data;if(event.origin!==location.origin||event.source!==frame?.contentWindow||v?.project_id!==project?.project_id||v.view_token!==frame?.dataset.exploreToken)return;const enter=$('enter-world'),feedback=$('explore-feedback');if(!enter)return;if(v.type==='explore:availability'){frame.dataset.exploreReady=String(v.ready);enter.disabled=!v.ready;feedback.textContent=v.message||'Ready. Click Enter World to begin.';}if(v.type==='explore:entered')setExplorePlaying(true);if(v.type==='explore:exited')setExplorePlaying(false);if(v.type==='explore:error'){enter.disabled=frame.dataset.exploreReady!=='true';feedback.textContent=v.message;}});
