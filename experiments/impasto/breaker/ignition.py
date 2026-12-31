from importlib import reload
import notes
reload(notes)
exec((folder/'bank.py').read_text().split("n=Notes")[0])
def wind(x,y):
    shade,c,t=sun(x,y)
    shade=.36*study[np.floor(y/1.5).astype(int),np.floor(x/1.5).astype(int)]+.64*shade
    delta=((x-730)**2/216**2+(y-185)**2/142**2)
    shade+=np.stack((np.ones_like(x)*6.6,-np.ones_like(x)*.4,-np.ones_like(x)*5.1),axis=-1)*np.exp(-delta)[:,:,None]
    shade[:,:,:]=shade.clip(1,255)
    c=c*(.32+.68*np.exp(-((x-713)/445)**4))
    return shade,c,t
n=Notes(e,(193,0,1007,324),wind,step=3.2,seed=14113)
print(n.report())
n.run(['f21',23,18,'f29',18,'f21','m17','f23'],359,ratio=1.05,focus=1.95,body=104,curve=.54,shear=.53,alternates=2,tack=.27,ridge=.00011,grace=2)
