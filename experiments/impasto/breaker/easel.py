from __future__ import annotations
from math import *
from random import Random
from pathlib import Path
from collections import Counter
from time import perf_counter
from copy import deepcopy
import sys,os,json
import resource
from PIL import Image
import numpy as np
from bristle_paint import Impasto,AreaLight,pigments
from bristle_paint.impasto import Sample
folder=Path(__file__).parent
output=Path('work/impasto/trial')
output.mkdir(parents=True,exist_ok=True)
time0=perf_counter()
def mark_time(txt,*args):
    print(txt, *args,round(perf_counter()-time0,2),"s",resource.getrusage(resource.RUSAGE_SELF).ru_maxrss//2**20,flush=True)
def pairs(s):
    if isinstance(s,str):
        s=tuple(float(x) for x in s.replace(","," ").split())
    if not len(s):raise ValueError("no path")
    if isinstance(s[0],(list,tuple,np.ndarray)):
        return tuple((float(x),float(y)) for x,y in s)
    assert not len(s)%2
    return list(zip(*[iter(s)]*2))
def bound(v,a=0,b=1):return max(a,min(b,v))
def lerp(a,b,t):return a+(b-a)*t
def ease(x):x=bound(x);return x*x*(3.-2.*x)
def hex3(rgb):
    return bytes(round(bound(v,0,255)) for v in rgb).hex()
def rgb(c):return tuple(bytes.fromhex(c.lstrip('#')))
def tone(a,b,x):
    return hex3([lerp(u,v,x) for u,v in zip(rgb(a),rgb(b))])
def paint(c):
    if c is None or isinstance(c,dict):return c
    if isinstance(c,str) and ' ' not in c:
        if c in pigments.TUBES:return c
        return '#'+c.lstrip('#')
    if isinstance(c,str):c=c.split()
    return [paint(v) for v in c]
def tint(c,u):return hex3([k+u for k in rgb(c)])
def bilerp(a,b,c,d,x,y):return tone(tone(a,b,x),tone(c,d,x),y)
def lane(x,stops):
    if x<stops[0][0]:return stops[0][1]
    for (lo,a),(hi,b) in zip(stops,stops[1:]):
        if x<hi:return tone(a,b,(x-lo)/(hi-lo))
    return stops[-1][1]

class Bay:
    W,H=1200,760
    def __init__(self,scale=1,ratio=1,paper='8a553b',seed=427163,pitch=318,tooth=.73,model='revigo'):
        self.scale=scale
        self.z=ratio
        self.i=0
        self.n=0
        self.p=Impasto(round(self.W*ratio),round(self.H*ratio),paper='#'+paper,palette=model,
            pitch_um=pitch/ratio,scale=scale,tooth=tooth,steps=4,seed=seed,board=(round(204*ratio),round(156*ratio)),brushes={'m':28*ratio})
        self.R=Random(741)
        self.chosen=[]
    def brush(self,size):
        if isinstance(size,str):
            name=size
            value=float(size[1:])
        else:
            value=size
            name='h%g'%size
        if name not in self.p.brushes:
            self.p.brush(name,max(.1,value*self.z),dict(h='hog',m='mop',f='filbert',s='scumble',r='round',k='blade',b='badger')[name[0]])
        return name
    def fork(self):
        a=object.__new__(Bay);a.__dict__=dict(self.__dict__)
        a.p=self.p.fork()
        a.R=deepcopy(self.R)
        a.chosen=list(self.chosen)
        return a
    def path(self,*xy):
        q=pairs(xy if len(xy)>1 else xy[0])
        return [(float(x)*self.z,float(y)*self.z) for x,y in q]
    def M(self,size,c,*xy,P=(.41,.73,.62,.22),t=0,l=0,d=.91,b=97,u=.0,y=231,S=1,F=1,V=None,
          f=None,w=None,a=0,clean=None,angle=None,take=0,ms=None,span=None):
        name=self.brush(size)
        if isinstance(c,str) and c.startswith('!'):
            c=c[1:] or None
            clean=1
        if clean:self.p.wipe(name,clean)
        path=self.path(*xy)
        if V:ms=max(4,sum(dist(p,q) for p,q in zip(path,path[1:]))*self.p.pitch_um*self.scale/V)
        opt=dict(brush=name,pressure=P,turn=t,lean=l,angle=angle,shear=S,feed=F,scoop=take,tack=a,ms=ms)
        if c:
            args=dict(color=paint(c),amount=d,body=b,medium=u,yield_pa=y,folds=f,parts=w)
            if span is not None:self.p.dip(**args,span=span,brush=name)
            else:opt.update(args)
        self.p.stroke(*path,**opt)
        self.n+=1
        return name
    def G(self,size,rows,**kw):
        for q in rows:
            c,*p=q
            spec=dict(kw)
            if isinstance(p[-1],dict):spec.update(p.pop())
            brush=spec.pop('size',size)
            self.M(brush,c,*p,**spec)
    def show(self,name,box=None,save=False,**opt):
        if save:self.p.save(output/(name+'-journal.json'))
        args=dict(azimuth=238,elevation=53,gloss=.31,fill=.55,radius=19,samples=6)
        args.update(opt)
        if box:args['crop']=tuple(v*self.z*self.scale for v in box)
        with self.p.plate() as p:
            w,h,b=p.pixels(**args)
            im=Image.frombytes("RGB",(w,h),b)
            im.save(output/(name+".png"),compress_level=1)
            if w>1500:im.resize((1200,round(h*1200/w)),Image.Resampling.LANCZOS).save(output/(name+'-sm.png'))
        mark_time(name,self.n,'strokes',self.p.revision,'commands')
    def run(self,part,**kw):
        ctx=dict(globals())
        ctx.update(kw)
        ctx.update(e=self,M=self.M,G=self.G,R=self.R,r=self.R.uniform,p=self.p,z=self.z,dry=self.p.dry)
        path=folder/(part+'.py')
        exec(compile(path.read_text(),str(path),'exec'),ctx)
        self.i+=1
        mark_time(part,self.n)
        return self
    def apply(self,names,**kw):
        for k in names.split():
            self.run(k,**kw)
        return self
    def finish(self,name,**kw):
        self.show(name,save=True,**kw)
        self.p.close()

if __name__=="__main__":
    e=Bay(scale=int(os.getenv("SCALE",1)),ratio=float(os.getenv('RATIO',1)),model=os.getenv('MODEL','revigo'))
    e.apply(' '.join(sys.argv[2:]),mode=int(os.getenv("MODE",0)))
    e.finish(sys.argv[1])
