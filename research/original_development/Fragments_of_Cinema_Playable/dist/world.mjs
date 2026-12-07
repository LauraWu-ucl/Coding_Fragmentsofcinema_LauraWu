// 由空间图校准楼梯宽度；踏步、走廊和楼层关系是人工设定的。
export function buildWorld(node, resolution, density) {
  const width = Math.round(Math.max(2.6, Math.min(4.2, node.source_aspect * (1.8 + node.scale[0]))) * 10) / 10;
  const boxes = [];
  const add = (id, x, y, z, w, h, d, material, role) =>
    boxes.push({ id, x, y, z, w, h, d, material, role });
  add('ground', 0, -.23, 3, 13, .46, 13, 'floor', 'support');
  add('landing', 0, 2.78, -8.1, 8.2, .44, 6.2, 'floor', 'support');
  add('passage', 0, 2.78, -14.4, 3.9, .44, 6.4, 'floor', 'support');
  const depth = 6 / resolution;
  for (let i = 0; i < resolution; i++) {
    const height = 3 * (i + 1) / resolution;
    add('stair_' + (i + 1), 0, height / 2, 1 - depth * (i + .5), width, height, depth, 'source', 'support');
  }
  for (const side of [-1, 1]) {
    add('passage_wall_' + side, side * 1.93, 4.25, -14.4, .28, 2.5, 6.4, 'wall', 'barrier');
    add('stair_wall_' + side, side * (width / 2 + .14), .8, -2, .28, 2.1, 6, 'edge', 'barrier');
    for (let i = 0; i < density; i++) {
      const z = -7 - i * 1.15;
      add('column_' + side + '_' + i, side * 3.5, 4.15, z, .55, 2.3, .55, 'wall', 'barrier');
    }
  }
  add('lintel', 0, 5.65, -11.35, 4.14, .35, .48, 'edge', 'detail');
  return { boxes, width, resolution, density };
}

// 每个小步先验证墙体，再检查脚下是否有可到达的地面。
export const spawn = () => ({ x: 0, y: 0, z: 7.4 });
function intersects(box, x, z, radius) {
  return Math.abs(box.x - x) < box.w / 2 + radius && Math.abs(box.z - z) < box.d / 2 + radius;
}
function walkTo(world, state, x, z) {
  const radius = .18;
  const supports = world.boxes.filter(b => b.role === 'support' && intersects(b, x, z, b.material === 'source' ? .025 : .015));
  const heights = supports.map(b => b.y + b.h / 2);
  if (heights.some(y => y > state.y + .42)) return state;
  const y = Math.max(...heights);
  if (!Number.isFinite(y) || y < state.y - .42) return state;
  if (world.boxes.some(b => b.role === 'barrier' && intersects(b, x, z, radius) &&
      y + .04 < b.y + b.h / 2 && y + 1.1 > b.y - b.h / 2)) return state;
  return { x, y, z };
}

export function move(world, state, dx, dz) {
  const steps = Math.max(1, Math.ceil(Math.hypot(dx, dz) / .045));
  for (let i = 0; i < steps; i++) {
    state = walkTo(world, state, state.x + dx / steps, state.z);
    state = walkTo(world, state, state.x, state.z + dz / steps);
  }
  return state;
}

// OBJ 与预览共用同一批几何体，来源标识写入文件头。
export function toOBJ(world, node) {
  const lines = ['# Fragments of Cinema', '# source ' + node.image_id, '# fragment ' + node.fragment_id, '# authored architecture; source-derived tread texture excluded'];
  for (const [i, b] of world.boxes.entries()) {
    lines.push('o ' + b.id);
    for (const [x,y,z] of [[-1,-1,-1],[1,-1,-1],[1,1,-1],[-1,1,-1],[-1,-1,1],[1,-1,1],[1,1,1],[-1,1,1]]) {
      lines.push('v ' + [b.x+x*b.w/2,b.y+y*b.h/2,b.z+z*b.d/2].map(v=>v.toFixed(5)).join(' '));
    }
    for (const face of [[4,3,2,1],[5,6,7,8],[1,2,6,5],[2,3,7,6],[3,4,8,7],[4,1,5,8]]) lines.push('f ' + face.map(v=>v+i*8).join(' '));
  }
  return lines.join('\n') + '\n';
}
