/* 使用已有 record_id 连接检索、选择托盘和 Montage Studio 导出。 */
const byId = id => document.getElementById(id);
const form = byId('filters');
const storageKey = 'fragments-cinema-archive-selection-v1';
const cache = new Map();
let selection = new Set();
let page = 1;
let totalPages = 1;
let currentRecords = [];
let activeScene;
let request;
let timer;
let storageAvailable = true;

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}
async function api(path, options={}) {
  const response = await fetch(path,options);
  if (!response.ok) {
    const data = await response.json().catch(()=>({detail:'Request failed'}));
    throw Error(data.detail || response.statusText);
  }
  return response.json();
}
function imageNode(url, description) {
  const image = document.createElement('img');
  image.src = url;
  image.alt = description;
  image.loading = 'lazy';
  // 真实加载失败保留错误状态，提供来源入口，不隐藏成正常图片。
  image.onerror = () => {
    image.replaceWith(element('span','Local image could not load. Open details for its source.','hint'));
  };
  return image;
}
function persist() {
  try { localStorage.setItem(storageKey, JSON.stringify([...selection])); }
  catch {
    storageAvailable = false;
    byId('export-status').textContent = 'Browser storage is unavailable. Export your selection before closing this page.';
  }
}
function toggle(id) {
  if (selection.has(id)) selection.delete(id);
  else selection.add(id);
  persist();
  refreshSelection();
}
function refreshSelection() {
  byId('selected-count').textContent = selection.size+' selected';
  byId('export').disabled = !selection.size;
  byId('clear').disabled = !selection.size;
  const chips = [...selection].map(id => {
    const row = cache.get(id);
    const chip = element('button',undefined,'chip');
    chip.title = 'Remove '+row.film_title+' from selection';
    chip.setAttribute('aria-label',chip.title);
    const url = row.media?.preview_url || row.preview_url;
    if (url) chip.append(imageNode(url,''));
    chip.append(element('span',row.film_title),element('b','×'));
    chip.onclick = () => toggle(id);
    return chip;
  });
  byId('selection-list').replaceChildren(...chips);
  for (const card of document.querySelectorAll('.card')) {
    const chosen = selection.has(card.dataset.id);
    card.classList.toggle('selected',chosen);
    const button = card.querySelector('.choose');
    button.setAttribute('aria-pressed',String(chosen));
    button.textContent = chosen ? '✓' : '+';
    button.setAttribute('aria-label',(chosen?'Deselect ':'Select ')+cache.get(card.dataset.id).film_title);
  }
  const detailButton = byId('detail-select');
  if (detailButton && activeScene) detailButton.textContent =
    selection.has(activeScene.record_id)?'Remove from selection':'Select scene';
}
function renderGrid() {
  const cards = currentRecords.map(row => {
    cache.set(row.record_id,row);
    const card = element('article',undefined,'card');
    card.dataset.id = row.record_id;
    const open = element('button',undefined,'open-scene');
    open.setAttribute('aria-label','Open '+row.film_title+' · '+row.source_frame_id);
    const frame = element('div',undefined,'frame');
    if (row.media.image_available) frame.append(imageNode(row.media.preview_url,row.film_title));
    else frame.append(element('span','Local image unavailable','hint'));
    const caption = element('div',undefined,'caption');
    caption.append(element('strong',row.film_title),
      element('small',row.source_frame_id+' · '+(row.place_labels || []).join(', ')));
    open.append(frame,caption);
    open.onclick = () => inspect(row.record_id);
    const choose = element('button','+','choose');
    choose.onclick = () => toggle(row.record_id);
    card.append(open,choose);
    return card;
  });
  if (!cards.length) cards.push(element('p','No scenes match these filters. Reset or broaden your search.','empty'));
  byId('grid').replaceChildren(...cards);
  refreshSelection();
}
async function search(reset=false) {
  if (reset) page = 1;
  request?.abort();
  const controller = new AbortController();
  request = controller;
  const params = new URLSearchParams();
  for (const [key,value] of new FormData(form)) if (value.trim()) params.append(key,value.trim());
  params.set('page',page);
  byId('grid').setAttribute('aria-busy','true');
  byId('status').textContent = 'Searching archive…';
  byId('prev').disabled = byId('next').disabled = true;
  try {
    const result = await api('/api/scenes?'+params,{signal:controller.signal});
    if (request !== controller) return;
    page = result.page;
    totalPages = result.pages;
    currentRecords = result.records;
    byId('count').textContent = result.total+' '+(result.total===1?'scene':'scenes');
    byId('page-info').textContent = result.total ? ((page-1)*24+1)+'–'+Math.min(page*24,result.total) : '0 shown';
    byId('pages').textContent = 'Page '+page+' of '+totalPages;
    byId('status').textContent = '';
    byId('prev').disabled = page===1;
    byId('next').disabled = page===totalPages;
    renderGrid();
  } catch (error) {
    if (error.name==='AbortError') return;
    byId('status').textContent = 'Search failed. '+error.message;
    byId('count').textContent = 'Results unavailable';
    byId('grid').replaceChildren();
  } finally {
    if (request===controller) byId('grid').setAttribute('aria-busy','false');
  }
}
function sourceLink(url,label) {
  const a = element('a',label);
  a.href = url;
  a.target = '_blank';
  a.rel = 'noopener';
  return a;
}
function field(list,label,value) {
  list.append(element('dt',label));
  const dd = element('dd');
  if (value instanceof Node) dd.append(value);
  else dd.textContent = value ?? 'Not recorded';
  list.append(dd);
}
async function inspect(id) {
  byId('detail').replaceChildren(element('p','Loading scene details…','hint'));
  activeScene = {record_id:id};
  try {
    const row = await api('/api/scenes/'+encodeURIComponent(id));
    if (activeScene.record_id!==id) return;
    activeScene = row;
    cache.set(id,row);
    const nodes = [element('h2',row.film_title)];
    if (row.media.image_available) {
      const preview = element('button',undefined,'image-button');
      preview.setAttribute('aria-label','Enlarge film still');
      preview.append(imageNode(row.media.preview_url,row.film_title));
      preview.onclick = () => {
        byId('large-image').src = row.media.preview_url;
        byId('large-image').alt = row.film_title;
        byId('preview-caption').textContent = row.film_title+' · '+row.source_frame_id;
        byId('preview').showModal();
      };
      nodes.push(preview);
    } else nodes.push(element('p','Local image unavailable. Use the recorded source below.','hint'));
    const choose = element('button',undefined,'gold');
    choose.id = 'detail-select';
    choose.onclick = () => toggle(id);
    nodes.push(choose);
    const list = element('dl');
    field(list,'PLACE TAGS',(row.place_labels || []).join(', ') || 'Not recorded');
    field(list,'TAG EVIDENCE',row.place_label_evidence);
    field(list,'OBJECTS / PEOPLE / FACES',
      [row.object_labels,row.people_labels,row.face_labels].map(v=>v===null?'Unrecorded':v.join(', ')||'None recorded').join(' / '));
    field(list,'SOURCE',sourceLink(row.source_url,'Open provider gallery'));
    field(list,'RIGHTS',row.rights_status+' · local coursework collection');
    field(list,'LOCAL IMAGE',row.width && row.height ? row.width+' × '+row.height+' px' : 'Unavailable');
    nodes.push(list);
    if (row.media.video_preview_url) {
      const video = document.createElement('video');
      video.controls = true;
      video.preload = 'none';
      video.src = row.media.video_preview_url;
      video.onerror = () => {byId('detail').append(element('p','Video could not load. Use the source link.','hint'));};
      nodes.push(video);
    } else {
      nodes.push(element('p',row.video_url ?
        'A clip URL is recorded. In-app playback permission is unverified.' :
        'No associated clip URL is recorded.','hint'));
      if (row.video_url) nodes.push(sourceLink(row.source_url,'Inspect the clip at its source'));
    }
    const technical = document.createElement('details');
    technical.append(element('summary','Provenance details'));
    const info = element('dl');
    field(info,'RECORD ID',row.record_id);
    field(info,'FILM ID',row.film_id);
    field(info,'SOURCE FRAME',row.source_frame_id);
    field(info,'PROVIDER SCENE ID',row.scene_id);
    field(info,'SOURCE TIMESTAMP',row.scene_timestamp_seconds);
    field(info,'ORIGINAL IMAGE URL',sourceLink(row.image_url,'Recorded image URL'));
    field(info,'LOCAL FILE',row.local_image_path);
    field(info,'IMAGE SHA256',row.sha256);
    field(info,'OBSERVED',row.observed_on);
    technical.append(info);
    nodes.push(technical);
    byId('detail').replaceChildren(...nodes);
    refreshSelection();
    if (matchMedia('(max-width:1150px)').matches) byId('detail').scrollIntoView({behavior:'smooth',block:'start'});
  } catch (error) {
    if (activeScene.record_id===id) byId('detail').replaceChildren(element('p','Scene could not load. '+error.message,'hint'));
  }
}
form.onsubmit = event => {event.preventDefault();clearTimeout(timer);search(true);};
form.onchange = event => {if(event.target.tagName==='SELECT'){clearTimeout(timer);search(true);}};
byId('keywords').oninput = () => {clearTimeout(timer);timer=setTimeout(()=>search(true),300);};
byId('reset-filters').onclick = () => {clearTimeout(timer);form.reset();search(true);};
byId('prev').onclick = () => {page--;search();};
byId('next').onclick = () => {page++;search();};
byId('clear').onclick = () => {selection.clear();persist();refreshSelection();};
byId('close-preview').onclick = () => byId('preview').close();
byId('export').onclick = async () => {
  byId('export').disabled = true;
  byId('export-status').textContent = 'Preparing selection…';
  try {
    const result = await api('/api/selections',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({record_ids:[...selection]})});
    const link = sourceLink(result.url,'Download '+result.count+' selected scenes');
    link.removeAttribute('target');
    link.download = result.filename;
    byId('export-status').replaceChildren(link);
    link.click();
  } catch (error) {
    byId('export-status').textContent = 'Export failed. '+error.message;
  } finally {
    byId('export').disabled = !selection.size;
  }
};
async function boot() {
  try {
    const catalog = await api('/api/catalog');
    byId('inventory').textContent = catalog.total+' FRAMES / '+Object.keys(catalog.films).length+' FILM ENTRIES';
    for (const row of catalog.scene_index) cache.set(row.record_id,row);
    try {
      const saved = JSON.parse(localStorage.getItem(storageKey) || '[]');
      if (Array.isArray(saved)) selection = new Set(saved.filter(id=>cache.has(id)));
    } catch {storageAvailable=false;}
    for (const name of ['place','object','people','face']) {
      const data = catalog.facets[name];
      const select = byId(name);
      if (name!=='place') select.add(new Option('Any recorded label ('+data.known+')','__known'));
      for (const [label,count] of Object.entries(data.values)) select.add(new Option(label.replaceAll('_',' ')+' ('+count+')',label));
      if (data.unknown) select.add(new Option('Unrecorded ('+data.unknown+')','__unknown'));
    }
    for (const [id,title] of Object.entries(catalog.films)) byId('film').add(new Option(title,id));
    refreshSelection();
    if (!storageAvailable) byId('export-status').textContent = 'Browser storage unavailable. Export before leaving.';
    await search();
  } catch (error) {
    byId('inventory').textContent = 'ARCHIVE UNAVAILABLE';
    byId('status').textContent = 'Could not read the archive. '+error.message;
  }
}
boot();
