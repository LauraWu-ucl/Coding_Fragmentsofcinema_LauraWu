# 固定现有围护和物件尺寸，实验只调整临时实例关系与派生落台。
from pathlib import Path
p=Path(__file__).with_name('prototype.py');s=p.read_text();s=s.replace("constraints=meaning['constraints'];warnings=[];applied=[]", "constraints=meaning['constraints'];warnings=[];applied=[]\n    room=state['translation']['architectural_assembly']['rooms'][0];cx,cz=room['cx'],room['cz'];x0,x1=cx-room['w']/2,cx+room['w']/2;z0,z1=cz-room['d']/2,cz+room['d']/2")
s=s.replace("place(arch,0,-max(2.4,arch['dimensions']['width']*.55))", "place(arch,cx,z0+arch['dimensions']['depth']/2+.5)")
s=s.replace("side*(aisle/2+width/2),back+i*spacing", "cx+side*(aisle/2+width/2),back+i*spacing")
s=s.replace("social=(0,1.1)", "social=(min(cx-2,0),z1-3)")
s=s.replace("place(n,0,social[1]-1.4,0)", "place(n,social[0],social[1]-1.4,0)")
s=s.replace("place(n,-1.6,social[1]+.1,90)", "place(n,social[0]-1.6,social[1]+.1,90)")
s=s.replace("place(n,-1.8,social[1]-1.2)", "place(n,social[0]-1.8,social[1]-1.2)")
s=s.replace("for n in stairs:place(n,max(4.2,n['dimensions']['width']/2+2.8),0);applied.append('Stair runs parallel to one side, outside seating cluster')", "for n in stairs:place(n,x1-n['dimensions']['width']/2-.5,z0+.8+5*n['dimensions']['depth']/6+2.4);applied.append('Stair runs parallel to one side, outside seating cluster')")
s=s.replace("for n in eligible(sorted(wall_ids),('cabinet',)):place(n,-3.2,-1.6);applied.append('Cabinet near the left boundary')", "for n in eligible(sorted(wall_ids),('cabinet',)):place(n,x0+n['dimensions']['depth']/2+.3,social[1]-2.6,90);applied.append('Cabinet near the left boundary')\n    if seats and requested('clear_circulation'):\n        for n in active.values():\n            if n['type']=='christmas_tree':place(n,x0+n['dimensions']['width']/2+.4,z1-n['dimensions']['depth']/2-.4)\n        applied.append('Entry axis reserved; tree moved away from the seating approach')")
s=s.replace("place(n,0,0);applied.append('Central ceremonial axis')", "place(n,cx,n['position']['z']);applied.append('Central ceremonial axis; existing stair is already close to axial')")
a=s.index('    # 用既有建筑引擎生成临时围护');b=s.index('    for k,n in active.items():',a)
s=s[:a]+'''    # 原围护保持不变；复用既有同步与验证，不让自动规划器覆盖候选意图。
    a=architecture.sync(state)
    errors=architecture.validate(a)
    a['constraints']={'generation_conflicts':[], 'edit_validation':errors}
''' + s[b:]
p.write_text(s)
