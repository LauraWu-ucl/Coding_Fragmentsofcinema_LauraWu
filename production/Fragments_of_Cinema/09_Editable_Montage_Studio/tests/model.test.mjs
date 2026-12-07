// 检查编辑历史、图层与显式连接，不使用伪造浏览器替代实际界面验收。
import test from 'node:test';
import assert from 'node:assert/strict';
import {History, clone, active, reorder, moveLayer, addConnection, setDeleted, toLocal, toWorld} from '../static/model.js';

const fixture = () => ({fragments: ['a','b','c'].map((id,i)=>({fragment_id:id,source_scene_id:`film:${id}`,source_derived:{film:'Verified film',mask:'original'},position:{x:100+i*30,y:200},rotation:0,scale:{x:1,y:1},base_size:[100,50],layer_order:i,deleted:false})),connections:[]});

test('drag, rotate, scale and reorder undo/redo restore exact provenance',()=>{
  const h=new History(fixture()),before=clone(h.doc);
  h.change(d=>{d.fragments[0].position.x=499;d.fragments[0].rotation=37;d.fragments[0].scale={x:2,y:3};reorder(d,'a',2);});
  const after=clone(h.doc);assert.deepEqual(h.doc.fragments[0].source_derived,before.fragments[0].source_derived);
  assert.ok(h.undo());assert.deepEqual(h.doc,before);assert.ok(h.redo());assert.deepEqual(h.doc,after);
});

test('one gesture creates one history entry and new changes invalidate redo',()=>{
  const h=new History(fixture()),before=clone(h.doc);
  for(let i=0;i<100;i++)h.doc.fragments[0].position.x=i;
  h.record(before);assert.equal(h.past.length,1);h.undo();h.change(d=>d.fragments[1].rotation=45);assert.equal(h.redo(),false);
});

test('move layers keeps unique contiguous order',()=>{
  const d=fixture();moveLayer(d,'a','c');assert.deepEqual(active(d).map(f=>f.fragment_id),['b','c','a']);
  reorder(d,'a',99);assert.deepEqual(d.fragments.map(f=>f.layer_order).sort(),[0,1,2]);
});

test('visual overlap creates no architecture; only explicit authoring adds edges',()=>{
  const d=fixture();d.fragments.forEach(f=>f.position={x:100,y:100});assert.equal(d.connections.length,0);
  assert.ok(addConnection(d,'a','b','threshold'));assert.equal(addConnection(d,'b','a'),false);assert.equal(addConnection(d,'a','a'),false);
  assert.equal(d.connections[0].origin,'authored');
});

test('delete and restore preserve every transform and incident edge',()=>{
  const h=new History(fixture());addConnection(h.doc,'a','b');const before=clone(h.doc);
  h.change(d=>setDeleted(d,'a',true));assert.equal(active(h.doc).length,2);assert.deepEqual(h.doc.connections,before.connections);
  h.change(d=>setDeleted(d,'a',false));assert.deepEqual(h.doc,before);h.undo();assert.equal(h.doc.fragments[0].deleted,true);h.redo();assert.deepEqual(h.doc,before);
});

test('rotated nonuniform transforms map precisely between canvas and source',()=>{
  const f=fixture().fragments[0];f.rotation=49;f.scale={x:2.3,y:1.7};
  const point=toWorld(f,20*f.scale.x,-15*f.scale.y),source=toLocal(f,point);
  assert.ok(Math.abs(source.x-70)<1e-10);assert.ok(Math.abs(source.y-10)<1e-10);
});
