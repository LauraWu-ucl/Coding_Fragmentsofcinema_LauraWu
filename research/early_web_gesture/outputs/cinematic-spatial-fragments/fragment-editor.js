import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { TransformControls } from 'three/addons/controls/TransformControls.js';
import { setupHands } from './hands.js';
const status=document.querySelector('#status');
const scene=new THREE.Scene();scene.background=new THREE.Color('#0b0e10');
const camera=new THREE.PerspectiveCamera(45,innerWidth/innerHeight,0.1,200);camera.position.set(6,4,14);
const renderer=new THREE.WebGLRenderer({antialias:true});renderer.setPixelRatio(Math.min(devicePixelRatio,2));renderer.setSize(innerWidth,innerHeight);document.querySelector('#viewport').appendChild(renderer.domElement);
const orbit=new OrbitControls(camera,renderer.domElement);orbit.enableDamping=true;orbit.minDistance=3;orbit.maxDistance=45;
const grid=new THREE.GridHelper(30,30,'#536458','#23302b');grid.position.y=-3.6;scene.add(grid);
const group=new THREE.Group();scene.add(group);
const transform=new TransformControls(camera,renderer.domElement);transform.setSize(0.85);scene.add(transform);
let selected=null,texture,anchor=null,mouseEditing=false,metadata;
const frames=[];
const target={get position(){return (selected||group).position;},get rotation(){return (selected||group).rotation;},get scale(){return (selected||group).scale;}};
setupHands({fragments:target,controls:orbit,clearAnchor:()=>anchor=null,getAnchor:()=>mouseEditing?null:anchor,setAnchor:a=>{anchor=a;}});
// Turn off camera gestures during pointer edits so both inputs cannot fight.
transform.addEventListener('dragging-changed',event=>{
  mouseEditing=event.value;orbit.enabled=!event.value;anchor=null;
  if(event.value) orbit.dispatchEvent({type:'start'}); else orbit.dispatchEvent({type:'end'});
});
function select(frame){
  selected=frame;anchor=null;transform.attach(frame);
  frames.forEach(f=>f.children[0].visible=f===frame);
  document.querySelector('#selection-status').textContent=`Selected: Window ${frames.indexOf(frame)+1} / ${frames.length}. Mouse handles and gestures edit this fragment only.`;
}
function addFrame(){
  if(!texture)return;
  const height=6,width=height*texture.image.width/texture.image.height;
  const frame=new THREE.Mesh(new THREE.PlaneGeometry(width,height),new THREE.MeshBasicMaterial({map:texture,side:THREE.DoubleSide,transparent:true,alphaTest:0.1,depthWrite:true}));
  const outline=new THREE.LineSegments(new THREE.EdgesGeometry(frame.geometry),new THREE.LineBasicMaterial({color:'#c7e6a2'}));frame.add(outline);
  if(selected){frame.position.copy(selected.position).add(new THREE.Vector3(2,0,-1));frame.rotation.copy(selected.rotation);frame.scale.copy(selected.scale);}else frame.position.set(0,0,0);
  frame.userData.home={position:frame.position.toArray(),rotation:frame.rotation.toArray(),scale:frame.scale.toArray()};
  group.add(frame);frames.push(frame);select(frame);
}
document.querySelector('#duplicate').addEventListener('click',addFrame);
document.querySelectorAll('[data-tool]').forEach(button=>button.addEventListener('click',()=>{
 transform.setMode(button.dataset.tool);
 document.querySelectorAll('[data-tool]').forEach(b=>b.setAttribute('aria-pressed',String(b===button)));
}));
document.querySelector('#reset').addEventListener('click',()=>{
 if(!selected)return;const home=selected.userData.home;selected.position.fromArray(home.position);selected.rotation.fromArray(home.rotation);selected.scale.fromArray(home.scale);anchor=null;
});
const raycaster=new THREE.Raycaster(),pointer=new THREE.Vector2();let down;
renderer.domElement.addEventListener('pointerdown',e=>{down={x:e.clientX,y:e.clientY};});
renderer.domElement.addEventListener('pointerup',e=>{
 if(!down||Math.hypot(e.clientX-down.x,e.clientY-down.y)>5||transform.axis)return;
 pointer.set(e.clientX/innerWidth*2-1,-e.clientY/innerHeight*2+1);raycaster.setFromCamera(pointer,camera);
 // Ignore transparent pixels so the open center of a window is not selectable.
 for(const hit of raycaster.intersectObjects(frames,false)){
  const x=Math.min(alphaCanvas.width-1,Math.max(0,Math.floor(hit.uv.x*alphaCanvas.width)));
  const y=Math.min(alphaCanvas.height-1,Math.max(0,Math.floor((1-hit.uv.y)*alphaCanvas.height)));
  if(alphaContext.getImageData(x,y,1,1).data[3]>25){select(hit.object);return;}
 }
});
const alphaCanvas=document.createElement('canvas'),alphaContext=alphaCanvas.getContext('2d',{willReadFrequently:true});
document.querySelector('#save').addEventListener('click',()=>{
 const data={version:1,title:'Thresholds — Window study',units:'arbitrary design units',source:metadata,fragments:frames.map((frame,i)=>({name:`Window ${i+1}`,position:frame.position.toArray(),rotation:frame.rotation.toArray(),scale:frame.scale.toArray()}))};
 const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));const link=document.createElement('a');link.href=url;link.download='thresholds-composition.json';link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
 status.textContent='Composition downloaded as JSON. Keep the project images with it; Blender export will be a separate step.';
});
window.addEventListener('resize',()=>{camera.aspect=innerWidth/innerHeight;camera.updateProjectionMatrix();renderer.setSize(innerWidth,innerHeight);});
renderer.setAnimationLoop(()=>{orbit.update();renderer.render(scene,camera);});
async function load(){
 const response=await fetch('./fragment-study.json');if(!response.ok)throw new Error('Could not load the fragment manifest');metadata=await response.json();
 texture=await new THREE.TextureLoader().loadAsync(metadata.image);texture.colorSpace=THREE.SRGBColorSpace;
 alphaCanvas.width=texture.image.width;alphaCanvas.height=texture.image.height;alphaContext.drawImage(texture.image,0,0);
 addFrame();document.querySelector('#duplicate').disabled=false;status.textContent='';
}
load().catch(error=>{console.error(error);status.textContent='Could not load fragment: '+error.message;});
