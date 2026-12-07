'use strict';

// 页面状态与按顺序保存的选择分离；筛选和翻页不会删除选择。
const $ = (selector) => document.querySelector(selector);
const categories = ['place', 'object', 'people', 'face', 'film', 'keyword'];
const labels = {place: 'Places', object: 'Objects', people: 'People', face: 'Faces', film: 'Film titles', keyword: 'Keywords'};
const embeddedProject=new URLSearchParams(location.search).get('project');
const embedded=location.pathname.startsWith('/archive/')&&!!embeddedProject;
const archiveFetch=(path,options)=>fetch((embedded?'/archive':'')+path,options);
const storageKey = 'fragments-cinema.selection.v1';
let confirmedSelection=[],selectionEpoch=0,selectionIntent=0;
let projectRevision=null,selectionSaveQueue=Promise.resolve(),selectionSaveError=null;
const state = {q: '', page: 1, page_size: 24, sort: 'title', filters: Object.fromEntries(categories.map(c => [c, []])), selectedOnly: false};
let selected = [];
let data = null;
let currentDetail = null;
let requestVersion = 0;
let searchTimer;
let toastTimer;
let facetsReady = false;
let summary = null;

// 所有元数据文本均通过转义输出，来源 URL 另行验证。
function esc(value) {
  return String(value ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
}
function display(value) { return String(value).replaceAll('_', ' '); }
function link(value, text) {
  try {
    const url = new URL(value);
    if (!['https:', 'http:'].includes(url.protocol)) return '';
    return `<a class="source-link" href="${esc(url.href)}" target="_blank" rel="noopener noreferrer">${esc(text)} ↗</a>`;
  } catch { return ''; }
}
function toast(message) {
  $('#toast').textContent = message;
  $('#toast').hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { $('#toast').hidden = true; }, 4500);
}
function savedIds() { return selected.map(r => r.record_id); }
function hasSelection(id) { return selected.some(r => r.record_id === id); }
function filterSnapshot() {
  return {query: state.q, ...structuredClone(state.filters), sort: state.sort, selected_only: state.selectedOnly};
}
function queryParams() {
  const params = new URLSearchParams({q: state.q, page: state.page, page_size: state.page_size, sort: state.sort});
  for (const c of categories) for (const value of state.filters[c]) params.append(c, value);
  if (state.selectedOnly) {
    params.set('selected_only', '1');
    for (const id of savedIds()) params.append('id', id);
  }
  return params;
}
// Discover 显示项目已保存的全局选择；Extract / Compose 仍使用当前电影的分区。
function projectSelection(document){return document.state.film_worlds?.length?[...new Set(document.state.film_worlds.flatMap(w=>w.state.selection))]:document.state.selection;}
async function restoreSelection(document,known=[]){
  const map=new Map([...confirmedSelection,...known].map(r=>[r.record_id,r]));
  const records=await Promise.all(projectSelection(document).map(async id=>map.get(id)||await(await archiveFetch('/api/scene/'+encodeURIComponent(id))).json()));
  confirmedSelection=records;projectRevision=document.revision;return records;
}
function repaintSelection(){renderTray();if(state.selectedOnly)refresh();else if(data)renderGrid();}
function saveSelection() {
  if(embedded){
    const records=[...selected],ids=records.map(r=>r.record_id),epoch=selectionEpoch,intent=++selectionIntent;
    selectionSaveQueue=selectionSaveQueue.then(async()=>{
      if(epoch!==selectionEpoch)return;
      try{
        const response=await fetch('/api/update',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({project_id:embeddedProject,revision:projectRevision,action:'set_selection',payload:{selected_record_ids:ids,scope:'project'}})});
        const document=await response.json();if(!response.ok)throw Error(document.error||'Selection save failed');
        const saved=await restoreSelection(document,records);selectionSaveError=null;
        if(intent===selectionIntent){selected=saved;repaintSelection();}
        parent.postMessage({type:'archive:selection',project_id:embeddedProject,revision:projectRevision},location.origin);
      }catch(error){
        // 放弃排队的旧意图，按服务端成功保存的状态回滚勾选，不能把失败选择留在界面。
        selectionEpoch++;selected=[...confirmedSelection];repaintSelection();
        try{const response=await fetch('/api/project/'+encodeURIComponent(embeddedProject));const saved=await response.json();if(!response.ok)throw Error(saved.error);selected=await restoreSelection(saved);selectionSaveError=null;repaintSelection();}
        catch(reloadError){selectionSaveError=reloadError;}
        toast('Selection not saved. Restored saved selection. '+error.message);
      }
    });
    return;
  }
  try { localStorage.setItem(storageKey, JSON.stringify(savedIds())); }
  catch { toast('Browser storage is unavailable. Keep this tab open to retain your selection.'); }
}

// 只从元数据提供的本地媒体地址加载影像；缺失媒体始终显示明确占位。
function placeholder(record) {
  return `<div class="placeholder"><div class="placeholder-top"><span>FRAME REFERENCE</span><span>↗</span></div><div class="placeholder-center"><span class="placeholder-symbol" aria-hidden="true"></span><p>STILL UNAVAILABLE</p></div><div class="placeholder-bottom"><span>${esc(record.source_frame_id || 'FRAME ID UNKNOWN')}</span><span>LOCAL COPY —</span></div></div>`;
}
function preview(record) {
  if (record.media.image_status === 'local' && record.media.image_src) return `<img src="${esc(record.media.image_src)}" alt="Local frame from ${esc(record.film_title)}" loading="lazy">`;
  return placeholder(record);
}
function attachImageFallbacks(container, records) {
  // 本地文件在浏览期间失效时也回退占位，不替换成其他电影的画面。
  container.querySelectorAll('img').forEach(img => img.addEventListener('error', () => {
    const record = records.find(r => img.getAttribute('src') === r.media.image_src);
    if (record) img.outerHTML = placeholder(record);
  }, {once: true}));
}
function renderGrid() {
  const grid = $('#grid');
  grid.innerHTML = data.results.map(r => `<article class="frame-card ${hasSelection(r.record_id) ? 'selected' : ''}" data-id="${esc(r.record_id)}"><button class="frame-image" data-open="${esc(r.record_id)}" aria-label="Open details for ${esc(r.film_title)}">${preview(r)}</button><button class="card-select" data-select="${esc(r.record_id)}" aria-label="${hasSelection(r.record_id) ? 'Deselect' : 'Select'} ${esc(r.film_title)}" aria-pressed="${hasSelection(r.record_id)}">${hasSelection(r.record_id) ? '✓' : '+'}</button><button class="frame-title" data-open="${esc(r.record_id)}">${esc(r.film_title)}</button><div class="frame-meta"><span class="place-tag">${esc((r.place_labels || []).map(display).join(' / ') || 'Place unknown')}</span><span class="frame-number">${esc(r.source_frame_id?.replace('frame-', '') || 'ID unknown')}</span></div></article>`).join('');
  attachImageFallbacks(grid, data.results);
  $('#empty').hidden = data.total !== 0;
  $('#select-page').disabled = data.results.length === 0;
  $('#select-page').textContent = data.results.length && data.results.every(r => hasSelection(r.record_id)) ? 'Deselect this page −' : 'Select this page +';
  $('#result-count').textContent = data.total.toLocaleString();
  $('.count-label').textContent = data.total === 1 ? 'frame' : 'frames';
  $('#result-summary').textContent = state.selectedOnly ? `In your selection · ${selected.length} collected frames` : `From ${data.archive_total} indexed frame references`;
  $('#range-label').textContent = `${data.start}–${data.end} OF ${data.total} FRAMES`;
  grid.setAttribute('aria-busy', 'false');
  renderPagination();
}
function renderPagination() {
  const {page, pages} = data;
  const pageNumbers = [...new Set([1, page - 1, page, page + 1, pages])].filter(n => n > 0 && n <= pages).sort((a, b) => a - b);
  let html = `<button data-page="${page - 1}" aria-label="Previous page" ${page === 1 ? 'disabled' : ''}>←</button>`;
  pageNumbers.forEach((number, index) => {
    if (index && number - pageNumbers[index - 1] > 1) html += '<span aria-hidden="true">…</span>';
    html += `<button data-page="${number}" aria-label="Page ${number}" ${number === page ? 'class="current" aria-current="page"' : ''}>${number}</button>`;
  });
  html += `<button data-page="${page + 1}" aria-label="Next page" ${page === pages || !data.total ? 'disabled' : ''}>→</button>`;
  $('#page-buttons').innerHTML = html;
}

// 创建一次筛选容器，之后仅更新计数，保留用户的展开状态、滚动和搜索文本。
function makeFacet(c, open = false) {
  const caption = c === 'place' ? 'Provider query matches · not visually reviewed' : ['object', 'people', 'face'].includes(c) ? 'No per-frame labels recorded in this index' : c === 'keyword' ? 'Tags recorded in the metadata' : '';
  return `<details class="facet" ${open ? 'open' : ''} data-facet="${c}"><summary>${esc(labels[c])}</summary>${caption ? `<p class="facet-caption">${caption}</p>` : ''}${['film', 'object'].includes(c) ? `<input class="facet-search" data-facet-search="${c}" placeholder="Find ${c === 'film' ? 'a film' : 'an object'}…" aria-label="Find ${c === 'film' ? 'film titles' : 'objects'}">` : ''}<div class="facet-options" data-options="${c}"></div></details>`;
}
function renderFacets() {
  if (!facetsReady) {
    $('#facet-groups').innerHTML = makeFacet('place', true) + makeFacet('object') + makeFacet('people') + makeFacet('face') + makeFacet('film') + makeFacet('keyword');
    facetsReady = true;
  }
  for (const c of categories) {
    const container = document.querySelector(`[data-options="${c}"]`);
    const scroll = container.scrollTop;
    container.innerHTML = data.facets[c].map((item, i) => `<label class="facet-option ${item.count === 0 ? 'zero' : ''}"><input type="checkbox" data-category="${c}" value="${esc(item.value)}" ${state.filters[c].includes(item.value) ? 'checked' : ''} aria-label="${esc(labels[c])}: ${esc(item.label)}"><span class="label">${esc(item.label)}</span><span class="facet-count">${item.count}</span></label>`).join('');
    filterFacet(c);
    container.scrollTop = scroll;
  }
  const filterCount = categories.reduce((n, c) => n + state.filters[c].length, 0);
  $('#filter-count').textContent = filterCount;
  $('#active-filters').innerHTML = categories.flatMap(c => state.filters[c].map(value => {
    const item = data.facets[c].find(f => f.value === value);
    return `<button class="filter-chip" data-remove-category="${c}" data-value="${esc(value)}" aria-label="Remove ${esc(labels[c])} filter ${esc(item?.label || value)}">${esc(item?.label || value)}<span aria-hidden="true">×</span></button>`;
  })).join('');
}
function filterFacet(c) {
  const search = document.querySelector(`[data-facet-search="${c}"]`);
  const needle = (search?.value || '').toLowerCase();
  document.querySelectorAll(`[data-options="${c}"] .facet-option`).forEach(option => { option.hidden = !option.textContent.toLowerCase().includes(needle); });
}
async function refresh() {
  // 忽略过期响应，避免快速输入或切换筛选时显示旧计数。
  const version = ++requestVersion;
  $('#grid').setAttribute('aria-busy', 'true');
  $('#error').hidden = true;
  $('#select-page').disabled = true;
  // 筛选已改变时立即撤下旧结果；等待新响应期间不得把旧电影误呈现为匹配项。
  // 只清理搜索展示，不改已保存选择、片段库或任何项目状态。
  $('#grid').replaceChildren();
  $('#empty').hidden = true;
  $('#page-buttons').replaceChildren();
  $('#result-count').textContent = '…';
  $('#range-label').textContent = 'UPDATING RESULTS';
  $('#result-summary').textContent = 'Applying archive filters…';
  try {
    const response = await archiveFetch('/api/scenes?' + queryParams());
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || 'Archive request failed');
    if (version !== requestVersion) return;
    data = result;
    state.page = result.page;
    renderGrid();
    renderFacets();
  } catch (error) {
    if (version !== requestVersion) return;
    $('#error').textContent = `The archive could not be loaded. ${error.message}. Refresh the page to retry.`;
    $('#error').hidden = false;
    $('#grid').innerHTML = '';
    $('#grid').setAttribute('aria-busy', 'false');
    $('#empty').hidden = true;
    $('#page-buttons').innerHTML = '';
    $('#result-count').textContent = '—';
    $('#range-label').textContent = 'UNAVAILABLE';
  }
}
function changeFilter() { clearTimeout(searchTimer); state.page = 1; refresh(); }
function resetFilters() {
  clearTimeout(searchTimer);
  state.q = '';
  state.filters = Object.fromEntries(categories.map(c => [c, []]));
  $('#search').value = '';
  changeFilter();
}

function renderTray() {
  $('#tray-count').textContent = String(selected.length).padStart(2, '0');
  $('#nav-selected').textContent = selected.length;
  $('#tray-hint').textContent = selected.length ? (embedded?'Saved project frames · all film worlds':'Saved in this browser · ordered selection') : 'Collect frames for your next montage';
  $('#clear-selection').disabled = !selected.length;
  $('#export').disabled = !selected.length;
  // 每个缩略图独立移除，只修改有序选择数组，不触碰原图文件。
  $('#tray-items').innerHTML = selected.map((r, i) => `<div class="tray-item"><button data-open="${esc(r.record_id)}" aria-label="Open selected frame ${i + 1}: ${esc(r.film_title)}">${preview(r)}<span class="tray-caption">${String(i + 1).padStart(2, '0')} / ${esc(r.film_title)}</span></button><button data-remove="${esc(r.record_id)}" aria-label="Remove ${esc(r.film_title)} from selection" title="Remove from selection">×</button></div>`).join('');
  attachImageFallbacks($('#tray-items'),selected);
  if (currentDetail) {
    const button = $('#detail-select');
    if (button) {
      button.textContent = hasSelection(currentDetail.record_id) ? 'Remove from selection −' : 'Add to selection +';
      button.setAttribute('aria-pressed', String(hasSelection(currentDetail.record_id)));
    }
  }
}
function selectionChanged() {
  saveSelection();
  renderTray();
  if (state.selectedOnly) refresh();
  else if (data) renderGrid();
}
function toggleSelection(id) {
  if (hasSelection(id)) selected = selected.filter(r => r.record_id !== id);
  else {
    const record = data?.results.find(r => r.record_id === id) || (currentDetail?.record_id === id ? currentDetail : null);
    if (!record) return;
    selected.push(record);
  }
  selectionChanged();
}
function selectView(selectedOnly) {
  state.selectedOnly = selectedOnly;
  $('#archive-view').classList.toggle('active', !selectedOnly);
  $('#selection-view').classList.toggle('active', selectedOnly);
  $('#archive-view').setAttribute('aria-pressed', String(!selectedOnly));
  $('#selection-view').setAttribute('aria-pressed', String(selectedOnly));
  changeFilter();
}

async function openDetail(id) {
  try {
    const response = await archiveFetch('/api/scene/' + encodeURIComponent(id));
    if (!response.ok) throw new Error('Frame unavailable');
    const r = await response.json();
    currentDetail = r;
    const media = r.media;
    const tag = (values) => values?.length ? values.map(v => `<span>${esc(display(v))}</span>`).join('') : '<span class="unknown-badge">Unknown / unlabelled</span>';
    $('#detail-content').innerHTML = `<div class="detail-preview">${preview(r)}</div><div class="detail-kicker">${esc(r.provider)} / FRAME REFERENCE</div><h2 id="detail-title">${esc(r.film_title)}</h2><p class="detail-note">${esc(r.source_frame_id)} · ${esc((r.place_labels || []).map(display).join(', '))}</p><div class="detail-actions"><button class="primary" id="detail-select" aria-pressed="${hasSelection(id)}">${hasSelection(id) ? 'Remove from selection −' : 'Add to selection +'}</button>${link(media.source_url, 'View source')}</div><section class="detail-section"><h3>RECORDED TAGS</h3><div class="tag-set">${tag(r.place_labels)}</div><p>${esc(r.place_label_evidence)}</p><dl class="tags-dl"><dt>Objects</dt><dd class="unknown-badge">${esc(r.object_labels?.join(', ') || 'Unknown / unlabelled')}</dd><dt>People</dt><dd class="unknown-badge">${esc(r.people_labels?.join(', ') || 'Unknown / unlabelled')}</dd><dt>Faces</dt><dd class="unknown-badge">${esc(r.face_labels?.join(', ') || 'Unknown / unlabelled')}</dd></dl></section><section class="detail-section"><h3>MEDIA & PREVIEW</h3><p>${media.image_status === 'local' ? 'An exact local image is available.' : 'No exact local image is available for this frame.'}</p>${link(media.image_reference, 'Original image reference')}<div class="preview-note">${media.video_status === 'playable' ? 'Permitted video preview · press play to load.' : media.video_status === 'permission_required' ? 'A video reference is recorded. Playback permission has not been documented.' : 'No playable video source is recorded.'}</div>${media.video_status === 'playable' ? `<video controls preload="none" src="${esc(media.video_src)}" aria-label="Permitted video preview for ${esc(r.film_title)}"></video><p>Permission: ${esc(media.permission_evidence)}</p>` : ''}${link(media.video_reference, 'Recorded video reference')}<p id="video-error" hidden>Video could not be played. The file or format may be unavailable; use the recorded source link.</p></section><section class="detail-section"><h3>IDENTITY & PROVENANCE</h3><dl><dt>Stable record ID</dt><dd>${esc(r.record_id)}</dd><dt>Provider film ID</dt><dd>${esc(r.film_id)}</dd><dt>Scene ID</dt><dd>${esc(r.scene_id ?? 'Unknown — not supplied')}</dd><dt>Scene timestamp</dt><dd>${r.scene_timestamp_seconds == null ? 'Unknown — not supplied' : esc(r.scene_timestamp_seconds) + ' seconds'}</dd><dt>Title evidence</dt><dd>${esc(r.title_evidence)}</dd><dt>Observed on</dt><dd>${esc(r.observed_on)}</dd><dt>Visual review</dt><dd>${esc(display(r.visual_label_review || 'unknown'))}</dd><dt>Rights status</dt><dd>${esc(r.rights_status || 'Unknown')}</dd><dt>License</dt><dd>${esc(r.license || 'Unknown — not supplied')}</dd><dt>Local mapping</dt><dd>${esc(media.mapping_provenance || 'No additional mapping recorded')}</dd></dl></section><section class="detail-section"><details><summary>Full original metadata</summary><pre>${esc(JSON.stringify(Object.fromEntries(Object.entries(r).filter(([k]) => k !== 'media')), null, 2))}</pre></details></section>`;
    attachImageFallbacks($('#detail-content'), [r]);
    $('#detail-select').addEventListener('click', () => toggleSelection(r.record_id));
    $('#detail-content video')?.addEventListener('error', () => { $('#video-error').hidden = false; });
    $('#detail-dialog').scrollTop = 0;
    if (!$('#detail-dialog').open) $('#detail-dialog').showModal();
  } catch (error) { toast(error.message); }
}

// 浏览器下载仅包含服务器校验后的档案记录，不写入原始索引。
async function exportSelection() {
  if (!selected.length) return;
  const button = $('#export');
  button.disabled = true;
  const count = selected.length;
  try {
    const response = await archiveFetch('/api/export', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({record_ids: savedIds(), filters: filterSnapshot()})});
    if (!response.ok) throw new Error((await response.json()).error || 'Export failed');
    const blob = await response.blob();
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement('a');
    anchor.href = url;
    anchor.download = 'fragments-selection.json';
    anchor.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    toast(`Exported ${count} frame${count === 1 ? '' : 's'} as JSON.`);
  } catch (error) { toast(`Export failed: ${error.message}`); }
  finally { button.disabled = !selected.length; }
}

// 集中事件委托让网格刷新后仍保持可访问的按钮与复选框操作。
document.addEventListener('click', event => {
  const open = event.target.closest('[data-open]');
  if (open) openDetail(open.dataset.open);
  const select = event.target.closest('[data-select]');
  if (select) toggleSelection(select.dataset.select);
  const remove = event.target.closest('[data-remove]');
  if (remove) { selected = selected.filter(r => r.record_id !== remove.dataset.remove); selectionChanged(); }
  const chip = event.target.closest('[data-remove-category]');
  if (chip) {
    state.filters[chip.dataset.removeCategory] = state.filters[chip.dataset.removeCategory].filter(v => v !== chip.dataset.value);
    changeFilter();
  }
  const page = event.target.closest('[data-page]');
  if (page && !page.disabled) {
    clearTimeout(searchTimer);
    state.page = Number(page.dataset.page);
    refresh();
    $('#collection').scrollIntoView({block: 'start'});
  }
});
$('#facet-groups').addEventListener('change', event => {
  const {category} = event.target.dataset;
  if (!category) return;
  state.filters[category] = event.target.checked ? [...new Set([...state.filters[category], event.target.value])] : state.filters[category].filter(v => v !== event.target.value);
  changeFilter();
});
$('#facet-groups').addEventListener('input', event => { if (event.target.dataset.facetSearch) filterFacet(event.target.dataset.facetSearch); });
$('#search').addEventListener('input', event => {
  state.q = event.target.value;
  state.page = 1;
  clearTimeout(searchTimer);
  searchTimer = setTimeout(refresh, 180);
});
$('#search').addEventListener('keydown', event => { if (event.key === 'Enter') { event.preventDefault(); clearTimeout(searchTimer); refresh(); } });
$('#sort').addEventListener('change', event => { state.sort = event.target.value; changeFilter(); });
$('#page-size').addEventListener('change', event => { state.page_size = Number(event.target.value); changeFilter(); });
$('#reset-filters').addEventListener('click', resetFilters);
$('#empty-reset').addEventListener('click', resetFilters);
$('#mobile-filter').addEventListener('click', () => {
  const open = $('.filters').classList.toggle('mobile-open');
  $('#mobile-filter').setAttribute('aria-expanded', String(open));
  if (open) $('.filters').scrollIntoView({block: 'start'});
});
$('#close-filters').addEventListener('click', () => {
  $('.filters').classList.remove('mobile-open');
  $('#mobile-filter').setAttribute('aria-expanded', 'false');
  $('#mobile-filter').scrollIntoView({block: 'start'});
});
$('#density').addEventListener('click', () => {
  const compact = $('#grid').classList.toggle('compact');
  $('#density').setAttribute('aria-pressed', String(compact));
  $('#density').setAttribute('aria-label', compact ? 'Use comfortable grid' : 'Use compact grid');
});
$('#select-page').addEventListener('click', () => {
  if (!data?.results.length) return;
  const allSelected = data.results.every(r => hasSelection(r.record_id));
  if (allSelected) selected = selected.filter(r => !data.results.some(item => item.record_id === r.record_id));
  else selected.push(...data.results.filter(r => !hasSelection(r.record_id)));
  selectionChanged();
});
$('#clear-selection').addEventListener('click', () => { selected = []; selectionChanged(); });
$('#selection-view').addEventListener('click', () => selectView(true));
$('#tray-open').addEventListener('click', () => { selectView(true); $('#collection').scrollIntoView({block: 'start'}); });
$('#archive-view').addEventListener('click', () => selectView(false));
$('#export').addEventListener('click', exportSelection);
$('#close-detail').addEventListener('click', () => $('#detail-dialog').close());
$('#detail-dialog').addEventListener('close', () => { $('#detail-content video')?.pause(); });
$('#about-button').addEventListener('click', () => $('#about-dialog').showModal());
$('#close-about').addEventListener('click', () => $('#about-dialog').close());
document.addEventListener('keydown', event => {
  if (event.key === '/' && !event.ctrlKey && !event.metaKey && !['INPUT', 'TEXTAREA', 'SELECT'].includes(document.activeElement.tagName) && !document.querySelector('dialog[open]')) { event.preventDefault(); $('#search').focus(); }
});

async function initialize() {
  try {
    const response = await archiveFetch('/api/summary');
    if (!response.ok) throw new Error('Could not read archive summary');
    summary = await response.json();
    $('#availability-text').textContent = summary.local_images ? `${summary.local_images} local image${summary.local_images === 1 ? '' : 's'} available · ${summary.playable_videos} permitted video previews` : 'Metadata collection · local stills unavailable · source links in each dossier';
    $('#archive-stats').textContent = `${summary.records} frame references · ${summary.films} films`;
    $('#index-facts').innerHTML = `<dt>Observed</dt><dd>${esc(summary.observed_on.join(', '))}</dd><dt>Source index</dt><dd>${esc(summary.source_index)}</dd><dt>SHA-256</dt><dd>${esc(summary.source_sha256)}</dd>`;
    // 仅保存稳定 ID，启动时从只读接口恢复元数据并清理失效 ID。
    let ids = [];
    if(embedded){
      const response=await fetch('/api/project/'+encodeURIComponent(embeddedProject));
      const document=await response.json();if(!response.ok)throw Error(document.error);
      ids=projectSelection(document);projectRevision=document.revision;
    }
    try { const stored = embedded?ids:JSON.parse(localStorage.getItem(storageKey) || '[]'); if (Array.isArray(stored)) ids = [...new Set(stored.filter(id => typeof id === 'string'))].slice(0, summary.records); }
    catch { toast('Saved selection could not be read. A new selection is ready.'); }
    const restored = await Promise.all(ids.map(async id => {
      try { const r = await archiveFetch('/api/scene/' + encodeURIComponent(id)); return r.ok ? await r.json() : null; }
      catch { return null; }
    }));
    selected = restored.filter(Boolean);confirmedSelection=[...selected];
    renderTray();
    await refresh();
  } catch (error) {
    $('#error').textContent = error.message + '. Check the local server and reload.';
    $('#error').hidden = false;
    $('#grid').setAttribute('aria-busy', 'false');
  }
}
// 同源父页面先等待选择保存完成，再切换阶段，避免快速点击丢失最后一次选择。
window.addEventListener('message',async event=>{
  if(!embedded||event.source!==parent||event.origin!==location.origin||event.data?.type!=='workflow:flush')return;
  await selectionSaveQueue;
  parent.postMessage({type:'workflow:flushed',request_id:event.data.request_id,project_id:embeddedProject,revision:projectRevision,error:selectionSaveError?.message},location.origin);
});
if(embedded){
  document.querySelectorAll('.hybrid-stages a').forEach(a=>a.onclick=event=>{event.preventDefault();parent.postMessage({type:'module:navigate',project_id:embeddedProject,stage:a.dataset.stageLink},location.origin);});
}
initialize();
