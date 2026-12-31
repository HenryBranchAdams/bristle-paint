from importlib import reload
import notes
reload(notes)
exec((folder/'ignition.py').read_text().split('n=Notes(e,(')[0])
def local(x,y):
    s,c,t=wind(x,y)
    deep=(x-719)**2/302**2+(y-174)**2/95**2
    rim=(x-563)**2/264**2+(y-189)**2/91**2
    s[:,:,0]+=np.exp(-rim)*7
    s+=(s-151)*np.array([.045,.065,.032])
    choose= .35+.42*np.exp(-deep)+.32*np.exp(-rim)
    return s.clip(4,255), c*choose,t
n=Notes(e,(120,0,1080,324),local,step=2.1,seed=4233)
print(n.report())
n.run(['f13',15,12,'f9','f14','f17',13,'s21','f16','f12'],552,ratio=1.36,focus=2.16,body=83,curve=.59,fuzz=.064,shear=.51,density=.94,alternates=2,tack=.33,ridge=.00006,grace=2.7,tilt=1.39)
