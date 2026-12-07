// 作者墙采用矩形分区，窗口与通道范围完全留空，避免隐藏的整面墙堵住开口。
export function wallCells(dimensions,holes=[],bottom=-dimensions.height/2){
 const w=dimensions.width,h=dimensions.height,x0=-w/2,x1=w/2,y0=bottom,y1=bottom+h;
 const xs=[x0,x1],ys=[y0,y1];
 for(const hole of holes){xs.push(Math.max(x0,Math.min(x1,hole.x-hole.width/2)),Math.max(x0,Math.min(x1,hole.x+hole.width/2)));ys.push(Math.max(y0,Math.min(y1,hole.y-hole.height/2)),Math.max(y0,Math.min(y1,hole.y+hole.height/2)));}
 const x=[...new Set(xs)].sort((a,b)=>a-b),y=[...new Set(ys)].sort((a,b)=>a-b),cells=[];
 for(let i=1;i<x.length;i++)for(let j=1;j<y.length;j++){
  const cx=(x[i]+x[i-1])/2,cy=(y[j]+y[j-1])/2;
  if(holes.some(o=>Math.abs(cx-o.x)<o.width/2&&Math.abs(cy-o.y)<o.height/2))continue;
  cells.push({x:cx,y:cy,z:0,w:x[i]-x[i-1],h:y[j]-y[j-1],d:dimensions.depth});
 }return cells;
}
// 源墙体素在开口内被移除，其余语义规则与源颜色流程保持不变。
export function outsideOpenings(cell,holes){return !holes.some(h=>Math.abs(cell.x-h.x)<h.width/2+cell.cell/2&&Math.abs(cell.y-h.y)<h.height/2+cell.cell/2);}
