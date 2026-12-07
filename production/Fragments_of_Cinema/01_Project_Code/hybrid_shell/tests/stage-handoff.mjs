// 延迟保存时双击只能提交一次；失败时保留原阶段和草稿。
import {readFile} from 'node:fs/promises';import {runInNewContext} from 'node:vm';import assert from 'node:assert/strict';
export async function runRegression(){
 const s=await readFile(new URL('../static/app.js',import.meta.url),'utf8'),code=s.slice(s.indexOf('function setStageBusy('),s.indexOf('async function openStudio'));
 const events=[],elements=new Map();let release;const saved=new Promise(r=>release=r);
 const c={canvasProject:()=>false,busy:false,navigating:false,mountedStage:'compose',stages:['discover','extract','compose','translate','explore'],project:{project_id:'test',revision:2,state:{active_world_id:'w'}},document:{body:{toggleAttribute(){}}},$:id=>{if(!elements.has(id))elements.set(id,{disabled:false,dataset:{},textContent:''});return elements.get(id);},status(){},flushModule:async()=>{events.push('flush');await saved;},api:async(path,v)=>{events.push(v?.action||path);if(path.endsWith('/workflow'))return {has_assembly:false};return c.project;},history:{replaceState(...a){events.push(a[2]);}},render(){},refreshProjects:async()=>{}};
 runInNewContext(code,c);const one=c.navigate('translate',false,true),two=c.navigate('translate',false,true);assert.equal(c.navigating,true);assert.equal(events.length,1);release();await Promise.all([one,two]);assert.equal(events.filter(e=>e==='complete_stage').length,1);assert.equal(c.navigating,false);
 events.length=0;c.flushModule=async()=>{throw Error('Save conflict');};await c.navigate('translate',false,true);assert.equal(events.filter(e=>e==='complete_stage').length,0);assert.ok(events.some(e=>typeof e==='string'&&e.endsWith('#compose')));
 events.length=0;c.flushModule=async()=>{};c.api=async(path,v)=>{events.push(v?.action||path);return path.endsWith('/workflow')?{has_assembly:true,needs_update:true}:c.project;};c.confirmAssemblyUpdate=async()=>false;await c.navigate('translate',false,true);assert.equal(events.filter(e=>e==='complete_stage').length,0);
 return ['waits for save','double submission blocked','failed save stays in stage','cancel leaves assembly unchanged'];
}
