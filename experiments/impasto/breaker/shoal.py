"""Loft a single breaking profile at different times along the reef."""
from pathlib import Path
import numpy as np
from scipy.interpolate import CubicSpline, PchipInterpolator
from scipy.ndimage import gaussian_filter as blur, map_coordinates
from math import *
import os,sys
from PIL import Image,ImageDraw
output=Path('work/impasto/trial')
output.mkdir(parents=True,exist_ok=True)
def ramp(t):
    t=np.clip(t,0,1)
    return t*t*(3-2*t)
def spline(x,t,y):return PchipInterpolator(t,y)(np.clip(x,t[0],t[-1]))
def proj(u,d,h):return np.stack((600+945*u/d,316+(2.9-h)*945/d),axis=-1)
def geom(mode=0,z=1,wind=.65):
    src=np.load(output/'pl6.npz')
    state=src['history']
    time=src['time']
    # u follows the reef and a follows the wave particles.
    nu=round(512*z); nv=round(277*z)
    u=np.linspace(-16,17,nu)[:,None]
    v=np.linspace(.31,6.59,nv)[None,:]
    ux,vy=np.broadcast_arrays(u,v)
    alpha,rel,depth,pivot,offset,timeScale,tipDx=[
       (-32,.82,13.1,-2.38,0,1.,1),
       (-48,.81,12.4,-2.17,.22,1.19,1),
       (-24,.81,13.7,-1.91,-.23,1.11,1.03),
       (-10,.73,12.7,-2.3,.18,1.16,1.11),
       (-36,.78,12.7,-2.36,.15,1.11,.86),
       (-30,.79,12.5,-2.46,.41,1.12,.93),
       (-41,.81,13.56,-2.7,-.66,1.12,1.11),
       (-37,.81,13.2,-2.53,.12,1.,.89),
    ][mode]
    A=radians(alpha)
    # Approach to the eye turns gently along the bar
    theta=A*(1.-.67*ramp((u-1.6)/7))
    tx=np.cos(theta); ty=np.sin(theta)
    x=pivot+np.cumsum(tx,axis=0)*(u[1]-u[0])
    y=depth+np.cumsum(ty,axis=0)*(u[1]-u[0])
    x=x-x[np.argmin(abs(u))]+pivot
    y=y-y[np.argmin(abs(u))]+depth
    local=600+x*945/y
    shape=spline(local,[-500,-110,30,174,279,396,460,527,614,711,806,998,1243,1588],
                    [392,350,321,294,257,219,218,240,282,361,416,453,425,521])
    if mode>=5:
        shape+=spline(local,[-100,141,227,295,327,398,459,484,567,597,648,692,746,800,870,950,1041,1173,1294],[3,13,20,11,0,-15,-5,-3,3,19,6,17,24,28,34,26,19,1,3])
    shape+=3.8*np.sin(2*u+.1)+3.6*np.cos(u*1.05)
    elevation=2.9+(316-shape)*y/945
    # Lagrangian parcels are those of the solver. Advance along
    # the breaker from plunging through overturn to approaching.
    t=3.94-2.04*ramp((u/timeScale+.08+offset)/6.4)
    if mode>=5:
        t-=.55*ramp((-u-.5)/5.5)
    t-=.33*ramp((-u-2.1)/9.)
    t+=.02*np.sin(u*2.34)
    if mode>=5:t+=.044*np.cos(1.34*u)+.055*np.sin(2.2*u+.42)+.012*np.sin(5.2*u+3)
    t=t.clip(.0,time.max())
    A0=state[0,4]
    sample=np.concatenate((state[:,:4,:],state[:,:4,:52]),axis=2)
    sample[:,0,len(A0):]+=2*pi
    def eval(j):
        return map_coordinates(sample[:,j],np.broadcast_arrays(t/time[1],v/A0[1]),order=3,mode='nearest')
    X,Z,U,V=map(eval,range(4))
    # Match height and center while preserving the curls. Shorten the
    # trough where the water shallows on the sand bar.
    zhi=np.max(Z,axis=1,keepdims=True)
    xr=1.04*t+1.165
    scale=(elevation-.38)/zhi
    low=rel*scale/4+.12
    width=3.66*tipDx*(.74+.26*low)
    r=(X-xr)*width
    U0=x+ty*r
    D=y-tx*r
    H=elevation+(Z-zhi)*scale
    # Secondary interactions
    rng=np.random.default_rng(5833)
    h0=H.copy()
    chop=0.
    for f in (1.3,3.2,6.6,12.,23.,47.):
        for j in range(4):
            k=f*rng.uniform(.66,1.23)
            a=rng.uniform(-.72,1.74)
            ph=k*(D*cos(a)+U0*sin(a))+rng.uniform(0,6.28)
            chop+=rng.uniform(.031,.065)*np.sin(ph)/k
    ph=vy*1.62+.13*ux
    height=ramp((H-.71)/2.)+ramp((vy-2.63)/2.31)*.61
    intensity=wind*height
    noisy=0.
    for sc in (1.,.44,.22,.12):
        w=rng.uniform(-pi,pi)
        m=rng.uniform(-pi,pi)
        noisy+=sc*np.sin(ux*3.44/sc+ph*.7/sc+m)*np.sin(ph*2.1/sc+ux*.75/sc+w)
    U0+=.066*intensity*noisy
    D+=.17*intensity*noisy
    H+=intensity*noisy*.109+wind*chop
    if mode>=5:
        # Gusts nibble at the lip. Bend the plume into the wind.
        gust=blur(rng.normal(size=(nu,nv)),(max(.32,1.31*z),max(.37,3.4*z)))*5.4*z
        H+=.092*intensity*gust*ramp((Z-.092)/.36)
        D+=.05*intensity*gust
        U0-=.37*intensity*ramp((Z-.31)/.26)
    G=np.stack([U0,D,H],axis=-1)
    tang=np.gradient(G,axis=1)
    lat=np.gradient(G,axis=0)
    N=np.cross(tang,lat)
    N/=np.maximum(np.linalg.norm(N,axis=-1,keepdims=True),1e-5)
    k=proj(U0,D,H)
    stretch=np.linalg.norm(tang,axis=-1)/(v[0,1]-v[0,0])
    B=(Z-.39)/.25
    velocity=np.hypot(U,V)
    lip=np.exp(-((vy-4.)/.52)**2)*ramp((t-2.)/.68)
    foam=(ramp((velocity-.72)/.57)*.64+.29*ramp(B)+.39*lip)*np.clip(1+noisy*.39,.36,1.24)
    dct=dict(x=U0,d=D,h=H,time=np.broadcast_to(t,U.shape),s=ux,a=vy,n=N,p=k,F=foam,u=U,v=V,jet=lip,stretch=stretch)
    return dct
def plot(name,a):
    draw=Image.new('RGB',(1200,600),'#31293b')
    p=ImageDraw.Draw(draw)
    for i in range(0,len(a['x']),4):
        k=a['p'][i]
        mask=a['d'][i]>.41
        intensity=255*(1-abs((k[0,0]-474)/1260))
        p.line([tuple(u) for u in k[mask]],fill=(56,round(intensity*.74),164))
    for i in range(0,a['a'].shape[1],14):
        k=a['p'][:,i]
        mask=a['d'][:,i]>.41
        p.line([tuple(u) for u in k[mask]],fill='#5585a1')
    for j in [2.51,4.05,5.34]:
        i=np.argmin(abs(a['a'][0]-j)); k=a['p'][:,i]
        mask=a['d'][:,i]>.41
        p.line([tuple(u) for u in k[mask]],fill='#eeb851' if j!=4.05 else '#ff6652',width=2)
    draw.crop((0,110,1040,600)).save(output/(name+'-net.png'))
def write(name,a):
    # Face normals and the source coordinates travel with each ray hit.
    sign=np.stack([a['x'],a['d'],a['h'],a['n'][...,0],a['n'][...,1],a['n'][...,2],
                   a['s'],a['a'],a['F'],a['stretch']],axis=-1)
    with (output/(name+'.mesh')).open('wb') as fp:
        np.array(sign.shape[:2],np.int32).tofile(fp)
        sign.astype('f').tofile(fp)
    np.savez_compressed(output/(name+'.npz'),**{k:v.astype('f') for k,v in a.items()})
if __name__=='__main__':
    for i in sys.argv[1:]:
        d=geom(int(i),z=float(os.getenv('Z',1)),wind=float(os.getenv('WIND',.65)))
        name=os.getenv('PFX','curl')+i
        plot(name,d)
        if os.getenv('WRITE','1')!='0':write(name,d)
