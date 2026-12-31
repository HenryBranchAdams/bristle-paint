from lunge import *
from scipy.ndimage import gaussian_filter as blur
def air(water,seed=1701,unit=.04,power=1.0,dx=0,dh=0):
    x,d,h,u,v,w,m,phi,a,b=water.T
    x=x+dx;h=h+dh
    keep=(x<-1.5)&(h>-.21)&(h<4.23)
    water=water[keep]
    x,d,h,u,v,w,m,phi,a,b=water.T
    r=np.random.default_rng(seed)
    x=x+dx;h=h+dh
    # Optical depth for an aerated liquid. Small drops scatter more per
    # unit volume. Restore some of the blue scattered light in the shadow.
    age=np.clip((h-.23)/2.15,0,1)
    weight=(.06+.58*age+.94*b)*np.maximum(.09,1-phi)**.7
    weight*=np.clip(.45+w*.31+np.sqrt(u*u+v*v)*.29,.31,1.26)
    X=x-d*.17
    H=h-d*.126
    def sky(A,B,C,rate,smooth):
        bx=int((A.max()-A.min())/rate)+3
        by=int((B.max()-B.min())/rate)+3
        bz=int((C.max()-C.min())/rate)+3
        i=np.rint((A-A.min())/rate+.5).astype(int)
        j=np.rint((B-B.min())/rate+.5).astype(int)
        k=np.rint((C-C.min())/rate+.5).astype(int)
        idx=i+bx*(j+by*k)
        vol=np.bincount(idx,m*(1.0+weight*4.6),minlength=bx*by*bz)
        density=blur(vol.reshape(bz,by,bx).astype('f'),(.76,smooth,smooth))
        stream=density[::-1].cumsum(axis=0)[::-1]
        return np.exp(-power*21*(stream[k,j,i]-.42*density[k,j,i])/(rate*rate))
    direct=sky(X,H,d,unit,1.13)
    bounce=sky(X,H,d,unit*2.57,1.51)
    soft=sky(x-.21*h,d+.25*h,h,unit*1.91,1.7)
    warm=(.54+.26*age+.27*np.clip((x+5.2)/2.16,0,1))*(.67+.59*bounce+.56*direct)
    warm*=np.clip(.23+.86*age,.26,1.32)
    ratios=(.56+.67*soft+.43*age)
    light=np.column_stack([.107*ratios,.153*ratios,.273*ratios])
    light+=np.array([.86,.416,.237])*warm[:,None]
    c=(np.clip(light,0,1)**.49)*245
    c+=np.array([1.3,-7.6,-10.])
    # Visibility through the near faces of the sheet
    img=proj(x,d,h)
    t=proj(x+.03*u,d+.03*v,h+.03*w)
    flow=t-img
    wt=m*(.27+weight*4.6)
    return np.column_stack([img,d,wt,c,flow,age,direct,w])
def view(z,exposure=1,dust=1.67,width=560,height=690):
    u,v,d,m,r,g,b,vx,vy,t,direct,w=z.T
    narrow=(u>=0)&(u<width)&(v>=0)&(v<height)
    z=z[narrow]
    u,v,d,m,r,g,b,vx,vy,t,direct,w=z.T
    C=140000*exposure
    index=u.astype(int)+v.astype(int)*width
    bins=np.clip(((d-5.5)*5).astype(int),0,26)
    acc=np.zeros((height,width,6),'f')
    for j in range(26,-1,-1):
        q=np.where(bins==j)[0]
        I=index[q]
        B=m[q]*C*(7.2/d[q])**2
        field=np.stack([np.bincount(I,weights=B*v,minlength=width*height).reshape(height,width) for v in [np.ones_like(q),*z[q,4:9].T]],axis=2)
        field=blur(field.astype('f'),(dust,dust,0))
        a=1-np.exp(-field[:,:,:1])
        acc=acc*(1-a)+a*(field/np.maximum(1.e-6,field[:,:,:1]))
    return acc
if __name__=='__main__':
    for tag in sys.argv[1:]:
        w=np.load(output/(tag+'.npz'))['water']
        p=air(w,unit=float(os.getenv("UNIT",.04)),power=float(os.getenv('TAU',1)))
        f=view(p,exposure=float(os.getenv("LIGHT",1)),dust=float(os.getenv("DUST",1.67)))
        rgb=(f[:,:,1:4]+[19.,41.,58.]*(1-f[:,:,:1])).clip(0,255).astype('uint8')
        Image.fromarray(rgb[168:654,:490]).save(output/(tag+'-spray.png'))
        np.savez_compressed(output/(tag+'-spray.npz'),plume=f)
