from interior import *
from functools import lru_cache
def ebb_warp(x):
    return spline(x,[0,162,322,480,570,662,748,824,976,1092,1200],[-11,-10,-4,2,16,46,68,60,44,39,27])
def profile():
    grid=read('tide6')
    top=np.argmax(grid[:,:,4]>.001,axis=0)
    return top+ebb_warp(np.arange(1200))
def convert(m):
    # Map through painterly color keys. Cool reflected indigo on the
    # underside. Scattering through the thin, lit lip goes to citron.
    knots=[0,23,38,59,86,122,158,187,216,255]
    rgbs=['0a111c','0c1821','0a1f28','112735','134549','1d746b','4f9d77','80ca85','cae99f','f6eb94']
    pal=np.array([list(bytes.fromhex(c)) for c in rgbs])
    return np.stack([np.interp(m,knots,pal[:,k]) for k in range(3)],-1)
def v(x):return x[...,None]
def inner(x,y,sx=1):
    arr=read('tide6')
    top=np.argmax(arr[:,:,4]>.001,axis=0)
    X=x.clip(0,1199).astype(int)
    Y=(y-ebb_warp(x)).clip(0,639).astype(int)
    height=Y-top[X]
    Y=np.maximum(Y,top[X])
    mask=arr[:,:,4]>.001
    a=arr[Y,X]
    smoothed=blur(arr[:,:,:3],(.91,.91,0))/np.maximum(.01,v(blur(mask.astype(float),.91)))
    radiance=smoothed[Y,X,:]
    energy=np.clip(radiance,0,24)
    color=(energy/(1+energy))**.512*255
    shimmer=ramp((color[...,0]-color[...,1]+23)/67)
    plate=color[...,1]*.71+color[...,2]*.26+color[...,0]*.054
    opacity=ramp((x-320)/358)*ramp((.94-a[...,11])/.65)
    jewel=np.exp(-((x-508)/173)**2 - ((y-363)/119)**2)
    strength=plate*(.91+.26*jewel+.077*ramp((x-164)/303))*(.996-.25*shimmer)
    strength*=.77+.23*ramp((x-85)/278)
    body=convert(strength)
    tint=np.exp(-((x-219)/280)**2-((y-361)/224)**2)
    body+=v(tint)*[3,1,23]
    body+=v(opacity)*[13,0,2]
    hue=v(ramp((x-515)/231))
    body+=hue*[15,-6,-3]
    shine=v((.9*shimmer+.05)*(.16+.81*ramp((x-431)/266)))
    body=body*(1-shine)+(color*[1.14,.95,.82]+[16,2,-3])*shine
    u=a[...,9]
    depth=a[...,10]
    # Convected streaks travel on lines of constant u on the surface.
    field=arr[...,9]; smooth=blur(field,2.57)/np.maximum(.001,blur(mask.astype(float),2.57))
    h,w=np.gradient(smooth)
    angle=np.arctan2(w[Y,X],-h[Y,X])
    theta=np.interp(x,[0,271,412,631,805,895,1039,1197],[2.26,2.16,1.79,.97,.66,.31,-.2,-.35])
    theta+=((angle-theta+pi*.5)%pi-.5*pi)*.53*ramp(height/57)
    return body.clip(7,255),height,theta,a
def deep(x,y):
    body,h,t,a=inner(x,y)
    m=ramp((610-y)/123)*ramp((x+19)/192)*ramp((910-x)/181)*ramp(h/25)
    return body,m,t
if __name__=='__main__':
    y,x=np.mgrid[0:639,0:1200]
    body,height,t,a=inner(x,y)
    art=(body).astype('uint8')
    art[height<0]=[50,43,66]
    Image.fromarray(art).save(output/'ebb.png')
