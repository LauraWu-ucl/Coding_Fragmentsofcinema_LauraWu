from pathlib import Path
from PIL import Image
import json, struct, math, shutil
root=Path('/Users/wudi/Documents/Codex/2026-11-03/cinematic-spatial-fragments-github-https-github')
composition=json.loads(Path('/Users/wudi/Downloads/thresholds-composition.json').read_text())
image_path=root/'outputs/cinematic-spatial-fragments'/composition['source']['image']
with Image.open(image_path) as image:
    width=6*image.width/image.height
height=6
blob=bytearray();views=[]
def append(data,target=None):
    while len(blob)%4:blob.append(0)
    view={'buffer':0,'byteOffset':len(blob),'byteLength':len(data)}
    if target:view['target']=target
    views.append(view);blob.extend(data)
    return len(views)-1
positions=[-width/2,-height/2,0,width/2,-height/2,0,width/2,height/2,0,-width/2,height/2,0]
pv=append(struct.pack('<12f',*positions),34962)
uv=append(struct.pack('<8f',0,1,1,1,1,0,0,0),34962)
iv=append(struct.pack('<6H',0,1,2,0,2,3),34963)
image_view=append(image_path.read_bytes())
nodes=[]
for frame in composition['fragments']:
    x,y,z,order=frame['rotation'];assert order=='XYZ'
    sx,cx=math.sin(x/2),math.cos(x/2)
    sy,cy=math.sin(y/2),math.cos(y/2)
    sz,cz=math.sin(z/2),math.cos(z/2)
    quaternion=[sx*cy*cz+cx*sy*sz,cx*sy*cz-sx*cy*sz,cx*cy*sz+sx*sy*cz,cx*cy*cz-sx*sy*sz]
    nodes.append({'name':frame['name'],'mesh':0,'translation':frame['position'],'rotation':quaternion,'scale':frame['scale']})
gltf={'asset':{'version':'2.0','generator':'Cinematic Spatial Fragments'},'scene':0,'scenes':[{'name':composition['title'],'nodes':list(range(len(nodes)))}],'nodes':nodes,'meshes':[{'name':'Extracted window frame','primitives':[{'attributes':{'POSITION':0,'TEXCOORD_0':1},'indices':2,'material':0}]}], 'materials':[{'name':'Window cutout','doubleSided':True,'alphaMode':'MASK','alphaCutoff':0.1,'pbrMetallicRoughness':{'baseColorTexture':{'index':0},'metallicFactor':0,'roughnessFactor':1}}],'textures':[{'source':0,'sampler':0}],'samplers':[{'magFilter':9729,'minFilter':9729,'wrapS':33071,'wrapT':33071}],'images':[{'bufferView':image_view,'mimeType':'image/png'}],'accessors':[{'bufferView':pv,'componentType':5126,'count':4,'type':'VEC3','min':[-width/2,-3,0],'max':[width/2,3,0]},{'bufferView':uv,'componentType':5126,'count':4,'type':'VEC2'},{'bufferView':iv,'componentType':5123,'count':6,'type':'SCALAR'}],'bufferViews':views,'buffers':[{'byteLength':len(blob)}],'extras':{'units':'Arbitrary design units, not measured architectural dimensions','source':composition['source']['source'],'description':'Three transparent image planes; not reconstructed building geometry.'}}
js=json.dumps(gltf,ensure_ascii=False,separators=(',',':')).encode()
js+=b' '*((-len(js))%4)
blob+=b'\0'*((-len(blob))%4)
length=12+8+len(js)+8+len(blob)
output=root/'outputs/blender-export/thresholds-composition.glb'
output.write_bytes(struct.pack('<III',0x46546c67,2,length)+struct.pack('<II',len(js),0x4e4f534a)+js+struct.pack('<II',len(blob),0x004e4942)+blob)
shutil.copy2('/Users/wudi/Downloads/thresholds-composition.json',output.with_suffix('.json'))
data=output.read_bytes();magic,version,size=struct.unpack_from('<III',data)
assert magic==0x46546c67 and version==2 and size==len(data)
assert len(nodes)==3
assert all(abs(sum(v*v for v in n['rotation'])-1)<1e-8 for n in nodes)
print(f'Exported and checked GLB structure: {len(nodes)} objects, embedded transparent PNG, {len(data)} bytes.')
