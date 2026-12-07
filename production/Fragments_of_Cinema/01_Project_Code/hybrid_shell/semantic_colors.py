"""将 8895 的部件颜色采样推广到任意已确认切片；只读真实原图与 SAM 像素。"""
from io import BytesIO
import numpy as np
from PIL import Image,ImageOps

# 逐项沿用批准的椅子区域，保持 8895 的颜色与采样顺序。
CHAIR_REGIONS={'seat_shell': (0.15, 0.73, 0.84, 0.94), 'seat_cushion': (0.2, 0.66, 0.8, 0.84), 'backrest': (0.19, 0.12, 0.59, 0.63), 'left_wing': (0.04, 0.06, 0.23, 0.61), 'right_wing': (0.5, 0.06, 0.7, 0.59), 'left_armrest': (0.06, 0.49, 0.34, 0.77), 'right_armrest': (0.65, 0.44, 0.94, 0.76), 'leg_front_left': (0.06, 0.83, 0.22, 1), 'leg_front_right': (0.75, 0.85, 0.99, 1), 'leg_back_left': (0.06, 0.83, 0.22, 1), 'leg_back_right': (0.75, 0.85, 0.99, 1)}
REGIONS={
 'chair':CHAIR_REGIONS,
 # 采样区域只约定源图上的部件位置；每个颜色仍核验为真实蒙版内的原始 RGB。
 'sofa':{'feet':(0,.85,1,1),'base':(.1,.68,.9,.95),'seat':(.15,.4,.85,.75),'backrest':(.14,.05,.86,.4),'armrests':(0,.15,.22,.8)},
 'side_table':{'tabletop':(0,0,1,.15),'drawer':(.15,.12,.85,.32),'apron':(.1,.15,.9,.35),'legs':(0,.35,1,1)},
 'christmas_tree':{'trunk':(.35,.86,.65,1),'crown':(.3,0,.7,.25),'branches':(.05,.3,.95,.85),'foliage':(.1,.2,.9,.85)},
 'cabinet':{'carcass':(0,0,1,.18),'plinth':(.05,.85,.95,1),'back':(.1,.2,.9,.9),'shelf':(.08,.4,.92,.6),'left_door':(.1,.2,.48,.87),'right_door':(.52,.2,.9,.87),'handle_left':(.35,.35,.5,.65),'handle_right':(.5,.35,.65,.65),'feet':(0,.9,1,1)},
 'window':{'frame':(0,0,.18,1),'mullion':(.42,.1,.58,.9),'transom':(.1,.45,.9,.55),'left_pane':(.18,.13,.43,.87),'right_pane':(.57,.13,.82,.87),'sill':(0,.85,1,1)},
 'column':{'shaft':(.2,.15,.8,.9),'base':(.05,.85,.95,1),'capital':(.05,0,.95,.2)},
 'bollard':{'shaft':(.15,.2,.85,.9),'base':(.05,.87,.95,1),'cap':(.05,0,.95,.25),'collar':(.05,.12,.95,.25)},
 'door':{'frame':(0,0,.18,1),'leaf':(.18,.12,.82,.92),'panels':(.25,.2,.75,.85),'handle':(.6,.4,.9,.65),'threshold':(0,.9,1,1)},
 'doorway':{'frame':(0,0,1,1),'threshold':(0,.9,1,1)},
 'arch':{'pier':(0,.2,.2,1),'arch_ring':(0,0,1,.45),'keystone':(.4,0,.6,.2),'base':(0,.85,1,1)},
 'wall':{'wall_face':(.1,.1,.9,.9),'buttress':(0,0,.2,1),'coping':(0,0,1,.15)},
 'floor':{'tile':(.1,.1,.9,.9),'edge':(0,0,.15,1),'base':(0,.8,1,1)}}

def palette(source_bytes,mask_bytes,cutout_bytes,fragment,rule):
    if rule not in REGIONS:raise ValueError('Unsupported semantic colour rule')
    original=np.asarray(ImageOps.exif_transpose(Image.open(BytesIO(source_bytes))).convert('RGB'))
    full_mask=np.asarray(Image.open(BytesIO(mask_bytes)).convert('L'))
    cutout=np.asarray(Image.open(BytesIO(cutout_bytes)).convert('RGBA'))
    h,w=cutout.shape[:2];mh,mw=full_mask.shape
    bbox=fragment['source_derived']['segmentation'].get('crop_bbox')
    candidates=[bbox] if bbox else []
    if (h,w)==(mh,mw):candidates.append([0,0,mw,mh])
    ys,xs=np.where(full_mask>0)
    if not len(xs):raise ValueError('Empty verified mask')
    raw=[int(xs.min()),int(ys.min()),int(xs.max())+1,int(ys.max())+1]
    candidates.extend([raw,[max(0,raw[0]-2),max(0,raw[1]-2),min(mw,raw[2]+2),min(mh,raw[3]+2)]])
    offset=None
    for b in candidates:
        if not isinstance(b,list) or len(b)!=4:continue
        x0,y0,x1,y1=b
        if x1-x0!=w or y1-y0!=h:continue
        alpha=full_mask[y0:y1,x0:x1]
        if np.array_equal(cutout[:,:,3],alpha) and np.array_equal(cutout[:,:,:3][alpha>0],original[y0:y1,x0:x1][alpha>0]):offset=(x0,y0);break
    if offset is None:raise ValueError('Cutout does not match original source pixels and mask')
    rgb=cutout[:,:,:3];foreground=cutout[:,:,3]>0;all_y,all_x=np.where(foreground)
    result={};fallback=[];size=24
    for part,region in REGIONS[rule].items():
        x0,y0,x1,y1=[int(v*(w if i%2==0 else h)) for i,v in enumerate(region)]
        yy,xx=np.where(foreground[y0:y1,x0:x1]);xx+=x0;yy+=y0
        # 区域内无像素时明确记录，只能取同一切片的前景，绝不换来源。
        if not len(xx):xx,yy=all_x,all_y;fallback.append(part)
        colors=[];samples=[]
        for v in range(size):
            for u in range(size):
                x=x0+(u+.5)*(x1-x0)/size;y=y0+(v+.5)*(y1-y0)/size
                i=int(np.argmin((xx-x)**2+(yy-y)**2));sx,sy=int(xx[i]),int(yy[i])
                colors.append(rgb[sy,sx].tolist());samples.append([sx+offset[0],sy+offset[1]])
        result[part]=dict(size=size,region=list(region),rgb=colors,source_pixels=samples)
    return dict(palettes=result,fallback_parts=fallback,geometry_origin='Authored category template; no 3D reconstruction',color_origin='Exact masked source RGB; authored region correspondence')
