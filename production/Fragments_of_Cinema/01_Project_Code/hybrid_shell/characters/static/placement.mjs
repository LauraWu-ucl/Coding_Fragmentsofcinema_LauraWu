// 复用验收过的确定性放置与原移动器，新增回调验证连接世界的通路。
import {makeGroup,move,gravity,blocked,surfaces} from '/shared/navigation.mjs';
import {validateNavigation} from '/world/shared-scene.mjs';
export function placeCharacter(a,view,characterId,size,scale,accept=()=>true,old=null){const doc={character_id:characterId},world={groups:view.groups};
function direct(w,from,to){let p={...from};const n=Math.ceil(Math.hypot(to.x-from.x,to.z-from.z)/.035);for(let j=0;j<n;j++){p=move(w,p,(to.x-from.x)/n,(to.z-from.z)/n);p=gravity(w,p,1/60);}return Math.hypot(p.x-to.x,p.z-to.z)<.1&&Math.abs(p.y-to.y)<.1;}
function npcGroup(p,size){return makeGroup('encounter-npc:'+doc.character_id,{position:{x:p.x,y:p.y,z:p.z},rotation:{y:p.rotation}},[{x:0,y:size.h/2,z:0,w:size.w,h:size.h,d:size.d,role:'barrier'}]);}
function choosePlacement(a,data,start,size,scale){
 // 在已验证地面上找直接可达、避开门口/必经路线的点，再用原导航验证器复核。
 const room=a.rooms[0],candidates=[];for(let x=room.cx-room.w/2+.65;x<room.cx+room.w/2-.65;x+=.38)for(let z=room.cz-room.d/2+.65;z<room.cz+room.d/2-.65;z+=.38){const dist=Math.hypot(x-start.x,z-start.z);if(dist<1.9||dist>4.5)continue;const y=surfaces(world,x,z).find(v=>Math.abs(v-start.y)<.1);if(y===undefined)continue;
  if([[0,0],[.26,0],[-.26,0],[0,.26],[0,-.26]].some(([dx,dz])=>blocked(world,x+dx,y,z+dz)))continue;
  const dx=(x-start.x)/dist,dz=(z-start.z)/dist,approach={x:x-dx*.85,y,z:z-dz*.85,grounded:true,vy:0};if(!direct(world,start,approach))continue;
  const routePoints=data.results.flatMap(r=>r.trace||[]);if(routePoints.some(p=>Math.abs(p.y-y)<.3&&Math.hypot(p.x-x,p.z-z)<.65))continue;
  candidates.push({x,y,z,rotation:Math.atan2(start.x-x,start.z-z)*180/Math.PI,scale,approach,validation:'existing-navigation-controller',distance:dist});
 }
 candidates.sort((a,b)=>Math.abs(a.distance-2.3)-Math.abs(b.distance-2.3)||a.x-b.x||a.z-b.z);
 for(const p of candidates.slice(0,18)){const group=npcGroup(p,size),test={...view,groups:[...view.groups,group]},valid=validateNavigation(a,test);if(valid.valid&&direct({groups:test.groups},start,p.approach)&&accept(p))return p;}
 throw Error('No accessible NPC placement preserves the saved circulation. Choose another space; architecture was not changed.');
}

const nav=validateNavigation(a,view);if(!nav.spawn||!nav.valid)throw Error('This saved canvas needs navigation corrections before inviting a character.');if(old&&surfaces(world,old.x,old.z).some(y=>Math.abs(y-old.y)<.1)&&!blocked(world,old.x,old.y,old.z)&&old.approach&&direct(world,nav.spawn,old.approach)){const g=npcGroup(old,size);if(validateNavigation(a,{...view,groups:[...view.groups,g]}).valid&&accept(old))return old;}return choosePlacement(a,nav,nav.spawn,size,scale);}
