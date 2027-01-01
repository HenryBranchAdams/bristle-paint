"""Look up at the sitter, then down at the easel. Move or leave the paint.

A grade of the sitting consists of spatial landmarks in the room, valued
with a nine-note string of colours and viewed as small groups. No image
of the sitter is rendered. No mark can be put down except by a loaded or
dirty tool. The painter may choose a broken and apparently less accurate
passage over a smooth one to maintain the direction of the plane.
"""
from __future__ import annotations

from math import cos, sin, pi
from random import Random
from time import perf_counter

import numpy as np
from scipy.spatial import cKDTree
from scipy.stats.qmc import Halton

from .sitting import Sitter, BONE, flesh, bump
from .sight import perceptual
from .unison import Poses, palette, rgb, hexes


def notes(x):
    return perceptual(np.where(x>10.31,((np.maximum(x,0)/255+.055)/1.055)**2.4,x/(255*12.92)))


def srgb(a):
    return 255*np.where(a>.0031308,1.055*np.maximum(0,a)**(1/2.4)-.055,12.92*a)


def signed(x):
    return np.minimum(1,np.maximum(0,x))


def model(e,night=False):
    light=(.55,-.63,.43) if night else (-.63,-.54,.61)
    return Poses(e,model=Sitter(angles=(30,6,-8),at=(338,246),light=light),key=.88 if night else 1.07)


def features(x,y,tone,n):
    """Occlusion and local colour. Leave space to draw into the sockets."""
    a=abs(x)
    v=y+x*.035
    u=x+.065*(y-4)
    join=y+1.8*np.exp(-((x+22)/8)**2)-.064*x
    half=np.clip((tone[...,1]-25)/125,0,1)
    def touch(f,s,c):
        return palette(f, rgb(c)[0]*np.ones_like(f),signed(s))
    # Too many oranges kill the turning greens.
    brown=tone@np.array([.28,.61,.11])
    tone=palette(tone,np.repeat(brown[...,None],3,axis=-1),.11+.11*half)
    tone+=.3*np.array([3,1,6])
    tone*=1.02
    # Broad quiet space behind the head and across the temple.
    tone=touch(tone,.71*bump(x,y,-62,-34,15,81),"39221e")
    tone=touch(tone,.84*bump(x,y,-42,-60,23,16),"201b18")
    tone=touch(tone,.73*bump(x,y,26,-64,39,11),"261915")
    tone=touch(tone,.79*bump(x,y,-44,85,30,21),"2b1c1b")
    tone=touch(tone,signed((.28-n)*1.72),"32211e")
    # Like a ridge of bone under skin, ending just shy of the orbit.
    tone=touch(tone,.58*bump(a,v+.031*(a-38)**2,33,-15,17,3.4),"291d1b")
    tone=touch(tone,.65*bump(a,v,31,-3,18,10),"462823")
    tone=touch(tone,.55*bump(a,v,30,0,16,5),"27181b")
    tone=touch(tone,.23*bump(a,v,29,7,13,4),"834737")
    tone=touch(tone,.31*bump(a,v,36,13,17,6),"b38066")
    tone=touch(tone,.24*bump(a,y,29,30,16,13),"ba5141")
    # Warm at the turn, violet in the base of the nose.
    tone=touch(tone,.28*bump(abs(u),y,10,35,8,6),"ab4331")
    tone=touch(tone,.58*bump(u,y,0,40,16,3),"5e2720")
    tone=touch(tone,.74*bump(abs(u),y,9,39,5,2.2),"35191b")
    tone=touch(tone,.23*bump(x,y,0,46,3,7),"683427")
    # One corner has begun to rise. Don't draw the seam until later.
    tone=touch(tone,.74*bump(x,join,1,56,20,4.5),"71322a")
    tone=touch(tone,.73*bump(x,join,0,61,20,2.6),"2e1518")
    tone=touch(tone,.52*bump(x,join,1,65,18,4),"a5503a")
    tone=touch(tone,.41*bump(x,join,-21,60,5,4),"4a231e")
    tone=touch(tone,.24*bump(x,join,0,72,17,4),"4f302a")
    return tone


def roots(head,count=16000):
    # A cloud of samples on the surface in millimetres. Throw away
    # occluded landmarks behind nearer planes of the head.
    ux,y=Halton(2,scramble=False).random(count).T
    y=y*172-68
    w=BONE(y)[:,0]
    x=(ux*1.94-.97)*w
    s=flesh(x,y)
    q=head.proj(s)
    z=(s@head.pose.T)[:,2]
    n=head.form(x,y)[:,2]
    v=(n>.105)&(y>-67+27*x**2/64**2+np.maximum(0,-x)*.32)
    which=np.where(v)[0]
    close=cKDTree(q[which]).query(q[which],k=7)
    dz=z[which[close[1]]]-z[which,None]
    take=which[(dz-1.7*close[0]).max(1)<6]
    return x[take],y[take],q[take],n[take]


def flow(x,y):
    """Hands around the arc of the cheek, across the skull, along the bridge."""
    if y<-14:
        return (-.24+.48*x/63,1/155)
    if y<9 and abs(x)>14:
        return (-.225 if x<0 else -.48,.012)
    if y<34 and abs(x)<15:
        return (1.26 if abs(x)<7 else 1.06,-.002)
    if y<45 and abs(x)>27:
        return (-.68-x/160,-.003)
    if y<54 and abs(x)>20:
        return (1.06,-.008)
    if y>74 or (y>56 and abs(x)>26):
        return (-.2-.026*x,-.01)
    return (-.13,-.005)


class Attend:
    def __init__(self,pose,seed=2978,count=12500):
        self.e=pose.e
        self.p=self.e.p
        self.pose=pose
        self.r=Random(seed)
        self.record=[]
        self.t=perf_counter()
        x,y,self.q,n=roots(pose.head,count=count)
        self.x=x
        self.y=y
        self.tree=cKDTree(self.q)
        self.xyz=np.stack((x,y,n),axis=1)
        self.desired=features(x,y,pose.lit(x,y,0)[0],n)
        self.values=notes(self.desired)
        self.point=self.q.tolist()
        self.o=np.arange(len(x))
        self.measured=self.observe(self.o)
        self.bias=np.ones(len(x))
        self.tally=0

    def observe(self,indices):
        return np.array(self.p.probe(*(self.point[i] for i in indices)))[:,:3]

    def trial(self,indices,centre,angle,bow,thick,long,mode):
        # Compare a broken, oblique touch with a more loaded stroke.
        # Lift to a flick, or let the pressure straighten the hairs.
        r=self.r
        a=angle+r.uniform(-.23,.23)
        roll=r.uniform(-26,29)
        kind=r.choice("hfks" if mode==0 else "rffmhb")
        bare=kind=="b"
        if r.random()<.45:
            a+=pi
            bow=-bow
        if mode:
            a+=r.uniform(-1.1,1.1)
            long*=r.uniform(.57,1.07)
            thick*=r.uniform(.64,.95)
        along=np.array((cos(a),sin(a)))
        across=np.array((-sin(a),cos(a)))
        w=max(3,round(thick))
        t=self.e.tool(f"{kind}{w}")
        length=max(long*.73,1)
        camber=.6*bow+r.uniform(-.083,.083)/length
        if kind=='k':
            length*=.83
        lead=w*dict(r=.143,f=.105,b=.098,m=.09,k=-.081,h=-.01,s=.031)[kind]
        shift=r.uniform(-.19,.19)*w
        abscissa=np.array([-.57,-.17,.19,.53])*length
        points=centre+np.outer(abscissa+lead,along)+np.outer(
            shift+camber*abscissa**2+np.array([.04,-.04,.02,-.06])*w, across)
        u,v=(
            (self.q[indices]-centre)@along, (self.q[indices]-centre)@across)
        charges=[]
        for cross in (-.32,.02,.38):
            tap=np.exp(-(u/(long*.38))**2-((v-cross*w)/(.21*w))**2)
            tap/=max(1e-8,tap.sum())
            color=tap@self.desired[indices]
            ground=tap@srgb(self.measured[indices])
            bite=color+.22*(color-ground)
            charges.append(bite+r.uniform(-3.5,4.5))
        thin=r.random()<.23
        pressure=(r.uniform(.23,.48),r.uniform(.62,.83),r.uniform(.59,.82),r.uniform(.12,.46))
        color=None if bare else hexes(charges)
        opts=dict(b=r.uniform(43,105),p=pressure,m=.4 if thin else r.uniform(0,.19),
                  d=r.uniform(.45,.91) if thin else r.uniform(.83,1.),s=2.6 if bare else r.uniform(.25,.72),
                  t=roll,clean=True)
        return t,color,points.tolist(),opts

    def pull(self,mark):
        t,color,q,opts=mark
        self.e.mark(t,color,q,**opts)

    def score(self,target,value,taps,near):
        # Test the room value of a group and the individual sites.
        delta=perceptual(value)-target
        delta[:,1:]*=1.33
        distant=taps@delta
        return np.sum(distant**2)*.55+np.sum((delta**2).sum(1)*near)*.45

    def touch(self,index,width):
        r=self.r
        pos=self.q[index]
        phi,arc=flow(self.x[index],self.y[index])
        thick=r.uniform(.66,1.34)*width
        long=thick*r.uniform(1.22,2.29)
        radius=(long*.9+thick*1.13)
        indices=np.asarray(self.tree.query_ball_point(pos,radius))
        u,v=(self.q[indices]-pos).T
        across=v*cos(phi)-u*sin(phi)
        along=u*cos(phi)+v*sin(phi)
        # Three groups across the paint, as far away as the room permits.
        wt=np.exp(-(along/(long*.53))**2-(across/(thick*.87))**2)
        wt/=wt.sum()
        taps=np.exp(-((across[None,:]/thick-np.array([[-.52],[0],[.52]]))/.48)**2
                    -(along/(long*.56))**2)
        taps/=np.maximum(1e-8,taps.sum(1,keepdims=True))
        target=self.values[indices]
        current=self.measured[indices]
        centre=self.score(target,current,taps,wt)
        best=.963*centre
        decision=None
        for mode in (0,1):
            cand=self.trial(indices,pos,phi,arc,thick,long,mode)
            with self.p.trial():
                self.pull(cand)
                self.e.count-=1
                actual=self.observe(indices)
            cost=self.score(target,actual,taps,wt)
            if cost<best:
                best=cost
                decision=cand
                after=actual
        if decision:
            self.pull(decision)
            self.tally+=1
            self.measured[indices]=after
        name=decision[0] if decision else 'leave'
        self.record.append([float(pos[0]),float(pos[1]),float(centre),float(best),name])
        r2=((u*u+v*v)/width**2)
        self.bias[indices]*=.12+.88*(1-np.exp(-r2/1.3))
        return decision

    def pass_(self,width,count):
        # Prefer broad regions of discrepancy. At the last passes
        # ask more often about the interior of the face.
        self.bias[:]=1
        self.measured=self.observe(self.o)
        population=self.o.tolist()
        for _ in range(count):
            choices=self.r.sample(population,24)
            dist=perceptual(self.measured[choices])-self.values[choices]
            err=np.sum(dist**2,axis=1)
            loss=err*self.bias[choices]
            pick=choices[int(np.argmax(loss))]
            self.touch(pick,width)
        print("looked",width,len(self.record),self.tally,round(perf_counter()-self.t,1),flush=True)

    def finish(self,script):
        for w,n in script:
            self.pass_(w,n)
        return self.record
