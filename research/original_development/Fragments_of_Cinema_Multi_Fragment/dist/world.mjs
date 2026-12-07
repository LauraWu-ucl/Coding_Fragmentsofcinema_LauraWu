// 每个小步先验证墙体，再检查脚下是否有可到达的地面。
export const spawn = () => ({ x: 0, y: 0, z: 7.4 });
function intersects(box, x, z, radius) {
  return Math.abs(box.x - x) < box.w / 2 + radius && Math.abs(box.z - z) < box.d / 2 + radius;
}
function walkTo(world, state, x, z) {
  const radius = .18;
  const supports = world.boxes.filter(b => b.role === 'support' && intersects(b, x, z, .025));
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
export function toOBJ(world) {
  const lines = ['# Fragments of Cinema', '# Authored geometry with source references; textures in the interactive study'];
  for (const fragment of world.fragments) lines.push('# ' + fragment.fragment_id + ' ' + fragment.source_id + ' ' + fragment.architectural_type);
  for (const [i, b] of world.boxes.entries()) {
    lines.push('o ' + b.id);
    for (const [x,y,z] of [[-1,-1,-1],[1,-1,-1],[1,1,-1],[-1,1,-1],[-1,-1,1],[1,-1,1],[1,1,1],[-1,1,1]]) {
      lines.push('v ' + [b.x+x*b.w/2,b.y+y*b.h/2,b.z+z*b.d/2].map(v=>v.toFixed(5)).join(' '));
    }
    for (const face of [[4,3,2,1],[5,6,7,8],[1,2,6,5],[2,3,7,6],[3,4,8,7],[4,1,5,8]]) lines.push('f ' + face.map(v=>v+i*8).join(' '));
  }
  return lines.join('\n') + '\n';
}
