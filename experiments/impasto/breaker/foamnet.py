import numpy as np
from scipy.ndimage import gaussian_filter as blur
from pathlib import Path
import rake
output=Path('work/impasto/trial')
output.mkdir(parents=True,exist_ok=True)
def curve(x,u,v,w,d,m=0):
    y,x=np.mgrid[400:760,0:1200]
    return np.exp(-((x-u)/w)**2-((y-v-(x-u)*m)/d)**2)
def gesture(d,k=1):
    a=d['foam']
    y,x=np.mgrid[400:760,0:1200]
    def spot(u,v,w,h,m=0):return np.exp(-((x-u)/w)**2-((y-v-(x-u)*m)/h)**2)
    z=.14+.68*spot(306,637,161,53,-.33)+.67*spot(337,634,82,77,.13)+.58*spot(388,651,171,34,-.46)
    z+=.54*spot(410,718,137,48,-.39)+.87*spot(499,711,124,45,-.53)+1.03*spot(657,725,138,41,.53)
    z+=.72*spot(818,638,136,30,-.38)+.93*spot(885,610,118,19,.12)
    z+=.87*spot(969,640,68,39,.47)+.7*spot(1060,592,84,26,-.39)+.42*spot(535,582,129,27,.23)
    z+=.74*spot(602,614,196,24,.23)+.68*spot(706,599,121,25,-.04)+.78*spot(920,585,113,41,-.21)
    z+=.45*spot(944,545,137,46,-.31)+.5*spot(784,716,149,44,-.27)
    base=np.minimum(1.45,z)
    N=.64+.39*(1.-np.exp(-np.maximum(.03,d['jump'])*3.72))
    L=d['seen']*d['slip']
    c0=a**.69*base*N
    alpha=blur(c0,(.62,1.45))
    return alpha
def bands(a,m=1):
    return [rake.paths(a,w,seed=s,floor=c*m,step=step,length=l,spread=space,shake=shake) for w,s,c,l,space,shake,step in [
        (21,554,.29,6.4,.88,.19,.91),
        (12,290,.41,7.6,1.02,.17,1),
        (7,145,.49,7.8,1.02,.18,.94),
        (4,443,.58,8.5,1.19,.18,1),
        (2,178,.74,11,1.36,.17,1.03)]]
if __name__=='__main__':
    d=dict(np.load(output/'lull14.npz'))
    a=gesture(d)
    b=bands(a)
    rake.plot(output/'filigree.png',b[:4],1200,360)
    rake.plot(output/'filigree2.png',b[3:],1200,360)
