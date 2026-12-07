// 项目来源与精确来源匹配使用纯数据测试，避免误加无关样例。
import test from 'node:test';
import assert from 'node:assert/strict';
import {projectSources,eligibleFragments,chooseEligibility} from '../static/project-library.js';
const document=()=>({fragments:[
 {fragment_id:'one',source_scene_id:'poc:one',deleted:false},
 {fragment_id:'two',source_scene_id:'poc:two',deleted:false}
],authored:{attributes:{}}});
test('unrelated samples stay out of project library',()=>{
 const doc=document();
 const samples=[{fragment_id:'sample',source_scene_id:'legacy:other'}];
 assert.deepEqual(projectSources(doc,samples),doc.fragments);
});
test('only exact source identity offers associated fragments',()=>{
 const doc=document();
 const related={fragment_id:'reviewed',source_scene_id:'poc:one'};
 assert.deepEqual(projectSources(doc,[related,{fragment_id:'wrong',source_scene_id:'poc:one-other'}]),[...doc.fragments,related]);
});
test('eligibility persists with document and excludes deleted pieces',()=>{
 const doc=document();chooseEligibility(doc,'two',false);
 assert.deepEqual(eligibleFragments(JSON.parse(JSON.stringify(doc))).map(f=>f.fragment_id),['one']);
 doc.fragments[0].deleted=true;
 assert.equal(eligibleFragments(doc).length,0);
 chooseEligibility(doc,'two',true);
 assert.deepEqual(eligibleFragments(doc).map(f=>f.fragment_id),['two']);
});
// 重复添加只产生图层实例，库定义与来源不复制或被覆盖。
import {libraryId,addInstance} from '../static/project-library.js';
function instanceDocument(){const source={fragment_id:'reviewed',source_scene_id:'film:one',architectural_category:'staircase',base_size:[100,200],assets:{cutout:{sha256:'alpha'}},source_derived:{original:'verified'},authored:{name:'Stair',attributes:{}},deleted:false};return {fragments:[source],canvas:{width:2400,height:1440},authored:{attributes:{}}};}
test('repeated library material creates independent stable instances',()=>{const d=instanceDocument(),source=structuredClone(d.fragments[0]);addInstance(d,source,'instance:one');addInstance(d,source,'instance:two');assert.equal(d.fragments.length,3);assert.equal(libraryId(d.fragments[2]),source.fragment_id);assert.deepEqual(d.fragments[2].assets,source.assets);assert.equal(projectSources(d,[]).length,1);d.fragments[1].rotation=42;assert.equal(d.fragments[2].rotation,0);});
test('deleted instances remain available in project library',()=>{const d=instanceDocument();d.fragments[0].deleted=true;addInstance(d,d.fragments[0],'instance:one');assert.equal(projectSources(d,[]).length,1);assert.equal(eligibleFragments(d).length,1);assert.equal(d.fragments[1].deleted,false);});
test('mask variants remain distinct library definitions',()=>{const d=instanceDocument();addInstance(d,d.fragments[0],'instance:one');d.fragments[1].assets.cutout.sha256='another-mask';assert.equal(projectSources(d,[]).length,2);});
// 服务端版本或项目身份改变后，旧草稿只能显式恢复，不能自动混入。
import {matchingProjectDraft} from '../static/project-library.js';
const loadedProject={project_id:'project-a',revision:3,montage:{authored:{attributes:{hybrid_project_context:{project_id:'project-a',base_montage_hash:'current'}}}}};
const savedDraft={session:{project_id:'project-a',revision:3},montage:structuredClone(loadedProject.montage)};
test('only matching project revision and montage baseline recover automatically',()=>{assert.equal(matchingProjectDraft(loadedProject,savedDraft),true);assert.equal(matchingProjectDraft({...loadedProject,revision:4},savedDraft),false);assert.equal(matchingProjectDraft({...loadedProject,project_id:'fresh-project'},savedDraft),false);});
test('same-project stale content and standalone samples cannot replace project assets',()=>{const draft=structuredClone(savedDraft);draft.montage.authored.attributes.hybrid_project_context.base_montage_hash='old-selection';assert.equal(matchingProjectDraft(loadedProject,draft),false);assert.equal(matchingProjectDraft(loadedProject,{montage:{fragments:['sample']}}),false);});
