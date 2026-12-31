from importlib import reload
import notes
reload(notes)
from scipy.ndimage import gaussian_filter as blurred
def track(x,y,scale=1,seed=0):
    out=[]
    for part in [1,3]:
        q=np.load(output/f'mist{part}-fog.npy')[:450,:761,:]
        if scale: q=blurred(q,(scale,scale,0))
        out.append(q[y.astype(int),x.astype(int)])
    fy= np.exp(-((y-219)/103)**2)
    comp=(.16+.22*np.exp(-((x-568)/141)**2))
    data=out[0]*comp[...,None]+out[1]*(1-comp[...,None])
    strength=data[:,:,0]
    drag=data[:,:,4:]/np.maximum(.01,data[:,:,:1])
    angle=np.arctan2(drag[:,:,1],drag[:,:,0])
    edge=1/(1+np.exp((y-185)/11.5))
    model=data[:,:,1:4]/np.maximum(.0001,data[:,:,:1])
    lit=np.exp(-((x-430)/138)**2)
    # Dial in the colors of satin over the cool dusk.
    model+=np.stack([-24+29*lit,-12+23*lit,-7+3*lit],axis=-1)
    model+=np.stack([np.zeros_like(x),7*(y>223),17*(y>224)],axis=-1)
    under=np.array(p.probe(*zip(x.ravel(),y.ravel())))[:,:3].reshape(x.shape+(3,))
    current=notes.srg(under)
    zone=np.exp(-((x-346)/284)**4-((y-156)/67)**4)
    dusk=np.array([63,49,71])+np.stack([x*.016,y*.02,x*0],axis=-1)
    dusk+=np.maximum(0,(x-234)/145)[:,:,None]*[36.,11.,-6.]
    allowance=np.clip((y-111)/80,0,1)
    shade=.23+.76*edge
    wash=(current*(1-(edge*zone*.41)[...,None])+dusk*(edge*zone*.41)[...,None])
    coverage=(np.clip(strength,0,1)**.96*.84)
    factor=coverage*.98*(1-.67*edge)
    ideal=wash*(1-factor[:,:,None])+model*factor[:,:,None]
    delta=(ideal-current)
    focus=coverage+edge*zone*.64
    border=np.clip((x-39)/130,0,1)*np.clip((760-x)/161,0,1)
    return np.clip(ideal+delta*.17,11,252),border*focus* np.clip((y-135)/76,0,1)**.7,angle
n=notes.Notes(e,(0,61,745,310),lambda x,y:track(x,y,4.1),step=2.7,seed=54234)
print(n.report())
n.run(['f20','f16',13,16,19,24,'m17','s19','s24','f12','f16'],278,
      ratio=1.27,focus=2.25,body=94,curve=.62,fuzz=.085,shear=.74,density=.79,blender=.08,
      alternates=2,tack=.47,ridge=.000096,grace=2.23,tilt=1.39)
