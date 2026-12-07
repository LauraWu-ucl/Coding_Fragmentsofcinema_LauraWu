// 用延迟响应复现“新勾选 + 旧电影网格”，同时验证过期响应不能覆盖新结果。
import {readFile} from 'node:fs/promises';
import {runInNewContext} from 'node:vm';
import assert from 'node:assert/strict';
export async function runRegression(sourceURL=new URL('../static/app.js',import.meta.url)){
 const source=await readFile(sourceURL,'utf8');
 const code=source.slice(source.indexOf('async function refresh()'),source.indexOf('function changeFilter()'));
 const elements=new Map(),pending=[],requests=[];const $=s=>{if(!elements.has(s))elements.set(s,{textContent:'old',innerHTML:'unrelated film cards',hidden:false,setAttribute(){},replaceChildren(){this.innerHTML='';}});return elements.get(s);};
 const context={$,requestVersion:0,state:{page:1,filters:{film:['all_about_eve']}},data:null,
  queryParams(){return new URLSearchParams(context.state.filters.film.map(f=>['film',f]));},
  archiveFetch(url){requests.push(url);return new Promise(resolve=>pending.push(resolve));},
  renderGrid(){ $('#grid').innerHTML=context.data.results.map(r=>r.film_title).join('|');$('#result-count').textContent=String(context.data.total);},renderFacets(){}};
 runInNewContext(code,context);const first=context.refresh();assert.equal($('#grid').innerHTML,'');assert.equal($('#range-label').textContent,'UPDATING RESULTS');assert.equal($('#select-page').disabled,true);assert.match(requests[0],/film=all_about_eve/);
 context.state.filters.film=['all_about_eve','21_grams'];const second=context.refresh();assert.match(requests[1],/film=all_about_eve&film=21_grams/);
 pending[1]({ok:true,json:async()=>({page:1,total:2,results:[{film_title:'ALL ABOUT EVE'},{film_title:'21 GRAMS'}]})});await second;assert.equal($('#grid').innerHTML,'ALL ABOUT EVE|21 GRAMS');
 pending[0]({ok:true,json:async()=>({page:1,total:1,results:[{film_title:'ALL ABOUT EVE'}]})});await first;assert.equal($('#grid').innerHTML,'ALL ABOUT EVE|21 GRAMS');
 context.state.filters.film=[];const clear=context.refresh();assert.equal($('#grid').innerHTML,'');assert.equal(requests[2],'/api/scenes?');pending[2]({ok:true,json:async()=>({page:1,total:400,results:[{film_title:'1900 PART1'}]})});await clear;assert.equal($('#result-count').textContent,'400');
 return ['pending results hidden','single/multiple film query preserved','stale response ignored','clear restores unfiltered query'];
}
