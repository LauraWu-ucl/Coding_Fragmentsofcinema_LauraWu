// 所有界面状态在本页维护；只有推理、来源校验和 PNG 合成使用独立本机接口。
import {History, clone, active, find, reorder, moveLayer, addConnection, setDeleted, toLocal, toWorld} from './model.js';

const $ = id => document.getElementById(id);
const canvas = $('canvas'), ctx = canvas.getContext('2d');
const STORAGE = 'fragments-of-cinema.editable-studio.v1';
let catalog = [], history, selected = null, tool = 'select', connectionStart = null, gesture = null, zoom = 1;
let images = new Map(), loadingImages = new Map(), toastTimer, generationNumber = 1;
const included = new Set();
const doc = () => history.doc;
const current = () => selected && find(doc(), selected);
const name = f => f.authored.name || f.architectural_category;
const film = f => f.source_derived.film_provenance.film_title;

function toast(message, error = false) {
  $('toast').textContent = message; $('toast').className = `visible${error ? ' error' : ''}`;
  clearTimeout(toastTimer); toastTimer = setTimeout(() => { $('toast').className = ''; }, error ? 6500 : 3500);
}

async function api(path, value) {
  const res = await fetch(path, value === undefined ? {} : {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(value)});
  if (!res.ok) { let error; try { error = (await res.json()).error; } catch { error = `HTTP ${res.status}`; } throw new Error(error); }
  return res;
}

function imageUrl(f, mode = doc().render.mode) {
  return mode === 'pixel' ? `/api/pixel/${f.fragment_id}/${doc().render.pixel_block_size}` : f.assets.cutout.url;
}

async function loadImage(url) {
  if (images.has(url)) return images.get(url);
  if (loadingImages.has(url)) return loadingImages.get(url);
  const promise = new Promise((resolve, reject) => {
    const im = new Image();
    im.onload = () => {
      // 用原 alpha 做命中检测，透明孔洞可以选中下方的片段。
      const temp = document.createElement('canvas'); temp.width = im.width; temp.height = im.height;
      const tc = temp.getContext('2d', {willReadFrequently: true}); tc.drawImage(im, 0, 0);
      const result = {image: im, alpha: tc.getImageData(0, 0, im.width, im.height).data};
      images.set(url, result); loadingImages.delete(url); resolve(result);
    };
    im.onerror = () => { loadingImages.delete(url); reject(new Error('Could not load a verified image.')); };
    im.src = url;
  });
  loadingImages.set(url, promise); return promise;
}

async function warmImages() {
  await Promise.all(doc().fragments.flatMap(f => [loadImage(f.assets.cutout.url), loadImage(imageUrl(f))]));
}

function persist() {
  try { localStorage.setItem(STORAGE, JSON.stringify(doc())); $('save-state').textContent = '● Autosaved on this browser'; }
  catch { $('save-state').textContent = 'Export JSON to keep your work'; }
}

function commit(fn) { history.change(fn); changed(); }
function changed() {
  if (selected && (!current() || current().deleted)) selected = null;
  renderAll(); persist();
}

function renderAll() {
  $('title').value = doc().title;
  canvas.width = doc().canvas.width; canvas.height = doc().canvas.height;
  $('transparent').checked = doc().canvas.transparent; $('background').value = doc().canvas.background;
  $('pixel-block').value = doc().render.pixel_block_size;
  $('original-mode').classList.toggle('active', doc().render.mode === 'original');
  $('pixel-mode').classList.toggle('active', doc().render.mode === 'pixel');
  $('undo').disabled = !history.past.length; $('redo').disabled = !history.future.length;
  for (const id of ['delete', 'layer-up', 'layer-down']) $(id).disabled = !current();
  $('stage-info').innerHTML = `${doc().canvas.width} × ${doc().canvas.height} <i>·</i> ${active(doc()).length} fragments`;
  $('generation-info').textContent = `CLIP · ${doc().generation.query} · seed ${doc().generation.seed}`;
  $('study-label').textContent = String(generationNumber).padStart(3, '0');
  $('edge-count').textContent = doc().connections.length;
  renderLibrary(); renderInspector(); renderLayers(); renderConnections(); fitCanvas();
  warmImages().then(draw).catch(e => toast(e.message, true));
  draw();
}

function renderLibrary() {
  $('source-list').replaceChildren();
  for (const f of catalog) {
    const inScene = find(doc(), f.fragment_id);
    const card = document.createElement('div'); card.className = `source-card${inScene && !inScene.deleted ? ' in-scene' : ''}`;
    card.tabIndex = 0; card.setAttribute('role', 'button'); card.setAttribute('aria-label', `Add or select ${f.architectural_category} from ${film(f)}`);
    const image = document.createElement('img'); image.className = 'source-thumb'; image.src = f.assets.cutout.url; image.alt = `${f.architectural_category} SAM cutout`;
    const caption = document.createElement('div'); caption.className = 'source-caption';
    const title = document.createElement('strong'); title.textContent = f.architectural_category;
    const subtitle = document.createElement('span'); subtitle.textContent = film(f);
    const tag = document.createElement('small'); tag.textContent = inScene && !inScene.deleted ? 'ON CANVAS ↗' : inScene ? 'RESTORE +' : 'ADD TO SCENE +';
    const check = document.createElement('input'); check.type = 'checkbox'; check.className = 'include-source'; check.checked = included.has(f.fragment_id);
    check.title = 'Include in AI arrangement'; check.setAttribute('aria-label', `Include ${film(f)} ${f.architectural_category} in arrangement`);
    check.addEventListener('click', e => e.stopPropagation()); check.addEventListener('change', () => check.checked ? included.add(f.fragment_id) : included.delete(f.fragment_id));
    caption.append(title, subtitle, tag); card.append(image, caption, check);
    card.addEventListener('click', () => addFragment(f)); card.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); addFragment(f); } });
    $('source-list').append(card);
  }
}

function addFragment(f) {
  const existing = find(doc(), f.fragment_id);
  if (existing && !existing.deleted) { select(f.fragment_id); return; }
  selected = f.fragment_id;
  commit(d => {
    if (existing) { setDeleted(d, f.fragment_id, false); return; }
    const factor = Math.min(500 / f.base_size[0], 600 / f.base_size[1]);
    d.fragments.push({...clone(f), position: {x: d.canvas.width / 2, y: d.canvas.height / 2}, rotation: 0,
      scale: {x: factor, y: factor}, layer_order: d.fragments.length, deleted: false,
      authored: {name: f.architectural_category, architectural_category: f.architectural_category, notes: '', attributes: {}},
      arrangement: {origin: 'Manually added verified fragment'}});
  });
  toast(existing ? 'Fragment restored with its original source and connections.' : 'Verified fragment added.');
}

function select(id) { selected = id; renderInspector(); renderLayers(); draw(); for (const key of ['delete', 'layer-up', 'layer-down']) $(key).disabled = !current(); }

function renderInspector() {
  const f = current(); $('empty-selection').hidden = !!f; $('selected-properties').hidden = !f;
  if (!f) return;
  $('selected-name').textContent = name(f); $('selected-film').textContent = film(f);
  const values = {'authored-name': f.authored.name, 'authored-category': f.authored.architectural_category, notes: f.authored.notes,
    'pos-x': f.position.x, 'pos-y': f.position.y, rotation: f.rotation, scale: f.scale.x * 100,
    width: f.base_size[0] * f.scale.x, height: f.base_size[1] * f.scale.y};
  for (const [id, value] of Object.entries(values)) if (document.activeElement !== $(id)) $(id).value = typeof value === 'number' ? Math.round(value * 100) / 100 : value;
  $('source-preview').src = f.assets.source.url;
  const provenance = $('provenance'); provenance.replaceChildren();
  for (const [label, text] of [['Scene ID', f.source_scene_id], ['Fragment ID', f.fragment_id], ['Category', f.architectural_category], ['Mask', 'Reviewed · original SAM alpha'], ['Method', f.source_derived.segmentation.method]]) {
    const row = document.createElement('div'), key = document.createElement('b'), val = document.createElement('code'); key.textContent = `${label} · `; val.textContent = text; row.append(key, val); provenance.append(row);
  }
  $('source-link').href = f.source_derived.film_provenance.source_page || f.source_derived.film_provenance.source;
  $('mask-link').href = f.assets.mask.url;
}

function renderLayers() {
  $('layer-list').replaceChildren(); $('deleted-list').replaceChildren();
  const sorted = [...doc().fragments].sort((a, b) => b.layer_order - a.layer_order);
  for (const f of sorted) {
    if (f.deleted) {
      const row = document.createElement('div'), label = document.createElement('span'), button = document.createElement('button'); label.textContent = name(f); button.textContent = '↶ Restore'; button.setAttribute('aria-label', `Restore ${name(f)}`);
      button.onclick = () => { selected = f.fragment_id; commit(d => setDeleted(d, f.fragment_id, false)); toast('Fragment restored.'); }; row.append(label, button); $('deleted-list').append(row); continue;
    }
    const row = document.createElement('div'); row.className = `layer-row${selected === f.fragment_id ? ' selected' : ''}`; row.draggable = true; row.tabIndex = 0; row.dataset.id = f.fragment_id; row.setAttribute('role', 'button'); row.setAttribute('aria-label', `Select layer ${name(f)} from ${film(f)}`);
    const grip = document.createElement('span'); grip.className = 'grip'; grip.textContent = '⠿';
    const image = document.createElement('img'); image.src = f.assets.cutout.url; image.alt = '';
    const title = document.createElement('strong'); title.textContent = name(f);
    const order = document.createElement('small'); order.textContent = String(f.layer_order + 1).padStart(2, '0'); row.append(grip, image, title, order);
    row.onclick = () => select(f.fragment_id); row.onkeydown = e => { if (e.key === 'Enter') select(f.fragment_id); };
    row.ondragstart = e => e.dataTransfer.setData('text/plain', f.fragment_id); row.ondragover = e => e.preventDefault();
    row.ondrop = e => { e.preventDefault(); const id = e.dataTransfer.getData('text/plain'); if (find(doc(), id)) commit(d => moveLayer(d, id, f.fragment_id)); };
    $('layer-list').append(row);
  }
  $('layer-count').textContent = active(doc()).length;
  $('deleted-count').textContent = doc().fragments.filter(f => f.deleted).length;
}

function showPane(pane) {
  $('inspector-pane').hidden = pane !== 'inspector'; $('connections-pane').hidden = pane !== 'connections';
  $('properties-tab').classList.toggle('active', pane === 'inspector'); $('connections-tab').classList.toggle('active', pane === 'connections');
}

function setTool(next) {
  tool = next; connectionStart = null;
  $('select-tool').classList.toggle('active', tool === 'select'); $('connect-tool').classList.toggle('active', tool === 'connect');
  $('interaction-hint').textContent = tool === 'connect' ? 'Click a first fragment, then a second to connect.' : 'Drag to move · corners to resize · ○ to rotate';
  if (next === 'connect') showPane('connections'); draw();
}

function renderConnections() {
  const list = $('connection-list'); list.replaceChildren();
  if (!doc().connections.length) { const p = document.createElement('p'); p.className = 'microcopy'; p.style.padding = '0 18px 20px'; p.textContent = 'No authored connections yet.'; list.append(p); }
  for (const edge of doc().connections) {
    const a = find(doc(), edge.from), b = find(doc(), edge.to);
    const row = document.createElement('div'); row.className = 'connection-row';
    const title = document.createElement('strong'); title.textContent = `${name(a)} ↔ ${name(b)}`;
    const status = document.createElement('small'); status.textContent = a.deleted || b.deleted ? 'SUSPENDED · endpoint deleted' : edge.enabled ? 'AUTHORED · active' : 'AUTHORED · disabled';
    const controls = document.createElement('div'); controls.className = 'connection-controls';
    const enabled = document.createElement('input'); enabled.type = 'checkbox'; enabled.checked = edge.enabled; enabled.setAttribute('aria-label', 'Enable connection');
    enabled.onchange = () => commit(d => { d.connections.find(e => e.id === edge.id).enabled = enabled.checked; });
    const select = document.createElement('select'); select.setAttribute('aria-label', 'Connection type');
    for (const kind of ['passage', 'adjacency', 'threshold', 'sightline']) { const op = document.createElement('option'); op.value = kind; op.textContent = kind; select.append(op); } select.value = edge.kind;
    select.onchange = () => commit(d => { d.connections.find(e => e.id === edge.id).kind = select.value; });
    const remove = document.createElement('button'); remove.textContent = '×'; remove.setAttribute('aria-label', 'Delete connection'); remove.onclick = () => commit(d => { d.connections = d.connections.filter(e => e.id !== edge.id); });
    controls.append(enabled, select, remove); row.append(title, status, controls); list.append(row);
  }
}

function fitCanvas() {
  const availableWidth = Math.max(260, $('stage-viewport').clientWidth - (innerWidth <= 880 ? 30 : 64));
  const availableHeight = Math.max(150, $('stage-viewport').clientHeight - 82);
  const available = Math.min(availableWidth, availableHeight * doc().canvas.width / doc().canvas.height);
  document.querySelector('.canvas-tag').style.width = `${available * zoom}px`;
  canvas.style.width = `${available * zoom}px`; canvas.style.height = `${available * zoom * doc().canvas.height / doc().canvas.width}px`;
  $('stage-surround').style.width = `${available * zoom + (innerWidth <= 880 ? 30 : 64)}px`;
  $('fit').textContent = zoom === 1 ? 'Fit' : `${Math.round(zoom * 100)}%`; draw();
}

function viewScale() { return canvas.getBoundingClientRect().width / canvas.width || 1; }
function handles(f) {
  const w = f.base_size[0] * f.scale.x / 2, h = f.base_size[1] * f.scale.y / 2;
  return {corners: [[-w,-h],[w,-h],[w,h],[-w,h]].map(([x,y]) => toWorld(f,x,y)), rotate: toWorld(f,0,-h-32/viewScale()), top: toWorld(f,0,-h)};
}

function draw() {
  if (!history) return;
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  if (!doc().canvas.transparent) { ctx.fillStyle = doc().canvas.background; ctx.fillRect(0, 0, canvas.width, canvas.height); }
  for (const f of active(doc())) {
    const im = images.get(imageUrl(f)); if (!im) continue;
    ctx.save(); ctx.translate(f.position.x, f.position.y); ctx.rotate(f.rotation * Math.PI / 180); ctx.scale(f.scale.x, f.scale.y);
    ctx.drawImage(im.image, -f.base_size[0] / 2, -f.base_size[1] / 2); ctx.restore();
  }
  if (!$('connections-pane').hidden || tool === 'connect') {
    for (const edge of doc().connections) {
      const a = find(doc(), edge.from), b = find(doc(), edge.to); if (a.deleted || b.deleted || !edge.enabled) continue;
      ctx.save(); ctx.strokeStyle = '#304e34'; ctx.lineWidth = 1.5 / viewScale(); ctx.setLineDash([6/viewScale(),4/viewScale()]); ctx.beginPath(); ctx.moveTo(a.position.x,a.position.y); ctx.lineTo(b.position.x,b.position.y); ctx.stroke();
      ctx.font = `${10/viewScale()}px sans-serif`; ctx.fillStyle = '#304e34'; ctx.textAlign = 'center'; ctx.fillText(edge.kind,(a.position.x+b.position.x)/2,(a.position.y+b.position.y)/2-6/viewScale()); ctx.restore();
    }
  }
  const f = current(); if (!f || f.deleted) return;
  const {corners, rotate, top} = handles(f); const unit = 1/viewScale();
  ctx.save(); ctx.strokeStyle = '#80ac45'; ctx.lineWidth = 1.3*unit; ctx.beginPath(); corners.forEach((p,i) => i ? ctx.lineTo(p.x,p.y) : ctx.moveTo(p.x,p.y)); ctx.closePath(); ctx.stroke();
  if (tool === 'select') {
    ctx.beginPath(); ctx.moveTo(top.x,top.y); ctx.lineTo(rotate.x,rotate.y); ctx.stroke();
    for (const p of corners) { ctx.fillStyle = '#d6f6b0'; ctx.fillRect(p.x-4*unit,p.y-4*unit,8*unit,8*unit); ctx.strokeRect(p.x-4*unit,p.y-4*unit,8*unit,8*unit); }
    ctx.beginPath(); ctx.arc(rotate.x,rotate.y,5*unit,0,Math.PI*2); ctx.fillStyle = '#d6f6b0'; ctx.fill(); ctx.stroke();
  }
  if (connectionStart === f.fragment_id) { ctx.fillStyle='#49752b'; ctx.beginPath();ctx.arc(f.position.x,f.position.y,7*unit,0,Math.PI*2);ctx.fill(); }
  ctx.restore();
}

function pointerPoint(e) { const r = canvas.getBoundingClientRect(); return {x:(e.clientX-r.left)*canvas.width/r.width, y:(e.clientY-r.top)*canvas.height/r.height}; }
function distance(a,b) { return Math.hypot(a.x-b.x,a.y-b.y); }
function hit(point) {
  for (const f of active(doc()).reverse()) {
    const p = toLocal(f,point); const im = images.get(f.assets.cutout.url);
    if (p.x>=0 && p.y>=0 && p.x<f.base_size[0] && p.y<f.base_size[1] && im && im.alpha[(Math.floor(p.y)*f.base_size[0]+Math.floor(p.x))*4+3]>18) return f;
  }
  return null;
}

canvas.addEventListener('pointerdown', e => {
  if (e.button !== 0 || !history) return;
  canvas.focus(); const point = pointerPoint(e); const f = current(); let type = 'move', corner = -1, target;
  if (tool === 'select' && f) {
    const h = handles(f), tolerance = 12/viewScale();
    if (distance(point,h.rotate)<tolerance) { type = 'rotate'; target = f; }
    else { corner = h.corners.findIndex(p=>distance(point,p)<tolerance); if (corner>=0) { type='resize';target=f; } }
  }
  if (!target) target = hit(point);
  if (tool === 'connect') {
    if (!target) return;
    select(target.fragment_id);
    if (!connectionStart) { connectionStart=target.fragment_id; $('interaction-hint').textContent='Now click the second fragment.'; draw(); }
    else { let added=false; commit(d=>{added=addConnection(d,connectionStart,target.fragment_id,$('connection-kind').value);}); connectionStart=null; toast(added?'Explicit architectural connection added.':'Choose two different, unconnected fragments.',!added); $('interaction-hint').textContent='Click a first fragment, then a second to connect.'; }
    return;
  }
  select(target?.fragment_id || null); if (!target) return;
  gesture={type,corner,start:point,fragment:clone(target),before:clone(doc()),anchor:corner>=0?handles(target).corners[(corner+2)%4]:null};
  canvas.setPointerCapture(e.pointerId); e.preventDefault();
});

canvas.addEventListener('pointermove', e => {
  if (!history) return;
  const point=pointerPoint(e);
  if (!gesture) {
    let cursor=tool==='connect'?'crosshair':hit(point)?'move':'default';
    const f=current(); if(f && tool==='select'){const h=handles(f); if(distance(point,h.rotate)<12/viewScale())cursor='grab';else if(h.corners.some(p=>distance(point,p)<12/viewScale()))cursor='nwse-resize';}
    canvas.style.cursor=cursor;return;
  }
  const f=current(), original=gesture.fragment;
  if(gesture.type==='move') { f.position.x=Math.max(-16384,Math.min(16384,original.position.x+point.x-gesture.start.x)); f.position.y=Math.max(-16384,Math.min(16384,original.position.y+point.y-gesture.start.y)); }
  if(gesture.type==='rotate') {
    const angle=p=>Math.atan2(p.y-original.position.y,p.x-original.position.x);
    const degrees=original.rotation+(angle(point)-angle(gesture.start))*180/Math.PI;
    f.rotation=e.shiftKey?Math.round(degrees/15)*15:degrees;
  }
  if(gesture.type==='resize') {
    const a=gesture.anchor, v={x:gesture.start.x-a.x,y:gesture.start.y-a.y}, length=v.x*v.x+v.y*v.y;
    // 对角线投影保持原比例，固定对角顶点；允许非均匀缩放的片段继续保留原比例。
    const ratio=Math.max(.02/Math.min(original.scale.x,original.scale.y),Math.min(20/Math.max(original.scale.x,original.scale.y),((point.x-a.x)*v.x+(point.y-a.y)*v.y)/length));
    f.scale={x:original.scale.x*ratio,y:original.scale.y*ratio};
    f.position={x:a.x+(original.position.x-a.x)*ratio,y:a.y+(original.position.y-a.y)*ratio};
  }
  renderInspector();draw();
});

function endGesture(cancel=false) {
  if(!gesture)return;
  if(cancel)history.doc=gesture.before;else history.record(gesture.before);
  gesture=null;changed();
}
canvas.addEventListener('pointerup',()=>endGesture()); canvas.addEventListener('pointercancel',()=>endGesture(true));

// 数字字段和拖拽共享同一数据模型；无效数字不进入可保存的布局。
const propertyHandlers={
  'authored-name':(f,v)=>{f.authored.name=v;},'authored-category':(f,v)=>{f.authored.architectural_category=v;},notes:(f,v)=>{f.authored.notes=v;},
  'pos-x':(f,v)=>{f.position.x=bounded(v,-16384,16384);},'pos-y':(f,v)=>{f.position.y=bounded(v,-16384,16384);},
  rotation:(f,v)=>{f.rotation=bounded(v,-36000,36000);},scale:(f,v)=>{const value=bounded(v,2,2000)/100;f.scale={x:value,y:value};},
  width:(f,v)=>{f.scale.x=bounded(Number(v)/f.base_size[0],.02,20);},height:(f,v)=>{f.scale.y=bounded(Number(v)/f.base_size[1],.02,20);}
};
function bounded(value,min,max){const v=Number(value);if(!Number.isFinite(v)||value==='')throw new Error('Enter a finite number.');if(v<min||v>max)throw new Error(`Value must be between ${min} and ${max}.`);return v;}
for(const [id,handler] of Object.entries(propertyHandlers))$(id).addEventListener('change',()=>{if(!current())return;try{const before=clone(doc());handler(current(),$(id).value);history.record(before);changed();}catch(e){toast(e.message,true);$(id).blur();renderInspector();}});

function undo(){if(history.undo()){connectionStart=null;changed();toast('Undo');}}
function redo(){if(history.redo()){connectionStart=null;changed();toast('Redo');}}
function removeSelected(){if(!current())return;commit(d=>setDeleted(d,selected,true));toast('Fragment deleted. Restore it from Deleted fragments.');}
$('undo').onclick=undo;$('redo').onclick=redo;$('delete').onclick=removeSelected;
$('layer-up').onclick=()=>selected&&commit(d=>reorder(d,selected,1));$('layer-down').onclick=()=>selected&&commit(d=>reorder(d,selected,-1));
$('title').onchange=()=>commit(d=>{d.title=$('title').value;});
$('transparent').onchange=()=>commit(d=>{d.canvas.transparent=$('transparent').checked;});
$('background').onchange=()=>commit(d=>{d.canvas.background=$('background').value;});
$('pixel-block').onchange=()=>commit(d=>{d.render.pixel_block_size=Number($('pixel-block').value);});
$('original-mode').onclick=()=>commit(d=>{d.render.mode='original';});$('pixel-mode').onclick=()=>commit(d=>{d.render.mode='pixel';});
$('select-tool').onclick=()=>setTool('select');$('connect-tool').onclick=()=>setTool('connect');$('start-connect').onclick=()=>setTool('connect');
$('properties-tab').onclick=()=>{showPane('inspector');setTool('select');};$('connections-tab').onclick=()=>{showPane('connections');draw();};
$('zoom-in').onclick=()=>{zoom=Math.min(2,zoom+.25);fitCanvas();};$('zoom-out').onclick=()=>{zoom=Math.max(.5,zoom-.25);fitCanvas();};$('fit').onclick=()=>{zoom=1;fitCanvas();};
// 专注模式为小屏幕扩展画布；布局和导出坐标完全不变。
$('focus-canvas').onclick=()=>{document.body.classList.toggle('focus-mode');$('focus-canvas').classList.toggle('active',document.body.classList.contains('focus-mode'));fitCanvas();};
window.addEventListener('resize',()=>history&&fitCanvas());

document.addEventListener('keydown',e=>{
  if(!history||['INPUT','TEXTAREA','SELECT'].includes(document.activeElement?.tagName))return;
  const mod=e.metaKey||e.ctrlKey;
  if(mod&&e.key.toLowerCase()==='z'){e.preventDefault();e.shiftKey?redo():undo();return;}
  if(mod&&e.key.toLowerCase()==='y'){e.preventDefault();redo();return;}
  if(mod&&e.key.toLowerCase()==='s'){e.preventDefault();saveJSON();return;}
  if(e.key==='Escape'){endGesture(true);setTool('select');select(null);return;}
  if(e.key==='Delete'||e.key==='Backspace'){e.preventDefault();removeSelected();return;}
  const f=current();if(!f)return;
  if(['ArrowLeft','ArrowRight','ArrowUp','ArrowDown'].includes(e.key)){e.preventDefault();commit(()=>{const step=e.shiftKey?10:1;if(e.key==='ArrowLeft')f.position.x-=step;if(e.key==='ArrowRight')f.position.x+=step;if(e.key==='ArrowUp')f.position.y-=step;if(e.key==='ArrowDown')f.position.y+=step;});}
  if(e.key==='['||e.key===']'){e.preventDefault();commit(d=>reorder(d,selected,e.key===']'?1:-1));}
});

async function generateArrangement(initial=false){
  if(included.size<2)throw new Error('Select at least two source checkboxes for the arrangement.');
  const button=$('generate');button.disabled=true;button.textContent='Arranging…';$('loading').hidden=false;
  try{
    const value=await(await api('/api/generate',{query:$('query').value,rule:$('rule').value,seed:Number($('seed').value),count:Number($('fragment-count').value),selected_ids:[...included]})).json();
    if(initial)history=new History(value);else{value.title=doc().title;history.replace(value);generationNumber++;}
    selected=null;connectionStart=null;setTool('select');await warmImages();changed();
    if(!initial)toast('CLIP arrangement ready. Every piece is editable.');
  }finally{button.disabled=false;button.textContent='✧ Arrange';$('loading').hidden=true;}
}
$('generate').onclick=()=>generateArrangement().catch(e=>toast(e.message,true));
$('query').onchange=()=>{if(['isolation','openness','tension','fragmentation'].includes($('query').value.toLowerCase()))$('rule').value=$('query').value.toLowerCase();};

function download(blob,filename){const link=document.createElement('a'),url=URL.createObjectURL(blob);link.href=url;link.download=filename;document.body.append(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),2000);}
function fileStem(){return doc().title.replace(/[^a-zA-Z0-9\u4e00-\u9fff_-]+/g,'-').replace(/^-|-$/g,'').slice(0,80)||'cinematic-montage';}
async function dataURL(url){const blob=await(await fetch(url)).blob();return new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(reader.result);reader.onerror=reject;reader.readAsDataURL(blob);});}
async function saveJSON(){
  if(!history)return;const button=$('save-json');button.disabled=true;
  try{
    // 导出开始时冻结文档；等待图片编码期间的后续编辑不会混进同一个文件。
    const exported=clone(doc());exported.asset_bundle={};
    await Promise.all(exported.fragments.map(async f=>{exported.asset_bundle[f.fragment_id]={};await Promise.all(['source','mask','cutout'].map(async role=>{exported.asset_bundle[f.fragment_id][role]=await dataURL(f.assets[role].url);}));}));
    await api('/api/validate',exported);download(new Blob([JSON.stringify(exported,null,2)],{type:'application/json'}),`${fileStem()}.montage.json`);toast('Portable JSON saved · sources, masks, deleted pieces and connections included.');
  }catch(e){toast(`Save failed: ${e.message}`,true);}finally{button.disabled=false;}
}
$('save-json').onclick=saveJSON;$('open-json').onclick=()=>$('file-input').click();
$('file-input').onchange=async()=>{
  const file=$('file-input').files[0];if(!file)return;
  try{
    if(file.size>32*1024*1024)throw new Error('JSON exceeds the 32 MB prototype limit.');
    const parsed=JSON.parse(await file.text()),validated=await(await api('/api/validate',parsed)).json();
    // 本服务已校验所有便携字节；编辑器从同哈希的本地夹具读取，避免历史栈重复保存大图。
    delete validated.asset_bundle;history.replace(validated);selected=null;setTool('select');await warmImages();changed();syncGenerator();toast('Montage reloaded. Provenance and masks verified.');
  }catch(e){toast(`Open failed: ${e.message}`,true);}finally{$('file-input').value='';}
};
$('export-png').onclick=async()=>{
  const button=$('export-png');button.disabled=true;
  try{const snapshot=clone(doc());const res=await api('/api/export/png',snapshot);download(await res.blob(),`${fileStem()}-${snapshot.render.mode}.png`);toast('PNG exported at full canvas resolution with provenance metadata.');}
  catch(e){toast(`Export failed: ${e.message}`,true);}finally{button.disabled=false;}
};

function syncGenerator(){const g=doc().generation;$('query').value=g.query;$('seed').value=g.seed;$('rule').value=g.rule;$('fragment-count').value=Math.max(2,doc().fragments.length);}
async function init(){
  try{
    catalog=await(await api('/api/catalog')).json();catalog.forEach(f=>included.add(f.fragment_id));
    const saved=localStorage.getItem(STORAGE);
    if(saved){try{const value=await(await api('/api/validate',JSON.parse(saved))).json();history=new History(value);await warmImages();changed();syncGenerator();$('loading').hidden=true;toast('Recovered your autosaved study.');return;}catch{toast('Previous autosave could not be loaded. Starting a new verified study.',true);}}
    await generateArrangement(true);
  }catch(e){$('loading').textContent=`Studio could not start: ${e.message}`;toast(e.message,true);}
}
init();
