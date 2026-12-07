"""固定本机模块的同源适配；不暴露任意网址或文件路径。"""
import json
import re
from urllib.parse import urlparse,unquote
from urllib.request import Request,urlopen
from urllib.error import HTTPError,URLError

STATIC={
 'archive':{'/','/index.html','/app.js','/styles.css','/favicon.svg','/cinematic-minimal.css'},
 'studio':{'/','/index.html','/studio.js','/studio.css','/model.js','/project-library.js','/spatial-plan.html','/cinematic-minimal.css'}}
POSTS={'archive':{'/api/export'},'studio':{'/api/import/selection','/api/attach-mask','/api/arrange-project','/api/generate','/api/validate','/api/export/png','/api/hybrid/session'}}

def proxy_request(module,origin,path,method='GET',body=None,range_header=None):
    parsed=urlparse(path);decoded=unquote(parsed.path)
    if '\\' in decoded or any(part in ('.','..') for part in decoded.split('/')):
        raise ValueError('Invalid module path')
    if method=='POST':allowed=decoded in POSTS[module]
    elif module=='archive':allowed=decoded in STATIC[module] or decoded in ('/api/summary','/api/scenes') or decoded.startswith(('/api/scene/','/api/media/'))
    else:allowed=decoded in STATIC[module] or decoded in ('/api/catalog','/api/health') or decoded.startswith(('/api/pixel/','/api/archive-image/','/api/derived/','/fixtures/'))
    if not allowed:raise ValueError('Module route unavailable')
    headers={'Content-Type':'application/json','Origin':origin}
    if range_header:headers['Range']=range_header
    request=Request(origin+path,data=body,headers=headers,method=method)
    try:
        response=urlopen(request,timeout=60)
    except HTTPError as error:response=error
    except URLError as error:raise ValueError('The existing '+module+' service is unavailable.') from error
    with response:
        data=response.read();status=response.status;mime=response.headers.get('Content-Type','application/octet-stream')
        extra={key:response.headers[key] for key in ('Content-Range','Accept-Ranges','Content-Disposition') if response.headers.get(key)}
        if response.headers.get('Content-Security-Policy'):
            extra['Content-Security-Policy']=response.headers['Content-Security-Policy'].replace("frame-ancestors 'none'","frame-ancestors 'self'")
    prefix='/'+module
    if status==200 and 'text/html' in mime:
        html=data.decode('utf-8')
        # 只在同源嵌入副本中改资源前缀，原端口的页面和安全策略不变。
        html=re.sub(r'''((?:src|href)=["'])/(?!/)''',lambda match:match[1]+prefix+'/',html)
        html=html.replace('</head>','<link rel="stylesheet" href="/workflow-embedded.css"></head>')
        html=html.replace('<body','<body class="workflow-embedded"',1)
        data=html.encode('utf-8')
    if module=='archive' and 'application/json' in mime and decoded!='/api/export':
        # 仅调整装饰性媒体地址；原始来源 URL、ID 和导出元数据保持不变。
        def adapt(value):
            if isinstance(value,list):return [adapt(v) for v in value]
            if isinstance(value,dict):return {k:prefix+v if k in ('image_src','video_src') and isinstance(v,str) and v.startswith('/') else adapt(v) for k,v in value.items()}
            return value
        data=json.dumps(adapt(json.loads(data)),ensure_ascii=False).encode()
    return data,mime,status,extra
