// 仅内存中的比较状态；不写入项目、不调用生产检索或保存接口。
const $=id=>document.getElementById(id);
const concepts={minimal:{n:'01',name:'Cinematic Minimal',description:'An archive first. Warm black, quiet editorial typography and a larger field of film imagery. Controls recede so that cinematic space can lead the conversation.',colors:['#101010','#151515','#f1eee8','#aaa49b','#c5a47e']},spatial:{n:'02',name:'Experimental Spatial',description:'An architectural research instrument. Cool charcoal, calibrated grids and coordinate annotations give the project a distinctive spatial language without turning the interface into a diagram.',colors:['#171a1c','#1b2124','#e9efea','#9eafb1','#aecbc7']},studio:{n:'03',name:'Cinematic Studio',description:'A working environment for sustained creative practice. Compact panels, a clear editing canvas and restrained mineral accents connect discovery, composition and spatial authorship.',colors:['#151817','#1d2220','#edece5','#a4afa7','#ccd5ab']}};
const stages=['Discover','Extract','Compose','Translate','Explore'];
let scenes=[],selection=[],page=0,query='',place='',selectedFragment=0,showGrid=true,showConnections=true,zoom=1,undo=[];
let transforms=[{x:70,y:65,w:215,h:180,r:-5},{x:235,y:130,w:235,h:165,r:0},{x:340,y:36,w:170,h:140,r:8}];
function el(tag,text,cls){const x=document.createElement(tag);if(text!==undefined)x.textContent=text;if(cls)x.className=cls;return x;}
function button(label,fn,cls){const b=el('button',label,cls);b.onclick=fn;return b;}
function small(text){return el('span',text,'small');}
function picture(scene){const image=document.createElement('img');image.src='/media/'+encodeURIComponent(scene.id);image.alt=scene.title;image.loading='lazy';return image;}
function notify(text){$('notice').textContent=text;$('notice').style.display='block';clearTimeout(notify.timer);notify.timer=setTimeout(()=>$('notice').style.display='none',3500);}
function goto(screen){$('screen').value=screen;render();}
function setSelection(scene){
 if(selection.some(s=>s.id===scene.id))selection=selection.filter(s=>s.id!==scene.id);else selection.push(scene);
 render();
}
function filtered(){return scenes.filter(s=>(!place||s.places.includes(place))&&(!query||(s.title+' '+s.places.join(' ')+' '+s.id).toLowerCase().includes(query.toLowerCase())));}
function showDetail(scene){
 const content=$('detail-content');content.replaceChildren(picture(scene),small('ORIGINAL CINEMATIC FRAME'),el('h2',scene.title));
 content.append(el('p','Source ID · '+scene.id),el('p','Provider place label · '+scene.places.join(', ')),el('p','Rights · '+scene.rights));
 const link=el('a','View original source ↗');link.href=scene.source;link.target='_blank';link.rel='noopener noreferrer';content.append(link,el('p','Original image and metadata from the existing local archive. Place labels are provider metadata, not a new detection result.'));
 $('detail').showModal();
}
function render(){
 const concept=$('concept').value,screen=$('screen').value,info=concepts[concept];
 $('preview').dataset.concept=concept;$('concept-number').textContent='DIRECTION '+info.n;$('concept-title').textContent=info.name;$('concept-description').textContent=info.description;
 $('stages').replaceChildren();stages.forEach((name,i)=>{
  const b=button('',()=>{if(name==='Discover'||name==='Compose')goto(name.toLowerCase());else{goto('navigation');notify(name+': workflow specification only in this design preview.');}});b.append(el('span',String(i+1).padStart(2,'0')),el('strong',name));
  if(i===1||i>2)b.append(el('span',i===1?'PARTIAL':'PLANNED','stage-status'));
  if(name.toLowerCase()===screen)b.classList.add('active');$('stages').append(b);
 });
 $('workspace').replaceChildren(screen==='discover'?discover():screen==='compose'?compose():navigation());
}
function sideHeading(title,value){const h=el('h3',title);if(value!==undefined)h.append(el('span',value));return h;}
function discover(){
 const wrapper=el('section',undefined,'workspace');const left=el('aside',undefined,'side left');left.append(sideHeading('Archive filters'),small('PLACES / PROVIDER LABELS'));
 const counts=new Map();scenes.forEach(s=>s.places.forEach(p=>counts.set(p,(counts.get(p)||0)+1)));
 const all=button('',()=>{place='';page=0;render();},'filter'+(!place?' active':''));all.append(el('span','All spaces'),el('span',scenes.length));left.append(all);
 for(const [p,n] of counts){const b=button('',()=>{place=p;page=0;render();},'filter'+(place===p?' active':''));b.append(el('span',p[0].toUpperCase()+p.slice(1)),el('span',n));left.append(b);}
 left.append(el('hr',undefined,'ruleline'),small('EVIDENCE, NOT ASSUMPTION'),el('p','Object and face annotations are not yet available. These filters use existing place metadata.','muted'));
 const center=el('section',undefined,'center');const heading=el('div',undefined,'page-heading');const title=el('div');title.append(el('span','01 / DISCOVER','eyebrow'),el('h1','Cinema as spatial evidence.'),el('p','Find a place. Follow a fragment. Begin a spatial study.'));heading.append(title,el('span','ARCHIVE / '+String(scenes.length).padStart(3,'0'),'index'));center.append(heading);
 const searchrow=el('form',undefined,'search-row');const input=document.createElement('input');input.className='search';input.type='search';input.placeholder='Search films, places or source IDs…';input.setAttribute('aria-label','Search archive');input.value=query;const submit=button('Search ↗',null,'primary');submit.type='submit';searchrow.append(input,submit);searchrow.onsubmit=e=>{e.preventDefault();query=input.value.trim();page=0;render();};center.append(searchrow);
 // 最小方向仍提供真实地点筛选，避免隐藏侧栏后失去基本操作。
 {
  const select=document.createElement('select');select.className='quick-place';select.setAttribute('aria-label','Filter places');select.add(new Option('All spatial categories',''));for(const p of counts.keys())select.add(new Option(p,p));select.value=place;select.onchange=()=>{place=select.value;page=0;render();};select.style.marginBottom='16px';center.append(select);
 }
 const results=filtered(),count=el('div',undefined,'search-count');count.append(el('span',results.length+' SCENES'+(place?' / '+place.toUpperCase():'')),el('span','METADATA SEARCH · NO NEW INFERENCE'));center.append(count);
 const gallery=el('div',undefined,'gallery');
 for(const [i,scene] of results.slice(page*9,page*9+9).entries()){
  const card=el('article',undefined,'scene'+(selection.some(s=>s.id===scene.id)?' selected':''));card.append(el('span','FRAME '+String(page*9+i+1).padStart(3,'0')+' / '+scene.id.slice(-8),'coordinate'));
  const wrap=el('div',undefined,'image-wrap');wrap.append(picture(scene));const add=button(selection.some(s=>s.id===scene.id)?'✓':'+',()=>setSelection(scene));add.setAttribute('aria-label',(selection.some(s=>s.id===scene.id)?'Remove ':'Select ')+scene.title);const inspect=button('Inspect ↗',()=>showDetail(scene),'inspect');inspect.setAttribute('aria-label','Inspect '+scene.title);wrap.append(add,inspect);
  const meta=el('div',undefined,'meta');meta.append(el('span',scene.places.join(' / ')),el('span',String(page*9+i+1).padStart(3,'0')));const name=el('h3',scene.title);name.title=scene.title;card.append(wrap,name,meta);gallery.append(card);
 }
 if(!results.length)gallery.append(el('p','No scenes match these filters.','empty'));center.append(gallery);
 const pagination=el('div',undefined,'pagination');const prev=button('← Previous',()=>{page--;render();});prev.disabled=page===0;const next=button('Next →',()=>{page++;render();});next.disabled=(page+1)*9>=results.length;pagination.append(prev,el('span','PAGE '+(page+1)+' / '+Math.max(1,Math.ceil(results.length/9))),next);center.append(pagination);
 const right=el('aside',undefined,'side right');right.append(sideHeading('Selected scenes',selection.length),small('YOUR TEMPORARY STUDY'));
 selection.slice(0,6).forEach(s=>{const row=el('div',undefined,'tray-item');const caption=el('div');caption.append(el('strong',s.title),el('small',s.places.join(' / ')));const remove=button('×',()=>setSelection(s));remove.setAttribute('aria-label','Remove '+s.title+' from selection');row.append(picture(s),caption,remove);right.append(row);});
 if(!selection.length)right.append(el('p','Select a frame with + to begin.','muted'));
 right.append(el('hr',undefined,'ruleline'),button('Compose selection →',()=>goto('compose'),'primary full'),el('p','Selection is shared across all three visual directions. This preview never saves to your real project.','muted'));
 wrapper.append(left,center,right);return wrapper;
}
function saveUndo(){undo.push(structuredClone(transforms));if(undo.length>30)undo.shift();}
function compose(){
 const wrapper=el('section',undefined,'workspace');const left=el('aside',undefined,'side left');left.append(sideHeading('Composition',selection.length),small('SCENES / BACK TO FRONT'));
 selection.forEach((s,i)=>{const row=button('',()=>{selectedFragment=i;render();},'layer'+(i===selectedFragment?' active':''));row.append(picture(s),el('span',s.title),el('small',String(i+1).padStart(2,'0')));left.append(row);});
 left.append(el('hr',undefined,'ruleline'),small('FULL-FRAME STUDY'),el('p','No masks are invented. These elements retain their original rectangular frames.','muted'),button('← Discover scenes',()=>goto('discover'),'full'));
 const center=el('section',undefined,'center'),heading=el('div',undefined,'page-heading'),title=el('div');title.append(el('span','03 / COMPOSE','eyebrow'),el('h1','A space between films.'),el('p','Visual arrangement ≠ architectural connectivity.'));heading.append(title,el('span','STUDY / 001','index'));center.append(heading);
 const tools=el('div',undefined,'toolstrip');const back=button('↶ Undo',()=>{if(undo.length){transforms=undo.pop();render();}});back.disabled=!undo.length;const grid=button('Grid',()=>{showGrid=!showGrid;render();},showGrid?'active':'');const edges=button('Connections',()=>{showConnections=!showConnections;render();},showConnections?'active':'');tools.append(back,grid,edges,el('span',undefined,'spacer'),button('−',()=>{zoom=Math.max(.4,zoom-.1);render();}),el('span',Math.round(zoom*100)+'%','small'),button('+',()=>{zoom=Math.min(1.4,zoom+.1);render();}));center.append(tools);
 const surround=el('div',undefined,'canvas-wrap'+(showGrid?' grid':'')),canvas=el('div',undefined,'canvas');surround.append(el('span','2D CANVAS / PREVIEW ONLY','canvas-caption'),canvas);
 // 将同一逻辑画布适配不同窗口，模型坐标保持一致。
 const fit=()=>{canvas.style.transform='scale('+Math.min((surround.clientWidth-40)/600,.94)*zoom+')';};requestAnimationFrame(fit);new ResizeObserver(fit).observe(surround);
 while(transforms.length<selection.length)transforms.push({x:50+(transforms.length%4)*105,y:50+(transforms.length%3)*65,w:180,h:135,r:0});
 if(selectedFragment>=selection.length)selectedFragment=0;
 const syncLines=()=>{canvas.querySelector('svg')?.remove();if(showConnections&&selection.length>1){const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');for(let i=1;i<Math.min(selection.length,5);i++){const a=transforms[i-1],b=transforms[i],line=document.createElementNS(svg.namespaceURI,'line');for(const [k,v] of Object.entries({x1:a.x+a.w/2,y1:a.y+a.h/2,x2:b.x+b.w/2,y2:b.y+b.h/2}))line.setAttribute(k,v);svg.append(line);}canvas.append(svg);}};
 selection.forEach((s,i)=>{
  const t=transforms[i],fragment=el('div',undefined,'fragment'+(i===selectedFragment?' selected':''));fragment.tabIndex=0;fragment.setAttribute('aria-label','Move '+s.title);fragment.setAttribute('role','button');fragment.append(picture(s));
  const position=()=>{Object.assign(fragment.style,{left:t.x+'px',top:t.y+'px',width:t.w+'px',height:t.h+'px',transform:'rotate('+t.r+'deg)',zIndex:i+1});};position();
  fragment.onpointerdown=e=>{e.preventDefault();selectedFragment=i;saveUndo();const start={x:e.clientX,y:e.clientY,tx:t.x,ty:t.y},scale=canvas.getBoundingClientRect().width/600;fragment.setPointerCapture(e.pointerId);canvas.querySelectorAll('.fragment').forEach(n=>n.classList.remove('selected'));fragment.classList.add('selected');fragment.onpointermove=v=>{t.x=Math.max(-100,Math.min(560,start.tx+(v.clientX-start.x)/scale));t.y=Math.max(-80,Math.min(330,start.ty+(v.clientY-start.y)/scale));position();syncLines();};fragment.onpointerup=()=>{fragment.onpointermove=null;render();};};
  fragment.onkeydown=e=>{if(['ArrowLeft','ArrowRight','ArrowUp','ArrowDown'].includes(e.key)){e.preventDefault();saveUndo();t.x+=e.key==='ArrowLeft'?-5:e.key==='ArrowRight'?5:0;t.y+=e.key==='ArrowUp'?-5:e.key==='ArrowDown'?5:0;render();}};canvas.append(fragment);
 });syncLines();if(!selection.length)canvas.append(el('p','Select scenes in Discover to begin.','empty'));center.append(surround);
 const bottom=el('div',undefined,'canvas-bottom');bottom.append(el('span','600 × 360 · '+selection.length+' FULL FRAMES'),el('span','DRAG TO MOVE · ARROW KEYS TO NUDGE'));center.append(bottom,el('p','Dashed connections are an authored visual example for this preview, not validated walkable links.','small'));
 const right=el('aside',undefined,'side right inspector');right.append(sideHeading('Fragment inspector'),small('SOURCE / READ ONLY'));
 if(selection.length){const s=selection[selectedFragment],t=transforms[selectedFragment];right.append(picture(s),el('p',s.title),el('small',s.id),el('div','SEGMENTATION PENDING','status-tag'));
  const fields=el('div',undefined,'field-grid');for(const [label,key] of [['X position','x'],['Y position','y'],['Rotation °','r'],['Width px','w']]){const l=el('label',label),input=document.createElement('input');input.type='number';input.value=Math.round(t[key]);input.setAttribute('aria-label',label);input.onchange=()=>{const n=Number(input.value);if(Number.isFinite(n)&&n>= (key==='w'?20:-1000)&&n<=1500){saveUndo();t[key]=n;render();}else notify('Use a value between '+(key==='w'?20:-1000)+' and 1500.');};l.append(input);fields.append(l);}right.append(fields,el('hr',undefined,'ruleline'),button('Inspect original ↗',()=>showDetail(s),'full'),el('p','Film identity and pixels are real. Layout edits are temporary, authored presentation choices.','muted'));
 }wrapper.append(left,center,right);return wrapper;
}
function navigation(){
 const c=el('section',undefined,'nav-preview');c.append(el('span','ONE PROJECT / FIVE CONNECTED STAGES','eyebrow'),el('h1','From cinematic evidence\nto inhabited space.'),el('p','Discover the scene. Isolate a fragment. Author relationships. Translate them into space. Return to the image, and begin again.'));
 const graphic=el('div',undefined,'graphic');for(let i=0;i<3;i++)graphic.append(el('div',undefined,'abstract-cube'));c.append(graphic);
 const journey=el('div',undefined,'journey');const descriptions=['Search 400 existing frames, inspect provenance and gather a selection.','Keep a full frame or define a source-preserving architectural cutout.','Arrange film fragments and author explicit spatial connections.','Map relationships to authored floors, walls, openings and dimensions.','Walk through a validated world and return to your composition.'];
 stages.forEach((name,i)=>{const card=el('article');card.append(el('span',String(i+1).padStart(2,'0')+' / '+['EVIDENCE','FRAGMENT','RELATIONSHIP','RULE','EXPERIENCE'][i],'number'),el('h2',name),el('p',descriptions[i]),el('span',i===0||i===2?'INTERACTIVE PREVIEW':i===1?'FULL-FRAME BYPASS':'PLANNED','status-tag'));const b=button(i===0?'Discover scenes →':i===2?'Compose selection →':i===1?'Extraction planned':'Not connected',()=>goto(name.toLowerCase()),i===2?'primary':'');b.disabled=i!==0&&i!==2;card.append(b);journey.append(card);});c.append(journey);
 const foot=el('div',undefined,'navigation-bottom');foot.append(el('span','PROJECT STATE\nStable source IDs · source imagery · authored visual transforms'),el('span','DESIGN PRINCIPLE\nComposition and connectivity remain separate.'));c.append(foot);return c;
}
function designSystem(){
 const concept=concepts[$('concept').value],content=$('token-content');content.replaceChildren();const swatches=el('div',undefined,'swatches');concept.colors.forEach((color,i)=>{const s=el('div',['BACKGROUND','SURFACE','TEXT','SECONDARY','ACCENT'][i]+' / '+color,'swatch');s.style.background=color;s.style.color=i===2||i===4?'#101510':'#f1eee8';swatches.append(s);});content.append(swatches);
 const grid=el('div',undefined,'token-grid');for(const [title,text] of [['Typography','Editorial headings: Georgia, 30–62 px. Spatial direction: precise sans-serif headings. Interface: system sans-serif, 11–13 px. Metadata: system monospace, 9–11 px in the proposed production system.'],['Spacing & grid','4 px base unit. 8 / 12 / 16 / 24 / 32 / 48 px spacing. Studio: three working columns. Minimal: image field plus quiet selection tray. Spatial: 32 px architectural underlay.'],['Controls & status','Charcoal controls, 1 px borders, 2 px corners. Accent fill for primary actions. Explicit focus rings, readable selected states and text labels alongside every status. Planned functionality stays disabled.'],['Images & canvas','Original aspect ratios and full-image previews. Selected sources use a fine accent border. A warm neutral composition canvas sits within a dark working field. Film credits remain close to imagery.'],['Responsive behavior','Three columns at wide desktop widths, two at laptop widths, one on small screens. Secondary panels collapse. Workflow navigation scrolls horizontally. A mobile detail drawer would be required in production.'],['Motion & accessibility','160 ms control transitions only. No decorative camera or parallax motion. Respect reduced-motion preferences. Dense metadata in this study is intentionally small; enlarge to at least 11 px in production and verify contrast and zoom.']]){const section=el('section');section.append(el('h3',title),el('p',text));grid.append(section);}content.append(grid);$('tokens').showModal();
}
$('concept').onchange=render;$('screen').onchange=render;$('system').onclick=designSystem;
document.querySelectorAll('.dialog-close').forEach(b=>b.onclick=()=>b.closest('dialog').close());document.querySelector('.brand').onclick=e=>{e.preventDefault();goto('navigation');};
async function boot(){
 try{scenes=await(await fetch('/scenes.json')).json();
  // 初始示例只用真实片名匹配，不创造片源或替换未知身份。
  const titles=['THE SHINING','ARABIAN NIGHTS','CINEMA PARADISO'];selection=titles.map(t=>scenes.find(s=>s.title===t)).filter(Boolean);
  // 相同场景始终占据第一页，保证三个方向的内容比较一致。
  scenes=[...selection,...scenes.filter(s=>!selection.some(v=>v.id===s.id))];render();
 }catch(error){$('workspace').append(el('p','Archive preview could not load: '+error.message,'empty'));}
}
boot();
