from wash import *
from scipy.interpolate import PchipInterpolator
def top(x):
    return PchipInterpolator([0,110,211,289,436,538,677,825,934,1045,1160,1200],
                             [410,462,509,528,540,558,566,549,532,506,483,450])(x)
class World:
    def __init__(self,tag):
        p=np.load(output/(tag+'.npz'))
        self.dx=float(p['dx']);self.span=float(p['span'])
        self.bed=p['rock']; self.states=p['frames']
        self.D=np.arange(0,self.bed.shape[0])*self.dx+2
    def go(self,idx):
        h,q,r,f=self.states[idx].transpose(2,0,1)
        self.h=h; self.f=f
        self.level=self.bed+h
        scale=float(os.getenv('SINK',1))
        if scale!=1:
            self.level=np.maximum(self.bed,self.level*scale+np.sqrt(np.maximum(0,.03-h))*.25)
            self.h=self.level-self.bed
        self.u=q/np.maximum(.01,h);self.v=r/np.maximum(.01,h)
        self.foam=f/np.maximum(.1,h)
        self.dy,self.dx0=np.gradient(blur(self.level,.46),self.dx)
        self.lap=np.gradient(self.dy,self.dx,axis=0)+np.gradient(self.dx0,self.dx,axis=1)
        self.frame=idx
        return self
    def at(self,arr,x,d):
        return map_coordinates(arr,[(d-2)/self.dx,(x+9)/self.dx],order=1,mode='nearest')
    def see(self,n=600,m=206,lo=348,hi=760,fl=945):
        px=np.arange(n)*1200/n
        py=np.arange(m)*(hi-lo)/m+lo
        # Project the near envelope of the water shell into vertical spans.
        p=np.linspace(2.01,self.D[-1],520)
        d=np.broadcast_to(p,(n,len(p)))
        x=d*(px[:,None]-600)/fl
        level=self.at(self.level,x,d)
        screen=316.+(2.9-level)*fl/d
        nearest=np.minimum.accumulate(screen,axis=1)
        dep=np.empty((m,n))
        for i in range(n):
            k=np.searchsorted(-nearest[i],-py)
            j=k.clip(1,len(p)-1)
            a=screen[i,j-1];b=screen[i,j]
            dep[:,i]=(p[j-1]+(p[j]-p[j-1])*np.clip((a-py)/np.maximum(a-b,.0001),0,1))
        self.X,self.Y=np.meshgrid(px,py)
        self.hit_x=dep*(self.X-600)/fl;self.hit_d=dep
        self.read=lambda arr:self.at(arr,self.hit_x,self.hit_d)
        self.t=self.read(self.level)
        self.b=self.read(self.bed)
        self.depth=self.read(self.h)
        self.sig=self.read(self.foam)
        self.u0=self.read(self.u);self.v0=self.read(self.v)
        self.speed=np.hypot(self.u0,self.v0)
        self.sx=self.read(self.dx0);self.sy=self.read(self.dy)
        self.visible=self.X*0+((self.Y>top(self.X))&(dep<self.D[-1]-.04))
        self.solid=(self.depth<.016)
        return self
    def block(self):
        # Tonal study. Brighter surfaces are exposed to the setting sun.
        d=np.hypot(np.hypot(self.sx,self.sy),1.)
        facing=(.34-self.sx*.28-self.sy*.897)/d
        h=self.solid
        f=np.clip(self.sig-.18,0,1)
        warm=1/(1+np.exp((650-self.X)/126))
        rocks=np.array([27,21,31])+np.maximum(0,facing[...,None])*[114,82,61]+(1./d)[...,None]*[28,18,23]
        light=.2+.6*warm
        teal=np.stack([29.-facing*16,57+facing*13,67+facing*22],axis=-1)
        lit=light*(1-f)*np.maximum(0,-facing+.04)
        water=teal+lit[...,None]*[160,55,15]+(f*(.54+.43*np.maximum(0,facing)))[...,None]*[193,156,128]
        im=np.where(h[...,None],rocks,water)
        tip=np.array([57,83,115])+np.clip(self.X[...,None]/1199,0,1)*[65,5,-48]
        return np.where(self.visible[...,None]>0,im,tip).clip(0,255).astype('uint8')
def test(tag):
    w=World(tag)
    f=np.linspace(0,len(w.states)-1,8).astype(int)
    pics=[]
    for i in f:pics.append(w.go(i).see(n=546,m=163,lo=400).block())
    im=np.stack(pics).reshape(4,2,163,546,3).transpose(0,2,1,3,4).reshape(4*163,-1,3)
    Image.fromarray(im).save(output/(tag+'-values.png'))
    print(tag,f)
if __name__=='__main__':
    for k in sys.argv[1:]:test(k)
