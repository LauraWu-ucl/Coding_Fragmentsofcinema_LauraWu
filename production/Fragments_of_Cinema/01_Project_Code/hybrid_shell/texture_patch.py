"""蒙版内部的真实像素贴片；复用原型的 RGB 裁切和最近邻 16×32 采样。"""
from io import BytesIO
import json
import numpy as np
from PIL import Image,ImageOps,PngImagePlugin

def patch(source_bytes,mask_bytes,preferred=None):
    image=ImageOps.exif_transpose(Image.open(BytesIO(source_bytes))).convert('RGB')
    mask=np.asarray(Image.open(BytesIO(mask_bytes)).convert('L'))>=128
    if mask.shape!=(image.height,image.width) or not mask.any():raise ValueError('Mask and source dimensions differ, or mask is empty')
    box=None
    if preferred:
        x0,y0,x1,y1=preferred
        if 0<=x0<x1<=image.width and 0<=y0<y1<=image.height and mask[y0:y1,x0:x1].mean()>.95:box=list(preferred)
    if box is None:
        ys,xs=np.where(mask);w=min(24,max(2,int((xs.max()-xs.min()+1)*.25)));h=min(67,max(2,int((ys.max()-ys.min()+1)*.4)))
        # 积分图寻找覆盖率超过 95% 的内部矩形，不以整个透明切片充当纹理。
        integral=np.pad(mask.astype('int32'),((1,0),(1,0))).cumsum(0).cumsum(1)
        while w>=2 and h>=2:
            counts=integral[h:,w:]-integral[:-h,w:]-integral[h:,:-w]+integral[:-h,:-w]
            yy,xx=np.where(counts>.95*w*h)
            if len(xx):
                i=np.argmin((xx+w/2-xs.mean())**2+(yy+h/2-ys.mean())**2)
                box=[int(xx[i]),int(yy[i]),int(xx[i]+w),int(yy[i]+h)];break
            w,h=max(1,w//2),max(1,h//2)
    if box is None:raise ValueError('No useful mask-interior patch. Refine the mask; no full-cutout fallback was used.')
    x0,y0,x1,y1=box
    texture=image.crop(box).resize((16,32),Image.Resampling.NEAREST)
    info=PngImagePlugin.PngInfo();info.add_text('SourcePatch',json.dumps(dict(crop=box,coverage=float(mask[y0:y1,x0:x1].mean()),sampling='NEAREST',size=[16,32])))
    output=BytesIO();texture.save(output,format='PNG',pnginfo=info);return output.getvalue()
