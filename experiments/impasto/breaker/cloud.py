"""Three-dimensional lights for the outer bar.
x is east, y points down, s is distance away from the rain.
No color here is laid directly onto canvas.
"""
from pathlib import Path
import numpy as np
from scipy.ndimage import map_coordinates,gaussian_filter
from PIL import Image
from math import ceil
def cut(v):
    return v.clip(0,1)
def smooth(v):
    v=cut(v)
    return v*v*(3-2*v)
def mix(a,b,t):return a+(b-a)*t[...,None]
def color(hex):return np.array(list(bytes.fromhex(hex)),np.float32)
def length(a,b):return np.sqrt(a*a+b*b)
def gaussian(x,y,a,b,sx,sy):
    return np.exp(-.5*(((x-a)/sx)**2+((y-b)/sy)**2))
class Field:
    def __init__(self,seed=941,size=2):
        self.z=size
        self.y,self.x=np.mgrid[0:346.:size,0:1200.:size].astype(np.float32)
        self.y+=size/2
        self.x+=size/2
        self.rng=np.random.default_rng(seed)
        self.path=Path('work/impasto/trial')
        self.path.mkdir(parents=True,exist_ok=True)
        self.layers=[]
        x,y=self.x,self.y
        w=(x-733)/765; h=(213-y)/765
        self.phase=(.04+.96/(1+7*(w*w+h*h))**2.3)
        self.heat=np.exp(-(w*w*3+h*h*4.6))
        self.sun=gaussian(x,y,738,209,205,97)
    def n(self,x,y,z=0,s=50,k=1,wind=0):
        u=self.rng.normal(size=(32,32,32)).astype(np.float32)
        z=np.asarray(z,dtype=np.float32)
        return map_coordinates(u,np.broadcast_arrays(z/s+2.,(y+x*wind)/s/k,x/s),mode='grid-wrap',order=1)*1.85
    def fract(self,x,y,z=0,s=50,k=1,wind=0):
        return self.n(x,y,z,s,k,wind)+self.n(x,y,z,s*.43,k,wind)*.61+self.n(x,y,z,s*.18,k,wind)*.35+self.n(x,y,z,s*.079,k,wind)*.21
    def high(self):
        x,y=self.x,self.y
        s=self.sun
        # Soft band of high-altitude dust and ice.
        dx=x-733; dy=y-199
        f=self.fract(x,y,s=152,k=.34,wind=-.05)
        shift=y+f*7.-(x-733)*.045
        sky=mix(color("456080"),color("f7bd87"),smooth((shift+65)/284))
        sky=mix(sky,color("eb7538"),smooth((shift-207)/133))
        sky=mix(sky,color("ffe686"),s*.89)
        light=np.exp(-(dx/117)**2-(dy/62)**2)
        sky=mix(sky,color("fffdd4"),1-(1-light)**2)
        # Upper cloud decks thinning into streaks caught below.
        cy=y+np.sin(x/160-2)*16
        jitter=self.fract(x,cy,s=99,k=.17,wind=-.045)
        t=smooth((123-cy+f*22+29*jitter)/111)*.89
        sky=mix(sky,mix(color("69637a"),color("fabe8b"),smooth(.35+(y-155)*.003+light+jitter*.115)),t)
        # Copper band.
        sy=self.fract(x+cy*.33,cy,s=82,k=.105,wind=.016)
        m=cut((y-164)/125)*.46*cut(.81+sy*.29)
        sky=mix(sky,mix(color("934161"),color("ff8643"),s),m)
        self.rgb=sky
        self.layers.append(sky.copy())
    def banks(self,shapes,*,z=5,dz=3,noise=18,s=67,k=.76,wind=.13,frequency=1,tau=1,
              night="363446",shade="844457",light="e6753e",vapor="eeb878",bias=0,back=0,scatter=1):
        # Ellipsoids in a turbulent moving frame. Allow tangential shear
        # in the wind direction, and independently stretch the horizontal.
        x0,y0=self.x,self.y
        zz=np.arange(-z,z+1,dtype=np.float32).reshape(-1,1,1)*dz
        x0=x0[None,...]
        y0=y0[None,...]
        a=self.fract(x0,y0,zz,s=s,k=k,wind=wind)
        y=y0+noise*a*k*.58
        x=x0+noise*self.fract(x0+38,y0-7,zz,s=s*.67,k=k,wind=wind)*.49
        d=np.full_like(x,-10.)
        for u,v,w,h,q,r,twist in shapes:
            f=(x-u)/w
            g=(y-v+(x-u)*twist)/h
            d=np.maximum(d,1-f*f-g*g-((zz-q)/r)**2)
        extinction=smooth(.33+d*frequency+a*.19+min(.12,noise*.007)*self.n(x,y,zz,s*.055,k=k))*tau*dz
        # Integrate sunlight back through each slice under the same sky.
        # Camera ray divergence toward the sun separates the day rim from
        # the center. Half steps at the boundaries of scattering volumes.
        distance=np.zeros_like(self.x)
        running=np.zeros_like(self.x)
        keep=np.ones_like(running)
        air=color(night)
        rim=color(light)
        base=color(shade)
        sky=color(vapor)
        glow=self.heat
        horizon=np.exp(-((self.y-252)/109)**2)
        g1=self.phase
        xstep=(736-self.x)/544*dz/self.z
        ystep=(196-self.y)/544*dz/self.z
        crd=np.stack((self.y/self.z-.5+ystep,self.x/self.z-.5+xstep))
        basin=gaussian(self.x,self.y,719,223,312,92)
        skyward=extinction.sum(axis=0)
        tops=np.cumsum(extinction,axis=1)
        bottoms=tops[:,-1:]-tops
        rgb=np.zeros(self.rgb.shape,np.float32)
        for i in range(len(zz)-1,-1,-1):
            di=extinction[i]
            running=map_coordinates(running,crd,order=1,mode='nearest')
            dist=running+.5*di
            running+=di
            # Ambient shadowing and multiple scattering from above and below.
            cool=np.exp(-tops[i]*.15)*.5
            under=np.exp(-bottoms[i]*.16)
            low=cut(.14+under*.72+.15*horizon+bias)
            forward=np.exp(-dist*.42)*g1
            hot=np.exp(-dist*.057)
            warmth=cut((hot**1.46*(.46+under*.52)+.13*horizon+.24*basin)*(.76+.24*glow))
            body=air+np.array([47,59,70],np.float32)*cool[...,None]+np.array([21,13,11],np.float32)*np.exp(-bottoms[i]*.031)[...,None]
            body=mix(body,base,low*(.48+.45*hot))
            body=mix(body,rim,cut((.63+forward*.8)*warmth*scatter))
            body=mix(body,sky,cut(.04*hot+forward*scatter*.78+g1*hot**2*.37))
            body+=gaussian(self.x,self.y,732,199,94,71)[...,None]*np.array([31,29,12])
            # Back-to-front compositing with only the sky as boundary.
            transmit=np.exp(-di)
            rgb=mix(body,rgb,transmit)
            keep*=transmit
        self.rgb=self.rgb*keep[...,None]+rgb
        self.layers.append(self.rgb.copy())
    def render(self):
        self.high()
        # Small banks on the horizon, vertical eddies piling up.
        self.banks([
         (190,298,400,58,0,11,.04),(544,291,118,18,-1,9,.04),
         (509,266,85,23,0,7,.01),(598,277,31,19,0,11,-.02),(635,282,18,14,9,10,-.11),
         (827,319,88,7,0,8,.02),(812,303,30,29,5,8,-.03),(811,286,22,19,4,8,.44),(798,265,14,18,3,10,.33),(833,281,20,22,2,10,-.08),(906,271,32,23,0,8,-.06),(791,317,45,17,0,10,-.08),(872,285,40,29,1,12,-.34),
         (833,302,47,26,0,10,-.16),(930,324,96,44,-8,13,.09),
         (1061,315,86,31,0,7,-.16),(1160,307,106,35,0,12,.12),
         (1146,294,53,32,2,10,.18),(1037,303,38,22,6,8,-.22)
        ],z=7,noise=8,s=33,k=.75,dz=2,wind=.04,tau=.29,night="93515c",shade="b95d4d",light="ef984a",vapor="ffe7a3",scatter=1.14)
        # Rose shelf across the top right, isolated small parting clouds.
        self.banks([
          (1285,69,224,63,0,42,-.03),(1047,96,162,44,17,43,-.11),
          (1168,134,162,30,-15,29,-.013),(952,84,103,38,-4,39,-.12),
          (831,108,167,19,0,28,-.08),(791,126,79,11,18,18,.05),
          (961,164,108,15,12,16,-.04),(1035,153,112,11,12,12,.085),(1099,136,108,8,2,12,.065),(1050,195,53,4,2,18,.045),(921,169,34,6,12,8,.12),
          (1226,176,264,17,0,16,-.04),(1167,212,94,14,13,18,.035),
          (1124,220,55,6,-10,11,.072),(850,228,85,7,6,11,.13),
          (704,257,72,4,0,14,.015),(645,224,76,6,6,8,-.025),(682,196,34,5,12,6,0.04),
        ],z=9,dz=4,noise=19,s=87,k=.36,wind=-.057,tau=.34,night="634e60",shade="ac5e59",light="ed7f55",vapor="ffcd83",scatter=1.36)
        # Opaque front.
        self.banks([
          (109,-19,525,158,0,82,-.2),(404,-8,289,150,-7,76,.12),
          (320,77,186,114,-12,59,.2),(138,110,215,123,2,57,-.07),
          (60,135,139,117,-31,56,.12),(235,172,95,51,-8,40,.13),
          (395,150,152,49,12,41,.18),(504,129,129,39,15,49,.13),
          (455,180,119,21,14,26,.21),(515,164,75,23,6,28,-.11),
          (542,135,70,43,35,61,.19),(646,83,61,34,10,42,.18),
          (701,32,73,41,0,54,.27),(723,3,88,37,31,65,-.01),
          (234,212,159,21,7,30,.085),(396,226,133,12,-25,23,.21),
          (605,166,72,11,27,18,.22),(105,257,156,23,0,28,-.06), (341,170,99,28,15,32,.05), (310,212,47,22,5,16,.02), (760,7,48,71,-11,37,.16), (577,178,49,14,-11,22,.09), (471,228,96,10,-27,31,.02), (649,141,62,25,23,37,.32), (732,84,32,22,19,28,.35),
        ],z=14,dz=5,tau=.31,s=101,noise=23,k=.61,wind=.17,night="202237",shade="553951",light="e74b25",vapor="ffc87c",scatter=1.05,frequency=1.55)
        # Falling rain through the shadow. Warmer spray at the foot.
        x,y=self.x,self.y
        drop=self.fract(x+.57*y,y,s=42,k=6,wind=0.)
        veil=smooth(.42+(y-199)/167+.065*drop)*smooth((363-x+.42*(330-y)+19.*drop)/265)
        self.rgb=mix(self.rgb,mix(color("3c4158"),color("94868a"),smooth((y-174)/199+drop*.064)),.83*veil)
        self.rgb=mix(self.rgb,color("cf9883"),.27*smooth((y-209)/144)*smooth((632-x+14.*drop)/293))
        # Silvery reflected light in the vault overhead.
        overhead=gaussian(x,y,125,37,429,97)
        t=self.fract(x,y,s=171,k=.49,wind=.15)
        self.rgb=mix(self.rgb,mix(color("2a3142"),color("8ca1ac"),smooth(.39+.24*t)),overhead*smooth((172-y+t*28)/242)*.65)
        self.rgb=mix(self.rgb,color('fffee5'),gaussian(x,y,733,208,67,24)*.93)
        self.layers.append(self.rgb.copy())
        return self
if __name__=='__main__':
    import sys
    name=sys.argv[1];z=float(sys.argv[2]) if len(sys.argv)>2 else 2
    F=Field(size=z).render()
    for i,f in enumerate(F.layers):
        Image.fromarray(f.clip(0,255).astype('uint8')).save(F.path/(name+str(i)+'.png'))
    np.savez_compressed(F.path/(name+'.npz'),layers=F.layers)
