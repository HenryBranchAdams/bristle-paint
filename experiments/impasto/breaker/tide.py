from math import *
from pathlib import Path
from PIL import Image
import numpy as np,sys
from scipy.ndimage import gaussian_filter as blur
output=Path('work/impasto/trial')
output.mkdir(parents=True,exist_ok=True)
def sat(x):return np.clip(x,0,1)
def mix(a,b,u):return a+(b-a)*u[...,None]
def norm(x,y,z):
    n=np.sqrt(x*x+y*y+z*z)
    return x/n,y/n,z/n
def rgb(s):return np.array(tuple(bytes.fromhex(s)),np.float32)
def swell(x,d,r,mode):
    # Lateral packet crossing a long swell, with a steep rippled face.
    A,B,C,D,E=(
        (3.32,3.72,1.45,3.1,.04),
        (3.71,.2,1.72,1.91,.124),
        (2.61,2.24,3.61,1.7,-.16),
        (4.4,.4,2.8,-1.62,-.17)
    )[mode]
    h=np.zeros_like(x)
    for i,(length,height,offset,direction) in enumerate([
        (29.2,.47,A,E),(18.1,.39,B,.30),(12.7,.21,C,-.55),(10.2,.16,D,.217),
        (5.8,.10,1.85,.73),(4.9,.072,B,-.4),
    ]):
        k=2*pi/length
        phase=(d*cos(direction)+x*sin(direction))*k+offset
        amp=height*(1+.3*np.sin(x*.22-d*.095+i))
        h+=amp*((1-.04*i)*np.sin(phase)-(.12+i*.017)*np.cos(2*phase))
    broad=h.copy()
    for j in range(9):
        base=3.25*.539**j
        amp=.016*base
        # Suppress waves smaller than the angular sampling aperture.
        cutoff=sat((base/(d*.0055+.013)-1)*.35)
        for i in range(4):
            a=r(-1.09,1.38)
            k=2*pi/(base*r(.79,1.18))
            ph=x*k*sin(a)+d*k*cos(a)+r(0,2*pi)
            h+=amp*r(.48,1.09)*np.cos(ph)*cutoff
    return h,broad
class Field:
    def __init__(self,mode=1,F=945,H=2.9,step=1,horizon=316,seed=416):
        self.F=F;self.H=H;self.horizon=horizon
        self.rng=np.random.default_rng(seed)
        self.step=step
        y=np.arange(horizon,670,step,dtype=np.float32)
        self.u=np.arange(0,1200,step,dtype=np.float32)+.5*step
        self.v=y+.5*step
        self.d=np.geomspace(4.7,645,1330,dtype=np.float32)
        self.mode=mode
    def sea(self):
        f=self.F
        u=(self.u[None,:]-600)/f
        d=self.d[:,None]
        x=u*d
        h,broad=swell(x,d,self.rng.uniform,self.mode)
        self.h=h
        z=self.horizon+(self.H-h)*f/d
        slope=np.gradient(h,axis=1)*f/(self.step*d)
        grad=np.gradient(h,self.d,axis=0)-u*slope
        self.grad=grad
        self.slope=slope
        self.z=z
        # A directed shadow from the bulk of the wave.
        az=(728-600)/f; el=(self.horizon-206)/f
        col=(605-600)/f
        sun=norm(az,1,el)
        nx,ny,nz=norm(-slope,-grad,1)
        vx,vy,vz=norm(-u,-1,(self.H-h)/d)
        cosv=sat(nx*vx+ny*vy+nz*vz)
        cosl=sat(nx*sun[0]+ny*sun[1]+nz*sun[2])
        hx,hy,hz=norm(vx+sun[0],vy+sun[1],vz+sun[2])
        # Include finite displacements. Bilinear sweeps advect the
        # silhouette toward the sun, softened by the extent of the sky.
        peak=h[-1].copy()
        occl=np.zeros_like(h)
        for i in range(len(d)-2,-1,-1):
            ds=self.d[i+1]-self.d[i]
            xp=self.u+(az-u[0])*f*ds/self.d[i+1]
            incoming=np.interp(xp,self.u,peak)-el*ds
            occl[i]=np.maximum(0,incoming-h[i])
            peak=np.maximum(h[i],incoming)
        sigma=.064+.044*sat(d/180)
        l= np.exp(-.5*(((hx/hz+slope)/sigma)**2+((hy/hz+grad)/(sigma*.71))**2))
        on=np.exp(-occl*10)*sat(cosl*13+.1)
        sunpath=l*on
        # Painter's value bands. Sky bounce uses the direction
        # reflected by each visible facet, with horizon vignetting.
        rx=2*cosv*nx-vx
        ry=2*cosv*ny-vy
        rz=2*cosv*nz-vz
        a=rx/np.maximum(ry,.12)
        e=rz/np.maximum(ry,.12)
        sky=mix(rgb('67556b'),rgb('8c4e42'),sat(1.07-e*2.7))
        sky=mix(sky,rgb('34384d'),sat((az-a-.081)*5.+e-.12))
        sky=mix(sky,rgb('d9834a'),np.exp(-((a-az)/.37)**2-((e-.1)/.18)**2))
        sky=mix(sky,rgb('ffd684'),np.exp(-((a-az)/.167)**2-((e-.11)/.1)**2))
        horizon=sat((e+.08)*7.25)
        fres=.022+.978*(1-cosv)**5
        face=sat(.245+.88*broad)*(.21+.79*on)
        sea=mix(rgb('101b2d'),rgb('38747a'),face)
        sea=mix(sea,rgb('191e2e'),sat((e-.24)*1.3))
        sea=mix(sea,sky,np.sqrt(fres)*horizon)
        sea=mix(sea,rgb('6d4147'),.69*sat((d-59)/326))
        sea=mix(sea,rgb('544659'),.21*sat((d-21)/94))
        sunpath=np.sqrt(sunpath)
        sunpath+=sat(sat((e+.025)*6)*np.exp(-((e-.112)/.14)**2-((a-az)/.105)**2))*.25*on
        rim= np.exp(-((u-az)/.147)**2)*sat((d-15)/115)
        sea=mix(sea,rgb('da793b'),(sat(d/294)*.45+rim*.41)*sat((a+.17)*5.))
        sea=mix(sea,rgb('ffac50'),sat(sunpath*3.21))
        sea=mix(sea,rgb('fff5b1'),sat((sunpath-.24)*1.86))
        self.sunpath=sunpath
        self.lux=sea
        self.q=dict(z=z,gradient=grad,slope=slope,path=sunpath,lit=on,depth=np.broadcast_to(d,h.shape),height=h,sky=sky,sea=sea)
        return self
    def pick(self):
        # Frontmost water intersection for each viewing direction.
        d0=np.minimum.accumulate(self.z,axis=0)
        ends=self.z==d0
        result={k:[] for k in self.q}
        for j in range(len(self.u)):
            a=np.where(ends[:,j])[0][::-1]
            b=np.interp(self.v,self.z[a,j],np.arange(len(a)))
            ia,ib=np.floor(b).astype(int),np.ceil(b).astype(int)
            left,right=a[ia],a[ib]
            frac=(b-ia).astype(np.float32)
            dep=self.d[left]/self.d[right]
            frac=np.where(dep>1.03,1.,frac)
            for k,X in self.q.items():
                l,r=X[left,j],X[right,j]
                result[k].append(l+(r-l)*(frac[:,None] if l.ndim==2 else frac))
        self.plate={k:np.stack(v,axis=1) for k,v in result.items()}
        return self
    def output(self,name,save=True):
        a=self.plate
        if save:np.savez_compressed(output/(name+'.npz'),**a)
        Image.fromarray(a['sea'].astype('uint8')).save(output/(name+'.png'))
        print(name,flush=True)
        return self
if __name__=='__main__':
    for mode in range(4):
        F=Field(mode,step=float(sys.argv[1])).sea().pick().output('swell'+str(mode),save=len(sys.argv)>2)
