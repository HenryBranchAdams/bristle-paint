"""A light study of wind stripping water off the curling sheet.
Launch spray from moving material points. Carry clouds of it through
a gust field. Bin by sun depth and estimate volume attenuation on
the way to the eye. The positions and tangents guide paint gestures.
"""
from ebb import *
from scipy.ndimage import gaussian_filter, map_coordinates
art=np.load(output/'curl6.npz')
S,A=art['s'][:,0],art['a'][0]
coords=np.stack([art[k] for k in ('x','d','h','u','v','F','jet')],axis=0)
def lookup(s,a):
    x=(s-S[0])/(S[1]-S[0])
    y=(a-A[0])/(A[1]-A[0])
    return np.stack([map_coordinates(row,[x,y],order=1) for row in coords],0)
def pencil(s,a,phase):
    streaks=.4*np.sin(phase*1.1+s*2.17+a*3)+.26*np.sin(1.8*phase+s*5.41-a*5.73+1.37)
    for i,k in enumerate([7.81,16.32,27.7,41.1,74.5]):
        streaks+= (.26-.022*i)*np.cos(k*(s+.4*a)+phase+i)*np.sin(k*(a-.71*s)+phase+i*2)
    return streaks
def vort(x, y, seed):
    rng=np.random.default_rng(seed)
    a=0
    for i,k in enumerate([.86,1.96,3.6,7.3,14.9,29.6,53.,102.,202.]):
        g=rng.normal(0,[.36,.33,.26,.22,.18,.166,.124,.124,.08][i],(321,416))
        a+=map_coordinates(g,(x*k,y*k),mode='grid-wrap',order=3)
    return a
def paths(mode=0,origin=0,nu=4200,ns=44,seed=6):
    # Four regions: tail of horizontal breaker, compact falling tongue,
    # upward gusts and a secondary wave hitting the rocks.
    rng=np.random.default_rng(seed+origin+mode*8)
    r=rng.uniform;g=rng.normal
    s=r(-6,5,nu)
    a=r(2.6,4.08,nu)
    if origin==0:
        # Clinging foam inside the curl.
        s=r(-2.9,4.75,nu)
        a=r(2.64,4.21,nu)
        pull=vort(s*.91+a*.62,a*3.3,41)+pencil(s,a,1.46)*.21
        weight=(.31+.69*np.sin(s*2.8+.91*a+pull)**2)*ramp((2.46-s+pull*.73)/1.52)
        weight+=.48*ramp((a-3.55)/.38)*ramp((4.38-s)/1.11)
        weight*=ramp((a-2.57)/.43)
        weight+=.13*ramp((2.94-a)/.39)*ramp((3.3-s)/2.3)
        weight*=ramp((pull+.37)/.91)
        weight*=.87
        age=r(.0,.11,nu)
    elif origin==1:
        # Launch on a curling flow, not normal to the ground.
        s=r(.14,4.79,nu)
        a=r(3.42,4.18,nu)
        pull=vort(s,a*1.8,99)+pencil(s,a,1.6)*.31
        weight=ramp((3.22-s+.42*pull)/1.13)*ramp((pull+.26)/.68)
        weight*=.26+.81*np.cos(s*3.2+.8+pull*.96)**2
        age=r(0,.46,nu)**1.18
    elif origin==2:
        s=r(-5.8,5.35,nu)
        a=r(2.21,3.13,nu)
        pull=vort(s,a,12)+pencil(s,a,2.46)*.28
        weight=ramp((5.14-s+pull*.34)/1.78)*ramp((pull+.31)/.69)
        weight*=.13+1.52*np.sin(2.11*s+2.73*a+pull*1.36)**2
        age=r(0,.81,nu)**1.71
        weight*=np.exp(-age*5.84)*.69
    else:
        s=r(-1.33,1.31,nu)
        a=r(3.14,3.5,nu)
        pull=vort(s,a,68)+pencil(s,a,3)*.61
        weight=ramp((pull+.61)/.73)*(.56+.52*np.cos(s*5+1)**2)
        age=r(0,.74,nu)**1.45
        weight*=np.exp(-age*5)
    # Subdivide larger turbulent parcels into daughter droplets in
    # two generations. Give neighbors similar velocity and age.
    if mode>=3:
        if origin==2:
            hotspot=.52*np.exp(-((s+2.64)/.39)**2)+np.exp(-((s+.24)/.47)**2)+.92*np.exp(-((s-.97)/.31)**2)+.69*np.exp(-((s-2.24)/.38)**2)
            weight*=.14+3.72*hotspot
            age+=np.maximum(0,.18*vort(s,a*.34,339))
        if origin==1:
            weight*=.48
        if origin==0:
            weight*=1.23
        if origin==3:
            weight*=.39+np.clip((1.31-s)/1.29,0,1)*.86
    branches=nu
    def cascade(x,k):
        return np.repeat(x,k,axis=0)
    s,a,weight,age,pull=[cascade(v,4) for v in (s,a,weight,age,pull)]
    s+=g(0,.044,len(s))
    a+=g(0,.027,len(s))
    age=np.maximum(0,age+g(0,.021,len(age)))
    x,d,h,u,v,F,J=lookup(s,a)
    b=np.interp(s,[.73,2.18,5.78],[-.75,-.72,-.43])
    vx=5.2*u*np.sin(b)
    vy=-5.2*u*np.cos(b)
    vz=5.3*v
    if origin==2:
        gust=pencil(s,a,3.42)*.84+.62*np.sin(s*1.31)
        vx*=.36
        vy*=.46
        vz=vz*.3+2.9+1.56*gust+1.7*np.sin(s*3.48+a)
        if mode==1:vz+=.63
        if mode==2:vz+=1.28
    elif origin==1:
        vx*=.48
        vy*=.6
        vz*=.81
        weight*=ramp((h-.15)/1.25)*ramp((a-3.42)/.34)
    elif origin==0:
        vx*=.24
        vy*=.23
        vz*=.3
    else:
        h=.90+.34*pull+.37*np.sin(s*3.9)
        x=-4.72+1.43*s
        d=8.95+.36*np.cos(s)+g(0,.32,len(s))
        vz=4.8+1.74*pull+1.51*np.sin(s*4.22+.17)
        vx=vx*.31+.72+.71*np.sin(s*1.46)
        vy=vy*.16-1.43
        weight*=.48
    vx+=.91*pull;vy-=.61+.53*pull
    spread=[.54,.97,1.29,1.07][origin]
    vx+=g(0,spread,len(s))
    vy+=g(0,.63*spread,len(s))
    vz+=g(0,spread,len(s))
    drag=np.exp(r(-2.79,-.41,len(s)))  # time constant in seconds
    if origin==2:
        drag*=.79
        if mode>=3:
            puffs=2.72*np.where(s<1.6,np.sin(s*1.26+.89),.09)+np.sin(d*3.32+.97)
            vz+=np.maximum(-1,puffs)
            vx-=.35*ramp(1.7-s)
            weight*=ramp((3.77-a)/1.09)
            if mode==4:
                vz+=1
                vx-=1.41
    m=ns//4
    def fiber(x,k):
        v=cascade(x,m)
        return v+g(0,k,len(v))
    x,d,h=[fiber(v,.032) for v in (x,d,h)]
    vx,vy,vz=[fiber(v,.33*spread) for v in (vx,vy,vz)]
    age=np.maximum(0,fiber(age,.015))
    drag=fiber(drag,0)
    weight=fiber(weight,0)
    weight*=np.exp(r(-1.26,.67,len(weight)))*(4200*44/(nu*ns))
    if mode>=3:
        weight*=np.exp(vort(x,d*.88,42)*1.12)
        if origin==3:
            vz+=.61*vort(x,d,23)
            vx+=1.11*np.sin(2.17*x+.89)
    # Closed-form solution for gravity and drag over a local gust.
    rise=1.78+.92*np.sin(x*2.76+d)-.29*d*.1
    wind=-5.2+1.73*np.sin(1.52*d+1.65*x)
    if origin==2:wind-=2.63
    dw=1.9+1.22*np.cos(x*.86-d*.54)
    if origin==2:
        rise+=1.47
        dw+=1.34
    tau=drag*(1-np.exp(-age/drag))
    x+=vx*tau+wind*(age-tau)
    d+=vy*tau+dw*(age-tau)
    h+=vz*tau+(rise-9.81*drag)*(age-tau)
    if mode>=3:
        # Compression of the falling sheet, roll-up by smaller eddies.
        for r in [.42,.165,.08,.034]:
            q=5.94/r
            radius=(.17 if origin==2 else .31)*r
            x+=radius*np.sin(h*q*.53+d*q*.39)*np.sin(d*q)
            d+=radius*np.sin(h*q*.79-x*q*.31)*np.sin(x*q*.92)
            h+=radius*np.cos(x*q*.73+d*q*.55)*np.sin(d*q*.22)
    state=np.exp(-age/drag)
    vx=vx*state+wind*(1-state)
    vy=vy*state+dw*(1-state)
    vz=vz*state+(rise-9.81*drag)*(1-state)
    return np.stack([x,d,h,weight,vx,vy,vz,age],axis=-1).astype('f')

def radiance(presets,mode=0,nu=4200,ns=44,weights=[1,1,1,1],seed=6):
    parts=[]
    for k in presets:
        a=paths(mode,k,nu,ns,seed)
        a[:,3]*=weights[k]
        parts.append(a)
    g=np.concatenate(parts)
    x,d,h,m,*_=g.T
    keep=(x>-12)&(x<6)&(d>3)&(d<20)&(h>-.62)&(h<8)&(m>.00001)
    g=g[keep]
    x,d,h,m,vx,vy,vz,age=g.T
    # Ray projection along the golden gap in the storm.
    X=x-.142*d
    Z=h-.115*d
    def optical(unit,shrink):
        n,k,l=[int(v/unit)+2 for v in [23.,13.,15.]]
        j=np.clip(((X+16)/unit).astype(int),0,n-1)
        i=np.clip(((Z+4)/unit).astype(int),0,k-1)
        b=np.clip(((d-4)/unit).astype(int),0,l-1)
        idx=j+n*(i+k*b)
        smoke=np.bincount(idx,m,minlength=n*k*l).reshape(l,k,n).astype('f')
        smoke=blur(smoke,(.72,shrink,shrink))
        acc=np.cumsum(smoke[::-1],axis=0)[::-1]
        return (acc[b,i,j]-smoke[b,i,j]*.5)/unit**2
    strength=optical(.092,.81)
    diffuse=optical(.15,1.87)
    scale=np.exp(-.00037*strength)
    warm=np.exp(-.000082*diffuse)
    breeze=ramp((h-1)/2.7)
    under=ramp((h-2.4)/1.21)
    D=ramp((x+4.48)/4.1)
    # Broad sky light and transmittance of the luminous plume
    low=np.stack([.094+breeze*.108,.115+breeze*.096,.169+breeze*.112],-1)
    sun=np.stack([.64+breeze*.43,.25+breeze*.27,.094+breeze*.11],-1)
    halation=(.56+.44*D)*(.28+.36*under+.59*D)
    energy=low*(.74+.53*warm[:,None])+sun*((.24*warm+scale*.97)*halation)[:,None]
    colors=(np.clip(energy,0,1)**.48*255).clip(18,249)
    pos=proj(x,d,h)
    pos[:,1]+=ebb_warp(pos[:,0])
    next=proj(x+.04*vx,d+.04*vy,h+.04*vz)
    next[:,1]+=ebb_warp(next[:,0])
    flow=next-pos
    return np.column_stack((pos,d,m,colors,flow,scale,age))
def paint(g,radius,density):
    tr=read('tide6')
    h,w=760,1200
    X,Y,d,m,R,G,B,vx,vy,l,age=g.T
    u=X.astype(int);v=Y.astype(int)
    j=u.clip(0,1199)
    i=(Y-ebb_warp(X)).astype(int).clip(0,639)
    depth=tr[i,j,4]
    keep=(X>=0)&(Y>=0)&(X<w)&(Y<h)&((d<depth+.49)|(depth<=0)|(Y>578))
    u=u[keep];v=v[keep];m=m[keep]*density
    d=d[keep]; idx=u+v*w
    bins=np.clip(((d-4)*.94).astype(int),0,14)
    wgt=np.zeros((h,w,6),'f')
    for t in reversed(range(15)):
        active=np.where(bins==t)[0]
        if not len(active):continue
        rr=idx[active]
        wt=m[active]*np.minimum(4,(10/d[active])**2)
        p=g[keep][active]
        field=np.stack([np.bincount(rr,wt*k,minlength=w*h).reshape(h,w) for k in (np.ones_like(wt),*p[:,4:9].T)],-1).astype("f")
        field=blur(field,(radius,radius,0))
        alpha=1-np.exp(-field[:,:,0,None])
        wgt=wgt*(1-alpha)+field/np.maximum(.000001,field[:,:,0,None])*alpha
    return wgt
if __name__=="__main__":
    prefix=sys.argv[1];mode=int(sys.argv[2]);parts=list(map(int,sys.argv[3]))
    n=int(os.getenv('NUM',4000))
    dens=list(map(float,os.getenv('LOAD','1,1,1,1').split(',')))
    g=radiance(parts,mode,nu=n,weights=dens)
    np.save(output/(prefix+'-field.npy'),g)
    print(len(g),np.round(np.percentile(g[:,9],(10,25,50,75,90)),2))
    f=paint(g,float(os.getenv('R',1.36)),float(os.getenv('EX',9.)))
    np.save(output/(prefix+'-fog.npy'),f)
    rgb=np.clip(f[:,:,1:4]+np.array([41,32,48])*(1-f[:,:,0,None]),0,255).astype('uint8')
    Image.fromarray(rgb[:685,:805]).save(output/(prefix+'.png'))
