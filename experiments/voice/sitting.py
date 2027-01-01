"""A sitter for the pianist. Sections and landmarks in millimetres.

There is no image of the sitter. The painter can ask for the position
and the light on a patch of cheek, turn the head or change the light.
"""
from __future__ import annotations

import numpy as np
from scipy.interpolate import PchipInterpolator

# Height, half span, brow-relative depth at centre, fall to temples.
# The axis of the neck is well behind the eyes.
SECTIONS=np.array([
    [-108,  3,-64, 3],
    [-104, 27,-49,25],
    [ -96, 42,-34,39],
    [ -82, 56,-18,56],
    [ -64, 63, -9,64],
    [ -46, 67, -2,69],
    [ -24, 68,  1,70],
    [ -14, 67,  1,70],
    [  -1, 67, -2,69],
    [  16, 69,  0,73],
    [  29, 68,  1,77],
    [  43, 65,  2,77],
    [  58, 61,  4,72],
    [  72, 54,  3,66],
    [  83, 45,  4,58],
    [  91, 34,  5,45],
    [ 100, 19,  0,22],
    [ 104,  9, -6,12],
    [ 105,  2,-12, 3],
],float)
BONE=PchipInterpolator(SECTIONS[:,0],SECTIONS[:,1:])
RIDGE=PchipInterpolator(
    [-36,-21,-12,-4,4,18,28,32,35,37,39,41,43,51],
    [0,1,3,5,9,17,23,25,24,19,13,7,3,0],
)
SQRT=np.sqrt


def bump(x,y,a,b,s,t):
    return np.exp(-(((x-a)/s)**2+((y-b)/t)**2))


def flesh(x,y):
    """Uneven planes over the skull. z is positive towards the viewer."""
    w,z,d=np.moveaxis(BONE(np.clip(y,-108,105)),-1,0)
    q=abs(x)
    fall=1-SQRT(np.maximum(0,1-(x/w)**2))
    z-=d*fall**1.18
    z+=2.6*bump(x,y,9,-45,25,26)
    z-=2.5*bump(q,y,55,-6,11,26) # temple
    # Brow, socket, pad of the upper lid and outer cheek.
    z+=3.2*bump(q,y+x*.034,32,-15,20,6)
    z-=4.8*bump(q,y+x*.04,29,-1,20,12)
    z+=4.3*bump(q,y+x*.04,32,-1,12,8)
    z+=4.9*bump(q,y+x*.047,37,21,17,18)
    z+=2.2*bump(q,y,23,29,13,16)
    z-=1.8*bump(q,y,20,8,11,5)
    z-=4*bump(q,y-x*.032,46,53,12,17)
    z+=3.5*bump(x,y,-34,34,22,18)
    z+=2.5*bump(q,y,14,52,17,16)
    z-=1.6*bump(q-.45*(y-48),y,21,49,3,11)
    z+=4*bump(x,y,0,86,20,11)
    z-=1.6*bump(x,y,0,73,14,4)
    # Mouth. One corner is lifting before the other.
    v=y+1.8*np.exp(-((x+22)/8)**2)-.064*x
    z+=6*bump(x,v,0,57,19,5.9)
    z+=6.4*bump(x,v,1,66,15,4.5)
    z-=1.1*bump(x,v,0,61,19,1.8)
    z+=1.1*bump(q,v,4,48,3,6)
    # The bridge and wings have distinct slopes and end at different heights.
    u=x+.065*(y-4)
    r=RIDGE(np.clip(y,-36,51))
    sigma=8.8+3.5*np.exp(-((y-23)/16)**2)
    z+=r*np.exp(-np.abs(u/sigma)**2.1)
    z+=8.5*bump(abs(u),y,11.9,34.9,5.2,6.9)
    z-=1.8*bump(abs(u),y,8.6,39,3,1.9)
    return np.stack(np.broadcast_arrays(x,y,z),axis=-1)


def rotation(angles):
    a,b,c=np.radians(angles)
    ca,cb,cc=np.cos((a,b,c));sa,sb,sc=np.sin((a,b,c))
    return (np.array([[cc,-sc,0],[sc,cc,0],[0,0,1]])
            @np.array([[1,0,0],[0,cb,sb],[0,-sb,cb]])
            @np.array([[ca,0,sa],[0,1,0],[-sa,0,ca]]))


def unit(x):
    return x/np.maximum(1e-10,np.linalg.norm(x,axis=-1,keepdims=True))


class Sitter:
    def __init__(self,angles=(30,9,-8),at=(337,243),size=2.48,light=(.62,-.64,.44),cast=True):
        self.cast=cast
        self.size=size
        self.at=np.array(at,dtype=float)
        self.pose=rotation(angles)
        self.light=unit(np.asarray(light,dtype=float))

    def proj(self,xyz):
        return (xyz@self.pose.T)[...,:2]*self.size+self.at

    def face(self,x,y):
        return self.proj(flesh(np.asarray(x),np.asarray(y)))

    def form(self,x,y):
        # Local plane seen by the painter
        d=1.2
        u=(flesh(x+d,y)-flesh(x-d,y))@self.pose.T
        v=(flesh(x,y+d)-flesh(x,y-d))@self.pose.T
        return unit(np.cross(u,v))

    def incident(self,x,y):
        x,y=np.broadcast_arrays(x,y)
        n=self.form(x,y)
        k=n@self.light
        # A broad skylight and a little bounce from the piano.
        l=(k+np.hypot(k,.31))*.49
        # Sample the horizon of the cheeks and nose along the light
        # direction. The window reaches about 17 degrees above its centre.
        if not self.cast:
            return l+.034*(1+n[...,1]),n[...,2]
        a,b,c=self.light@self.pose
        travel=np.array([3,5,7,9,12,15,18,24,30,36,48],float)
        xq,yq=x[...,None]+a*travel,y[...,None]+b*travel
        rise=(flesh(xq,yq)[...,2]-flesh(x,y)[...,2,None])/travel-c
        horizon=np.max(np.where((xq**2<BONE(yq)[...,0]**2)&(yq>-108)&(yq<104),rise,-1),axis=-1)
        l*=np.clip(.58-horizon*1.57,.02,1)
        l+=.034*(1+n[...,1])
        return l,n[...,2]

    def axes(self,*pts):
        return self.face(*np.asarray(pts).T).round(1).tolist()


if __name__=='__main__':
    p=Sitter()
    for part,pts in {
        "skull":[(-1,-104),(-51,-78),(-59,-61),(-56,-34),(-58,14)],
        "brow":[(-48,-14),(-32,-16),(-16,-12),(0,-9),(19,-13),(33,-18),(46,-16)],
        "globe":[(-46,2),(-32,1),(-16,3),(17,2),(31,-1),(46,-2)],
        "bridge":[(0,6),(-1,19),(-2,32),(-2,39),(-15,36),(-9,39),(7,39),(14,36)],
        "mouth":[(-24,57),(-8,59),(0,60),(6,61),(22,62),(0,66)],
        "jaw":[(-50,62),(-35,80),(-19,96),(-6,101),(15,99),(30,89),(45,78)],
        "chin":[(0,74),(0,86),(0,98),(0,104)],
    }.items():print(part,p.axes(*pts))
