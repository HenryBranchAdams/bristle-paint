"""Local 3-D study of an aerated surge folded over a shelf.
Motion stays in world coordinates until the final projection."""
from wash import *
from spume import vort
from shoal import proj
def compile():
    lib=output/"surf3.dylib"
    sources=[folder/"breaker.cpp",folder/"surgebank.hpp"]
    if not lib.exists() or any(s.stat().st_mtime>lib.stat().st_mtime for s in sources):
        subprocess.run(['c++','-std=c++17','-O3','-ffast-math','-ffp-contract=fast','-fPIC','-shared',str(sources[0]),'-o',str(lib)],check=True)
    fn=ct.CDLL(str(lib)).break3
    ptr=np.ctypeslib.ndpointer(np.float32,flags='C_CONTIGUOUS')
    I=ct.c_int;F=ct.c_float
    fn.argtypes=[I,I,I,F,ptr,ptr,I,ptr]
    fn.restype=I
    return fn
def burst(scale=1,t=.41,seed=323,drift=-3.6,gain=1.,peak=1.34,dx=0,dy=0,reach=-.1,spin=1,jet=0,shift=0,lean=0,shear=0,slant=0,
          resolution=0,blend=.954,ratio=556,samples=4,it=28,tol=.0013):
    f=compile()
    w,h,d=[int(round(t*scale))*8 for t in (7,6,7)]
    unit=5.6/w
    lo=np.array([-6.9+dx,5.6+dy,-1.])
    rng=np.random.default_rng(seed)
    r=rng.uniform;g=rng.normal
    y,x=np.mgrid[:h,:w]
    x=lo[0]+(x+.5)*unit;y=lo[1]+(y+.5)*unit
    floor=rock(x,y,crest=-.61,reefs=1)
    floor=np.clip(np.round((floor-lo[2])/unit),0,d)
    def initial_height(x,y):
        s=x+4.52-shift
        q=y-9.39-(.15+slant)*s+.15*np.sin(x*3.24)
        incoming=np.exp(-(q/.83)**2-(s/1.67)**4)
        front=np.exp(-((q+.17)/.61)**2-((s+.61)/1.39)**4)
        backwash=np.exp(-((y-6.17-.21*s)/.53)**2)
        h=-.138+.072*np.sin(2.71*x+2*y)+.046*np.sin(4.11*y-x*3.41)
        return h+peak*(.85*incoming+.29*front)+.38*backwash,incoming,front,backwash
    bottom=lo[2]+floor*unit
    top,_,_,_=initial_height(x,y)
    zidx=np.arange(d)[:,None,None]
    hit=(zidx>=floor)&(zidx<((top-lo[2])/unit))
    iz,iy,ix=np.where(hit)
    points=np.repeat(np.stack([ix,iy,iz],axis=-1),int(samples),axis=0)
    points=points+r(.53,1.47,points.shape)
    xx,yy,zz=((points-.5)*unit+lo).T
    s=xx+4.48-shift
    q=yy-9.39-(.15+slant)*s
    ht,inc,front,back=initial_height(xx,yy)
    tuft=vort(2.1*xx+zz,yy+zz*1.21,seed)
    gust=vort(xx*.63+zz,yy*.75-zz,seed+2)
    weight=np.clip(1.34*inc+.27*front,0,1)**.62
    weight*=1-shear*np.clip((ht-zz)/1.35,0,1)

    u=(lean+.73+.83*np.sin(2.73*s+q*1.3)+tuft*.74)*weight+back*.16
    v=-(5.9*gain+.52*front+.83*np.cos(2.3*s)+.93*gust)*weight+2.3*back
    w0=(-2.1+.83*tuft+1.93*np.sin(q*2.31+.43*s)+reach)*weight
    u+=spin*(.54*gust+.22*np.sin(xx*8+yy*7))
    v+=spin*.61*tuft
    w0+=spin*(.68*gust+.14*g(0,1,len(v)))
    w0+=jet*np.exp(-((yy-8.11)/.42)**2-(s/1.5)**2)
    vel=np.column_stack([u,v,w0])
    buf=np.zeros((len(v),10),'f')
    buf[:,:3]=points;buf[:,3:6]=vel
    buf[:,6]=1/samples
    buf[:,9]=np.clip(.68*weight+.23*back+.29*np.maximum(0,tuft),0,1)
    original=buf.copy()
    print('grid',w,h,d,unit,'m, markers',len(points),flush=True)
    vals=np.array([drift,.35,.28,blend,ratio,10,it,t,tol,0,0,0,0],'f')
    start=perf_counter()
    code=f(w,h,d,unit,floor.astype('f',order='C'),buf,len(buf),vals)
    assert code>0 and np.isfinite(buf).all(),code
    q=buf[buf[:,6]>0]
    q[:,:3]=lo+(q[:,:3]-.5)*unit
    q[:,6]*=unit**3
    print('elapsed',round(perf_counter()-start,3),'s, steps',code,'residual range / work / peak',vals[9:].round(6),flush=True)
    print('volume',q[:,6].sum(),'m3, heights',np.percentile(q[:,2],[70,90,98,99.5,100]).round(3),flush=True)
    if os.getenv("SOURCES"):
        orig=original[buf[:,6]>0]
        orig[:,:3]=lo+(orig[:,:3]-.5)*unit
        speed=np.linalg.norm(q[:,3:6],axis=-1)
        for grade in (q[:,2]>2.3,speed>9,q[:,2]>q[:,2].max()-.1):
            if np.any(grade):
                print(grade.sum(),'start',np.round(np.percentile(orig[grade,:6],(10,50,90),axis=0),2),'end',np.round(np.percentile(q[grade,:8],(10,50,90),axis=0),2))
        print("kinetic",.5*np.sum(np.sum(orig[:,3:6]**2,axis=1)*q[:,6]),.5*np.sum(np.sum(q[:,3:6]**2,axis=1)*q[:,6]),"potential change",np.sum((q[:,2]-orig[:,2])*q[:,6]*9.81))
    return q
def display(q,name):
    x,d,h,u,v,w,m,phi,a,b=q.T
    pos=proj(x,d,h)
    i,j=np.rint(pos).astype(int).T
    color=np.clip(.16+.38*b+.46*(1-np.clip(phi,0,1))+.31*np.maximum(0,h)/3,0,1)
    keep=(i>=-48)&(j>=0)&(i<550)&(j<740)
    i=i[keep]+48;j=j[keep]
    m=m[keep]*12400;color=color[keep]
    idx=i+j*600
    def channel(w):
        return np.bincount(idx,w,minlength=740*600).reshape(740,600)
    d=blur(channel(m),1.91)
    l=blur(channel(m*color),1.91)/np.maximum(d,.001)
    c=(1-np.exp(-d))
    image=(np.array([25,35,52])+(l*c)[...,None]*[230,202,170]).astype('uint8')
    Image.fromarray(image[61:690,48:560]).save(output/(name+'.png'))
if __name__=='__main__':
    name=sys.argv[1]
    q=burst(**{k:float(v) if k not in ('seed','samples','it') else int(v) for k,v in (s.split('=') for s in sys.argv[2:])})
    display(q,name)
    if os.getenv("CAPTURE","1")=="1":np.savez_compressed(output/(name+'.npz'),water=q)
