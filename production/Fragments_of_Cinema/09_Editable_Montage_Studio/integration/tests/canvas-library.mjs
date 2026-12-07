// 共享库的选择标签和草稿归属只由服务器项目/画布上下文决定。
import assert from 'node:assert/strict';
import {projectSources,matchingProjectDraft} from '../static/project-library.js';
export function runRegression(){
 const current={fragment_id:'sam:one',source_scene_id:'scene:one',authored:{attributes:{source_selection_status:'historical'}}};
 const past={fragment_id:'sam:two',source_scene_id:'scene:two',authored:{attributes:{source_selection_status:'selected'}}};
 const context={project_id:'p',canvas_id:'canvas:a',world_id:'canvas:a',selected_source_ids:['scene:one'],base_montage_hash:'same'};
 const montage={fragments:[past],authored:{attributes:{hybrid_project_context:context,project_fragment_library:[current,past]}}};
 const result=projectSources(montage,[{fragment_id:'sample',source_scene_id:'scene:one'}]);
 assert.deepEqual(result.map(f=>f.authored.attributes.source_selection_status),['selected','historical']);assert.equal(result.length,2);assert.equal(current.authored.attributes.source_selection_status,'historical');
 const loaded={project_id:'p',revision:2,montage},draft={session:{project_id:'p',revision:2},montage:structuredClone(montage)};
 assert.equal(matchingProjectDraft(loaded,draft),true);draft.montage.authored.attributes.hybrid_project_context.canvas_id='canvas:b';assert.equal(matchingProjectDraft(loaded,draft),false);
 return ['current/historical status follows saved selection','no automatic sample substitution','different canvas draft rejected'];
}
