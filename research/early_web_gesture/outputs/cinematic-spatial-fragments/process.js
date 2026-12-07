const buttons=[...document.querySelectorAll('[data-step]')];
let current=0,modelStarted=false;
function show(index){
 current=Math.max(0,Math.min(4,index));
 document.querySelectorAll('[data-panel]').forEach(p=>p.hidden=Number(p.dataset.panel)!==current);
 buttons.forEach(b=>{const active=Number(b.dataset.step)===current;b.classList.toggle('active',active);b.setAttribute('aria-current',active?'step':'false');});
 document.querySelector('#previous').disabled=current===0;
 document.querySelector('#next').disabled=current===4;
 const studio=document.querySelector('#studio');
 // Unload the editor when leaving: no hidden camera stream or extra render loop.
 if(current===2&&!studio.getAttribute('src'))studio.src=studio.dataset.src;
 if(current!==2&&studio.getAttribute('src'))studio.removeAttribute('src');
 if(current===3&&!modelStarted){modelStarted=true;loadModel();}
}
buttons.forEach(b=>b.addEventListener('click',()=>show(Number(b.dataset.step))));
document.querySelectorAll('[data-next]').forEach(b=>b.addEventListener('click',()=>show(Number(b.dataset.next))));
document.querySelector('#previous').onclick=()=>show(current-1);
document.querySelector('#next').onclick=()=>show(current+1);
show(0);
fetch('fragment-study.json').then(r=>r.json()).then(data=>document.querySelector('#cutout').src=data.image).catch(()=>document.querySelector('#cutout').alt='Extraction image unavailable');
fetch('images.json').then(r=>r.json()).then(urls=>{const gallery=document.querySelector('#gallery');urls.forEach(url=>{const a=document.createElement('a');a.href=url;a.target='_blank';const img=document.createElement('img');img.src=url;img.alt=url.split('/').pop();img.loading='lazy';a.append(img);gallery.append(a);});});
async function loadModel(){
 const status=document.querySelector('#model-status');
 try{
  const THREE=await import('three');
  const {GLTFLoader}=await import('three/addons/loaders/GLTFLoader.js');
  const {OrbitControls}=await import('three/addons/controls/OrbitControls.js');
  const host=document.querySelector('#model-view');
  const renderer=new THREE.WebGLRenderer({antialias:true});renderer.setPixelRatio(Math.min(devicePixelRatio,2));renderer.setSize(host.clientWidth,host.clientHeight);host.append(renderer.domElement);
  const scene=new THREE.Scene();scene.background=new THREE.Color('#101713');
  const camera=new THREE.PerspectiveCamera(40,host.clientWidth/host.clientHeight,.1,200);
  const controls=new OrbitControls(camera,renderer.domElement);controls.enableDamping=true;
  scene.add(new THREE.HemisphereLight(0xffffff,0xa1b099,3));
  const gltf=await new GLTFLoader().loadAsync('thresholds-composition.glb');scene.add(gltf.scene);
  const box=new THREE.Box3().setFromObject(gltf.scene),center=box.getCenter(new THREE.Vector3()),size=box.getSize(new THREE.Vector3());
  controls.target.copy(center);camera.position.copy(center).add(new THREE.Vector3(8,5,12));controls.update();
  const grid=new THREE.GridHelper(24,24,'#52624f','#253226');grid.position.y=box.min.y-.2;scene.add(grid);
  status.textContent='Saved composition / 3 window fragments';
  new ResizeObserver(()=>{if(host.clientWidth){renderer.setSize(host.clientWidth,host.clientHeight);camera.aspect=host.clientWidth/host.clientHeight;camera.updateProjectionMatrix();}}).observe(host);
  renderer.setAnimationLoop(()=>{if(current===3){controls.update();renderer.render(scene,camera);}});
 }catch(error){status.textContent='3D preview unavailable. Use Download Blender GLB to view the saved study.';console.error(error);}
}
