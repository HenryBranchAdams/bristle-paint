"""Turbulent drift on a material coordinate patch. Periodic surface tracers
can concentrate because the third, normal velocity gradient is missing."""
import numpy as np, ctypes as ct,sys,os,subprocess
from scipy.ndimage import gaussian_filter as blur, map_coordinates
from scipy.fft import fft2, ifft2
from PIL import Image
from pathlib import Path
from time import perf_counter
folder=Path(__file__).parent
output=Path('work/impasto/trial')
output.mkdir(parents=True,exist_ok=True)
def velocity(n,c,seed,f0,f1,decorrelation):
    rng=np.random.default_rng(seed)
    y,x=np.mgrid[:n,:n]
    x,y=np.fft.fftfreq(n)[x]*n,np.fft.fftfreq(n)[y]*n
    k=np.maximum(1,np.sqrt(x*x+y*y))
    # Equal log shells roll off as k^(-2/3) in 2D. Apodize both cutoffs.
    spectrum=k**(-8/3)*np.exp(-(f0/k)**4-(k/f1)**4)
    spectrum[0,0]=0.
    spec=np.sqrt(spectrum/spectrum.sum()/n**2)*n**2
    def basis():
        a,b=fft2(rng.normal(size=(2,n,n)))
        a*=np.sqrt(1-c); b*=np.sqrt(c)
        return np.stack([a*y+b*x,-a*x+b*y],axis=2)*(1j*spec/k)[...,None]
    u=basis(); v=basis()
    lam=decorrelation*2*np.pi*f0*(k/f0)**(2/3)
    def vel(t):
        a=np.cos(lam*t); b=np.sin(lam*t)
        return ifft2(u*a[...,None]+v*b[...,None],axes=(0,1)).real.astype('f')
    return vel
def move(name,c=.42,seed=84,lo=4,hi=43,span=.136,drift=.71,grids=256,samples=1536,it=112):
    vel=velocity(grids,c,seed,lo,hi,drift)
    traj=folder/'tracers.cpp'; lib=output/'tracers.dylib'
    if not lib.exists() or traj.stat().st_mtime>lib.stat().st_mtime:
        subprocess.run(['c++',str(traj),'-std=c++17','-O3','-ffast-math','-shared','-fPIC','-o',str(lib)],check=True)
    fp=ct.CDLL(str(lib)).move
    fp.argtypes=[np.ctypeslib.ndpointer(np.float32,flags="C_CONTIGUOUS"),ct.c_int,np.ctypeslib.ndpointer(np.float32,flags="C_CONTIGUOUS"),ct.c_int,ct.c_float]
    fp.restype=None
    rng=np.random.default_rng(seed+41267)
    pts=(np.mgrid[:samples,:samples][::-1].transpose(1,2,0).reshape((-1,2))+rng.random((samples*samples,2)))/samples
    pts=np.ascontiguousarray(pts,dtype='f')
    t0=perf_counter()
    frames=[]
    for k in range(it):
        u=np.ascontiguousarray(vel((k+.5)*span/it))
        if k==0:
            grad=np.gradient(u,axis=(0,1))
            print('rms',np.sqrt(np.mean(u*u)*2),'C',np.sum((grad[0][:,:,1]+grad[1][:,:,0])**2)/np.sum(np.array(grad)**2))
        fp(u,grids,pts,len(pts),span/it)
        if (k+1) in (it//4,it//2,3*it//4,it):
            ix=(pts*samples).astype('i')%samples
            d=np.bincount(ix[:,1]*samples+ix[:,0],minlength=samples*samples).reshape((samples,samples))
            frames.append(d.astype(np.uint16))
    print('elapsed',round(perf_counter()-t0,2),'mean',frames[-1].mean(),'max',frames[-1].max(),flush=True)
    np.savez_compressed(output/(name+'.npz'),frames=frames)
    density=blur(np.block([[frames[0],frames[1]],[frames[2],frames[3]]]).astype('f'),2.75,mode='wrap')
    paper((density**1.42)*.42).resize((1056,1056),Image.Resampling.LANCZOS).save(output/(name+'.png'))
def paper(d):
    return Image.fromarray(np.array([11.,26.,39.],dtype='uint8')+((1-np.exp(-d))[...,None]*[239,211,193]).astype('uint8'))
def projection(name,i,scale=8.0,reach=4.0,shear=0,rx=0,ry=0):
    from ebb import inner
    arr=np.load(output/(name+'.npz'))['frames'][i].astype('f')
    y,x=np.mgrid[125:575,:822]
    col,heights,theta,data=inner(x,y)
    a=data[...,10];u=data[...,9]
    rate=arr.shape[0]/scale
    q=((a*reach+ry)*rate,(u+a*shear+rx)*rate)
    cover=map_coordinates(blur(arr,1.83,mode='wrap'),q,order=1,mode='grid-wrap')
    return cover*(heights>2)*(a<=4.07),data
def diagnostic(name,key=None,**args):
    if key is None:key=name
    for i in range(4):
        d,_=projection(name,i,**args)
        paper(d**1.55*.235).save(output/(key+'-wave'+str(i)+'.png'))
if __name__=='__main__':
    name=sys.argv[1]; a=[float(x) for x in sys.argv[2:]]
    if len(a)>1:a[1]=int(a[1])
    move(name,*a)
    diagnostic(name)
