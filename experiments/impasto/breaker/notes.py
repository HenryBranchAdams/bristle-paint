"""A director for painting by eye against a sculpted subject.

Paint at the scale of a mass, never a pixel. Follow its underlying flow and
choose paint from the error over a whole footprint. A trial does the real
pick-up, compression and release. In most places we would rather leave the
first pass conspicuously visible.
"""
from easel import *
from scipy.ndimage import gaussian_filter as blur,uniform_filter
def norm(a):return np.sum(a*a,axis=-1)
def to_lab(a):
    # opponent space, weight hue and temperature more than in Oklab
    m=np.array([[.41222147,.53633254,.05144599],[.21190350,.68069955,.10739696],[.08830246,.28171884,.62997870]])
    m2=np.array([[.21045426,.79361779,-.00407205],[1.97799850,-2.42859221,.45059371],[.02590404,.78277177,-.80867577]])
    return np.cbrt(a@m.T)@m2.T * np.array([100,137,126])
def linear(a):
    v=a/255
    return np.where(v>.04045,((np.maximum(v,0)+.055)/1.055)**2.4,v/12.92)
def srg(a):return (np.maximum(a,0)**(1/2.4)*1.055-.055)*255
def angle_mod(t):return (t+pi*.5)%pi-pi*.5
def filtered(a,s):
    return blur(a,(s,s) if a.ndim==2 else (s,s,0),mode="nearest")
def l2(a,b):return (a[...,0]-b[...,0])**2+(a[...,1]-b[...,1])**2+(a[...,2]-b[...,2])**2
def structure(v,sigma):
    gy,gx=np.gradient(v,axis=(0,1))
    u=filtered(np.sum(gy*gy-gx*gx,axis=-1),sigma)
    v=filtered(-2*np.sum(gy*gx,axis=-1),sigma)
    a=np.arctan2(v,u)*.5
    conf=np.sqrt(u*u+v*v)/(np.maximum(filtered(norm(gy)+norm(gx),sigma),.0001))
    return a,conf
def size(s):return int(s[1:]) if isinstance(s,str) else s
class Notes:
    def __init__(self,e,rect,sample,step=5,seed=171):
        self.e,self.p=e,e.p
        self.rng=np.random.default_rng(seed)
        self.r=self.rng.uniform
        self.R=Random(seed)
        l,t,w,h=self.rect=rect
        self.step=step
        q,m=max(1,round(h/step)),max(1,round(w/step))
        self.rows,self.cols=q,m
        y,x=np.mgrid[:q,:m]
        self.x=l+(x+.5+self.r(-.39,.39,x.shape))*w/m
        self.y=t+(y+.5+self.r(-.39,.39,x.shape))*h/q
        self.points=list(zip((self.x*e.z).ravel().tolist(),(self.y*e.z).ravel().tolist()))
        self.idx=np.arange(x.size).reshape(x.shape)
        self.target,self.conf,self.prior,*other=sample(self.x,self.y)
        self.lab=to_lab(linear(self.target))
        self.value=np.zeros_like(self.lab)
        self.shadow=np.zeros(x.shape)
        self.order=np.zeros(x.shape)
        self.dryness=np.zeros(x.shape)
        self.wash=np.zeros_like(self.target)
        self.read()
    def probe(self,idx):
        data=self.points if idx is None else [self.points[v] for v in self.idx[idx].ravel().tolist()]
        results=np.asarray(self.p.probe(*data))
        shape=self.idx[idx].shape if idx is not None else self.idx.shape
        a=results[:,:3].reshape(shape+(3,))
        return to_lab(a),srg(a),results[:,3].reshape(shape),results[:,4].reshape(shape)
    def read(self):
        self.value,self.wash,self.shadow,self.dryness=self.probe(None)
    def report(self):
        return np.round(np.percentile(np.sqrt(norm(self.lab-self.value)),(50,75,90,98)),2)
    def patch(self,x,y,d):
        l,t,w,h=self.rect
        xs=round((x-l)/w*self.cols)
        ys=round((y-t)/h*self.rows)
        n=ceil(d/self.step+1.)
        return np.s_[max(0,ys-n):ys+n+1,max(0,xs-n):xs+n+1]
    def fit(self,which,focus=1,ratio=1,fuzz=.12,pull=.19,density=.8,body=90,tack=0,blender=.04,wild=.0,
            grace=0,yield_pa=121,lean=.54,alternates=1,ridge=.00015,shear=.76,tilt=1,curve=1):
        g=self.R.uniform
        W=size(which)
        tiny=max(.001,.18*W/self.step)
        xx,yy=self.x,self.y
        if not hasattr(self,'turn') or self.count%21==0:
            self.turn,self.strength=structure(filtered(self.lab,.55*tiny),tiny*1.6)
            self.average=filtered(self.lab,tiny)
        if self.count%4==0:
            self.supply=filtered(self.value-self.lab,tiny)
            err=np.sqrt(norm(self.supply))
            self.pos=(self.conf*np.maximum(.31,err-1.8)*np.exp(-self.order*1.5)).reshape(-1)
        r=self.rng.integers(len(self.pos),size=round(focus*48+5))
        m=r[np.argmax(self.pos[r]*self.r(.45,1.05,r.shape))]
        j=np.unravel_index(m,xx.shape)
        x,y=xx[j],yy[j]
        # Orientation from subject/pressure and guiding wind.
        idx=self.patch(x,y,W*2.2)
        dx,dy=xx[idx]-x,yy[idx]-y
        radius=(dx*dx+dy*dy)/(W*W)
        current=self.value[j]
        goal=self.lab[j]
        delta=self.average[j]-current
        dot=np.sum((self.lab[idx]-self.value[idx])*delta,axis=-1)
        ok=np.exp(-norm(self.lab[idx]-goal)/(121+norm(delta)*.15))
        u=np.maximum(.0,dot/(3+norm(delta)))
        weights=np.exp(-.46*radius)*ok* np.maximum(.1,np.minimum(1.2,u))
        mu=np.sum(weights)
        a=np.sum(weights*(dx*dx-dy*dy))
        b=2*np.sum(weights*dx*dy)
        base=atan2(b,a)/2
        conf=sqrt(a*a+b*b)/(np.sum(weights*(dx*dx+dy*dy))+.1)
        desire=self.prior[j]
        t=desire+angle_mod(self.turn[j]-desire)*min(.83,self.strength[j]*.91)
        t+=angle_mod(base-t)*min(.72,conf*.87)
        t+=self.R.gauss(0,fuzz)
        if self.R.random()<.51:t+=pi
        # Length and placement come from the area of compatible light
        # in a strip through the chosen mass. Let the tail get dirty.
        x0=x;y0=y
        forward=dx*cos(t)+dy*sin(t)
        cross=dy*cos(t)-dx*sin(t)
        core=weights*np.exp(-1.5*(cross/W)**2)
        area=core.sum()+1e-6
        origin=np.sum(core*forward)/area
        side=np.sum(core*cross)/area
        length=3.5*sqrt(np.sum(core*(forward-origin)**2)/area)/W
        length=bound(length+g(-.41,.43),.64,4.5)*ratio
        length=min(7.,length)*W
        x=x0+origin*cos(t)-side*sin(t)*.76
        y=y0+origin*sin(t)+side*cos(t)*.76
        sx,sy=g(-.12,.12)*W,g(-.14,.14)*W
        sag=g(-.32,.36)*curve*sqrt(W*length*.5)
        def gesture(pos):
            o=g(-.056,.056)*W
            z=pos-.5
            adj=o+z*z*4*sag
            return x+z*length*cos(t)-adj*sin(t)+sx,y+z*length*sin(t)+adj*cos(t)+sy
        pts=[gesture(q) for q in [0,g(.22,.36),g(.5,.72),1]]
        w=core*np.exp(-1.6*((forward-origin)/length)**2)
        w=w/(w.sum()+1e-8)
        want=(w[...,None]*self.target[idx]).sum(axis=(0,1))
        have=(w[...,None]*self.wash[idx]).sum(axis=(0,1))
        want=(want*.63+self.target[j]*.37)
        goal=want+(want-have)*g(-.02,.24+pull)
        zone=self.patch(x,y,(length+W)*.56+W*.42)
        gs=self.lab[zone]
        save=self.value[zone]
        old=norm(save-gs)
        w0= .28+.72*self.conf[zone]
        best=None
        merit=-1.e5
        self.e.brush(which)
        if blender>0:self.e.brush('b'+str(W))
        useblend=self.R.random()<blender
        if grace>0 and norm(delta)<grace**2:
            self.order[j]+=1
            self.pos[m]=0
            return False
        n0=self.e.n
        for alt in range(alternates):
            pressure=(g(.11,.62),g(.54,.88),g(.41,.83),g(.01,.41))
            extra=dict(t=(g(-34,39)*tilt,g(-28,32)*tilt,g(-44,49)*tilt), l=(g(-lean,lean),g(-lean,lean)),P=pressure)
            if useblend:
                info=('b'+str(W),'!',pts,dict(**extra,S=g(.83,2.7)))
            else:
                volume=bound(g(.76,1.26)*body,10,285)
                temp=self.R.gauss(0,6+wild*8)
                extra.update(b=volume,d=bound(g(.53,1.12)*density,.12),y=g(.71,1.52)*yield_pa,a=tack*g(.56,1.26),S=g(.37,1.38)*shear)
                c=goal+self.r(-4,4,3)
                if alt==1 or self.R.random()<.16:
                    color=self.p.match('#'+hex3(c),self.points[m],body=volume*.6,cover=.08)
                    extra['clean']=g(.63,1)
                else:
                    if self.R.random()<.58:
                        change=self.r(-8,8,3)+temp
                        change[2]-=temp*.4
                        color=hex3(c+change)+' '+hex3(c-change*.87)
                        extra.update(f=self.R.choice([1,2,3,3,4]))
                    else:color=hex3(c)
                    if self.R.random()<.75:color='!'+color
                info=(which,color,pts,extra)
            with self.p.trial():
                self.e.M(*info[:3],**info[3])
                data=self.probe(zone)
            a,b,h,d=data
            motion=norm(a-save)
            improvement= (old-norm(a-gs))*w0
            # Protect edges from long smears. Leave some color vibration
            # at lower spatial scales, and avoid piling up soft passages.
            reward=improvement.sum()+np.sum(norm(self.supply[zone])-norm(self.supply[zone]+(a-save)*.58))*.22
            spread=1+np.sum(motion/(9+motion))
            reward-=np.sum(np.maximum(h-self.shadow[zone],0)*np.maximum(0,h-480))*ridge
            grade=reward/spread**.68
            if grade>merit:
                best=info,data
                merit=grade
            if grade>180 or (alt>0 and grade>18):break
            useblend=alt==1 and merit<0 and blender>0
        self.e.n=n0
        self.pos[m]=0
        self.order[idx]+=np.exp(-7*radius)*.27
        if best is not None and merit>0:
            info,data=best
            self.e.M(*info[:3],**info[3])
            self.value[zone],self.wash[zone],self.shadow[zone],self.dryness[zone]=data
            self.merit.append(merit)
            return True
        return False
    def run(self,choices,count,**params):
        n=self.e.n
        self.merit=[]
        self.order[:]=0
        a=perf_counter()
        for i in range(count):
            self.count=i
            self.fit(self.R.choice(choices),**params)
        print('  accepted',self.e.n-n,'of',count,'in',round(perf_counter()-a,2),'s, delta',self.report(),flush=True)
