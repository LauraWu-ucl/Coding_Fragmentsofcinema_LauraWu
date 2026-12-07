# 新识别楼梯使用同一 7875 梯段的紧凑装配，原有基准节点不自动变更。
from pathlib import Path
H=Path('/Users/wudi/Desktop/skills/Fragments_of_Cinema/01_Project_Code/hybrid_shell')
p=H/'translation.py';s=p.read_text().replace("node=nodes[f['fragment_id']]", "node=nodes[f['fragment_id']]\n        if node.get('type') is None and kind=='staircase' and node.get('rule_mode','auto')=='auto':\n            node.setdefault('assembly_profile','compact')");p.write_text(s)
p=H/'static/translate/geometry.mjs';s=p.read_text().replace("for(const b of original.boxes){", "for(const b of original.boxes){\n   // 只裁剪新楼梯的可选原型外围走廊；踏步算法和原始基准不变。\n   if(node.assembly_profile==='compact'&&!/^stair_(?:\\d+|wall_-?1)$/.test(b.id)&&b.id!=='landing')continue;")
s=s.replace("if(b.id==='landing')next.w=Math.max(b.w,w+.8);", "if(b.id==='landing'){next.w=Math.max(b.w,w+.8);if(node.assembly_profile==='compact')Object.assign(next,{w:Math.max(3,w+.6),d:2.4,z:-5*d/6-1.2});}")
p.write_text(s)
p=H/'assembly.py';s=p.read_text().replace("b.update({k:v for k,v in n.get('supports',{}).get('landing',{}).items() if k in b})", "if n.get('assembly_profile')=='compact':b.update(w=max(3,n['dimensions']['width']+.6),d=2.4)\n        b.update({k:v for k,v in n.get('supports',{}).get('landing',{}).items() if k in b})")
s=s.replace("d=n['dimensions']['depth'];ground=dict(position=pos(*world(n,[0,0,3*d/6])),rotation=n['rotation'],dimensions=dims(13,.3,13*d/6));bounds.append(footprint(ground,.7))", "d=n['dimensions']['depth'];ground=dict(position=pos(*world(n,[0,0,3*d/6])),rotation=n['rotation'],dimensions=dims(13,.3,13*d/6))\n            if n.get('assembly_profile')=='compact':ground=dict(position=pos(*world(n,[0,0,-d/3-.8])),rotation=n['rotation'],dimensions=dims(max(4,n['dimensions']['width']+1),.3,d+3.2))\n            bounds.append(footprint(ground,.7))")
p.write_text(s)
p=H/'architectural_engine.py';s=p.read_text().replace("points=[world(n,x,0,z) for x in (-max(4.1,w/2+.3),max(4.1,w/2+.3)) for z in (-17.6*d/6,9.5*d/6)]", "# 紧凑装配边界来自实际梯段与落台；旧原型完整外围仍按原范围保存。\n        half=max(4.1,w/2+.3);ends=(-17.6*d/6,9.5*d/6)\n        if n.get('assembly_profile')=='compact':half=w/2+.6;ends=(-5*d/6-2.4,d/6+.8)\n        points=[world(n,x,0,z) for x in (-half,half) for z in ends]")
s=s.replace("height=max(height,n['position']['y']+h*2+1.2)", "height=max(height,n['position']['y']+h+(2.2 if n.get('assembly_profile')=='compact' else h+1.2))")
s=s.replace("exit=world(n,0,h,-5*d/6-.12);landing=world(n,0,h,-8.1*d/6)", "exit=world(n,0,h,-5*d/6-.12);landing=world(n,0,h,-5*d/6-1.2 if n.get('assembly_profile')=='compact' else -8.1*d/6)")
p.write_text(s)
