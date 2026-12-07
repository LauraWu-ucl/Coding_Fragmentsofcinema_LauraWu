"""只读空间快照、角色库与独立会话；不提供任何生产项目写入接口。"""
import hashlib
from collections import Counter
import json
import math
import re
import threading
import time
import uuid
from pathlib import Path

from retrieval import ROOT, DATA, MODEL, now, requests

PROJECT = ROOT.parents[1]
SOURCE_PROJECT = 'b2eeb85d-33f5-4853-80e3-51bf0d5539a5'
LOCK = threading.RLock()
BUSY = set()


def atomic(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.' + uuid.uuid4().hex + '.tmp')
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2)); temporary.replace(path)


def snapshots():
    path = DATA / 'space_snapshots/catalog.json'
    return json.loads(path.read_text()) if path.exists() else []


def refresh_snapshots():
    # 读取实际最新磁盘修订，并用固定画布 ID 获取现有只读世界输入；不会调用保存/生成。
    source = PROJECT / '05_Exports/Hybrid_Projects' / SOURCE_PROJECT / 'project.json'
    before = source.read_bytes(); document = json.loads(before); catalog = []
    binaries = DATA / 'space_snapshots/media'; binaries.mkdir(parents=True, exist_ok=True)
    for canvas in document['state']['canvases']:
        cid = canvas['canvas_id']; saved = canvas['state']['translation'].get('architectural_assembly')
        if not saved:
            continue
        response = requests.get('http://127.0.0.1:8890/world/api/input', params={'project': SOURCE_PROJECT, 'canvas': cid, 'revision': document['revision']}, timeout=90)
        response.raise_for_status(); value = response.json()
        if value['canvas_id'] != cid or value['architectural_assembly'] != saved:
            raise ValueError('Production canvas/assembly identity mismatch; no snapshot published.')
        urls = {}
        def localise(item):
            if isinstance(item, dict):return {k: localise(v) for k,v in item.items()}
            if isinstance(item, list):return [localise(x) for x in item]
            if isinstance(item, str) and re.fullmatch(r'/world/(media|texture)/[a-f0-9]{64}', item):
                if item not in urls:
                    r = requests.get('http://127.0.0.1:8890' + item, timeout=30); r.raise_for_status()
                    digest = hashlib.sha256(r.content).hexdigest(); path = binaries / digest
                    if not path.exists():path.write_bytes(r.content)
                    (binaries / (digest + '.mime')).write_text(r.headers.get('Content-Type', 'image/png'))
                    urls[item] = '/snapshot-assets/' + digest
                return urls[item]
            return item
        value = localise(value)
        identity = hashlib.sha256((SOURCE_PROJECT + cid + str(document['revision']) + saved['geometry_hash']).encode()).hexdigest()[:32]
        context = {'project_id': SOURCE_PROJECT, 'canvas_id': cid, 'canvas_name': canvas['title'], 'project_revision': document['revision'],
            'assembly_id': saved['assembly_id'], 'geometry_hash': saved['geometry_hash'],
            'applied_spatial_intent': canvas['state']['translation'].get('spatial_intent', {}).get('intent'),
            'rooms': saved['rooms'], 'inventory': [{'instance_id': i['instance_id'], 'name': i['name'], 'category': i['node']['type'],
                'dimensions': i['node']['dimensions'], 'position': i['node']['position']} for i in saved['instances'] if i.get('active', True)]}
        snapshot = {'snapshot_id': identity, 'created_at': now(), 'context': context, 'input': value,
                    'production_document_sha256': hashlib.sha256(before).hexdigest(), 'policy': 'Immutable read-only snapshot; not canonical architectural storage'}
        atomic(DATA / 'space_snapshots' / identity / 'snapshot.json', snapshot)
        catalog.append({'snapshot_id': identity, 'canvas_id': cid, 'name': canvas['title'], 'revision': document['revision'],
                        'assembly_id': saved['assembly_id'], 'inventory_count': len(context['inventory'])})
    if source.read_bytes() != before:
        raise ValueError('Production changed during snapshot preparation; retry without overwriting architecture.')
    atomic(DATA / 'space_snapshots/catalog.json', catalog)
    return catalog


def library():
    result = []
    for path in (DATA / 'characters').glob('*/latest.json'):
        asset = json.loads(path.read_text())
        record = json.loads((DATA / 'results' / (asset['study_request_id'] + '.json')).read_text())
        result.append({'character_id': asset['character_id'], 'asset_id': asset['asset_id'], 'name': record['submitted']['character_name'],
                       'film': record['resolved_film']['title'], 'preview_url': asset['source']['preview_url']})
    return {'characters': result, 'spaces': snapshots(), 'encounters': [{'encounter_id': p.stem, 'character_name': d['character_name'], 'canvas_name': d['space']['context']['canvas_name']}
        for p in sorted((DATA / 'encounters').glob('*.json'), key=lambda p:p.stat().st_mtime, reverse=True)[:12] for d in [json.loads(p.read_text())]]}


def read(identity):
    if not re.fullmatch(r'[a-f0-9]{32}', str(identity)):
        raise ValueError('Invalid encounter identity')
    return json.loads((DATA / 'encounters' / (identity + '.json')).read_text())


def save(document):
    atomic(DATA / 'encounters' / (document['encounter_id'] + '.json'), document)


def invite(payload):
    cid, sid = payload.get('character_id', ''), payload.get('snapshot_id', '')
    if not re.fullmatch(r'character:[a-f0-9]{24}', cid) or not any(s['snapshot_id'] == sid for s in snapshots()):
        raise ValueError('Choose a saved character and an available read-only canvas snapshot.')
    asset = json.loads((DATA / 'characters' / cid.split(':')[1] / 'latest.json').read_text())
    record = json.loads((DATA / 'results' / (asset['study_request_id'] + '.json')).read_text())
    snapshot = json.loads((DATA / 'space_snapshots' / sid / 'snapshot.json').read_text())
    doc = {'schema': 'fragments-of-cinema.character-encounter/0.1', 'encounter_id': uuid.uuid4().hex, 'created_at': now(), 'revision': 0,
           'character_id': cid, 'character_name': record['submitted']['character_name'], 'profile': record['profile'], 'character_film': record['resolved_film'],
           'asset': asset, 'space': snapshot, 'placement': None, 'messages': [], 'inference_records': []}
    save(doc); return doc


def place(identity, payload):
    with LOCK:
        doc = read(identity)
        if payload.get('revision') != doc['revision']:raise ValueError('Encounter changed. Reload before placing.')
        if doc['placement'] is not None:raise ValueError('This stationary placement is already saved.')
        p = payload.get('placement', {});room=doc['space']['input']['architectural_assembly']['rooms'][0]
        values=[p.get(k) for k in ['x','y','z','rotation','scale']]
        if any(type(v) not in (int,float) or not math.isfinite(v) for v in values):raise ValueError('Invalid placement coordinates')
        if not (room['cx']-room['w']/2 < p['x'] < room['cx']+room['w']/2 and room['cz']-room['d']/2 < p['z'] < room['cz']+room['d']/2 and -.2<=p['y']<room['height'] and .2<p['scale']<1.5):
            raise ValueError('Placement is outside the saved room bounds.')
        if p.get('validation') != 'existing-navigation-controller':raise ValueError('A validated accessible placement is required.')
        doc['placement']=p;doc['revision']+=1;save(doc);return doc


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
                'character_id':doc['character_id'],'canvas_id':context['canvas_id'],'inventory_counts':model_context['inventory_counts'],'snapshot_id':doc['space']['snapshot_id'],'created_at':now(),'done_reason':answer.get('done_reason')})
            latest['revision']+=1;save(latest);return latest
    finally:
        with LOCK:BUSY.discard(identity)
