from importlib import reload
import notes,ebb
reload(notes);reload(ebb)
def shadow(x,y):
    shade,m,t=ebb.deep(x,y)
    hue= np.exp(-((x-456)/161)**2-((y-390)/100)**2)
    m=m*(.33+.81*hue)
    shade[:,:,0]+=hue*13
    shade=(shade-[3.,1.4,.7])*(.969+hue[:,:,None]*.071)
    return shade.clip(5,247),m,t
n=notes.Notes(e,(105,193,756,396),shadow,step=2.6,seed=9002)
outside=(n.y<ebb.profile()[n.x.astype(int)]+4)
n.lab[outside]=n.value[outside]
n.target[outside]=n.wash[outside]
n.conf[outside]=0
print(n.report())
n.run(['f15','f18',14,17,12,'f12','f11','f18',16,12],495,ratio=1.08,focus=1.81,body=84,curve=.67,fuzz=.06,shear=.51,density=.94,alternates=2,tack=.29,ridge=.00013,grace=2.8,tilt=1.38)
