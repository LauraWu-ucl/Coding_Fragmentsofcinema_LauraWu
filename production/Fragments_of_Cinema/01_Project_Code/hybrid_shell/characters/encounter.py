"""复用已验证的独立角色对话事务；不存储建筑编辑。"""
import hashlib,json,math,re,threading,time,uuid
from collections import Counter
from .retrieval import ROOT,DATA,MODEL,now,requests
LOCK=threading.RLock()
BUSY=set()

def atomic(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.' + uuid.uuid4().hex + '.tmp')
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2)); temporary.replace(path)


def read(identity):
    if not re.fullmatch(r'[a-f0-9]{32}', str(identity)):
        raise ValueError('Invalid encounter identity')
    return json.loads((DATA / 'encounters' / (identity + '.json')).read_text())


def save(document):
    atomic(DATA / 'encounters' / (document['encounter_id'] + '.json'), document)


def chat(identity, payload):
    request_id=payload.get('request_id','');text=payload.get('message','')
    if not re.fullmatch(r'[a-f0-9]{32}',request_id) or not isinstance(text,str) or not 1<=len(text.strip())<=2000:raise ValueError('Enter a message within 2,000 characters.')
    with LOCK:
        doc=read(identity)
        if identity in BUSY:raise ValueError('A reply is already being generated. Please wait.')
        if not doc['placement']:raise ValueError('Enter a safely placed encounter first.')
        if payload.get('revision')!=doc['revision']:raise ValueError('Conversation changed. Reopen it to load the latest messages.')
        if any(x['request_id']==request_id for x in doc['inference_records']):raise ValueError('This message has already been sent.')
        BUSY.add(identity)
    try:
        context=doc['space']['context']
        # 来源片段可能叫 staircase 而已手动指定 arch；对白只接收真实几何类别，原标签仍保留在来源面板。
        model_context={**context,'inventory':[{k:v for k,v in item.items() if k!='name'} for item in context['inventory']],
                       'inventory_counts':dict(Counter(item['category'] for item in context['inventory']))}
        # 给小模型紧凑的真实语义资料，避免来源长 URL/重复证据挤掉对话重点。
        compact_profile={key:[item['text'] for item in values] for key,values in doc['profile'].items()}
        compact_space={key:model_context[key] for key in ['canvas_id','canvas_name','applied_spatial_intent','inventory_counts']}
        compact_space['inventory']=[{'category':i['category'],'dimensions':i['dimensions']} for i in model_context['inventory']]
        system=(f'You are a fictional conversational interpretation of {doc["character_name"]} from {doc["character_film"]["title"]}. '
          'Answer the user naturally in first person, usually 1-3 concise sentences, under 75 words. Use the saved personality and speaking style. '
          'Any topic is welcome; do not force architecture into the conversation. Use actual recent messages for memory. You are stationary; do not claim physical actions. '
          'Do not invent canonical film facts, location amenities or personal past events absent from the profile. Admit uncertainty when asked for unknown facts. '
          'You cannot see the user or their expressions, gestures, camera or clothing. Do not claim sensory observations or shared encounters beyond the actual chat history. '
          'General opinions, friendly suggestions and clearly hypothetical ideas are allowed. '
          'The space below is an authored installation, NOT a canonical film location or live visual perception. Use it only when relevant. '
          'If asked its name use canvas_name; inventory_counts are actual geometry, regardless of source-image labels. Do not invent visible objects. '
          'Reply to the user, never echo their question. Return only JSON spoken_reply, no analysis. /no_think\n'+
          json.dumps({'saved_character_profile':compact_profile,'authored_space':compact_space},ensure_ascii=False))
        messages=[{'role':'system','content':system}]+doc['messages'][-12:]+[{'role':'user','content':text.strip()}]
        # 沿用 P0 已验证的结构化输出，模型只生成 spoken_reply，避免模板把分析当对白。
        schema={'type':'object','properties':{'spoken_reply':{'type':'string','description':'Only the final natural in-character spoken reply, no reasoning or analysis','maxLength':800}},'required':['spoken_reply'],'additionalProperties':False}
        messages[0]['content']+='\nAnswer the user; never repeat their question as your own words. Return JSON with spoken_reply containing ONLY the final answer addressed to the user, never analysis or planning. /no_think'
        start=time.monotonic()
        # 偶发逐字回显只重试一次；失败不写入对话，也不使用预设台词补位。
        for attempt in range(2):
            if attempt:messages[0]['content']+='\nThe last draft echoed the user. Give an original conversational reply, not a repetition of their question.'
            r=requests.post('http://127.0.0.1:11434/api/chat',json={'model':MODEL,'think':False,'format':schema,'stream':False,'keep_alive':'10m',
                'options':{'temperature':.5 if not attempt else .65,'num_ctx':8192,'num_predict':260},'messages':messages},timeout=120);r.raise_for_status();answer=r.json()
            reply=json.loads(answer.get('message',{}).get('content','{}')).get('spoken_reply','').strip()
            normalise=lambda value:re.sub(r'\W+',' ',value.lower()).strip()
            echo=normalise(reply)==normalise(text) and not re.search(r'\b(repeat|quote|say exactly|echo)\b',text,re.I)
            if not reply or echo:continue
            if reply and not echo:break
        if echo:raise ValueError('The model repeated your message. No reply was saved; please retry.')
        if '<think>' in reply or re.search(r'\b(I must respond|Key points from profile|The user is asking)\b',reply,re.I):
            raise ValueError('The model returned reasoning rather than dialogue. No reply was saved; retry.')
        if not reply:raise ValueError('Ollama returned no spoken reply. No substitute dialogue was generated.')
        with LOCK:
            latest=read(identity)
            if latest['revision']!=doc['revision']:raise ValueError('Encounter changed during inference. Reopen before retrying.')
            latest['messages'] += [{'role':'user','content':text.strip()},{'role':'assistant','content':reply}]
            latest['inference_records'].append({'request_id':request_id,'model':answer.get('model',MODEL),'think':False,'attempts':attempt+1,'grounding':'saved profile and actual geometry context; prompt-grounded, not fact-certified','method':'structured spoken reply; think disabled','duration_seconds':round(time.monotonic()-start,2),
                'character_id':doc['character_id'],'canvas_id':context['canvas_id'],'inventory_counts':model_context['inventory_counts'],'assembly_binding':doc['space']['binding_id'],'project_id':doc['project_id'],'assembly_revision':context['project_revision'],'assembly_id':context['assembly_id'],'geometry_hash':context['geometry_hash'],'created_at':now(),'done_reason':answer.get('done_reason')})
            latest['revision']+=1;save(latest);return latest
    finally:
        with LOCK:BUSY.discard(identity)
