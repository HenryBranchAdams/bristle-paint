"""At the bar. Hull and spars in metres from the heel of the mast."""
from math import *
import numpy as np
class Cutter:
    def __init__(self,x=955,d=71,z=.37,course=18,heel=16,trim=5,rake=2,F=945,H=2.9,horizon=316,s=1):
        self.H=H;self.F=F;self.y0=horizon
        self.M=np.array([(x-600)*d/F,d,z],float)
        self.a,self.p,self.h,self.rake=map(radians,(course,trim,heel,rake))
        self.s=s
        a,p,h=self.a,self.p,self.h
        xaxis=np.array((cos(a)*cos(p),sin(a)*cos(p),sin(p)))
        side=np.array((-sin(a),cos(a),0))
        zenith=np.cross(xaxis,side)
        yaxis=side*cos(h)-zenith*sin(h)
        zaxis=side*sin(h)+zenith*cos(h)
        self.frame=np.array([xaxis,yaxis,zaxis])*s
        self.fit()
    def point(self,s,u,h):
        x,d,v=self.M+np.asarray([s,u,h])@self.frame
        return 600+x*self.F/d,self.y0+(self.H-v)*self.F/d
    def fit(self):
        post=lambda z:np.array([-tan(self.rake)*(z-1),0,z])
        self.anchors=dict(heel=post(1.07),peak=post(15.22),top=post(14.43),throat=post(9.55),goose=post(3.06),
            gaff=[-3.37,2.42,14.33],boom=[-7.29,3.77,3.92],
            stern=[-8.41,0,1.43],bow=[4.54,0,1.54],sprit=[8.72,0,1.77],
            tack=[-.24,.04,3.16],clew=[-6.92,3.64,4.15],luff=[-.46,.05,9.48],tip=[-3.21,2.27,14.11],
            shroud=[-1.51,-1.86,1.06],runner=[-6.73,-1.22,1.13],outhaul=[-7.18,1.07,1.27],
            hound=post(10.53),jib=[.27,.04,13.12],foot=[8.39,.05,2.18],sheet=[3.38,1.45,3.45],
            staytop=[.12,0,9.54],staysheet=[.21,.71,3.09],stayfoot=[4.32,0,1.74])
        self.anchors={k:np.array(v,dtype=float) for k,v in self.anchors.items()}
        self.main=['tack','clew','luff','tip']
        self.fore=['foot','sheet','jib','jib']
        self.stay=['stayfoot','staysheet','staytop','staytop']
    def to_xy(self,a):
        if isinstance(a,str):a=self.anchors[a]
        return self.point(*a)
    def hull(self,s,t,z):
        # Port and starboard at sheer. Full at quarters, fine ends.
        q=(s+8.41)/12.95
        c=1.02+(.51 if s>-2 else .41)*abs((s+2.1)/6.65)**2.5
        beam=(1.-(abs((s+2.54)/(7.08 if s>-2.54 else 6.55)))**2.17)**.68
        return np.array([s,(beam*1.91)*t*(1.-.3*min(1,z*z)),c+z])
    def rail(self,start=-8.41,end=4.53,*,side=-1,z=0,n=8):
        return [self.point(*self.hull(s,side,z)) for s in np.linspace(start,end,n)]
    def fabric(self,kind,s,t):
        # Coons-like billow. Allow the free edges to curve in and
        # the pressed centres to fly away to port.
        a,b,c,d=[self.anchors[v] for v in getattr(self,kind)]
        lower=(1-s)*a+s*b
        upper=(1-s)*c+s*d
        r=lower*(1-t)+upper*t
        if kind=='main':
            displacement=.93*sin(pi*s**.77)*(1-.63*(2*t-1)**2)
            r+=np.array((.21,1,.03))*displacement
            r[0]+=.53*sin(pi*t)*s
            r[0]+=.22*sin(pi*s)*t
            r[2]+=.22*sin(pi*s)*(1.-t)
            r[1]+=.11*cos(2.8*pi*t+s*.69)*s
        else:
            main=kind=='fore'
            u=(1.-t)**.89
            r[1]+=sin(pi*t)*(.25+.57*s if main else .12+.21*s)+sin(pi*s**1.18)*u*(1.45 if main else .72)
            r[0]+=sin(pi*t)*(1.27*s-.035 if main else .26*s-.05)
            r[2]+=sin(pi*s)*(.83 if main else .36)*u
        return r
    def sail(self,kind,s,t):return self.to_xy(self.fabric(kind,s,t))
    def plot(self,points):return [self.to_xy(v) for v in points.split()]
    def edge(self,kind,path,n=6):
        pts=[]
        for (s,t),(u,v) in zip(path,path[1:]):
            pts.extend([self.sail(kind,s+a*(u-s),t+a*(v-t)) for a in np.linspace(0,1,n,endpoint=False)])
        return pts+[self.sail(kind,*path[-1])]
    def yard(self):
        return {k:tuple(round(x,1) for x in self.to_xy(k)) for k in self.anchors}
options=[
    dict(x=972,d=71,z=.56,course=25,heel=24,trim=6.4,rake=3.4,s=.94),
    dict(x=980,d=70,z=.48,course=29,heel=27,trim=6.9,rake=3.1,s=.85),
    dict(x=944,d=70,z=.43,course=11,heel=16,trim=6,rake=3.1,s=.89),
    dict(x=981,d=71,z=.48,course=19,heel=20,trim=7.4,rake=2.6,s=.93),
    dict(x=953,d=70,z=.38,course=19,heel=24.7,trim=7.8,rake=3.4,s=.95),
    dict(x=974,d=69,z=.38,course=7,heel=7,trim=5.5,rake=1.1,s=.84),
    {},
    dict(x=971,d=72,z=.51,course=29,heel=23,trim=6.5,rake=2.7,s=.97),
    dict(x=974,d=74,z=.68,course=15,heel=12,trim=3.3,rake=1.1,s=.89),
    dict(x=953,d=68,z=.02,course=8,heel=18,trim=6.5,rake=1.9,s=1.04),
    dict(x=966,d=69,z=.26,course=22,heel=18,trim=4.3,rake=2.1,s=.93),
    dict(x=992,d=69,z=.26,course=34,heel=16,trim=4.2,rake=2.2,s=1.01),
]
if __name__=='__main__':
    for opt in options:
        rig=Cutter(**opt)
        a=rig.yard()
        print(*(k+str(a[k]) for k in ['bow','stern','peak','tip','boom','sprit','sheet','staysheet']))
