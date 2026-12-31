exec((folder/'tambour.py').read_text())
from importlib import reload
reload(notes)
R.seed(721)
def note(x,y):
    a,s,q=crescendo(x,y,number,amp=1.24,season=1.03)
    b,t,r=crescendo(x,y,second,amp=1,season=1.24)
    alpha=s*.56+.44*t
    prefer=s/(t+s+.0001)
    c=b+(a-b)*prefer[:,:,None]
    on=np.clip((y-492)/126,0,1)
    pulse=np.exp(-((x-944)/81)**2-((y-557)/76)**2)
    key=np.clip((y-565)/83,0,1)
    c+=pulse[...,None]*alpha[...,None]*[26.,18.,-6.]
    c+=alpha[...,None]*key[...,None]*[-16.,3.,11.]
    theta=np.where(alpha>.52,-.09+.28*q,q)
    base=np.clip((y-485)/79,0,1)
    return c.clip(14,238),alpha*base*np.minimum(1,.68+pulse),theta
f=notes.Notes(e,(745,408,455,308),note,step=2.3,seed=387)
f.run(['m16',18,23,'f18','s23','f21','f19','s24','m22'],123,focus=2.73,ratio=.93,curve=.78,body=103,yield_pa=182,
    fuzz=.21,tack=.43,blender=.05,wild=.23,shear=.61,density=.84,alternates=2,grace=2.5,tilt=1.27)
