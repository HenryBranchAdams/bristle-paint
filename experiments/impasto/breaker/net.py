from floaters import *
from rake import paths,plot
def field(k='film1',idx=3,scale=6.7,**kw):
    a,d=projection(k,idx,scale,**kw)
    y,x=np.mgrid[125:575,:822]
    # Prefer wind-carried threads under the foam, secondary branches
    # and a few broken beads over the lip of the wave.
    def spot(u,v,w,h,t=0):
        return np.exp(-((x-u)/w)**2-((y-v-t*(x-u))/h)**2)
    high=np.minimum(1.3,spot(156,268,172,70,-.33)+spot(267,258,93,106,-.75)+spot(373,230,92,66,-.23)
        +spot(465,242,118,26,.58)+spot(584,309,80,26,.76))
    second=spot(191,347,53,123,-1.25)+spot(349,323,64,58,-.46)+spot(472,293,66,48,.05)+spot(541,344,39,33,.16)
    low=spot(299,426,83,37,-.25)+spot(442,425,72,16,.26)+spot(581,458,111,26,.61)+spot(686,508,87,46,.8)
    lit=spot(512,261,69,51,.6)+spot(667,385,115,51,.75)
    glow=spot(440,384,132,65)
    att=np.minimum(1.17,.09+high*.98+second*.65+lit+.52*low)*(1-.66*glow)
    F=(1-np.exp(-a**1.23*.32))
    return (F+.15*np.minimum(1.6,np.log1p(a)))*att,att
def bands(f):
    return [paths(f,w,seed=s,floor=c,length=l,spread=spread,shake=shake) for w,s,c,l,spread,shake in [
        (11,2135,.38,7,1.28,.14),(5.3,3544,.49,8,1.09,.19),(2.6,173,.65,8,1.01,.22),(1.3,1744,.79,10,1.41,.29)]]
if __name__=='__main__':
    for i,(k,idx,scale,kw) in enumerate([
        ('film1',3,6.7,{}),('film0',1,4.6,dict(reach=2.8,shear=1.35,rx=-.7,ry=.47)),('film1',2,7.7,dict(reach=3.85,shear=-1.7,rx=.9,ry=.5))]):
        f,a=field(k,idx,scale,**kw)
        plot(output/f'net{i}.png',bands(f))
