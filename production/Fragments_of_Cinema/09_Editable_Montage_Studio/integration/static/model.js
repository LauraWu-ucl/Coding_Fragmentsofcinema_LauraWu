// 编辑状态与界面解耦；每次拖动结束才写入一条历史记录。
export const clone = value => structuredClone(value);
export const active = doc => doc.fragments.filter(f => !f.deleted).sort((a, b) => a.layer_order - b.layer_order);
export const find = (doc, id) => doc.fragments.find(f => f.fragment_id === id);

export class History {
  constructor(doc) { this.doc = clone(doc); this.past = []; this.future = []; }
  record(before) {
    if (JSON.stringify(before) === JSON.stringify(this.doc)) return false;
    this.past.push(clone(before));
    if (this.past.length > 100) this.past.shift();
    this.future = [];
    return true;
  }
  change(fn) { const before = clone(this.doc); fn(this.doc); return this.record(before); }
  replace(doc) { const before = clone(this.doc); this.doc = clone(doc); this.record(before); }
  undo() { if (!this.past.length) return false; this.future.push(clone(this.doc)); this.doc = this.past.pop(); return true; }
  redo() { if (!this.future.length) return false; this.past.push(clone(this.doc)); this.doc = this.future.pop(); return true; }
}

export function reorder(doc, id, delta) {
  const layers = [...doc.fragments].sort((a, b) => a.layer_order - b.layer_order);
  const index = layers.findIndex(f => f.fragment_id === id);
  const next = Math.max(0, Math.min(layers.length - 1, index + delta));
  if (index < 0) return;
  const [item] = layers.splice(index, 1); layers.splice(next, 0, item);
  layers.forEach((f, i) => { f.layer_order = i; });
}

export function moveLayer(doc, id, target) {
  const from = find(doc, id), to = find(doc, target);
  if (from && to) reorder(doc, id, to.layer_order - from.layer_order);
}

export function addConnection(doc, from, to, kind = 'passage') {
  if (from === to || !find(doc, from) || !find(doc, to)) return false;
  if (doc.connections.some(e => [e.from, e.to].includes(from) && [e.from, e.to].includes(to))) return false;
  doc.connections.push({id: crypto.randomUUID(), from, to, kind, origin: 'authored', enabled: true, attributes: {}});
  return true;
}

export function setDeleted(doc, id, deleted) {
  // 软删除保留变换、图层和连接；恢复后不需要重建来源关系。
  const fragment = find(doc, id);
  if (fragment) fragment.deleted = deleted;
}

export function toLocal(fragment, point) {
  const t = -fragment.rotation * Math.PI / 180;
  const dx = point.x - fragment.position.x, dy = point.y - fragment.position.y;
  return {x: (dx * Math.cos(t) - dy * Math.sin(t)) / fragment.scale.x + fragment.base_size[0] / 2,
          y: (dx * Math.sin(t) + dy * Math.cos(t)) / fragment.scale.y + fragment.base_size[1] / 2};
}

export function toWorld(fragment, x, y) {
  const t = fragment.rotation * Math.PI / 180;
  return {x: fragment.position.x + x * Math.cos(t) - y * Math.sin(t),
          y: fragment.position.y + x * Math.sin(t) + y * Math.cos(t)};
}

// 清空只软删除当前文档的图层；共享库、变换和连接仍保留，整次操作可撤销。
export function clearCanvas(doc) {
  for (const fragment of doc.fragments) fragment.deleted=true;
}
