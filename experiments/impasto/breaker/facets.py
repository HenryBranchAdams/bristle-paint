from easel import *
from notes import filtered, to_lab, linear, srg, norm
from scipy.ndimage import gaussian_filter, distance_transform_edt as edt
class Facets:
    # Shape the lay of a blade from the lit ribs of weathered slate.
    def __init__(self,e,tag='ledge5',seed=289,shift=0,brilliance=1.,hot=0):
        self.e=e;self.p=e.p
        self.g=np.random.default_rng(seed)
        self.R=Random(seed)
        bank=dict(np.load(output/(tag+'.npz')))
        y,x=np.mgrid[481:760,:1200]
        self.y=y;self.x=x
        self.h,self.w=self.shape=x.shape
        mask=bank['mask']
        mask=mask**.48
        valid=(mask>.39)&(y>=np.where(x<400,496,549))
        inside=edt(valid)-edt(1-valid)
        self.mask=mask
        self.inside=inside
        fire=np.clip((x-521)/191,0,1)
        # Cooler down planes, subtle hematite warmth at the lip.
        rgb=bank['rgb']*np.array([.91,.89,1.05])+.11*bank['spec']
        v=np.clip((rgb[...,0]-40)/94,0,1)
        exposed=np.clip(.8*bank['n'][...,2]+.4*bank['pitch'],0,1)
        corr=brilliance*.95+hot*v
        self.shade=rgb*corr[...,None]+(exposed*v)[...,None]*[13.,-3.,-9.]
        self.shade+=fire[...,None]*[6,-1,-2]+np.array([shift,shift,shift])
        self.shade=self.shade.clip(3,242)
        N=bank['n']
        # Sample the projective rather than the world orientation.
        self.faces=N
        self.grain=bank['edge']
        # Tangent to the strata with a little freedom for the cross-cuts.
        self.strike=np.where(x<441,.27,-.16)+np.clip(-bank['n'][...,0]*.3,-.19,.19)
        self.spec=bank['spec']
        self.done=np.zeros(self.shape)
        self.hits=np.zeros(self.shape)
        self.pick=valid
        self.valid=valid
        self.wish=to_lab(linear(self.shade))
        self.read()
    def read(self):
        self.idx=np.where(self.inside>-42)
        good=self.idx
        base=np.zeros_like(self.shade)
        self.bed=np.zeros(self.shape)
        data=np.asarray(self.p.probe(*zip(self.x[good].tolist(),self.y[good].tolist())))
        base[good]=srg(data[:,:3])
        self.bed[good]=data[:,3]
        self.last=self.image=base
        if not hasattr(self,'goal'):self.goal=self.image+(self.shade-self.image)*self.mask[...,None]**.58
    def prepare(self,width,cut=.5):
        sig=width*.23
        self.z=width
        cand=(self.inside>=-(.07+.06*cut)*width)
        if width>21:
            cand&=self.inside>=(.08-.28*cut)*width
        self.light=filtered(self.shade,sig)
        direction=filtered(self.faces,sig*.48)
        self.normal=direction/np.maximum(.12,np.linalg.norm(direction,axis=2,keepdims=True))
        self.slope=self.normal[...,2]
        self.a=filtered(self.strike,sig)
        w=filtered(self.wish,sig)
        self.weight=w
        self.wedge=filtered(self.spec,sig)
        self.select=np.flatnonzero(cand)
        self.hits*=.23;self.done*=.77
        self.err=filtered(self.goal-self.image,sig)
    def pick0(self,focus,aim):
        points=self.g.choice(self.select,round(36*focus)+4)
        k=np.unravel_index(points,self.shape)
        diff=self.err[k]
        scratch=.16+self.g.random(len(points))**.73
        reward=.38+np.sqrt(norm(diff)/3)
        reward+=np.maximum(0,self.wedge[k][:,0]-28)*aim
        novelty=np.exp(-.63*self.done[k]-2.16*self.hits[k])
        return np.unravel_index(points[(novelty*reward*scratch).argmax()],self.shape)
    def cut(self,j,i,w,prob):
        u=self.R.uniform
        r=ceil(3.9*w)
        zone=np.s_[max(0,j-r):j+r+1,max(0,i-r):i+r+1]
        x=self.x[zone]-self.x[j,i];y=self.y[zone]-self.y[j,i]
        d=(x*x+y*y)/(w*w)
        color=norm(self.weight[zone]-self.weight[j,i])
        plane=np.maximum(0,1.-np.sum(self.normal[zone]*self.normal[j,i],axis=-1))
        score=np.exp(-color/83.-plane*3.18)*np.maximum(np.minimum(self.mask[zone]*1.67,1),.07)
        mass=score*np.exp(-d*.55)
        face=self.slope[j,i]
        skew=self.a[j,i]+u(-.19,.19)
        side=face<.74
        if prob and (face<.6 or u(0,1)<prob):skew=pi/2+u(-.42,.36)
        a=np.sum(mass*(x*x-y*y))
        b=2*np.sum(mass*x*y)
        m=np.sum(mass*(x*x+y*y))+.00002
        t=.5*atan2(b+.34*m*sin(2*skew),a+.34*m*cos(2*skew))
        t+=self.R.gauss(0,.067)
        if self.R.random()<.44:t+=pi
        f=x*cos(t)+y*sin(t)
        g=y*cos(t)-x*sin(t)
        if w>13:
            # Choose adhesion length from the distance to the next visible break.
            strip=np.exp(-3*(g/w)**2)
        else:strip=np.exp(-5*(g/w)**2)
        weight=mass*strip
        total=weight.sum()+1.e-9
        off=np.sum(weight*f)/total
        l=sqrt(np.sum(weight*(f-off)**2)/total)
        off=np.clip(off,-.85*w,.85*w)
        L=np.clip(l*u(2.15,3.47),.71*w,w*(4.04 if w>14 else 5.71))
        def leading(pos):
            q=mass*np.exp(-1.7*((f-pos)/w)**2-2.5*(g/w)**2)
            com=np.sum(q*g)/(q.sum()+1.e-5)
            return 1.7*com+u(-.083,.083)*w
        places=[-.55,-.13,.37,.47]
        path=[]
        for s in places:
            pos=off+s*L
            change=leading(pos)
            path.append((self.x[j,i]+pos*cos(t)-change*sin(t),self.y[j,i]+pos*sin(t)+change*cos(t)))
        blit=(np.exp(-3*(g/w)**2-5*((f-off)/L)**2))
        self.hits[zone]+=blit*.62+.6*np.exp(-d*4)
        self.done[zone]+=mass*.23
        prefer=blit*score
        light=np.sum(self.shade[zone]*prefer[...,None],axis=(0,1))/(prefer.sum()+1.e-7)
        want=.66*light+.34*self.light[j,i]
        error=self.err[j,i]*u(.04,.19)
        return path,zone,t,want+error,face,blit
    def step(self,focus=1.,aim=0,power=1.,delivery=1.,pull=.15,prob=.24,steel=.5,spin=.23,lift=.79,breaks=.25,grace=0):
        j,i=self.pick0(focus,aim)
        width=self.z
        r=self.R.uniform;pick=self.R.choice
        w=max(1,round(width*r(.74,1.26)))
        path,zone,t,want,face,blit=self.cut(j,i,w,prob)
        if norm(self.err[j,i])<grace**2 and self.R.random()<.82:return
        # Sight through a sparse lattice to see whether the face survives the turn.
        test=self.g.uniform(size=blit.shape)<np.minimum(1,(blit**.43+.17)*72.1/(w*w))
        y,x=self.y[zone][test],self.x[zone][test]
        if x.size<3:return
        data=list(zip((x+.5).tolist(),(y+.5).tolist()))
        current=self.image[zone][test]
        desired=self.goal[zone][test]
        weight=.16+.84*self.mask[zone][test]
        goal=(1-pull)*want+pull*self.shade[j,i]
        temp=r(-7,10)
        scumble=self.R.random()<breaks
        knife=not scumble and self.R.random()<steel
        hand='s' if scumble else ('k' if knife else pick(['h','h','f','f','h']))
        size=hand+str(w)
        self.e.brush(size)
        warm=tint(hex3(goal+[r(2,12),-2,-r(0,7)]),temp)
        cold=tint(hex3(goal+[-r(0,10),3,r(3,17)]),-temp)
        color='!'+warm+' '+cold
        if self.R.random()<.27:color='!'+hex3(goal+self.g.normal(0,5,3))
        if self.R.random()<.22:color=color[1:]
        angle=degrees(t)+90+r(-26,28)
        twist=spin*r(21,55)
        opt=dict(angle=tuple(angle+twist*r(-1.,1.) for i in [0,1,2]),l=(r(-.61,.81),r(-.7,.56)),
                 d=min(1.,r(.61,.92)*delivery),b=r(74,183)*power,y=r(150,376),u=r(.02,.19),
                 S=r(.26,.92),a=r(.38,1.46)*lift,f=pick([0,1,1,2,2,3]),V=r(67,132),P=(r(.24,.7),r(.48,.9),r(.39,.72),r(.13,.48)))
        with self.p.trial():
            self.e.M(size,color,path,**opt)
            probe=np.asarray(self.p.probe(*data))
        self.e.n-=1
        observed=srg(probe[:,:3])
        height=self.bed[zone][test]
        delta=observed-current
        error=desired-current
        benefit=((2*np.sum(delta*error,axis=1)-norm(delta))*weight)
        value=np.sum(benefit)
        if value<.1:return
        self.e.M(size,color,path,**opt)
        self.image[zone][test]=observed
        self.bed[zone][test]=probe[:,3]
        return True
    def run(self,width,n,**kw):
        self.prepare(width)
        k=self.e.n;t=perf_counter()
        for i in range(n):
            if i%12==0:
                self.err=filtered(self.goal-self.image,width*.21)
            self.step(**kw)
            if i>0 and i%51==0:self.read()
        self.read()
        print('cuts',self.e.n-k,'/',n,width,round(perf_counter()-t,1),np.round(np.percentile(np.sqrt(norm(self.image-self.shade))[self.mask>.37],[25,50,90]),1),flush=True)
