// 提取阶段独立管理临时提示；只有显式确认才写入有版本保护的项目。
window.SAMExtraction={render(root,initial,api,onSave){
  let project=initial,source=initial.state.selection[0],points=[],box=null,result=null,candidate=null,tool='positive',working=false,drag=null,dirty=true,pending=null,lastError=null,confirmedRun=null;
  const el=(tag,text,cls)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n;};
  const button=(text,fn)=>{const b=el('button',text);b.type='button';b.onclick=fn;return b;};
  const panel=el('section',undefined,'sam-extract');root.append(panel);
  panel.append(el('p','Select a source → mark an element → run SAM → inspect and refine → name and confirm. Green points include; red points exclude. Categories are your labels, not SAM detections.'));
  if(!source){panel.append(el('p','No frames are currently selected. Select source frames in Discover; historical cutouts remain in the shared project library.'));const retained=el('section',undefined,'sam-library');panel.append(retained);renderFragmentLibrary(retained);return {flush:async()=>{}};}
  const sourceLabel=el('label','Source scene'),select=el('select');select.setAttribute('aria-label','Source scene');
  project.state.selection.forEach(id=>select.add(new Option((project.state.scenes[id]?.metadata?.film_title||'Film')+' · frame '+(project.state.selection.indexOf(id)+1),id)));sourceLabel.append(select);panel.append(sourceLabel);
  const tools=el('div',undefined,'sam-tools'),toolButtons={};
  for(const [key,label]of [['positive','Positive point +'],['negative','Negative point −'],['box','Draw bounding box']]){
    const b=button(label,()=>{tool=key;paint();});toolButtons[key]=b;tools.append(b);
  }
  const clear=button('Clear prompts',()=>{points=[];box=null;invalidate();});tools.append(clear);panel.append(tools);
  const canvas=el('canvas');canvas.id='sam-source-canvas';canvas.setAttribute('aria-label','Source image: click positive or negative points; drag a bounding box');canvas.tabIndex=0;
  const canvasWrap=el('div',undefined,'sam-source');canvasWrap.append(canvas);panel.append(canvasWrap);
  const info=el('p',undefined,'evidence'),message=el('p','Add a positive point or draw a box, then run SAM.');message.setAttribute('role','status');/* 提示统计折叠展示，运行错误与下一步提示保持可见。 */const promptDetails=el('details');promptDetails.append(el('summary','Prompt details'),info);panel.append(promptDetails,message);
  const run=button('Run SAM / Refine mask',infer),fresh=button('New fragment',()=>{points=[];box=null;result=null;candidate=null;dirty=true;previews.replaceChildren();invalidate();});
  const actions=el('div',undefined,'sam-tools');actions.append(run,fresh);panel.append(actions);
  const candidates=el('select');candidates.setAttribute('aria-label','SAM candidate');candidates.hidden=true;panel.append(candidates);
  const previews=el('div',undefined,'sam-previews');panel.append(previews);
  const fields=el('div',undefined,'sam-tools'),name=el('input'),category=el('select');name.placeholder='Fragment name';name.maxLength=120;name.setAttribute('aria-label','Fragment name');category.setAttribute('aria-label','Architectural category');
  ['Doorway','Arch','Staircase','Corridor','Column','Window','Wall','Room','Furniture','Human figure','Other'].forEach(t=>category.add(new Option(t)));
  const confirm=button('Confirm & Save Fragment',save);confirm.disabled=true;fields.append(name,category,confirm);panel.append(fields);
  const library=el('section',undefined,'sam-library');panel.append(library);
  const image=new Image(),overlay=new Image();
  function paint(){
    if(!image.complete||!image.naturalWidth)return;
    const ctx=canvas.getContext('2d');ctx.clearRect(0,0,canvas.width,canvas.height);ctx.drawImage(image,0,0);
    if(candidate&&!dirty&&overlay.complete&&overlay.naturalWidth){ctx.save();ctx.globalAlpha=.35;ctx.globalCompositeOperation='screen';ctx.drawImage(overlay,0,0,canvas.width,canvas.height);ctx.restore();}
    const radius=Math.max(3,canvas.width/130);ctx.lineWidth=Math.max(1,canvas.width/350);
    if(box){ctx.strokeStyle='#C5A47E';ctx.strokeRect(box[0],box[1],box[2]-box[0],box[3]-box[1]);}
    for(const p of points){ctx.beginPath();ctx.arc(p.x,p.y,radius,0,Math.PI*2);ctx.fillStyle=p.label?'#63e6a4':'#ff6b6b';ctx.fill();ctx.strokeStyle='#101010';ctx.stroke();}
    for(const [key,b]of Object.entries(toolButtons)){b.classList.toggle('active',tool===key);b.setAttribute('aria-pressed',String(tool===key));}
    info.textContent=source+' · '+canvas.width+' × '+canvas.height+' · '+points.length+' points'+(box?' · box selected':'');
  }
  function invalidate(){lastError=null;dirty=true;confirm.disabled=true;message.textContent='Prompts changed. Run SAM to preview the updated mask.';paint();}
  function coords(event){const r=canvas.getBoundingClientRect();return [Math.max(0,Math.min(canvas.width-1,(event.clientX-r.left)*canvas.width/r.width)),Math.max(0,Math.min(canvas.height-1,(event.clientY-r.top)*canvas.height/r.height))];}
  // 显示缩放与原图坐标分离，保证点和框对应原始像素。
  canvas.onpointerdown=e=>{if(working)return;e.preventDefault();canvas.setPointerCapture(e.pointerId);const [x,y]=coords(e);if(tool==='box'){drag=[x,y];box=null;}else{if(points.length>=64){message.textContent='Maximum 64 points. Clear prompts to start again.';return;}points.push({x,y,label:tool==='positive'?1:0});invalidate();}};
  canvas.onpointermove=e=>{if(!drag)return;const [x,y]=coords(e);box=[Math.min(x,drag[0]),Math.min(y,drag[1]),Math.max(x,drag[0]),Math.max(y,drag[1])];paint();};
  canvas.onpointerup=e=>{if(drag){const [x,y]=coords(e);box=[Math.min(x,drag[0]),Math.min(y,drag[1]),Math.max(x,drag[0]),Math.max(y,drag[1])];drag=null;if(box[2]-box[0]<2||box[3]-box[1]<2)box=null;invalidate();}};
  canvas.onpointercancel=()=>{drag=null;};
  function setWorking(value){working=value;select.disabled=value;run.disabled=value;fresh.disabled=value;clear.disabled=value;Object.values(toolButtons).forEach(b=>b.disabled=value);confirm.disabled=value||dirty||!candidate?.accepted;}
  function track(operation){if(pending)return pending;lastError=null;pending=operation().finally(()=>pending=null);return pending;}
  function infer(){return track(performInfer);}
  async function performInfer(){
    setWorking(true);message.textContent='Running real SAM inference… First use loads the local checkpoint; subsequent refinements reuse image features.';
    try{result=await api('/api/extraction/run',{project_id:project.project_id,source_id:source,points,box});dirty=false;candidates.replaceChildren();result.candidates.forEach(c=>candidates.add(new Option('Mask '+(c.index+1)+' · predicted quality '+c.predicted_mask_quality.toFixed(3)+(c.accepted?'':' · rejected'),c.index)));candidates.hidden=false;
      const best=[...result.candidates].sort((a,b)=>(Number(b.accepted)-Number(a.accepted))||b.predicted_mask_quality-a.predicted_mask_quality)[0];if(!best)throw Error('SAM returned no masks. Refine the prompts.');candidates.value=best.index;showCandidate();
    }catch(error){lastError=error;dirty=true;message.textContent=error.message;}finally{setWorking(false);}
  }
  function showCandidate(){candidate=result.candidates.find(c=>c.index===Number(candidates.value));previews.replaceChildren();for(const [title,url]of [['SAM segmentation mask',candidate.mask_url],['Transparent cutout',candidate.cutout_url]]){const f=el('figure'),img=el('img');img.src=url;img.alt=title;img.onerror=()=>{message.textContent='Extraction asset failed to load. Please rerun SAM.';confirm.disabled=true;};f.append(el('figcaption',title),img);previews.append(f);}overlay.onload=paint;overlay.src=candidate.mask_url;message.textContent=(candidate.accepted?'Preview ready. Inspect the silhouette before confirming.':candidate.rejection_reason)+' Coverage '+(candidate.coverage*100).toFixed(1)+'% · '+result.cache+'. Predicted quality is not object-detection confidence.';confirm.disabled=working||dirty||!candidate.accepted;paint();}
  candidates.onchange=showCandidate;
  function save(){return track(performSave);}
  async function performSave(){
    if(dirty||!candidate?.accepted)return;setWorking(true);message.textContent='Saving confirmed fragment…';
    try{project=await api('/api/update',{project_id:project.project_id,revision:project.revision,action:'confirm_sam_fragment',payload:{run_id:result.run_id,candidate_index:candidate.index,name:name.value,category:category.value}});confirmedRun=result.run_id;await onSave(project);renderLibrary();message.textContent='Saved to this project · revision '+project.revision+'. New fragment clears prompts without deleting saved cutouts.';dirty=true;
    }catch(error){lastError=error;message.textContent=error.message;}finally{setWorking(false);}
  }
  // 来源选择与片段保留分开；历史切片折叠展示，绝不冒充当前选择。
  function renderLibrary(){renderFragmentLibrary(library);}
  function renderFragmentLibrary(target){
    target.replaceChildren(el('h2','Shared Confirmed Fragment Library'));const selected=new Set(project.state.selection),fragments=Object.values(project.state.extraction?.fragments||{});
    if(!fragments.length){target.append(el('p','No confirmed fragments yet. No sample assets are substituted.'));return;}
    const current=el('section'),historical=el('details');historical.append(el('summary','Historical fragments · '+fragments.filter(f=>!selected.has(f.source_id)).length));current.append(el('h3','Current selection'));
    for(const f of fragments){const card=el('article'),img=el('img');img.src=f.mask.cutout_url;img.alt=f.name;const details=el('div');details.append(el('h3',f.name),el('p',(selected.has(f.source_id)?'CURRENT SELECTION':'HISTORICAL · retained')+' · '+f.category+' · '+(f.source_provenance.film_title||'Unknown film')),el('p','Confirmed cutout','fragment-status'));const download=el('a','Download transparent PNG','button');download.href=f.mask.cutout_url;download.download=f.fragment_id.replace(':','_')+'.png';const extra=el('details');extra.append(el('summary','Fragment details'),el('p',f.fragment_id,'evidence'),download);details.append(extra);card.append(img,details);(selected.has(f.source_id)?current:historical).append(card);}
    target.append(current,historical);
  }
  function loadSource(){lastError=null;confirmedRun=null;source=select.value;points=[];box=null;result=null;candidate=null;dirty=true;previews.replaceChildren();candidates.hidden=true;confirm.disabled=true;image.onload=()=>{canvas.width=image.naturalWidth;canvas.height=image.naturalHeight;paint();};image.onerror=()=>{message.textContent='Source image failed to load; original media may be unavailable.';run.disabled=true;};image.src='/media/'+encodeURIComponent(source);message.textContent='Add positive/negative points or drag a box. AI category detection is not part of this milestone.';}
  select.onchange=loadSource;loadSource();renderLibrary();
  // 父壳离开 Extract 前等待真实推理/保存；未确认掩膜必须明确处理，不能假装已保存。
  return {flush:async()=>{if(pending)await pending;if(lastError)throw lastError;if(result&&result.run_id!==confirmedRun&&!dirty)throw Error('Confirm & Save the SAM fragment before continuing, or choose New fragment to discard its preview.');}};
}};
