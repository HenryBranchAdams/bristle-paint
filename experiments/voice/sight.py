"""A moving palette. Lay a real trial in front of each proposed correction."""

from dataclasses import dataclass
import json
from math import cos, radians, sin
from pathlib import Path
from random import Random

import numpy as np

from .easel import Easel


def perceptual(samples):
    """A daylight response. Opponent axes suffice for the local comparisons."""
    x=np.asarray(samples,dtype=np.float64)[...,:3]
    r,g,b=np.moveaxis(np.maximum(0,x)**(1/3),-1,0)
    return np.stack((100*(.24*r+.66*g+.1*b),46*(r-g),32*(g-b)),axis=-1)


def colour(c):
    x=np.asarray(list(bytes.fromhex(c)),dtype=np.float64)/255
    return perceptual(np.where(x>.04045,((x+.055)/1.055)**2.4,x/12.92))


@dataclass
class Plane:
    x: float
    y: float
    width: float
    length: float
    angle: float
    key: str
    temperature: str=""
    ambition: float=.84

    def __post_init__(self):
        self.u=cos(radians(self.angle))
        self.v=sin(radians(self.angle))

    def point(self,t,a):
        s=t*self.length
        z=a*self.width
        return self.x+s*self.u-z*self.v,self.y+s*self.v+z*self.u

    def probes(self):
        return [self.point(t,a) for t in (-.48,-.27,0,.27,.48)
                for a in (-.8,-.43,-.19,0,.19,.43,.8)]


class Sight:
    """Value planes and their neighbours are a drawing, not a pixel target.

    A trial can displace more wet paint than it lays. Judge what remained
    and moved at the margins as well as what came off the brush. Pay special
    attention to sharp changes at the boundary of each *neighbouring* plane.
    """
    def __init__(self,e,seed,steps=2):
        self.e=e
        self.p=e.p
        self.rng=Random(seed)
        self.steps=steps
        self.record=[]
        self.layers=[]
        self.look={}
        self.axes={}

    def rake(self, patch):
        return perceptual(self.p.probe(*patch.probes())).reshape(5,7,3)

    def candidate(self, plane, i, lift, current):
        r=self.rng
        g=r.uniform
        h=plane.width
        off=g(-.16,.16)
        join=g(-.08,.08)
        t=g(-.14,.09)
        roll=g(-43,43)
        # A cool side of the brush, a ragged flat, or a dry stroke moving
        # existing paint. Include a broken narrow correction on a second pass.
        alt=plane.temperature or plane.key
        indices=(("f","h","m"),("k","s","h"),("b","s","f"))
        family=r.choice(indices[i])
        body=g(43,81) if i==0 else g(70,138)
        force=g(.58,.85)
        color=plane.key+" "+alt if r.random()<.44 else plane.key
        if i==2:
            # Put back a trace of what the previous pass missed.
            if family=="b":
                color=None
            elif lift>0:
                color=alt
            else:
                color=plane.key
            roll=g(-43,43)
            body*=.67
        d=.49 if i==0 else g(.27,.56)
        if lift:
            d*=.76
        factor=(1,.74,.64)[i] * (.73 if lift else 1)
        name=family+str(max(3,round(h*factor)))
        reverse=1 if r.random()>.43 else -1
        q=[plane.point(j*reverse*d+t,k+off) for j,k in
           ((-1,join),(-.39,-join),(.41,g(-.06,.06)),(1,-join))]
        cover=1 if i==0 else g(.57,.88)
        impasto=dict(b=body,d=cover,m=g(.03,.26),s=g(.24,.61) if i==0 else g(.52,1.1),
                     p=(g(.28,.58),force,g(.47,.77),g(.13,.41)),
                     l=g(-.41,.41),t=(roll,roll+g(-28,24),roll+g(-31,29)),clean=True)
        if color is None:
            impasto.update(s=g(1.27,3),f=0)
        return name,color,q,impasto

    @staticmethod
    def cost(paint, goal, old, previous):
        # Compare groups of values at distance and lighter half-tones when close.
        core = paint[:,2:5]
        middle=core.mean((0,1))
        error=middle-goal
        broad=3.2*error@error
        local=np.mean(np.sum((core-goal)**2,axis=-1))
        # Protect a neighbour. An unrestricted solution would flatten the
        # entire strip, and a perfect central stripe could divide two shapes.
        rim=np.mean((paint[:,[0,6]]-old[:,[0,6]])**2)
        undesired=np.maximum(0,np.abs(np.diff(paint[...,0],axis=1))-np.abs(np.diff(previous[...,0],axis=1))-6)
        jumps=np.mean(undesired**2)
        return float(broad + .48*local + 1.4*rim + 1.12*jumps)

    def paint(self, plane):
        e=self.e
        p=self.p
        start=self.rake(plane)
        goal=colour(plane.key)
        first_mean=start[:,2:5].mean((0,1))
        goal=plane.ambition*goal+(1-plane.ambition)*first_mean
        current=start
        for j in range(self.steps):
            initial=self.cost(current,goal,start,current)
            if initial<27:
                self.record.append((plane.x,plane.y,"enough",initial,initial))
                return
            candidates=[self.candidate(plane,i,j,current) for i in range(3)]
            for tool in candidates:
                e.tool(tool[0])
            scored=[]
            for candidate in candidates:
                tool,c,q,d=candidate
                with p.trial():
                    e.mark(tool,c,q,**d)
                    observed=self.rake(plane)
                    scored.append(self.cost(observed,goal,start,current))
                e.count-=1
            # A small preference for retaining the current passage.
            best=int(np.argmin([initial*.965]+scored))
            label="leave"
            if best:
                tool,c,q,d=candidates[best-1]
                e.mark(tool,c,q,**d)
                current=self.rake(plane)
                label=tool if c is not None else "dry"
            self.record.append((plane.x,plane.y,label,initial,*scored))
            if not best:
                return

    def sweep(self, *records):
        for args in records:
            self.paint(Plane(*args))

    def report(self, path):
        Path(path).parent.mkdir(exist_ok=True,parents=True)
        Path(path).write_text(json.dumps(self.record,separators=(",",":"))+"\n")

