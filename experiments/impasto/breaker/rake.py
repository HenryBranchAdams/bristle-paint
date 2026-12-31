"""Turn concentration ridges into pressure paths with a local curvature
limit. Work from broad to narrow and grow both ways from the peak."""
from scipy.ndimage import gaussian_filter as blur, map_coordinates
from random import Random
from math import *
import numpy as np

def paths(field,width,seed=37,floor=.28,step=1.,spread=1.,length=9.,scrub=.4,shake=.25,order=False):
    rng=Random(seed)
    H,W=field.shape
    L=max(width*.42,.68)
    active=blur(np.array(field,'f'),L)
    dy,dx=np.gradient(active)
    yy,yx=np.gradient(dy)
    xx=np.gradient(dx,axis=1)
    def smoothed(d):return blur(d,.61*L)
    # Most negative eigenvalue of the Hessian. Keep signed directions mod pi.
    cs=smoothed(xx-yy);sn=smoothed(2*yx)
    theta=.5*np.arctan2(sn,cs)
    sinT,cosT=np.sin(theta),np.cos(theta)
    curv=(np.hypot(sn,cs)-smoothed(xx+yy))*.5*L*L
    sharp=np.minimum(.79,np.maximum(.02,curv/np.maximum(.01,active)))
    weights=active*(.57+sharp)
    mask=active>=floor
    mask[:2]=False;mask[-2:]=False;mask[:,:2]=False;mask[:,-2:]=False
    y,x=np.where(mask)
    def side(sign):
        points=np.array([y+sign*L*cosT[y,x],x-sign*L*sinT[y,x]])
        return map_coordinates(active,points,order=1,mode='nearest')
    m=(active[mask]>side(-1))&(active[mask]>=side(1))
    x,y=x[m],y[m]
    index=np.argsort(-(weights[y,x]*(.8+.32*np.random.default_rng(seed).random(len(x)))))
    used=np.zeros_like(active,bool)
    def done(x,y,radius):
        used[max(0,round(y-radius)):round(y+radius+1),max(0,round(x-radius)):round(x+radius+1)]=True
    out=[]
    for idx in index:
        i=int(x[idx]);j=int(y[idx])
        if used[j,i]:continue
        strength=float(active[j,i])
        if rng.random()>.97-.24*max(0,floor/(strength+.001)):
            done(i,j,L*.82*spread)
            continue
        radius=max(.61,rng.uniform(.62,1.31)*width*min(1.17,sqrt(strength/(floor*1.65+.006))))
        skip=max(.68,(.61*radius+.78)*step)
        cover=spread*radius*.63
        count=max(3,int(length*rng.uniform(.59,1.49)*radius/skip))
        def extend(n,sign):
            a,b=sign*float(cosT[j,i]),sign*float(sinT[j,i])
            u,v=i,j
            line=[]
            for k in range(n):
                q=u+a*skip; r=v+b*skip
                l,m=round(q),round(r)
                if l<2 or m<2 or l>=W-2 or m>=H-2:break
                if used[m,l] and k>0:break
                c,d=float(cosT[m,l]),float(sinT[m,l])
                dot=a*c+b*d
                if dot<0: c,d=-c,-d
                energy=float(active[m,l])
                if energy<floor*.49 or (energy<strength*.4 and abs(dot)<.42):break
                if abs(dot)<.19:break
                a,b=.37*a+.63*c,.37*b+.63*d
                norm=hypot(a,b)
                a,b=a/norm,b/norm
                # One bounded transverse Newton step towards the ridge.
                move=(a*float(dy[m,l])-b*float(dx[m,l]))*L**2/max(.09*energy,float(curv[m,l]))
                move=max(-.55*skip,min(.55*skip,move))
                u+=a*skip-b*move;v+=b*skip+a*move
                if not(0<u<W and 0<v<H):break
                if k>3 and abs(u-i)+abs(v-j)<1.31*skip:break
                line.append((u,v,energy))
            return line
        n1=round(count*rng.uniform(.26,.72))
        path=extend(n1,1)[::-1]+[(i,j,strength)]+extend(count-n1,-1)
        for u,v,_ in path:done(u,v,cover)
        if len(path)<2:continue
        if rng.random()<.5:path.reverse()
        thrust=rng.uniform(.44,.73)
        pbias=rng.uniform(.41,.77)
        p=[]
        kind=rng.random()
        for k,(u,v,f) in enumerate(path):
            pressure=thrust*min(1.24,(f/(strength*.9))**.62)*rng.uniform(.8,1.22)
            if k==0:pressure*=pbias
            if k==len(path)-1:pressure*=rng.uniform(.05,.37)
            amp=shake*(radius*.68+.17)*(1+scrub*kind)
            p.append((u+rng.uniform(-amp,amp),v+rng.uniform(-amp,amp),max(.034,min(.92,pressure))))
        out.append((radius,i,j,strength,p))
    if not order:rng.shuffle(out)
    return out

def plot(name,bands,w=822,h=450):
    from PIL import Image,ImageDraw
    im=Image.new('RGB',(w*2,h*2),'#172633');d=ImageDraw.Draw(im)
    for j,g in enumerate(bands):
        col=['#727185','#d9b49a','#fbebbe','#f89657'][j]
        print(len(g),sum(len(p) for *_,p in g))
        for r,i,k,a,p in g:
            for (x1,y1,z1),(x2,y2,z2) in zip(p,p[1:]):
                d.line([(x1*2,y1*2),(x2*2,y2*2)],width=max(1,round(r*(z1+z2)*1.49)),fill=col)
    im.resize((w,h),Image.Resampling.LANCZOS).save(name)
