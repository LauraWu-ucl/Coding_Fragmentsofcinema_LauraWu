# 约束结构正确不等于语义正确；保留首轮输出，并最多允许一次有依据的修正。
from pathlib import Path
p=Path(__file__).with_name('prototype.py');s=p.read_text();s=s.replace("if c['target'] is not None and c['target'] not in ids:","if c['target'] is not None and (not isinstance(c['target'],str) or c['target'] not in ids):")
start=s.index('def interpret(');end=s.index('\ndef authored_constraints',start)
s=s[:start]+'''def semantic_errors(value,ctx):
    kinds={i['instance_id']:i['category'] for i in ctx['instances']};errors=[]
    allowed={'symmetry':{'column'},'repetition':{'column'},'clustering':{'chair','sofa','side_table'},'wall_adjacency':{'staircase','cabinet'},'facing':{'chair','sofa','side_table','cabinet'},'focal_point':{'arch','staircase'}}
    for c in value['constraints']:
        relation=c['relation'];bad=[kinds[k] for k in c['subjects'] if relation in allowed and kinds[k] not in allowed[relation]]
        if bad:errors.append(relation+': unsupported subject categories '+str(bad))
        if c['target'] in c['subjects']:errors.append(relation+': target must not be a subject; use null for a central axis')
        if relation in ('clustering','wall_adjacency','focal_point','clear_circulation') and c['target'] is not None:errors.append(relation+': use null for implicit social center, enclosure wall, focal designation or clearance')
    return errors

def interpret(ctx,model):
    # schema 限制格式；第二层验证身份、类别和关系，不相信模型语义或坐标。
    instructions='Translate intent into relationships, never coordinates or code. Use actual IDs and semantic categories, not misleading source names. Implemented adapters: symmetry/repetition apply to columns with an arch target; clustering applies to chair/sofa/side_table around an implicit empty social center (target null); wall_adjacency applies to staircase/cabinet with implicit enclosure wall (target null); facing applies to seating; focal_point designates one arch or staircase (target null); alignment supports a central stair axis (target null) and column rows. clear_circulation is a mandatory deterministic validation regardless of whether requested. Never include the target in subjects. Keep locks. JSON schema: '+json.dumps(schema(ctx))
    payload={'model':model,'stream':False,'think':False,'format':schema(ctx),'options':{'temperature':0,'seed':42,'num_ctx':8192,'num_predict':1800},'messages':[{'role':'system','content':instructions},{'role':'user','content':json.dumps(ctx)}]}
    cache=json.loads((HERE/'results.json').read_text()) if (HERE/'results.json').exists() else {}
    previous=next((r for r in cache.get('results',[]) if r['context']==ctx and r['interpreter'].get('model')==model),None)
    def call():
        with urllib.request.urlopen(urllib.request.Request('http://127.0.0.1:11434/api/chat',data=json.dumps(payload).encode(),headers={'Content-Type':'application/json'}),timeout=600) as r:return json.load(r)
    response=previous['interpreter']['raw_response'] if previous else call();attempts=[response];value=validate(json.loads(response['message']['content']),ctx);issues=semantic_errors(value,ctx)
    initial=list(issues)
    if issues:
        payload['messages'] += [{'role':'assistant','content':response['message']['content']},{'role':'user','content':'Correct these semantic errors once: '+json.dumps(issues)+'. Return only corrected JSON; preserve the design intention.'}]
        response=call();attempts.append(response);value=validate(json.loads(response['message']['content']),ctx);issues=semantic_errors(value,ctx)
    return value,{'origin':'Ollama structured output','model':model,'raw_response':response,'request':payload,'attempts':attempts,'initial_semantic_errors':initial,'remaining_semantic_errors':issues}
''' + s[end:]
s=s.replace("if requested('focal_point') and arch:", "if arch and (requested('focal_point') or any(c['target']==arch['instance_id'] and c['relation'] in ('symmetry','repetition','alignment') for c in constraints)):")
s=s.replace("for side,row in [(-1,left),(1,right)]:", "spacing=min(spacing,(z1-.4-max(n['dimensions']['depth'] for n in cols)/2-back)/max(1,max(len(left),len(right))-1))\n        if spacing<max(n['dimensions']['depth'] for n in cols)+.3:raise ValueError('Insufficient room for the requested column repetition and clearance')\n        for side,row in [(-1,left),(1,right)]:")
s=s.replace("candidate=proposal(c,meaning)", "if provenance.get('remaining_semantic_errors'):raise ValueError('Unresolved model semantics: '+str(provenance['remaining_semantic_errors']))\n        candidate=proposal(c,meaning)")
p.write_text(s)
