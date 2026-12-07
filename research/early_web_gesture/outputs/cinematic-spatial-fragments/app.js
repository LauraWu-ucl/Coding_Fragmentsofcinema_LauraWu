import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';

const status = document.querySelector('#status');
const scene = new THREE.Scene();
scene.background = new THREE.Color('#0b0e10');
const camera = new THREE.PerspectiveCamera(45, innerWidth / innerHeight, 0.1, 250);
camera.position.set(17, 10, 27);
const renderer = new THREE.WebGLRenderer({ antialias: true });
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
renderer.setSize(innerWidth, innerHeight);
renderer.outputColorSpace = THREE.SRGBColorSpace;
document.querySelector('#viewport').appendChild(renderer.domElement);
const controls = new OrbitControls(camera, renderer.domElement);
controls.enableDamping = true;
controls.minDistance = 7;
controls.maxDistance = 65;
controls.target.set(0, 0, 0);
controls.update();
controls.saveState();
const fragments = new THREE.Group();
scene.add(fragments);
const layoutSelect = document.querySelector('#layout');
const sectionGuides = new THREE.Group();
fragments.add(sectionGuides);
// Section outlines belong to the same group as the images, including during gestures.
for (let layer = 0; layer < 5; layer++) {
  const x = (layer - 2) * 0.65;
  const y = (layer - 2) * 0.35;
  const z = (2 - layer) * 3.8;
  const points = [[-6.2,-3.2],[6.2,-3.2],[6.2,3.2],[-6.2,3.2]].map(([px,py]) => new THREE.Vector3(px+x,py+y,z));
  const outline = new THREE.LineLoop(new THREE.BufferGeometry().setFromPoints(points),new THREE.LineBasicMaterial({color:'#819487',transparent:true,opacity:0.22}));
  sectionGuides.add(outline);
  const labelCanvas = document.createElement('canvas');
  labelCanvas.width=512; labelCanvas.height=64;
  const context=labelCanvas.getContext('2d');
  context.fillStyle='#b5c5b8';context.font='24px monospace';
  context.fillText(`SECTION ${String(layer+1).padStart(2,'0')} / Z ${z.toFixed(1)}`,12,40);
  const labelTexture=new THREE.CanvasTexture(labelCanvas);
  labelTexture.colorSpace=THREE.SRGBColorSpace;
  const label=new THREE.Mesh(new THREE.PlaneGeometry(4.8,0.6),new THREE.MeshBasicMaterial({map:labelTexture,transparent:true,side:THREE.DoubleSide,depthWrite:false}));
  label.position.set(x-3.8,y+3.65,z);
  sectionGuides.add(label);
}
function positionFrame(plane) {
  const i=plane.userData.index;
  const col=i%5, layer=Math.floor(i/5);
  if(layoutSelect.value==='sections') {
    // Three images above, two below, all parallel within a depth section.
    const positions=[[-4,1.45],[0,1.45],[4,1.45],[-2,-1.45],[2,-1.45]];
    const [x,y]=positions[col];
    plane.position.set(x+(layer-2)*0.65,y+(layer-2)*0.35,(2-layer)*3.8);
    plane.rotation.set(0,0,0);
  } else {
    plane.position.set((col-2)*4.1+Math.sin(i*2.3)*0.6,(2-layer)*2.05,Math.sin(i*1.7)*4.2);
    plane.rotation.set(Math.sin(i*1.3)*0.08,Math.sin(i*2.1)*0.25,Math.sin(i)*0.035);
  }
}
layoutSelect.addEventListener('change',()=>{
  fragments.children.filter(child=>child.userData.isFrame).forEach(positionFrame);
  sectionGuides.visible=layoutSelect.value==='sections';
  document.querySelector('.subtitle').textContent=sectionGuides.visible?'Five sections. Twenty-five cinematic fragments.':'Moments in cinema. Fragments of space.';
  document.querySelector('#reset').click();
});
const grid = new THREE.GridHelper(40, 40, '#43504b', '#222e2b');
grid.position.y = -6;
scene.add(grid);
document.querySelector('#grid').addEventListener('change', e => grid.visible = e.target.checked);
document.querySelector('#reset').addEventListener('click', () => { controls.reset(); fragments.position.set(0,0,0); fragments.rotation.set(0,0,0); fragments.scale.setScalar(1); gestureAnchor = null; });
window.addEventListener('resize', () => {
  camera.aspect = innerWidth / innerHeight;
  camera.updateProjectionMatrix();
  renderer.setSize(innerWidth, innerHeight);
});
renderer.domElement.addEventListener('webglcontextlost', e => {
  e.preventDefault();
  status.textContent = 'Graphics rendering paused. Please refresh the page.';
});
renderer.setAnimationLoop(() => {
  controls.update();
  renderer.render(scene, camera);
});

async function loadFragments() {
  const response = await fetch('./images.json');
  if (!response.ok) throw new Error('Could not read the image list');
  const urls = await response.json();
  const loader = new THREE.TextureLoader();
  let loaded = 0;
  const results = await Promise.allSettled(urls.map(async (url, i) => {
    const texture = await loader.loadAsync(url);
    texture.colorSpace = THREE.SRGBColorSpace;
    texture.anisotropy = Math.min(4, renderer.capabilities.getMaxAnisotropy());
    const ratio = texture.image.width / texture.image.height;
    const width = 3.5;
    const geometry = new THREE.PlaneGeometry(width, width / ratio);
    const plane = new THREE.Mesh(geometry, new THREE.MeshBasicMaterial({map: texture, side: THREE.DoubleSide}));
    plane.userData.index=i;
    plane.userData.isFrame=true;
    positionFrame(plane);
    const edges = new THREE.LineSegments(new THREE.EdgesGeometry(geometry), new THREE.LineBasicMaterial({color: '#728078', transparent: true, opacity: 0.5}));
    plane.add(edges);
    fragments.add(plane);
    loaded++;
    document.querySelector('#count').textContent = `${loaded} / ${urls.length} FRAMES`;
  }));
  const failed = results.filter(r => r.status === 'rejected').length;
  status.textContent = failed ? `${loaded} frames loaded; ${failed} failed. Please share a screenshot for help.` : '';
}
loadFragments().catch(error => {
  console.error(error);
  status.textContent = 'Frame loading failed: ' + error.message;
});

import { setupHands } from './hands.js';
let gestureAnchor = null;
setupHands({ fragments, controls, clearAnchor: () => { gestureAnchor = null; }, getAnchor: () => gestureAnchor, setAnchor: a => { gestureAnchor = a; } });
