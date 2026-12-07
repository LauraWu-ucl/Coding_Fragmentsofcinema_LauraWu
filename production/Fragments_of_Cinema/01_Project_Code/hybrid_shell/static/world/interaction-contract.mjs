// 仅预留数据接口，不创建 NPC、对话、交互 UI 或新的键盘处理器。
/** @typedef {{id:string, anchor_id:string, source_scene_id:(string|null)}} FutureNpcPlacement */
/** @typedef {{id:string, npc_id:string, dialogue_graph_id:(string|null)}} FutureCharacterInteraction */
/** @typedef {{id:string, label:string, next_node_id:(string|null)}} FutureDialogueChoice */
/** @typedef {{id:string, text:string, choices:FutureDialogueChoice[]}} FutureDialogueNode */
export function createWorldContext(input,layout){
 return {schema:'fragments-of-cinema.world-context/1',project_id:input.project_id,project_revision:input.revision,generation_input:input.input_sha256,
  source_instances:input.instances.map(n=>({instance_id:n.instance_id,fragment_id:n.fragment_id,source_id:n.source_id})),
  spatial_anchors:layout.rooms.map(r=>({id:'room:'+r.id,bounds:[r.cx-r.w/2,r.cz-r.d/2,r.cx+r.w/2,r.cz+r.d/2],origin:'procedural-architecture',placement_status:'requires_validation_before_character_placement'})),
  input_reservations:{KeyE:'source-evidence',KeyF:'reserved-unbound-character-action'},
  extensions:{npc_placements:[],character_interactions:[],dialogue_graphs:[]},enabled_features:{source_evidence:true,npc:false,character_interaction:false,branching_dialogue:false}};
}
