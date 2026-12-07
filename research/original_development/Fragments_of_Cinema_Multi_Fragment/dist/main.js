import * as T from './vendor/three.module.js';
import {move, toOBJ} from './world.mjs';
import {compileLayout} from './layout.mjs';

const get = id => document.getElementById(id);
const viewport = get('viewport');
const keyState = new Set();

// 保留来源信息，并将读取或渲染错误显示在场景区域内。
async function json(name) {
  const response = await fetch('./assets/' + name);
  if (!response.ok) throw Error('Could not read ' + name);
  return response.json();
}
let inspected;
function showStage(stage) {
  if (!inspected) return;
  const stages = {
    still: ['still.jpg','Original film still'],
    mask: ['mask.png','Reviewed SAM segmentation mask'],
    cutout: ['cutout.png','Transparent cutout']
  };
  const [file, label] = stages[stage];
  get('source-preview').src = './assets/' + inspected.fragment_id + '/' + file;
  get('source-preview').alt = label;
  get('stage-caption').textContent = label;
  for (const button of document.querySelectorAll('[data-stage]')) {
    button.setAttribute('aria-pressed', String(button.dataset.stage === stage));
  }
}
for (const button of document.querySelectorAll('[data-stage]')) {
  button.onclick = () => showStage(button.dataset.stage);
}

async function start() {
  const defaultLayout = await json('layout.json');
  let layout = defaultLayout;
  const sourceMaterials = new Map();
  // 纹理来源固定为经过审核的数据库记录，编辑布局时只改变空间参数。
  await Promise.all(defaultLayout.fragments.map(async fragment => {
    const texture = await new T.TextureLoader().loadAsync('./assets/'+fragment.fragment_id+'/texture.png');
    texture.colorSpace = T.SRGBColorSpace;
    texture.magFilter = texture.minFilter = T.NearestFilter;
    texture.generateMipmaps = false;
    sourceMaterials.set(fragment.fragment_id,new T.MeshLambertMaterial({map:texture}));
  }));

  // 渲染场景与物理检测共用同一组墙体和踏步参数。
  const renderer = new T.WebGLRenderer({antialias:true});
  renderer.setPixelRatio(Math.min(devicePixelRatio, 1.75));
  viewport.prepend(renderer.domElement);
  const scene = new T.Scene();
  scene.background = new T.Color('#242321');
  scene.fog = new T.Fog('#242321',26,65);
  const camera = new T.PerspectiveCamera(48,1,.1,90);
  scene.add(new T.HemisphereLight('#fff1da','#444850',2.1));
  const light = new T.DirectionalLight('#ffd9b1',2.15);
  light.position.set(-5,10,7);
  scene.add(light);
  const grid = new T.GridHelper(76,76,0x4d4840,0x34322e);
  grid.position.y = -.49;
  scene.add(grid);
  const material = (color,map=null) => new T.MeshLambertMaterial({color,map});
  const materials = {floor:material('#66594a'),wall:material('#82735f'),edge:material('#483f36')};
  const unit = new T.BoxGeometry(1,1,1);
  const architecture = new T.Group();
  const avatar = new T.Group();
  scene.add(architecture,avatar);
  const body = material('#dba26f');
  const head = material('#ffe8ca');
  const legs = material('#403c44');
  for (const [m,x,y,z,w,h,d] of [[body,0,.56,0,.48,.48,.32],[head,0,.94,0,.35,.29,.35],[legs,-.125,.18,0,.17,.36,.22],[legs,.125,.18,0,.17,.36,.22]]) {
    const part = new T.Mesh(unit,m);
    part.position.set(x,y,z);
    part.scale.set(w,h,d);
    avatar.add(part);
  }
  let world, player;
  let yaw = .68, pitch = .43, zoom = 10.5;
  function inspect(id) {
    const zone = world.zones.get(id);
    inspected = zone.node;
    const evidence = inspected.provenance;
    get('source-zone').value = id;
    get('source-heading').textContent = evidence.film;
    get('source-id').textContent = inspected.source_id;
    get('fragment').textContent = inspected.fragment_id;
    get('rule').textContent = inspected.authored.rule + ' · mask aspect controls relative width (' +
      zone.width.toFixed(2) + ' u); transforms and construction are authored.';
    get('inspection').textContent = evidence.review + ' Mask coverage ' + (evidence.mask_coverage*100).toFixed(2) + '%.';
    get('source-link').href = evidence.source_page;
    showStage('still');
  }
  function rebuild(next=layout) {
    const compiled = compileLayout(next,Number(get('resolution').value),Number(get('density').value));
    world = compiled;
    layout = next;
    architecture.clear();
    for (const box of world.boxes) {
      const source = sourceMaterials.get(box.zone);
      const zone = world.zones.get(box.zone);
      const surface = box.material !== 'source' ? materials[box.material] :
        zone.node.architectural_type === 'staircase' ?
          [materials.edge,materials.edge,source,materials.edge,materials.edge,materials.edge] : source;
      const mesh = new T.Mesh(unit,surface);
      mesh.position.set(box.x,box.y,box.z);
      mesh.scale.set(box.w,box.h,box.d);
      mesh.userData.box = box;
      architecture.add(mesh);
    }
    player = {...world.spawn};
    get('source-zone').replaceChildren(...world.fragments.map(node =>
      new Option(node.architectural_type+' · '+node.provenance.film,node.fragment_id)));
    inspect(layout.entry);
    const status = get('route-status');
    status.textContent = world.issues.length ? world.issues.join(' ') :
      world.links.length + ' traversable connections · ' + world.zones.size + ' reachable fragments.';
    status.dataset.valid = String(!world.issues.length);
  }
  get('source-zone').onchange = event => inspect(event.target.value);
  const editor = get('layout-json');
  function resetEditor() {
    editor.value = JSON.stringify(layout,null,2);
  }
  rebuild();
  resetEditor();
  get('resolution').onchange = () => rebuild();
  get('density').onchange = () => rebuild();
  get('apply').onclick = () => {
    try {
      const edited = JSON.parse(editor.value);
      // 来源、审核与规则字段来自原记录，防止布局编辑意外伪造来源。
      edited.fragments = edited.fragments.map(fields => {
        const node = defaultLayout.fragments.find(item => item.fragment_id===fields.fragment_id);
        if(!node || fields.source_id!==node.source_id || fields.architectural_type!==node.architectural_type)
          throw Error('Unknown fragment or changed source identity.');
        const {position,rotation,scale,connections} = fields;
        return {...node,position,rotation,scale,connections};
      });
      rebuild(edited);
      resetEditor();
    } catch(error) {
      get('route-status').textContent = 'Layout not applied. '+error.message;
      get('route-status').dataset.valid = 'false';
    }
  };
  get('restore').onclick = () => { rebuild(defaultLayout); resetEditor(); };
  get('reset').onclick = () => {
    player = {...world.spawn};
    yaw = .68; pitch = .43; zoom = 10.5;
    viewport.focus();
  };
  function download(filename,data,type) {
    const url = URL.createObjectURL(new Blob([data],{type}));
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url),10000);
  }
  get('export').disabled = get('export-layout').disabled = false;
  get('export').onclick = () => download('fragments-world.obj',toOBJ(world),'text/plain');
  get('export-layout').onclick = () => download('fragments-layout.json',
    JSON.stringify({...layout, validation:{links:world.links,issues:world.issues}},null,2),'application/json');

  // 键盘仅在场景聚焦时生效，避免干扰选择框；方向键旋转镜头。
  const keys = ['w','a','s','d','arrowleft','arrowright','arrowup','arrowdown'];
  viewport.onkeydown = event => {
    const k = event.key.toLowerCase();
    if (keys.includes(k)) { event.preventDefault(); keyState.add(k); }
  };
  window.addEventListener('keyup',event => keyState.delete(event.key.toLowerCase()));
  window.addEventListener('blur',() => keyState.clear());
  viewport.onblur = () => keyState.clear();
  for (const button of document.querySelectorAll('[data-key]')) {
    const key = button.dataset.key;
    button.onpointerdown = event => {button.setPointerCapture(event.pointerId); keyState.add(key);};
    button.onlostpointercapture = () => keyState.delete(key);
  }

  // 单击显示真实来源，拖动和滚轮分别控制视角和距离。
  const ray = new T.Raycaster();
  const canvas = renderer.domElement;
  let pointer;
  canvas.onpointerdown = event => {
    viewport.focus({preventScroll:true});
    canvas.setPointerCapture(event.pointerId);
    pointer = {x:event.clientX,y:event.clientY,travel:0};
  };
  canvas.onpointermove = event => {
    if (!pointer) return;
    const dx = event.clientX-pointer.x, dy = event.clientY-pointer.y;
    pointer = {x:event.clientX,y:event.clientY,travel:pointer.travel + Math.hypot(dx,dy)};
    yaw -= dx*.008; pitch += dy*.006;
  };
  canvas.onpointercancel = () => {pointer = null;};
  canvas.onpointerup = event => {
    if (pointer && pointer.travel < 5) {
      const r = canvas.getBoundingClientRect();
      ray.setFromCamera(new T.Vector2((event.clientX-r.left)*2/r.width-1,1-(event.clientY-r.top)*2/r.height),camera);
      const hit = ray.intersectObjects(architecture.children)[0]?.object.userData.box;
      if (hit) inspect(hit.zone);
    }
    pointer = null;
  };
  canvas.addEventListener('wheel',event=>{event.preventDefault(); zoom += Math.sign(event.deltaY)*.8;},{passive:false});
  new ResizeObserver(() => {
    const {clientWidth:w,clientHeight:h} = viewport;
    if (!w || !h) return;
    renderer.setSize(w,h,false);
    camera.aspect = w/h;
    camera.updateProjectionMatrix();
  }).observe(viewport);

  // 记录实测帧间隔，限制造成物理穿透的异常长帧。
  let previous, elapsed = 0, frames = 0;
  function render(now) {
    const interval = previous === undefined ? 0 : (now-previous)/1000;
    previous = now;
    const dt = Math.min(.045,interval);
    const held = k => Number(keyState.has(k));
    let dx = held('d')-held('a'), dz = held('s')-held('w');
    if (dx || dz) {
      const length = Math.hypot(dx,dz);
      dx /= length; dz /= length;
      player = move(world,player,dx*4.3*dt,dz*4.3*dt);
      avatar.rotation.y = Math.atan2(dx,dz);
    }
    yaw += (held('arrowright')-held('arrowleft'))*dt*1.7;
    pitch = T.MathUtils.clamp(pitch+(held('arrowup')-held('arrowdown'))*dt,.18,1.35);
    zoom = T.MathUtils.clamp(zoom,3,21);
    avatar.position.set(player.x,player.y,player.z);
    const target = new T.Vector3(player.x,player.y+.7,player.z-1.65);
    camera.position.set(target.x+zoom*Math.sin(yaw)*Math.cos(pitch),target.y+zoom*Math.sin(pitch),target.z+zoom*Math.cos(yaw)*Math.cos(pitch));
    camera.lookAt(target);
    get('level').textContent = player.y >= 2.99 ? 'LEVEL 02' : player.y > 0 ? 'STAIRCASE' : 'LEVEL 01';
    get('position').textContent = 'X ' + player.x.toFixed(2) + ' / Y ' + player.y.toFixed(2) + ' / Z ' + player.z.toFixed(2);
    viewport.dataset.camera = [yaw,pitch,zoom].map(v=>v.toFixed(2)).join(',');
    renderer.render(scene,camera);
    if (interval > 0) {elapsed += interval; frames++;}
    if (elapsed >= 1) {
      get('performance').textContent = Math.round(frames/elapsed) + ' FPS · ' + renderer.info.render.calls + ' draw calls';
      elapsed = 0; frames = 0;
    }
    requestAnimationFrame(render);
  }
  requestAnimationFrame(render);
}
start().catch(error => {
  get('level').textContent = 'SCENE UNAVAILABLE';
  get('error').hidden = false;
  get('error').textContent = error.message + ' · The 3D view requires WebGL 2.';
});
