import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';

const status = document.querySelector('#status');
const scene = new THREE.Scene();
scene.background = new THREE.Color('#0b0e10');
const camera = new THREE.PerspectiveCamera(45, innerWidth / innerHeight, 0.1, 250);
camera.position.set(2, 5, 25);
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
const grid = new THREE.GridHelper(40, 40, '#43504b', '#222e2b');
grid.position.y = -6;
scene.add(grid);
document.querySelector('#grid').addEventListener('change', e => grid.visible = e.target.checked);
document.querySelector('#reset').addEventListener('click', () => controls.reset());
window.addEventListener('resize', () => {
  camera.aspect = innerWidth / innerHeight;
  camera.updateProjectionMatrix();
  renderer.setSize(innerWidth, innerHeight);
});
renderer.domElement.addEventListener('webglcontextlost', e => {
  e.preventDefault();
  status.textContent = '图形渲染已暂停，请刷新页面。';
});
renderer.setAnimationLoop(() => {
  controls.update();
  renderer.render(scene, camera);
});

async function loadFragments() {
  const response = await fetch('./images.json');
  if (!response.ok) throw new Error('图片清单读取失败');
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
    // Five staggered rows with alternating depth: a field of cinematic slices.
    const col = i % 5;
    const row = Math.floor(i / 5);
    plane.position.set((col - 2) * 4.1 + Math.sin(i * 2.3) * 0.6, (2 - row) * 2.05, Math.sin(i * 1.7) * 4.2);
    plane.rotation.set(Math.sin(i * 1.3) * 0.08, Math.sin(i * 2.1) * 0.25, Math.sin(i) * 0.035);
    const edges = new THREE.LineSegments(new THREE.EdgesGeometry(geometry), new THREE.LineBasicMaterial({color: '#728078', transparent: true, opacity: 0.5}));
    plane.add(edges);
    fragments.add(plane);
    loaded++;
    document.querySelector('#count').textContent = `${loaded} / ${urls.length} FRAMES`;
  }));
  const failed = results.filter(r => r.status === 'rejected').length;
  status.textContent = failed ? `${loaded} 张已加载，${failed} 张失败。请截图告诉我。` : '';
}
loadFragments().catch(error => {
  console.error(error);
  status.textContent = '图片加载失败，请截图告诉我：' + error.message;
});
