from lunge import *
from soundings import World,fade,U,lum,mix
def run(scale=1.,t=.31,seed=2048,wind=-4.4,gain=1.,slope=.51,twirl=1.,salt=.64,h=.94,impact=3.46,lift=0,year=8,samples=4):
    w=World("back9").go(year)
    nx,ny,nz=[8*round(n*scale) for n in (8,7,7)]
    dx=4.7/nx
    lo=np.array([.94,5.74,-1.])
    y,x=np.mgrid[:ny,:nx]
    x=lo[0]+(x+.5)*dx;y=lo[1]+(y+.5)*dx
    base=rock(x,y,crest=-.61,reefs=1)
    floor=np.clip(np.rint((base-lo[2])/dx),0,nz)
    def bore(x,y,seed):
        u=x-impact
        v=y-8.92+slope*u+.093*np.sin(u*6)
        a=np.exp(-(v/.76)**2-(u/1.27)**4)
        b=np.exp(-((v-.29)/.85)**2-(u/1.26)**2)
        scale=.9+.18*vort(x*.84,y,seed)+.155*np.cos(u*7.84+1.)
        return U(.87*a+.18*b)*scale,v
    pulse,_=bore(x,y,seed)
    level=w.at(w.level,x,y)
    top=np.maximum(.19*level-.123,level)+h*pulse*fade((w.at(w.h,x,y)+.025)/.09)
    z=np.arange(nz)[:,None,None]
    grid=(z>=floor)&(z<(top-lo[2])/dx)
    grid&=z<(nx+12)
    k,j,i=np.where(grid)
    rng=np.random.default_rng(seed)
    pos=np.stack([i,j,k],axis=-1).repeat(samples,axis=0)
    pos=pos+rng.uniform(.52,1.48,pos.shape)
    X,D,H=((pos-.5)*dx+lo).T
    water=w.at(w.h,X,D)
    traction=fade(water/.19)
    u=w.at(w.u,X,D);v=w.at(w.v,X,D)
    div=np.gradient(w.u,w.dx,axis=1)+np.gradient(w.v,w.dx,axis=0)
    push=w.at(blur(div,1.9),X,D)
    vz=np.clip(-.34*push,-1.5,1.4)*traction
    pulse,dist=bore(X,D,seed)
    amount=U(1.25*pulse)**.73
    wisps=vort(2.5*X+H,D*3-.26*X,seed+31)
    vortices=vort(1.52*D-H,X-H*1.8,seed+26)
    aspect=fade((H+1.)/1.5)
    amount*=.34+.76*aspect
    u-=amount*(3.73*gain*slope-.52*vortices*twirl)
    v-=amount*(4.72*gain+.58*wisps*twirl)
    u+=wisps*twirl*.49
    v+=vortices*twirl*.51
    vz+=amount*(lift-1.6+1.08*np.sin(2*dist+.63*wisps))+.64*twirl*wisps
    b=np.zeros((len(X),10),'f')
    b[:,:3]=pos
    b[:,3:6]=np.stack([u,v,vz],axis=-1)
    b[:,6]=1/samples
    b[:,9]=U(salt*amount+.29*U(wisps))
    settings=np.array([wind,.21,.54,.963,825,10,32,t,.00065,0,0,0,0],'f')
    print('grid',nx,ny,nz,'markers',len(X),flush=True)
    t0=perf_counter()
    steps=compile()(nx,ny,nz,dx,floor.astype('f',order='C'),b,len(X),settings)
    print('progress',steps,settings[9:].round(5),'s',round(perf_counter()-t0,2),flush=True)
    assert steps>0 and np.isfinite(b).all()
    b=b[b[:,6]>0].copy()
    b[:,:3]=lo+(b[:,:3]-.5)*dx
    b[:,6]*=dx**3
    return b
def image(q,tag,bright=1,dust=1.8,shift=0):
    x,d,h,u,v,w,m,phi,a,b=q.T
    X,Y=proj(x,d,h+shift).T
    # Scalar scattering with attenuation along the direction of the sun and camera.
    def fog(x,d,h,density=.06,width=1.57):
        i,j,k=[((v-v.min())/density).astype(int) for v in (x,d,h)]
        wi=i.max()+1;hi=j.max()+1
        n=i+wi*(j+hi*k)
        rate=np.bincount(n,m*(.6+.8*b),minlength=wi*hi*(k.max()+1)).reshape((-1,hi,wi))
        rate=blur(rate,(.82,width,width))
        tau=rate[::-1].cumsum(0)[::-1]-.59*rate
        return (tau[k,j,i]/density**2).astype('f')
    sn=fog(x-.21*d,h-.143*d,d,.051,1.04)
    zen=fog(x,d,h,.083,1.43)
    V=fog(X/130,Y/130,-d,.025,.71)
    depth=np.maximum(.001,1-phi)
    height=U((h+.08)/1.63)
    weight=U(.21*np.exp(-9*V)+.72*depth**.7+.53*height+.5*b)
    intercept=U(1.-np.exp(-.36*zen))
    block=np.exp(-6.3*sn)
    warm=block**.53*.74+.46*np.exp(-1.61*zen)
    base=np.stack([.43+.08*np.exp(-zen),.18+.03*height,.13+.06*height],axis=-1)
    pearl=base*w[:,None]*.02+[.012,.047,.059]+lum(height**1.1)*[.21,.063,.014]
    light=lum(warm)*[1.43,.62,.16]+lum(block*height)*[2.,1.2,.46]+[.036,.057,.072]
    lit=U(1.-1./(1.+np.maximum(.006,light+pearl)*1.63))**.51*255
    hot=weight*U((h-.06)/.51)**.91
    # Find silhouettes of dry stone.
    g=rock(x,d,crest=-.61,reefs=1)
    hot*=fade((h-g+.11)/.21)*fade((x-1.18)/.85)*fade((5.28-x)/.91)
    vel=proj(x+.04*u,d+.04*v,h+.04*w+shift)-np.stack([X,Y],axis=-1)
    p=np.column_stack([X-700,Y-309,d,m*hot,lit,vel])
    from plumes import view
    z=view(np.column_stack([p,w,w,w]),exposure=bright,dust=dust,width=500,height=420)
    return z
def capture(z,tag):
    view=z[:,:,1:4]+(1-z[:,:,:1])*[39,36,52]
    Image.fromarray(view.clip(0,255).astype('uint8')[91:]).save(output/(tag+'.png'))
if __name__=='__main__':
    tag=sys.argv[1]
    q=run(**{k:float(v) if k not in ('seed','year','samples') else int(v) for k,v in (s.split('=') for s in sys.argv[2:])})
    capture(image(q,tag,bright=.76,dust=2.),tag)
    if os.getenv('SAVE','1')=='1':np.savez_compressed(output/(tag+'.npz'),water=q)
