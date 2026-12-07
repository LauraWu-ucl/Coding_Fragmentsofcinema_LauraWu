// 当前项目与样例库分开；只有精确相同的来源 ID 才能提供关联的审核片段。
export function projectSources(document, samples) {
  const sources = new Set(document.fragments.map(fragment=>fragment.source_scene_id));
  const current = new Set(document.fragments.map(fragment=>fragment.fragment_id));
  // 同一素材和掩膜只展示一次；多个图层实例仍独立保存在文档中。
  // 主项目确认库先于已有实例，确保名称和稳定片段 ID 不被实例覆盖。
  const candidates=[...(document.authored?.attributes?.project_fragment_library||[]),...document.fragments,
    ...samples.filter(fragment=>!document.authored?.attributes?.hybrid_project_context?.canvas_id && sources.has(fragment.source_scene_id) && !current.has(fragment.fragment_id))];
  const seen=new Set();
  const values=candidates.filter(fragment=>{const key=libraryId(fragment)+'|'+(fragment.assets?.cutout?.sha256||'original');if(seen.has(key))return false;seen.add(key);return true;});
  // 当前选择来自服务器上下文，而不是可能过期的已放置实例标签。
  const context=document.authored?.attributes?.hybrid_project_context;
  return context?.canvas_id?values.map(f=>({...f,authored:{...f.authored,attributes:{...f.authored?.attributes,source_selection_status:context.selected_source_ids.includes(f.source_scene_id)?'selected':'historical'}}})):values;
}

export function eligibleFragments(document) {
  const stored = document.authored.attributes.layout_included_ids;
  const requested = Array.isArray(stored) ? new Set(stored) : null;
  return document.fragments.filter(fragment=>!fragment.deleted && (!requested || requested.has(fragment.fragment_id)));
}

export function chooseEligibility(document, id, included) {
  const selected = new Set(eligibleFragments(document).map(fragment=>fragment.fragment_id));
  if (included) selected.add(id); else selected.delete(id);
  document.authored.attributes.layout_included_ids = [...selected];
}

// 片段身份与实例身份分开，稳定来源 ID、原始像素和掩膜引用不变。
export const libraryId=fragment=>fragment.authored?.attributes?.library_fragment_id||fragment.fragment_id;
export function addInstance(document,fragment,identity='instance:'+crypto.randomUUID()) {
  if(document.fragments.length>=400)throw Error('This project supports at most 400 retained layer instances.');
  const node=structuredClone(fragment);
  node.fragment_id=identity;
  node.authored={name:fragment.authored?.name||fragment.architectural_category,
    architectural_category:fragment.authored?.architectural_category||fragment.architectural_category,
    notes:fragment.authored?.notes||'',attributes:{...(fragment.authored?.attributes||{}),library_fragment_id:libraryId(fragment)}};
  const factor=Math.min(500/node.base_size[0],600/node.base_size[1]);
  node.position={x:document.canvas.width/2+(document.fragments.length%5)*24,y:document.canvas.height/2};
  node.rotation=0;node.scale={x:factor,y:factor};node.layer_order=document.fragments.length;node.deleted=false;
  node.arrangement={origin:'Human added independent instance of verified library fragment'};
  document.schema_version='fragments-of-cinema.montage/1.1';
  delete document.asset_bundle;
  document.fragments.push(node);chooseEligibility(document,identity,true);
  return identity;
}

// 同一项目但旧版本的草稿也不能自动覆盖当前文档。
export function matchingProjectDraft(loaded,draft){
  const context=draft?.montage?.authored?.attributes?.hybrid_project_context;
  const baseline=loaded.montage?.authored?.attributes?.hybrid_project_context;
  return !!context && draft.session?.project_id===loaded.project_id && draft.session?.revision===loaded.revision && context.project_id===loaded.project_id && context.base_montage_hash===baseline?.base_montage_hash && context.canvas_id===baseline?.canvas_id && context.world_id===baseline?.world_id;
}
