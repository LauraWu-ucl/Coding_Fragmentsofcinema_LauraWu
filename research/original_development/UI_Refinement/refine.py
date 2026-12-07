# 仅调整 DOM、样式和标签；所有控件 ID、事件处理及数据接口保持不变。
from pathlib import Path
import shutil,datetime,json,hashlib
R=Path('/Users/wudi/Desktop/skills/Fragments_of_Cinema');H=R/'01_Project_Code/hybrid_shell/static';S=R/'09_Editable_Montage_Studio/integration/static'
B=R/'08_Documentation/Backups'/('B3_ACCEPTED_BEFORE_UI_'+datetime.datetime.now().strftime('%Y%m%d_%H%M%S'));B.mkdir();shutil.copytree(H,B/'hybrid_static');shutil.copytree(S,B/'studio_static')
protected=list((R/'05_Exports').rglob('*.json'))+list((R/'01_Project_Code/multi_space').glob('*.*'))+list((R/'01_Project_Code/hybrid_shell').glob('*.py'))+list((R/'10_Experiments').rglob('*'))
(B/'protected.json').write_text(json.dumps({str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in protected if p.is_file() and '__pycache__' not in p.parts}))
# 全局：一个项目菜单、一个主画布选择器、一个阶段页脚。
p=H/'index.html';s=p.read_text();a=s.index('<body data-app="hybrid">');b=s.index('<nav class="stages"',a)
s=s[:a]+'''<body data-app="hybrid"><header><a class="brand" href="#discover">FRAGMENTS OF CINEMA</a><p id="status" role="status" aria-live="polite">Loading…</p><details class="project-menu"><summary>Project</summary><div class="menu-sheet"><label>Saved projects<select id="projects" aria-label="Saved project"></select></label><button id="new-project">New project</button><div class="project-utilities"><button id="import">Import JSON</button><a id="export" class="button" href="#">Export project</a></div><details><summary>Project details</summary><p id="revision"></p><dl id="summary"></dl><p id="saved"></p><p id="last-update"></p><p id="detail-status"></p><button id="reload">Reload saved project</button><div id="canvas-context-detail"></div></details></div></details></header>
<section class="project-bar project-title"><textarea id="title" rows="1" aria-label="Project title" maxlength="200"></textarea><div class="history-tools"><button id="undo" disabled>Undo</button><button id="redo" disabled>Redo</button></div></section>
<section class="canvas-controls" id="canvas-controls"><label id="world-label" for="film-world">Spatial canvas</label><select id="film-world" aria-label="Film world"></select><details class="canvas-menu"><summary>Manage canvases</summary><div class="menu-sheet"><button id="enable-worlds">Organise by film</button><button id="world-earlier">Move earlier</button><button id="world-later">Move later</button><select id="add-film" aria-label="Film to add"></select><input id="canvas-name" aria-label="New canvas name" maxlength="200" hidden><button id="add-world">Add canvas</button><button id="remove-world">Remove canvas…</button><p id="world-note" class="muted"></p></div></details></section>
''' + s[b:]
a=s.index('<main>');b=s.index('<!-- 页面内确认',a);s=s[:a]+'<main><section id="stage-content"></section></main>\n'+s[b:]
s=s.replace('<p id="stage-guidance"></p><button id="stage-continue">','<span class="footer-phrase">FILM EVIDENCE · HUMAN COMPOSITION · AUTHORED SPACE</span><details><summary>Stage guidance</summary><p id="stage-guidance"></p></details><button id="stage-continue">')
a=s.index('<footer class="independent-footer">');b=s.index('<input id="file"',a);s=s[:a]+s[b:];p.write_text(s)
p=H/'app.js';s=p.read_text();s=s.replace("function status(message,error=false){$('status').textContent=message;$('status').classList.toggle('error',error);}","""// 状态只显示简洁结果；错误和需处理的提示完整保留，原始消息可在项目详情查看。
function status(message,error=false){$('detail-status').textContent=message;const warning=error||/could not|unavailable|cancelled|failed|conflict|permission|needs attention/i.test(message);$('status').textContent=warning?message:/saving/i.test(message)?'Saving…':/loading|opening/i.test(message)?'Loading…':'Saved';$('status').classList.toggle('error',warning);}
""")
s=s.replace("const stage=currentStage();\n  for(const a", "const stage=currentStage();document.body.dataset.stage=stage;\n  for(const a")
s=s.replace("$('title').value=state.title;$('revision')", "$('title').value=state.title;$('title').title=state.title;requestAnimationFrame(()=>{$('title').style.height='auto';$('title').style.height=$('title').scrollHeight+'px';});$('revision')")
s=s.replace("(i+1)+' · '+w.film_title+' · '+(w.state.translation?.architectural_assembly?'3D generated':w.state.montage?'Composed':'Sources only')", "(i+1)+' · '+w.film_title")
s=s.replace("$('film-world').disabled=!worlds.length;", "$('film-world').disabled=!worlds.length;$('film-world').title=worlds.find(w=>w.world_id===state.active_world_id)?.film_title||'Current canvas';")
# 原次级上下文控件移到项目详情，保留全部快捷功能但不重复占据主界面。
s=s.replace("const region=$('stage-context');region.replaceChildren();", "const region=$('stage-context');region.replaceChildren();$('canvas-context-detail').replaceChildren();")
needle=" const config={discover:['Continue to Extract'"
s=s.replace(needle," $('canvas-context-detail').append(...region.childNodes);\n"+needle)
s += "\n// 标题自适应换行，仅调整显示尺寸；保存仍由既有 change 处理。\n$('title').addEventListener('input',()=>{$('title').style.height='auto';$('title').style.height=$('title').scrollHeight+'px';});$('title').addEventListener('keydown',e=>{if(e.key==='Enter'&&!e.isComposing){e.preventDefault();$('title').blur();}});\n"
p.write_text(s)
# 提取：来源名替代 ID；详细证据和下载仍可从每张卡片展开。
p=H/'extraction.js';s=p.read_text().replace("(project.state.scenes[id]?.metadata?.film_title||'Film')+' · '+id", "(project.state.scenes[id]?.metadata?.film_title||'Film')+' · frame '+(project.state.selection.indexOf(id)+1)")
s=s.replace("el('p',f.fragment_id,'evidence')", "el('p','Confirmed cutout','fragment-status')")
s=s.replace("details.append(download);card.append", "const extra=el('details');extra.append(el('summary','Fragment details'),el('p',f.fragment_id,'evidence'),download);details.append(extra);card.append")
p.write_text(s)
# Compose：工具不删除；排列参数、文件工具、来源证据按需展开。
p=S/'index.html';s=p.read_text().replace('<div class="header-actions">','<details class="studio-project-menu"><summary>Project &amp; exports</summary><div class="header-actions">',1).replace('</div>\n    <input type="file" id="selection-input"','</div></details>\n    <input type="file" id="selection-input"',1)
s=s.replace('<section class="generator" aria-label="Current project layout">','<details class="arrange-settings"><summary>Layout settings</summary><section class="generator" aria-label="Current project layout">')
start=s.index('<button id="generate"');end=s.index('</button>',start)+9;generate=s[start:end];s=s[:start]+s[end:];s=s.replace('<p id="layout-help" class="layout-help" role="status"></p>','<p id="layout-help" class="layout-help" role="status"></p></details>')
s=s.replace('<div class="tool-group"><button id="undo"','<div class="tool-group">'+generate+'<button id="undo"')
s=s.replace('<div class="property-section"><div class="section-label">SOURCE / READ ONLY', '<details class="source-details"><summary>Source &amp; provenance</summary><div class="property-section"><div class="section-label">SOURCE / READ ONLY')
s=s.replace('</div>\n        </div>\n        <div class="property-section canvas-settings">','</div></details>\n        </div>\n        <details class="render-settings"><summary>Canvas &amp; Pixel settings</summary><div class="property-section canvas-settings">')
s=s.replace('</section>\n      <section id="connections-pane"','</details></section>\n      <section id="connections-pane"',1)
p.write_text(s)
p=S/'studio.js';s=p.read_text().replace("'HISTORICAL · retained · ':'CURRENT SELECTION · '","'Retained · ':''");p.write_text(s)
print(B)
