"""Run from the issue worktree root. Outputs are written to work/issue8."""
from pathlib import Path
from base64 import b64encode
from copy import deepcopy
import json,sys,math,subprocess
import numpy as np
from PIL import Image
ROOT=Path.cwd()
sys.path.insert(0,str(ROOT/'engine'))
from engine import Engine
from studio_setup import apply_setup
out=ROOT/'work/issue8'
W,H=256,192
doc=json.loads((ROOT/'studies/studio-oil.json').read_text())
apply_setup(doc,dict(canvas=dict(width=W,height=H,paper='#eadac0',origin=[49,71]),brushes=dict(sea=30,fold=14,edge=7,liner=4,flat=38)))
doc.pop('brush_profiles',None)
doc['open_seconds']=12
groups=[[],[],[]]
def mark(group,b,color,amount,p,xy,angle=None,tag=0,coat=.30):
    points=[]
    elapsed=0
    for i,(x,y) in enumerate(xy):
        if i:
            dx,dy=x-xy[i-1][0],y-xy[i-1][1]
            elapsed+=max(45,round(math.hypot(dx,dy)*5))
        else:
            dx,dy=xy[1][0]-x,xy[1][1]-y
        a=angle if angle is not None else math.degrees(math.atan2(dy,dx))+90
        points.append([elapsed,x,y,p,a])
    groups[group].extend([dict(op='wipe',brush=b),dict(op='load',brush=b,color=color,amount=amount,tracer=tag,tip_fraction=1,coat_fraction=coat),
        dict(op='stroke',brush=b,points=points,pressure_displacement=False)])
# The sail's angled leech cuts the blue water at upper left.
for i in range(12):
    y=3+i*12
    end=round(106-y*.69)
    if end>2:
        mark(0,'sea',['#345857','#436a6b','#547779','#315754'][i%4],.86,.73,[(1,y),(max(2,end*.5),y+2),(end,y-1)],90)
# Rope at the leech, and the tension folds fanning toward a reef point.
for off,col in [(0,'#6a5944'),(4,'#d3b583'),(7,'#fff2ce')]:
    mark(0,'edge',col,.54,.56,[(108+off,0),(78+off,46),(40+off,99),(1+off,158)])
for b,col,xys in [
 ('fold','#aa916d',[(13,175),(73,149),(121,133),(171,112)]),
 ('fold','#f7edcf',[(18,180),(80,153),(122,138),(171,115)]),
 ('edge','#b69b76',[(81,190),(111,159),(144,133),(171,114)]),
 ('fold','#f4e8ca',[(88,191),(118,159),(148,135),(171,116)]),
 ('fold','#ccb699',[(251,31),(219,68),(190,95),(175,108)]),
 ('edge','#fff2d3',[(254,36),(222,70),(192,97),(177,110)])]:
    mark(0,b,col,.48,.50,xys)
# Folded reef line doubles back below the brass cringle.
for off,col,b,charge in [(2,'#87714f','edge',.48),(0,'#9e8058','edge',.65),(-1,'#f8e3b2','liner',.7)]:
    for xy in [[(173,113),(173,130),(180,148),(179,157),(173,159),(168,154),(167,143),(171,127),(173,115)],
               [(173,117),(178,135),(189,149),(195,165),(197,178)]]:
        mark(0,b,col,charge,.5,[(x+off,y) for x,y in xy])
for b,col,r,p in [('edge','#7e694e',5,.52),('liner','#c8a168',4,.55),('liner','#574c3c',2.1,.62)]:
    mark(0,b,col,.68,p,[(173+r*math.cos(i*math.pi/6),112+r*.8*math.sin(i*math.pi/6)) for i in range(13)])
groups[0].append(dict(op='wait',seconds=156))
# Four interrupted runs of hand-sewn stitches outline an irregular repair.
corners=[(130,53),(210,76),(186,129),(110,101),(130,53)]
for edge,(a,b) in enumerate(zip(corners,corners[1:])):
    count=[9,7,9,6][edge]
    for i in range(count):
        def pt(t):
            return [round(a[j]+(b[j]-a[j])*t,2) for j in (0,1)]
        mark(1,'liner','#41362b',.18,.42,[pt((i+.06)/count),pt((i+.74)/count)],tag=1,coat=.15)
groups[1].append(dict(op='wait',seconds=156))
# The warm dressing crosses the seam, leaving some stitches exposed.
for j,(x,y) in enumerate([(128,63),(139,72),(154,81),(169,91)]):
    mark(2,'flat','#c6a164',.26,.38,[(x,y),(x+23,y+6),(x+49,y+13)],None,coat=.15)
def capture(e):
    return np.frombuffer(e.pixels(albedo=True)[2],np.uint8).reshape(H,W,3).copy()
def field(e,name):
    return np.array(e.surface(name)).reshape(H,W)
def run(smooth,ink):
    d=deepcopy(doc)
    if smooth:
        d['canvas']['ground_map'].update(height_um_f32le=b64encode(bytes(W*H*4)).decode(),sample_id='Matched smooth control')
    snaps=[]; stages=[]
    with Engine(d) as e:
        for k,group in enumerate(groups):
            for act in group:
                if k==1 and not ink and act['op']!='wait':
                    if act['op']=='stroke':
                        e.apply(dict(op='wait',seconds=act['points'][-1][0]/1000))
                    continue
                e.apply(act)
                if not smooth and ink and act['op']=='stroke':
                    snaps.append(capture(e))
            stages.append((capture(e),field(e,'free_surface_um'),field(e,'bound_tracer')))
        if not smooth and ink:
            for n,frame in enumerate(snaps):
                Image.fromarray(frame).save(out/f'frame-{n:03d}.png')
            for label,stage in zip(['block','seam','finish'],stages):
                Image.fromarray(stage[0]).save(out/f'{label}.png')
        return stages
if __name__=='__main__':
    result={}
    for name in ['prepared','smooth']:
        art=run(name=='smooth',True);ctrl=run(name=='smooth',False)
        rgb=lambda stage: stage[0].astype(float)
        lum=np.array([.2126,.7152,.0722])
        core=(rgb(ctrl[1])-rgb(art[1]))@lum>4
        mask=core & (art[2][1]-art[1][1]>=1) & (ctrl[2][1]-ctrl[1][1]>=1)
        contrast=((rgb(ctrl[2])-rgb(art[2]))@lum)[mask]
        assert len(contrast)>0 and np.array_equal(art[1][2],art[2][2])
        result[name]=dict(core=int(core.sum()),crossed=len(contrast),median_darkening=float(np.median(contrast)),height_um=float(np.median((art[1][1]-ctrl[1][1])[core])))
        if name=='prepared':
            # Three unscaled native crops, registered to the same seam.
            crops=[stage[0][45:140,100:222] for stage in (art[1],art[2],ctrl[2])]
            Image.fromarray(np.concatenate(crops,axis=1)).save(out/'close-up.png')
    (out/'study.json').write_text(json.dumps(dict(doc,actions=sum(groups,[]))))
    (out/'results.json').write_text(json.dumps(result,indent=2))
    print(result)
