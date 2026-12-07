// 模拟拒绝与排队点击，确保失败勾选回滚，并且下一次正常保存仍可继续。
import {readFile} from 'node:fs/promises';import {runInNewContext} from 'node:vm';import assert from 'node:assert/strict';
export async function runRegression(){
 const s=await readFile(new URL('../static/app.js',import.meta.url),'utf8'),code=s.slice(s.indexOf('function projectSelection('),s.indexOf('// 只从元数据'));
 const saved={record_id:'saved'},newFrame={record_id:'new'},doc={revision:8,state:{film_worlds:[{state:{selection:['saved']}}]}};let fail=true,posted=0;
 const c={selected:[saved,newFrame],confirmedSelection:[saved],selectionEpoch:0,selectionIntent:0,selectionSaveQueue:Promise.resolve(),selectionSaveError:null,projectRevision:7,embedded:true,embeddedProject:'test',state:{selectedOnly:false},data:{},location:{origin:'local'},parent:{postMessage(){}},renderTray(){},renderGrid(){},refresh(){},toast(){},archiveFetch(){throw Error('Unexpected media fetch');},fetch:async(path,options)=>{
  if(!options)return {ok:true,json:async()=>doc};posted++;if(fail)return {ok:false,json:async()=>({error:'revision conflict'})};return {ok:true,json:async()=>({revision:9,state:{film_worlds:[{state:{selection:['saved','new']}}]}})};
 }};runInNewContext(code,c);c.saveSelection();c.saveSelection();await c.selectionSaveQueue;assert.equal(JSON.stringify(c.selected.map(r=>r.record_id)),JSON.stringify(['saved']));assert.equal(posted,1);assert.equal(c.projectRevision,8);assert.equal(c.selectionSaveError,null);
 fail=false;c.selected=[saved,newFrame];c.saveSelection();await c.selectionSaveQueue;assert.equal(JSON.stringify(c.selected.map(r=>r.record_id)),JSON.stringify(['saved','new']));assert.equal(c.projectRevision,9);return ['rejected checkmarks reverted','queued stale intentions discarded','latest server revision restored','next save succeeds'];
}
