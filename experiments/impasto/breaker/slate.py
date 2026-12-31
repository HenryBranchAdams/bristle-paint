from soundings import *
from scipy.spatial import cKDTree

def fault(x,d,scale,aspect,theta,offset,alpha,rng,amp=1.):
    # Striated shale. A displaced pair of Voronoi sheets gives the
    # lower crevice and the plane cut by the neighbouring fault.
    t=theta+.08*np.sin(x*.72+d)
    u=(np.cos(t)*x-np.sin(t)*(d-6.))/scale
    v=(np.sin(t)*x+np.cos(t)*(d-6.))*aspect/scale
    a,b=u.min(),u.max()
    c,e=v.min(),v.max()
    N=round((b-a+3)*(e-c+3))
    q=np.column_stack([rng.uniform(a-1.5,b+1.5,N),rng.uniform(c-1.5,e+1.5,N)])
    f=cKDTree(q)
    z=np.stack([u,v],axis=-1)
    dist,who=f.query(z,k=2)
    n=who[...,0]
    du,dv=(z-q[n]).transpose(2,0,1)
    edge=(dist[...,1]-dist[...,0])/np.maximum(.1,np.linalg.norm(q[who[...,1]]-q[n],axis=2))
    border=U(edge/.13)
    dx,dy=(rng.standard_normal(size=(2,N))*.17)
    layer=(dx[n]+offset)*du+(dy[n]+alpha)*dv
    layer=np.maximum(layer,-.46)
    layer+=rng.uniform(-.48,.47,N)[n]
    # Break off corners, wear exposed edges
    raw=layer-np.maximum(0,.29-edge)*.94
    color=rng.uniform(-1,1,N)[n]*(.54+.46*border)
    age=fade((raw-.24)*3)
    return raw*scale*amp,color,edge,age

def stone(seed,step=.007,amp=1.0,coarse=1.,bump=1.,angle=-.18,wear=1.,lith=0.,crack=0.,signphase=1.,slope=1.,swing=1.):
    x,d=np.meshgrid(np.arange(-5.2,5.2,step,dtype=float),np.arange(3.6,8.8,step,dtype=float))
    rng=np.random.default_rng(seed)
    base=rock(x,d,crest=-.61,amp=.37/(1+lith),reefs=1)
    sign=np.tanh(x*1.42)
    tilt=.38*slope*sign*x-d*.184*swing
    # Bands of hard rock tilted towards the camera. Each layer has a
    # gentler dip than the whole, with split vertical bedding planes.
    theta=(base-tilt)*(3.29+.59*sign)+signphase*.36
    lip=theta-np.floor(theta)
    base+=lith*(.53-lip)*(.161+.032*sign)
    T=sign*x*.81+d*.43+base*.11+.05*np.sin(x*1.2+d*.87)
    for i,step0 in enumerate([.293,.659,.891]):
        sep=abs(np.sin((T+step0)*pi/(.51+i*.328)))
        base-=crack*(.069+.013*i)*np.maximum(0,1.-sep/(.16+.051*i))
    base=blur(base,.008/step)
    lite=0.
    edge=0.
    terrain=base
    t=angle
    for a,b,j,r,s,z in [(.72,1.83,t,.21,.24,.276*coarse),(.394,2.43,t-.14,-.11,.14,.167),(.18,1.67,t+.41,.26,-.12,.197),(.093,2.13,t+.1,.21,.05,.146),(.047,2.6,t,.16,-.05,.089)]:
        raw,tint,joint,age=fault(x,d,a,b,j,r,s,rng)
        terrain=terrain+z*raw*amp
        lite=lite+(.21+a)*tint
        edge+=z*fade((.32-joint)/.35)
    mineral=blur(rng.normal(size=x.shape),1.)
    terrain=blur(terrain,wear*.0054/step)
    rockface=terrain.copy()
    terrain+=.0032*mineral*bump
    return x,d,terrain,rockface,lite+.46*np.cos(3.7*theta),edge

def flood(x,d,terrain,seed,step,load=.017,steps=144):
    # Gradually allow a shallow cover to drain from every high point.
    # Only a fraction spills per step. A band of runnels remains
    # after the trailing edge has withdrawn.
    xx=x.shape[0];yy=x.shape[1]
    w=World('back9').go(14)
    level=w.at(w.level,x,d)
    depth=w.at(w.h,x,d)
    dry=1.-fade((depth-.008)/.16)
    rng=np.random.default_rng(seed)
    initial=load*np.maximum(.16,1.+blur(rng.normal(size=x.shape),12)*15)
    height=terrain.astype('f')
    z=height+initial.astype('f')
    loss=0
    for i in range(steps):
        dh=np.minimum(z[1:,:]-height[1:,:],np.maximum(height[:-1,:]-z[:-1,:],z[1:,:]-z[:-1,:]))*.224
        dw=np.minimum(z[:,1:]-height[:,1:],np.maximum(height[:,:-1]-z[:,:-1],z[:,1:]-z[:,:-1]))*.224
        z[1:,:]-=dh;z[:-1,:]+=dh
        z[:,1:]-=dw;z[:,:-1]+=dw
    print('pooling: height error',float((z-height-initial).mean()),'depth 90,99p',np.percentile(z-height,[90,99]).round(5),flush=True)
    return z,z-height,depth,level

def wet_geometry(n=2290,step=.007,load=.012,**kw):
    x,d,t,g,lite,edge=stone(n,step,**kw)
    wet,h,depth,swash=flood(x,d,t,n+2,step,load)
    # A very thin film changes the normal even where it is
    # hydrodynamically negligible.
    water=fade((depth-.006)/.075)*fade((swash-t)/.046)
    water=np.maximum(water,fade((d-8.14)/.34))
    level=wet+np.maximum(0,swash-wet)*water
    return x,d,dict(level=level,stone=t,wet=wet,rim=h,tint=lite,edge=edge,water=water)

def observe(x,d,fields,n=1200,m=279,lo=481,hi=760,fl=945):
    step=x[0,1]-x[0,0]
    level=fields['level']
    def at(T,xs,ds):
        return map_coordinates(T,[(ds-d[0,0])/step,(xs-x[0,0])/step],order=1,mode='nearest')
    px=np.arange(n)*1200/n
    py=np.arange(m)*(hi-lo)/m+lo
    u=np.linspace(d[0,0],d[-1,0],1183)
    depth=np.broadcast_to(u,(n,len(u)))
    xs=depth*(px[:,None]-600)/fl
    bottom=at(level,xs,depth)
    height=316.+(2.9-bottom)*fl/depth
    nearest=np.minimum.accumulate(height,axis=1)
    dest=np.empty((m,n))
    for i in range(n):
        j=np.searchsorted(-nearest[i],-py).clip(1,len(u)-1)
        a=height[i,j-1];b=height[i,j]
        dest[:,i]=u[j-1]+(u[j]-u[j-1])*U((a-py)/np.maximum(.0001,a-b))
    X,Y=np.meshgrid(px,py)
    Ux=dest*(X-600)/fl
    D=dest
    sample=lambda q:at(q,Ux,D)
    world={k:sample(v) for k,v in fields.items()}
    world.update(x=Ux,d=D,X=X,Y=Y)
    # Normals and effective slope variance at several lengths.
    for id,z in [('high',0.),('mid',.014),('slow',.061)]:
        h=blur(level,z/step) if z else level
        sy,sx=np.gradient(h,step)
        N=normalize(np.stack([-sample(sx),-sample(sy),np.ones_like(D)],axis=-1))
        world[id]=N
    H=world['level']
    V=normalize(np.stack([-Ux,-D,2.9-H],axis=-1))
    world['view']=V
    sun=normalize(np.array([.18,1,.139]))
    world['sun']=sun
    occl=0
    for j in range(8):
        theta=j*pi/4.
        hor=0.
        for r in np.geomspace(.025,.82,9):
            h=at(level,Ux+r*cos(theta),D+r*sin(theta))
            hor=np.maximum(hor,(h-H)/r)
        occl+=hor/np.sqrt(1+hor*hor)
    world['occl']=U(1.-occl/8)
    shade=0
    for r in np.geomspace(.015,1.98,21):
        h=at(level,Ux+r*sun[0],D+r*sun[1])
        shade=np.maximum(shade,(h-H)/r-sun[2])
    world['vis']=1-fade(shade/.14)
    return world

def render(w,power=1.,shine=1.,cold=.67):
    x,d,Y,H,V,S=w['x'],w['d'],w['Y'],w['level'],w['view'],w['sun']
    lamp=w['vis']
    lit=.15+.85*fade((x+2.62)/3.2)
    N=w['high']
    D=w['mid']
    M=w['slow']
    sky=w['occl']
    vein=w['tint']
    tone=U(.47+.28*vein-.17*N[...,0]-.13*np.cos(1.82*d+3.76*x))
    stone=mix([.0028,.0038,.0094],[.030,.0097,.0185],tone)
    stone*=lum(.31+.29*N[...,2]+.77*sky*sky)
    stone*=lum(.94- np.minimum(.59,w['edge']*.96))
    stone+=lum(U(dot(N,S))**.7*lamp*(.12+.83*lit)*sky)*[.159,.055,.013]
    # The reflected arch, the storm front, the warm slot of the sky.
    stone+=lum(sky*U(.05+(-.57*D[...,1]+.86*M[...,2]-.22*M[...,0]))**1.6)*[.0019,.0099,.025]
    stone+=lum(U(dot(N,normalize(np.array([.3,-.65,.77]))))**3*U(-vein+.56)*sky)*[.003,.019,.033]
    total=0.
    for n,blend,sharp in [(N,.56,1.),(D,.32,.53),(M,.12,.11)]:
        a=U(dot(n,V))
        R=lum(2*a)*n-V
        sx,sy,up=R.transpose(2,0,1)
        facing=U(dot(R,S))
        f,ray=refract(w,n,V)
        hut=np.exp(-((sx+.13)/.65)**2)
        peak=.69*np.exp(-((sx+.25)/.36)**2)+.19
        open_water=fade((up-peak)/.13)
        warm=U((.38*lit+.13)*(.46+.64*sy))
        deep=mix([.015,.041,.093],[.032,.107,.093],U(.41+.74*sy))
        water=mix(deep,[.22,.37,.36],np.exp(-((up-peak)/.21)**2)*hut*U(sy))
        storm=mix([.033,.133,.293],[.27,.144,.215],warm)
        skycolor=mix(storm,[1.6,.46,.11],lit*np.exp(-((up-.32)/.35)**2)*sy.clip(0,1)**.82)
        exposed=fade((up+.12)/.48)
        skycolor=mix(water,skycolor,exposed)
        flash=lit*(2.87*facing**(225*sharp)+.78*facing**(41*sharp)+27.4*facing**(1183*sharp))
        warmhit=lum(flash*lamp**.72)*[2.1,.68,.17]
        total+=lum((f**.85)*sky**1.21*U(a/.17)*blend)*(skycolor*cold*1.37+warmhit*shine)
    # Each sheltered pocket holds a slightly different amount of wash.
    sheen=(.62+1.23*fade(w['rim']/.009))
    final=stone+total*lum(sheen)
    v=dot(N,S)
    srgb=(1.-1./(1+power*final))**.484*255
    return dict(rgb=srgb.astype('f'),spec=(1.-1./(1.+total))**.48*255,mask=1-w['water'],height=H,
                pitch=dot(N,S),n=N,edge=w['edge'],glance=U(dot(N,V)),vis=lamp,film=w['rim'])

def study(tag,save=0,power=1.,shine=1.,**kw):
    world=observe(*wet_geometry(**kw))
    z=render(world,power=power,shine=shine)
    raw=z['rgb']
    vals=raw[z['mask']>.4]
    print('shade',np.round(np.percentile(vals,[5,30,50,65,80,90,95,97,99,99.8],axis=0),1).T)
    comp=mix([76,88,111],raw,z['mask'])
    Image.fromarray(comp.clip(0,255).astype('uint8')).save(output/(tag+'.png'))
    if save:np.savez_compressed(output/(tag+'.npz'),**{k:v.astype('f') for k,v in z.items()})
if __name__=='__main__':
    opts={k:float(v) for k,v in (arg.split('=') for arg in sys.argv[2:])}
    if 'n' in opts:opts['n']=int(opts['n'])
    study(sys.argv[1],**opts)
