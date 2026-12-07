// 生产装配沿用批准的房间、踏步、材质角色和灯位；仅增补作者放置约束。
// 一个确定性装配器服务所有影片：依据实例几何和保存的构图推导房间，不按影片名称分支。
import {boxesFor} from '/shared/geometry.mjs';
const clamp=(v,a,b)=>Math.max(a,Math.min(b,v)),round=v=>Math.round(v*10000)/10000;
const targetHeight={chair:1.02,cabinet:1.55,staircase:2,window:1.65,door:2.1,doorway:2.1,column:2.5,bollard:1.05,arch:2.5,wall:2.8,floor:.25};
function footprint(n){const a=n.rotation.y*Math.PI/180,c=Math.abs(Math.cos(a)),s=Math.abs(Math.sin(a)),w=n.dimensions.width*c+n.dimensions.depth*s,d=n.dimensions.depth*c+n.dimensions.width*s;return {x0:n.position.x-w/2,x1:n.position.x+w/2,z0:n.position.z-d/2,z1:n.position.z+d/2,w,d};}
export function assemble(input){
 if(input.schema!=='cinematic-world-input/1'||!input.instances.length||input.instances.length>100)throw Error('Unsupported world input');
 const original=structuredClone(input),adjustments=[],warnings=[...input.warnings],boxes=[],decorations=[],artworks=[],lights=[],zones=[],routes=[];
 const candidates=input.instances.filter(i=>i.translate?.dimensions&&targetHeight[i.type]);const ratios=candidates.map(i=>targetHeight[i.type]/i.translate.dimensions.height).sort((a,b)=>a-b);const scale=input.placement_plan?.version===2?.65:clamp(ratios.length?(ratios[Math.floor(ratios.length/2)]+ratios[Math.floor((ratios.length-1)/2)])/2:1,.25,2);
 const anchors=input.instances.map(i=>i.translate?.position||{x:(i.compose.position.x-1200)/160,y:0,z:(i.compose.position.y-720)/160});const center=input.placement_plan?.version===2?{x:0,z:0}:{x:anchors.reduce((s,p)=>s+p.x,0)/anchors.length,z:anchors.reduce((s,p)=>s+p.z,0)/anchors.length};
 const instances=input.instances.map((i,index)=>{
  const previous=i.translate,aspect=i.compose.base_size[0]/Math.max(1,i.compose.base_size[1]),height=targetHeight[i.type]||1.5;
  const dimensions=previous?Object.fromEntries(Object.entries(previous.dimensions).map(([k,v])=>[k,round(clamp(v*scale,k==='depth'?.18:.3,k==='height'?3.5:8))])):{width:clamp(height*aspect,.6,3),height,depth:i.type==='staircase'?4:.65};
  const n={id:i.instance_id,instance_id:i.instance_id,fragment_id:i.fragment_id,source_id:i.source_id,name:i.name,type:i.type,kind:i.type,position:{x:round((anchors[index].x-center.x)*scale),y:0,z:round((anchors[index].z-center.z)*scale)},rotation:{x:0,y:previous?.rotation.y??-i.compose.rotation,z:0},dimensions,steps:previous?.steps||12,density:previous?.density??3,supports:{},resolution:32,origin:'confirmed-film-fragment',geometry_origin:'Approved authored '+i.type+' template; not reconstructed geometry',appearance_origin:'Verified masked film pixels',original_translate:previous,original_compose:i.compose};
  if(input.placement_plan&&(previous?.transform_locked||previous?.manual_transform)){n.position.y=(previous.position.y||0)*scale;n.rotation={...previous.rotation};}
  if(previous?.position.y||previous?.rotation.x||previous?.rotation.z)adjustments.push({id:n.id,reason:'Upright floor placement for playable assembly; original 3D pose retained in manifest'});
  if(n.type==='staircase'&&!(input.placement_plan&&(previous?.transform_locked||previous?.manual_transform))){const yaw=Math.round(n.rotation.y/90)*90;if(yaw!==n.rotation.y)adjustments.push({id:n.id,reason:'Stair yaw snapped to a cardinal direction for enclosure',before:n.rotation.y,after:yaw});n.rotation.y=yaw;}
  // 保留水平相对关系；只在实例侵入中轴通路或互相重叠时作显式最小避让。
  if(!input.placement_plan&&!['staircase','floor','window','door','doorway','arch'].includes(n.type)){
   const f=footprint(n),limit=1.4/2+.2+f.w/2;
   if(Math.abs(n.position.x)<limit){const before={...n.position};n.position.x=(n.position.x>=0?1:-1)*limit;adjustments.push({id:n.id,reason:'Reserved 1.4-unit circulation aisle',before,after:{...n.position}});}
  }
  return n;
 });
 const occupied=[];for(const n of instances){if(n.type==='floor'||input.placement_plan)continue;let b=footprint(n);for(let k=0;k<80&&occupied.some(o=>b.x0<o.x1+.2&&b.x1>o.x0-.2&&b.z0<o.z1+.2&&b.z1>o.z0-.2);k++){const before={...n.position};n.position.x+=(n.position.x>=0?1:-1)*.25;b=footprint(n);if(k===0)adjustments.push({id:n.id,reason:'Collision clearance from another source instance',before});}occupied.push(b);}
 const ext=instances.map(footprint),minX=Math.min(...ext.map(b=>b.x0)),maxX=Math.max(...ext.map(b=>b.x1)),minZ=Math.min(...ext.map(b=>b.z0)),maxZ=Math.max(...ext.map(b=>b.z1));
 const W=round(clamp(Math.max(Math.abs(minX),Math.abs(maxX))*2+3.8,7,80)),D=round(clamp(Math.max(Math.abs(minZ),Math.abs(maxZ))*2+5.5,9,80));
 const axis=(maxZ-minZ)>(maxX-minX)?'x':'z',spawn={x:0,y:0,z:D/2-3.5,grounded:true,vy:0};
 const main={id:'main',cx:0,cz:0,w:W,d:D,height:3.25};const annex=axis==='z'?{id:'annex',cx:0,cz:-D/2-Math.max(6.5,D*.72)/2,w:Math.max(6,W*.85),d:Math.max(6.5,D*.72),height:3.25}:{id:'annex',cx:W/2+Math.max(5.5,W*.78)/2,cz:spawn.z,w:Math.max(5.5,W*.78),d:Math.max(6,D*.7),height:3.25};
 // 放置意图仅影响作者允许调整的构件；原始坐标始终保存在 original_translate。
 if(input.placement_plan){
  const free=instances.filter(n=>n.original_translate?.placement_intent==='Freestanding'&&!n.original_translate?.transform_locked&&!n.original_translate?.manual_transform&&!['floor','staircase','window','door','doorway','arch'].includes(n.type));
  if(free.some(n=>footprint(n).x0<.9&&footprint(n).x1>-.9)){
   const left=Math.max(...free.map(n=>footprint(n).x1))+.9,right=.9-Math.min(...free.map(n=>footprint(n).x0)),shift=left<right?-left:right;
   // 自由家具作为关系组作最小共同平移，保留用户的相对偏移而不是逐件散放。
   for(const n of free){const before={...n.position};n.position.x+=shift;adjustments.push({id:n.id,reason:'Minimum common group translation for 1.4-unit circulation; relative offsets preserved',before,after:{...n.position}});}
  }
  for(const n of instances){
   const saved=n.original_translate||{},intent=saved.placement_intent;if(!['Wall-bound','Boundary'].includes(intent))continue;
   if(saved.transform_locked||saved.manual_transform){warnings.push(n.name+': protected transform kept; '+intent+' alignment not applied');continue;}
   // 门洞所在边不可作为实体墙/家具的依附边，避免封堵主通路。
   const sides=[{side:'west',distance:Math.abs(n.position.x+W/2)},{side:'east',distance:Math.abs(n.position.x-W/2)},{side:'north',distance:Math.abs(n.position.z+D/2)},{side:'south',distance:Math.abs(n.position.z-D/2)}].filter(v=>v.side!==(axis==='z'?'north':'east')).sort((a,b)=>a.distance-b.distance||a.side.localeCompare(b.side));
   const side=sides[0].side,before={position:{...n.position},rotation:{...n.rotation}},inset=intent==='Boundary'?0:n.dimensions.depth/2+.35;
   if(side==='west'||side==='east'){n.rotation.y=side==='west'?90:-90;n.position.x=(side==='west'?-1:1)*(W/2-inset);n.position.z=clamp(n.position.z,-D/2+n.dimensions.width/2+.35,D/2-n.dimensions.width/2-.35);}
   else{n.rotation.y=side==='north'?0:180;n.position.z=(side==='north'?-1:1)*(D/2-inset);n.position.x=clamp(n.position.x,-W/2+n.dimensions.width/2+.35,W/2-n.dimensions.width/2-.35);}
   n.boundary_side=side;adjustments.push({id:n.id,reason:intent+' placement on '+side+' enclosure wall',before,after:{position:{...n.position},rotation:{...n.rotation}}});
  }
 }
 // 同墙家具沿墙作最小有界避让；不移动锁定构件，不把边界接触当作穿透。
 if(input.placement_plan){
  const placed=[];
  for(const n of instances.filter(n=>n.original_translate?.placement_intent==='Wall-bound'&&n.boundary_side).sort((a,b)=>a.id.localeCompare(b.id))){
   const lateral=['east','west'].includes(n.boundary_side),axisU=lateral?'z':'x',limit=(lateral?D:W)/2-n.dimensions.width/2-.35,original=n.position[axisU];
   for(let k=0;k<120;k++){
    const b=footprint(n),overlap=placed.some(other=>{const o=footprint(other);return b.x0<o.x1+.12&&b.x1>o.x0-.12&&b.z0<o.z1+.12&&b.z1>o.z0-.12;});if(!overlap)break;
    const step=Math.ceil((k+1)/2)*.15*(k%2===0?1:-1);n.position[axisU]=clamp(original+step,-limit,limit);
    if(k===119)warnings.push(n.name+': no collision-free wall slot; adjust the composition or dimensions');
   }
   if(n.position[axisU]!==original)adjustments.push({id:n.id,reason:'Minimum along-wall furniture clearance',before:original,after:n.position[axisU]});placed.push(n);
  }
 }
 const rooms=[main,annex],sourceStairs=instances.filter(n=>n.type==='staircase');
 if(!sourceStairs.length&&input.policy.upper_gallery){const stair={id:'auth:vertical-connector',instance_id:'auth:vertical-connector',type:'staircase',kind:'staircase',position:{x:annex.cx+annex.w/2-1.6,y:0,z:annex.cz+annex.d/2-2},rotation:{x:0,y:0,z:0},dimensions:{width:1.6,height:1.6,depth:3.2},steps:10,density:0,supports:{},origin:'procedural-architecture',name:'Authored stair — no reviewed stair fragment'};instances.push(stair);}
 for(const n of instances.filter(n=>n.type==='staircase')){const room=n.origin==='procedural-architecture'?annex:main;n.room_id=room.id;room.height=Math.max(room.height,n.dimensions.height+2.3);}
 const add=(id,x,y,z,w,h,d,material='wall',role='barrier',origin='procedural-architecture',extra={})=>{const b={id,x,y,z,w,h,d,material,role,origin,...extra};boxes.push(b);return b;};
 const deco=(id,x,y,z,w,h,d,material='plaster',solid=true)=>decorations.push({id,x,y,z,w,h,d,material,role:'barrier',origin:'procedural-architecture',solid});
 const portal={axis,coordinate:axis==='z'?-D/2:W/2,center:axis==='z'?0:spawn.z,width:2.2,height:2.25,origin:'procedural-architecture'};
 function wall(room,side){
  const horizontal=['north','south'].includes(side),length=horizontal?room.w:room.d,at=horizontal?room.cz+(side==='north'?-room.d/2:room.d/2):room.cx+(side==='west'?-room.w/2:room.w/2),u0=(horizontal?room.cx:room.cz)-length/2,u1=u0+length;
  if(room.id==='annex'&&side===(axis==='z'?'south':'west'))return;
  const opening=room.id==='main'&&side===(axis==='z'?'north':'east')?portal:null;
  const segment=(id,a,b,y,h)=>{if(b-a<.01||h<.01)return;add(room.id+':'+side+':'+id,horizontal?(a+b)/2:at,y,horizontal?at:(a+b)/2,horizontal?b-a:.3,h,horizontal?.3:b-a);};
  if(opening){const l=opening.center-opening.width/2,r=opening.center+opening.width/2;segment('left',u0,l,room.height/2,room.height);segment('right',r,u1,room.height/2,room.height);segment('header',l,r,(opening.height+room.height)/2,room.height-opening.height);
   for(const u of [l-.04,r+.04])deco(room.id+':jamb:'+u,horizontal?u:at-.17,opening.height/2,horizontal?at+.17:u,horizontal?.12:.2,opening.height,horizontal?.2:.12);
   deco(room.id+':crown',horizontal?opening.center:at-.17,opening.height+.06,horizontal?at+.17:opening.center,horizontal?opening.width+.3:.22,.13,horizontal?.22:opening.width+.3);
  }else segment('full',u0,u1,room.height/2,room.height);
  // 线脚分段避开门洞，不再用整条护墙板堵住通路。
  const runs=opening?[[u0,opening.center-opening.width/2],[opening.center+opening.width/2,u1]]:[[u0,u1]];
  for(const [a,b]of runs)for(const [y,h,t]of [[.12,.24,.08],[.7,.055,.07],[room.height-.11,.14,.12]])deco(room.id+':trim:'+side+':'+a+':'+y,horizontal?(a+b)/2:at+(side==='west'?.18:-.18),y,horizontal?at+(side==='north'?.18:-.18):(a+b)/2,horizontal?b-a:t,h,horizontal?t:b-a);
 }
 for(const room of rooms){add(room.id+':floor',room.cx,-.14,room.cz,room.w,.28,room.d,'floor','support');add(room.id+':ceiling',room.cx,room.height+.1,room.cz,room.w,.2,room.d,'ceiling');for(const side of ['north','south','west','east'])wall(room,side);zones.push({id:room.id,title:room.id==='main'?(sourceStairs.length?'Stair hall':'Source salon'):'Connected chamber',bounds:[room.cx-room.w/2,room.cz-room.d/2,room.cx+room.w/2,room.cz+room.d/2],level:0});
  deco(room.id+':rug-border',room.cx,.008,room.cz,room.w*.66,.012,room.d*.56,'wood',false);deco(room.id+':rug',room.cx,.018,room.cz,room.w*.64,.01,room.d*.54,'rug',false);
  lights.push({kind:'spot',position:[room.cx+room.w*.2,room.height-.35,room.cz+room.d*.18],target:[room.cx,0,room.cz],intensity:46,color:room.id==='main'?'#d4dfec':'#e7c8a2',angle:1.1});
  for(const x of [-.26,.26])for(const z of [-.26,.26])deco(room.id+':bulb:'+x+':'+z,room.cx+x,room.height-.48,room.cz+z,.12,.14,.12,'bulb');deco(room.id+':light-plate',room.cx,room.height-.37,room.cz,.75,.07,.75,'brass');
  // 同一套采光与家具规则服务不同大小、不同方向的房间。
  const windowSide=room.id==='main'&&axis==='x'?-1:1,wx=room.cx+windowSide*(room.w/2-.25),wz=room.cz-room.d*.05;deco(room.id+':window',wx,1.85,wz,.12,1.7,1.4,'glass');for(const z of [wz-.72,wz+.72,wz])deco(room.id+':window-frame:'+z,wx-windowSide*.07,1.85,z,.15,1.85,.065);deco(room.id+':window-sill',wx-windowSide*.15,.92,wz,.35,.1,1.6);
  const bx=room.cx-room.w/2+.85,bz=room.cz+room.d*.25;deco(room.id+':bench-seat',bx,.42,bz,.85,.13,1.8,'wood');for(const z of [bz-.65,bz+.65])deco(room.id+':bench-leg:'+z,bx,.2,z,.7,.4,.08,'wood');deco(room.id+':bench-back',bx-.32,.78,bz,.12,.65,1.8,'wood');
  const avoidPortal=room.id==='main'&&axis==='z';artworks.push({x:avoidPortal?room.cx-room.w/2+.22:room.cx,y:Math.max(1.9,room.height-1.15),z:avoidPortal?room.cz+room.d*.15:room.cz-room.d/2+.22,width:1.7,rotation:avoidPortal?Math.PI/2:0,room:room.id});
 }
 function place(b,n){const yaw=n.rotation.y*Math.PI/180,c=Math.cos(yaw),s=Math.sin(yaw);return {x:n.position.x+c*b.x+s*b.z,y:n.position.y+b.y,z:n.position.z-s*b.x+c*b.z,w:Math.abs(c)*b.w+Math.abs(s)*b.d,h:b.h,d:Math.abs(s)*b.w+Math.abs(c)*b.d};}
 for(const n of instances.filter(n=>n.type==='staircase')){
  const room=rooms.find(r=>r.id===n.room_id),source=n.origin==='confirmed-film-fragment';for(const b of boxesFor(n).filter(b=>/^stair_\d+$/.test(b.id))){const p=place(b,n);add(n.id+':'+b.id,p.x,p.y,p.z,p.w,p.h,p.d,source?'source:'+n.id:'wood','support',n.origin,{instance_id:n.id,source_id:n.source_id||null});
   for(const side of [-1,1])for(const [part,y,h,w,d]of [['post',b.h+.3,.6,.055,.055],['rail',b.h+.64,.07,.07,b.d+.03]]){const r=place({x:side*(n.dimensions.width/2+.11),y,z:b.z,w,h,d},n);add(n.id+':'+b.id+':'+part+side,r.x,r.y,r.z,r.w,r.h,r.d,part==='rail'?'brass':'wood');}
  }
  const exit=place({x:0,y:n.dimensions.height,z:-5*n.dimensions.depth/6,w:0,h:0,d:0},n),yaw=((n.rotation.y%360)+360)%360,alongX=yaw===90||yaw===270,negative=yaw===0||yaw===90;
  const edge=alongX?room.cx+(negative?-room.w/2+.16:room.w/2-.16):room.cz+(negative?-room.d/2+.16:room.d/2-.16),coordinate=alongX?exit.x:exit.z,depth=Math.abs(edge-coordinate),height=exit.y;
  if(depth<1){warnings.push('Insufficient landing depth for '+n.id);continue;}
  const plate={x:alongX?(edge+coordinate)/2:room.cx,z:alongX?room.cz:(edge+coordinate)/2,w:alongX?depth:room.w-.32,d:alongX?room.d-.32:depth};add(n.id+':landing',plate.x,height-.14,plate.z,plate.w,.28,plate.d,'wood','support');
  const lo=(alongX?room.cz-room.d/2:room.cx-room.w/2)+.18,hi=(alongX?room.cz+room.d/2:room.cx+room.w/2)-.18,u=alongX?exit.z:exit.x,gap=n.dimensions.width/2+.14;
  for(const [a,b]of [[lo,u-gap],[u+gap,hi]])if(b>a){const centerU=(a+b)/2;add(n.id+':landing-rail:'+a,alongX?coordinate:centerU,height+.65,alongX?centerU:coordinate,alongX?.07:b-a,.07,alongX?b-a:.07,'brass');for(let t=a+.12;t<b;t+=.5)add(n.id+':landing-post:'+t,alongX?coordinate:t,height+.31,alongX?t:coordinate, .055,.62,.055,'wood');}
  zones.push({id:'gallery:'+n.id,title:'Upper gallery',bounds:[plate.x-plate.w/2,plate.z-plate.d/2,plate.x+plate.w/2,plate.z+plate.d/2],level:height});
  const first=place({x:0,y:0,z:n.dimensions.depth/6+.5,w:0,h:0,d:0},n);routes.push({kind:'stair',instance_id:n.id,entry:{x:first.x,y:0,z:first.z},exit:{x:exit.x,y:height,z:exit.z},landing:{x:plate.x,y:height,z:plate.z},origin:source?'Confirmed fragment + authored stair rule':'Procedural support, no source fragment'});
 }
 const portalPoint=axis==='z'?{x:0,y:0,z:-D/2}:{x:W/2,y:0,z:spawn.z};routes.unshift({kind:'doorway',from:'main',to:'annex',point:portalPoint,width:portal.width,height:portal.height,origin:'procedural-architecture'});
 // 现有连接只保留本片端点；跨片端点从本预览排除，不虚构可通行性。
 const ids=new Set(input.instances.map(i=>i.instance_id));const retainedConnections=input.connections.filter(e=>ids.has(e.from)&&ids.has(e.to));const excludedConnections=input.connections.length-retainedConnections.length;
 if(excludedConnections)warnings.push(excludedConnections+' cross-film/unselected connections excluded');
 for(const n of instances)if(n.origin==='confirmed-film-fragment'&&n.type!=='staircase'&&n.type!=='floor'&&n.position.y!==0&&!(input.placement_plan&&(n.original_translate?.transform_locked||n.original_translate?.manual_transform)))n.position.y=0;
 const manifest={schema:'cinematic-generated-world/1',film:input.film,project_id:input.project_id,project_revision:input.revision,input_sha256:input.input_sha256,normalization:{scale,center,units:'1 u ≈ 1.5 m',origin:'Authored human-scale normalization'},instances,rooms,routes,adjustments,retained_connections:retainedConnections,saved_supports_reference:input.saved_supports,warnings,architecture_origin:'Deterministic enclosure, floors, openings, landings and decor; not recovered geometry',mapping:'Saved Translate horizontal positions are centered and uniformly scaled; Compose is the fallback. Aisle and overlap adjustments are explicit. Source IDs are unchanged. Shared prior supports are referenced, then replaced by this film-only enclosure.'};
 return {boxes,decorations,instances,rooms,zones,routes,artworks,lights,spawn,manifest,source:original};
}
