import {move} from './world.mjs';

// 每个区段由局部体素、两个通行端口及显式连接声明构成。
const LENGTH = {staircase:6,corridor:7,doorway:6};
const ports = ['start','end'];
const dimensions = node => {
  const aspect = node.source_derived.mask_aspect;
  const graphScale = node.source_derived.graph_node?.scale?.[0] ?? .3;
  const base = node.architectural_type === 'staircase' ? 1.8 + graphScale : 2.6;
  return [Math.max(2.45,Math.min(4.8,aspect*base)), LENGTH[node.architectural_type]];
};

function transform(node,x,y,z) {
  const [a,b,c] = node.scale;
  const [i,j,k] = node.position;
  const angle = node.rotation * Math.PI/180;
  const cos = Math.round(Math.cos(angle)), sin = Math.round(Math.sin(angle));
  return {x:i+x*a*cos+z*c*sin,y:j+y*b,z:k-x*a*sin+z*c*cos};
}

function makeZone(node,resolution,density) {
  const [width,length] = dimensions(node);
  const stairs = node.architectural_type === 'staircase';
  const opening = node.architectural_type === 'doorway';
  const boxes = [];
  function add(key,x,y,z,w,h,d,material,role) {
    const [a,b,c] = node.scale;
    const swap = node.rotation % 180 !== 0;
    boxes.push({id:node.fragment_id+'_'+key,zone:node.fragment_id,...transform(node,x,y,z),
                w:swap?d*c:w*a,h:h*b,d:swap?w*a:d*c,material,role});
  }
  if (stairs) {
    add('approach',0,-.2,2.5,5,.4,5,'floor','support');
    const depth = length/resolution;
    for(let i=0;i<resolution;i++){
      const height=3*(i+1)/resolution;
      add('tread_'+i,0,height/2,-depth*(i+.5),width,height,depth,'source','support');
    }
  } else {
    const span = opening ? Math.max(width+2,5) : width;
    add('deck',0,-.2,-length/2,span,.4,length,'floor','support');
    for(const side of [-1,1]){
      add('wall_'+side,side*(span/2-.14),1.25,-length/2,.28,2.5,length,'source','barrier');
      if (opening) add('portal_'+side,side*(width/2+.15),1.2,-.3,.28,2.4,.6,'source','barrier');
      for(let i=0;i<density;i++){
        add('pier_'+side+'_'+i,side*(span/2+.12),1.42,-length*(i+1)/(density+1),.36,2.84,.45,'edge','detail');
      }
    }
    if(opening) add('lintel',0,2.55,-.3,width+.58,.3,.6,'source','detail');
  }
  const rise=stairs?3:0;
  return {node,boxes,width:width*node.scale[0],
    anchors: {start:transform(node,0,0,0),end:transform(node,0,rise,-length)},
    inward: {start:transform(node,0,stairs?.18:0,-.4),end:transform(node,0,rise,-length+.3)},
    entry:transform(node,0,0,stairs?3:-.3)};
}

function trace(world,from,to) {
  let player={...from};
  const count=Math.ceil(Math.hypot(to.x-from.x,to.z-from.z)/.06);
  for(let i=1;i<=count;i++){
    const x=from.x+(to.x-from.x)*i/count, z=from.z+(to.z-from.z)*i/count;
    player=move(world,player,x-player.x,z-player.z);
  }
  return Math.hypot(player.x-to.x,player.z-to.z)<.08 && Math.abs(player.y-to.y)<.43;
}

// 重合只是必要条件；再用真实角色碰撞和踏步规则双向验证通路。
export function compileLayout(layout,resolution=12,density=3) {
  if(layout?.schema_version!==1 || !Array.isArray(layout.fragments) || !layout.fragments.length ||
     ![8,12,20].includes(resolution) || ![1,3,5].includes(density)) throw Error('Invalid layout version, fragments or voxel settings.');
  const zones=new Map();
  for(const node of layout.fragments){
    if(!node.source_id || !/^[a-f0-9]{14}$/.test(node.fragment_id) || zones.has(node.fragment_id) ||
       !Object.hasOwn(LENGTH,node.architectural_type) ||
       !Array.isArray(node.position) || node.position.length!==3 || !node.position.every(Number.isFinite) ||
       !Array.isArray(node.scale) || node.scale.length!==3 || !node.scale.every(x=>Number.isFinite(x)&&x>=.5&&x<=2) ||
       !Number.isInteger(node.rotation) || node.rotation%90!==0 ||
       !Number.isFinite(node.source_derived?.mask_aspect) || node.source_derived.mask_aspect<=0 ||
       !node.connections || Object.keys(node.connections).some(p=>!ports.includes(p))){
      throw Error('Invalid fragment: check source, transform, type and connection ports.');
    }
    zones.set(node.fragment_id,makeZone(node,resolution,density));
  }
  if(!zones.has(layout.entry)) throw Error('Select an existing entry fragment.');
  const world={fragments:layout.fragments,zones,boxes:[...zones.values()].flatMap(z=>z.boxes),
               spawn:zones.get(layout.entry).entry,links:[],issues:[]};
  const routes=new Map([...zones.keys()].map(id=>[id,new Set()]));
  for(const [id,zone] of zones){
    const pathStart=zone.node.architectural_type==='staircase'?zone.entry:zone.inward.start;
    const internal=trace(world,pathStart,zone.inward.end) && trace(world,zone.inward.end,pathStart);
    if(!internal) world.issues.push(zone.node.architectural_type+' has an obstructed internal route.');
    for(const [port,ref] of Object.entries(zone.node.connections)){
      const other=zones.get(ref?.fragment_id);
      const reverse=other?.node.connections[ref?.port];
      if(!other || !ports.includes(ref.port) || other===zone || reverse?.fragment_id!==id || reverse?.port!==port){
        world.issues.push(zone.node.architectural_type+' '+port+' has a missing or nonreciprocal link.');
        continue;
      }
      if(id>ref.fragment_id) continue;
      const a=zone.anchors[port], b=other.anchors[ref.port];
      const left=zone.inward[port], right=other.inward[ref.port];
      const facing=(left.x-a.x)*(right.x-b.x)+(left.z-a.z)*(right.z-b.z);
      const valid=Math.hypot(a.x-b.x,a.y-b.y,a.z-b.z)<.035 && facing<-.08 &&
        trace(world,left,right) && trace(world,right,left);
      world.links.push({from:id,to:ref.fragment_id,from_port:port,to_port:ref.port,valid});
      if(valid){routes.get(id).add(ref.fragment_id);routes.get(ref.fragment_id).add(id);}
      else world.issues.push(zone.node.architectural_type+' '+port+' ↔ '+other.node.architectural_type+' '+ref.port+' is not traversable.');
    }
  }
  const visited=new Set([layout.entry]);
  const pending=[layout.entry];
  for(const id of pending) for(const connected of routes.get(id)) if(!visited.has(connected)){
    visited.add(connected);pending.push(connected);
  }
  for(const [id,zone] of zones) if(!visited.has(id)) world.issues.push(zone.node.architectural_type+' cannot be reached from the entry.');
  return world;
}
