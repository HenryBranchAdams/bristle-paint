"""Reference geometry for the breaker.
Irrotational gravity wave in deep water. Periodic Cauchy dipole
(Baker and Xie, 2011, eq. 2.1). Integrate Bernoulli on moving markers
instead of differentiating the layer density. Stop before jet impact.
"""
from pathlib import Path
from math import pi
import numpy as np
from numpy.fft import fft,ifft,fftfreq
from scipy.interpolate import CubicSpline
from time import perf_counter
from PIL import Image,ImageDraw
import sys
output=Path('work/impasto/trial')
output.mkdir(parents=True,exist_ok=True)
class Wave:
    def __init__(self,n=192,amp=.53,flow=1.,center=3.4,stretch=.69,pulse=0):
        self.n=n
        self.k=fftfreq(n,d=1/n)
        self.k[n//2]=0.
        self.filt=np.exp(-44*(np.abs(fftfreq(n)*2)**20))
        self.alpha=p=2*pi*np.arange(n)/n
        x=p-stretch*np.sin(p-center)
        y=amp*np.cos(x)
        phi=amp*np.sin(x)*flow
        if pulse:
            phi+=pulse*np.sin(2*x+.61)
        self.state=np.stack((x,y,phi))
        self.labels=x.copy()
        self.t=0
        self.time=[]
        self.hist=[]
        self.steps=0
        self.ident=np.eye(n)
        self.index=np.diag_indices(n)
        self.arg=(p[:,None]-p[None,:])*.5
        self.arg[self.index]=pi/2
        self.cot=np.cos(self.arg)/np.sin(self.arg)
        self.cot[self.index]=0
    def difference(self,x):
        return ifft(1j*self.k*fft(x))
    def hilbert(self,x):
        return ifft(-1j*np.sign(self.k)*fft(x)).real
    def solve(self,m):
        # Evaluate complex velocity from the harmonic conjugate.
        x,y,f=m
        w=x+1j*y
        wp=1+self.difference(w-self.alpha)
        wpp=self.difference(wp)
        # cot((w_i - w_j)/2) = i (z_i+z_j)/(z_i-z_j),
        # using z=exp(i w) instead of complex trigonometry on n^2 pairs
        z=np.exp(1j*w)
        denom=z[:,None]-z[None,:]
        denom[self.index]=1
        C=(z[:,None]+z[None,:])*(1j*wp)[None,:]/denom
        C[self.index]=-wpp/wp
        # Solve a second-kind, real, dense Fredholm equation. The
        # periodic singular part is transformed with the exact Hilbert
        # multiplier so Nyquist noise cannot drift along the free surface.
        A=C.imag/self.n+self.ident
        mu=np.linalg.solve(A,2*f)
        psi=-.5*((C.real-self.cot)@mu/self.n+self.hilbert(mu))
        u=(self.difference(f+1j*psi)/wp).conj()
        return np.stack((u.real,u.imag,.5*np.abs(u)**2-y))
    def energies(self,st=None):
        x,y,f=s=self.state if st is None else st
        ux=self.difference(x-self.alpha).real+1
        uy=self.difference(y).real
        u,v,_=self.solve(s)
        return np.mean(y*ux),.5*np.mean(y*y*ux+f*(v*ux-u*uy))
    def advance(self,dt):
        m=self.state
        a=self.solve(m)
        b=self.solve(m+a*(dt*.5))
        c=self.solve(m+b*(dt*.5))
        d=self.solve(m+c*dt)
        z=m+(a+2*b+2*c+d)*(dt/6)
        z[0]-=self.alpha
        z=ifft(fft(z)*self.filt).real
        z[0]+=self.alpha
        self.state=z;self.steps+=1;self.t+=dt
    def capture(self):
        a=self.solve(self.state)
        self.hist.append(np.vstack((self.state[:2],a[:2],self.labels)))
        self.time.append(self.t)
    def run(self,tstop,dt=.023,debug=True):
        start=perf_counter()
        self.capture()
        E=self.energies()[1]
        for n in range(ceil(tstop/dt)):
            self.advance(dt)
            self.capture()
            if debug and n%10==9 or self.t>=tstop:
                x,y,f=self.state
                z=x+1j*y
                t=1+self.difference(z-self.alpha)
                radius=np.abs(t)**3/(np.abs((np.conjugate(t)*self.difference(t)).imag)+1e-12)
                volume,energy=self.energies()
                print('t %.3f, mass %g, dE %.3g, top %.3f %.3f, R %.4f, min tangent %.3f speed %.3f'%
                    (self.t,volume,energy/E-1,x[y.argmax()],y.max(),radius.min(),t.real.min(),np.abs(t).min()),flush=True)
                if not np.isfinite(energy) or energy<E*.81 or energy>E*1.21:break
        print(self.steps,'steps in %.2fs'%(perf_counter()-start),flush=True)
        return self
    def save(self,name):
        np.savez_compressed(output/(name+'.npz'),history=self.hist,time=self.time)
        return self
from math import ceil
def look(name):
    a=np.load(output/(name+'.npz'))
    t=a['time']
    m=a['history']
    draw=Image.new('RGB',(948,523),'#202334')
    p=ImageDraw.Draw(draw)
    us=np.arange(.2,1.01,.1)
    for i in range(9):
        idx=min(len(t)-1,round((len(t)-1)*us[i]))
        x,y=m[idx,:2]
        k=y.argmax()
        l=i%3*316;h=i//3*174
        c=x[k]
        p.text((l+5,h+6),'%.2f'%t[idx],fill='#fffddc')
        for j in range(len(x)-1):
            if abs(x[j]-c)<1.17 and abs(y[j])<.94:
                p.line([(l+156+124*(X-c),h+105-112*Y) for X,Y in zip(x[j:j+2],y[j:j+2])],fill='#7acfb6',width=2)
    draw.save(output/(name+'.png'))
if __name__=='__main__':
    name=sys.argv[1]
    wave=Wave(*([int(sys.argv[4])]+list(map(float,sys.argv[5:])) if len(sys.argv)>4 else []))
    wave.run(*map(float,sys.argv[2:4])).save(name)
    look(name)
