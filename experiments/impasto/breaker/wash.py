from pathlib import Path
import numpy as np
from scipy.ndimage import gaussian_filter as blur,map_coordinates
import sys,os,subprocess,ctypes as ct
from PIL import Image
from math import *
from time import perf_counter
folder=Path(__file__).parent
output=Path('work/impasto/trial')
output.mkdir(parents=True,exist_ok=True)
def sweep(bed,initial,dx=.04,n=18,span=.065,f=1.14,friction=.026,life=2.2,outer=True):
    source=folder/'swash.cpp'
    lib=output/'swash.dylib'
    if not lib.exists() or lib.stat().st_mtime<source.stat().st_mtime:
        subprocess.run(['c++','-std=c++17','-ffp-contract=fast','-O3','-shared','-fPIC',str(source),'-o',str(lib)],check=True)
    point=np.ctypeslib.ndpointer(np.float32,flags='C_CONTIGUOUS')
    I=ct.c_int;F=ct.c_float
    fn=ct.CDLL(str(lib)).wash
    fn.argtypes=[I,I,F,point,point,I,F,F,F,F,F,point,ct.c_void_p]
    h,w=bed.shape
    frames=np.empty((n,h,w,4),'f')
    error=np.zeros(n)
    code=fn(w,h,dx,np.ascontiguousarray(bed,'f'),np.ascontiguousarray(initial,'f'),n,span,outer,f,friction,life,frames,error.ctypes.data)
    assert code>0 and np.isfinite(frames).all()
    print('iterations',code,'elapsed',round(span*n,2),'s, max mass error m3',max(abs(error))*dx**2)
    return frames
def rock(x,y,crest=0,seed=8264,amp=1,reefs=0):
    rng=np.random.default_rng(seed)
    base=-1.28+.067*(8-y)+.23*np.cos(.84*x-.7*y)+.06*np.sin(3*x+1.5*y)
    def slab(cx,cy,z,A,W,L,p,q,t,s=.7):
        # Jointed slate, inclined along strike, bevelled on four sides.
        a=radians(A)
        u=(x-cx)*cos(a)+(y-cy)*sin(a)
        v=(y-cy)*cos(a)-(x-cx)*sin(a)
        t0=(u+v*.32)
        h=z+u*p+v*q
        h-=np.maximum.reduce([np.zeros_like(u),(t0-W)*t,(v-L)*(t+s),(-W-t0)*t,(-v-L)*(t+s),(.75*(u+v)-.63*(W+L))*t])
        return h
    left=np.maximum.reduce([
        slab(-4.12,6.6,1.32,-10,1.4,.93,-.47,.35,1.76),
        slab(-3.16,6.2,.83,-19,1.26,.53,-.73,.24,1.7),
        slab(-2.67,6.61,.63,-21,.71,.47,-.53,-.14,1.86),
        slab(-3.51,7.61,.49,4,.79,.47,-.29,.04,2.2),
        slab(-2.27,6.34,.43,-16,.39,.38,-.36,.21,2.84),
        slab(-2.65,5.53,1.07,1,1.16,.4,-.43,.35,2.37),
        slab(-4.68,8.4,.47,-29,1.13,.31,-.18,.06,2.36),
    ])
    right=np.maximum.reduce([
        slab(3.65,5.44,.98,12,2.27,.83,.37,.35,2.12),
        slab(3.27,5.98,.66,22,1.51,.53,.33,.18,1.86),
        slab(4.25,6.33,1.18,31,1.03,.97,.45,.15,2.72),
        slab(3.52,7.04,.66,15,.75,.37,.51,-.11,2.25),
        slab(2.76,6.77,.37,8,.73,.33,.57,-.27,3.46),
        slab(3.21,7.87,.18,6,.27,.38,-.34,.21,3.3),
    ])
    if reefs:
        right=np.maximum.reduce([
            slab(3.21,5.61,1.17,9,3.2,.84,.19,.03,2.24),
            slab(2.77,5.96,.83,16,1.98,.59,.21,.13,2.91),
            slab(3.54,6.55,.97,14,1.23,.76,.26,.25,2.23),
            slab(3.44,7.18,.62,18,1.03,.43,.21,-.09,3.05),
            slab(2.04,6.54,.6,4,.42,.34,.36,.24,2.76),
            slab(3.43,7.85,.31,7,.53,.41,.39,.37,2.7),
        ])
        left=np.maximum.reduce([
            slab(-4.61,6.43,1.14,-12,1.46,.73,-.52,.14,2.18),
            slab(-3.36,6.7,.92,-15,1.67,.74,-.52,-.14,2.64),
            slab(-2.64,6.21,.82,-23,1.25,.63,-.77,-.17,2.06),
            slab(-3.27,5.71,1.03,-9,1.25,.4,-.47,.24,2.34),
            slab(-3.95,7.47,.61,-8,.67,.32,-.61,-.19,3.06),
        ])
    low=np.maximum.reduce([slab(-1.7,5.4,-.07,-13,.74,.61,-.24,.14,2.23),
                          slab(.46,5.8,.09,21,.54,.48,.23,.14,2.12),
                          slab(-1.65,8.23,-.51,-8,.92,.39,-.34,.18,1.2)])
    ice=0.
    for scale in [2,4,8,16,32,64]:
        for j in range(4):
            ang=rng.normal(.12,.58)
            freq=scale*rng.uniform(1,1.59)
            amp0=rng.uniform(.027,.079)*(2/scale)**.83
            ice=ice+amp0*np.sin((np.cos(ang)*x+np.sin(ang)*y)*freq+rng.uniform(0,8))
    return np.maximum.reduce([base,left+crest,right+crest,low])+ice*amp

def start(dx=.04,variant=0,phase=0,mult=1,**kw):
    x,y=np.meshgrid(np.arange(-9,9,dx),np.arange(2,14,dx))
    z=rock(x,y,**kw)
    phi=phase+np.sin(3.61*x+2.1*y)*.27+np.cos(1.79*x-3.27*y)*.22
    def bell(X,A):return np.exp(-(X/A)**2)
    incoming=bell(y-11.8-.45*x-.36*np.sin(x*1.66)-phi*.33,.74)*.9
    crash=bell(x+3.4,1.37)*bell(y-9.46-.29*x-.28*np.sin(x*2.18),.66)
    across=bell(y-7.3+.32*x+phi*.45,.58)
    back=bell(y-5.7-.61*x+phi*.4,.48)
    if variant==1:
        incoming=bell(y-11.4-.63*x-.26*np.sin(x*2.74)-phi*.39,.94)*.71
        crash=bell(x+3.88,2.05)*bell(y-9.76-.06*x-.13*np.sin(x*4.63),.77)
        across=bell(y-7.94+.28*x+phi*.33,.49)
        back=bell(y-5.54-.44*x+phi*.23,.4)
    if variant==2:
        incoming=bell(y-11.72+.36*x-.18*np.sin(x*2.7)-phi*.32,.69)*.72
        crash=bell(x+4.7,2.7)*bell(y-10.33-.32*x-.13*np.sin(x*4.45),.63)
        across=bell(y-9.14+.57*x+phi*.25,.57)
        back=bell(y-6.11-.28*x+phi*.38,.54)
    if variant==3:
        incoming=bell(y-11.05-.23*x-.24*np.sin(2.78*x)-.52*phi,.57)*.85
        crash=bell(x+3.8,2.13)*bell(y-10.05-.27*x+.17*np.sin(2.54*x),.91)
        across=bell(y-8.46+.58*x+phi*.51,.74)
        back=bell(y-5.61-.48*x+phi*.59,.49)
    s=.093*np.sin(-2.6*x+3.2*y+phi)+.135*np.cos(1.46*y+1.06*x)
    elev=-.22+(.75*incoming+.65*crash+.39*across+.29*back+s)*mult
    h=np.maximum(0,elev-z)
    u=1.16*incoming+1.83*crash-1.39*across+.21*np.cos(2*y)
    v=-2.49*incoming-3.47*crash-1.26*across+1.84*back+.31*np.cos(3.2*x-1.7*y)+.19
    foam=h*(.18+.82*crash+.46*incoming+.55*back+.48*across)
    return x,y,z,np.stack([h,h*u*mult,h*v*mult,foam],axis=-1)
def test():
    x,y,z,a=start(.07)
    c=np.maximum(0,.21-z)
    a=np.stack([c,c*0,c*0,c*.5],axis=-1)
    frames=sweep(z,a,dx=.07,n=10,span=.1,outer=False)
    print('lake',np.max(abs(frames[-1,...,0]-c)),np.max(abs(frames[-1,...,1:3])))
    x,y,z,a=start(.07)
    frames=sweep(z,a,dx=.07,n=15,span=.08,outer=False)
    print('dam',frames[...,0].min(),np.max(abs(frames[...,1:3])))
def write(tag,dx=.059,n=18,span=.062,**kwargs):
    t0=perf_counter()
    x,y,z,a=start(dx,**kwargs)
    frames=sweep(z,a,dx=dx,n=n,span=span)
    print('seconds',round(perf_counter()-t0,3))
    np.savez_compressed(output/(tag+'.npz'),rock=z.astype('f'),dx=dx,frames=frames,span=span)
if __name__=='__main__':
    if sys.argv[1]=='test':test()
    else:write(sys.argv[1],variant=int(sys.argv[2]),**{k:float(v) if k!='n' else int(v) for k,v in (s.split('=') for s in sys.argv[3:])})
