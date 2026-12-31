exec((folder/'reef.py').read_text())
from scipy.ndimage import maximum_filter
import rake
R.seed(584734)
data=bank_data()
def metal(v):
    return lane(v,[(0,'1b303d'),(.15,'492636'),(.25,'693a33'),(.39,'93402e'),(.54,'c05a27'),(.78,'f28d37'),(.95,'ffb243'),(1.12,'ffdb7c'),(1.3,'ffedad')])
def silver(v):
    return lane(v,[(0,'083348'),(.21,'28203d'),(.42,'694044'),(.68,'b86345'),(.96,'e88443'),(1.21,'ffb34a'),(1.43,'ffd492')])
def glitter(stage,bright=0,ratio=1,occupy=1):
    # Treat the simulated glints as ribbons. Use broad, dirty reflections
    # at first, then a much shorter gesture dipped in cleaner pigment.
    sh=data['shimmer']
    y,x=np.mgrid[400:760,:1200]
    energy=sh*data['seen']*data['slip']*(1-data['foam']*.36)
    strength=energy**.47
    width,cut,cap,loss=[(14,.202,161,0),(8.1,.31,227,.08),(4.2,.44,243,.18),(1.82,.68,180,.42)][stage]
    scal=width*.62
    g=blur(strength,(scal*.37,scal*1.23))
    pad=(max(1,round(scal*.73)),max(1,round(scal*1.62)))
    rng=np.random.default_rng(85471+stage)
    confidence=g*rng.uniform(.79,1.09,g.shape)
    mask=(maximum_filter(confidence,size=pad)==confidence)&(g>cut)
    ids=np.where(mask)
    count=min(len(ids[0]),round(cap*occupy))
    W=confidence[ids]**(.82 if stage==0 else 1.7)
    if count==0:return
    choice=rng.choice(len(W),size=count,p=W/W.sum(),replace=False)
    bank=sorted([(float(g[ids[0][j],ids[1][j]]),int(ids[1][j]),int(ids[0][j])) for j in choice])
    for value,i,j in bank:
        spot=np.s_[max(0,j-round(width)):min(360,j+round(width+1)),max(0,i-round(width*2.87)):min(1200,i+round(width*2.87+1))]
        dy=y[spot]-400-j;dx=x[spot]-i
        f=energy[spot]**1.21*np.exp(-.47*((dy/(width*.62))**2+(dx/(1.51*width))**2))
        q=f.sum()+.0001
        du=(dx*f).sum()/q;dv=(dy*f).sum()/q
        a=((dx-du)*(dy-dv)*f).sum()/q;b=((dx-du)**2*f).sum()/q
        c=((dy-dv)**2*f).sum()/q
        slope=bound(a/(b+.03),-.53,.52)
        near=bound((j-128)/139)
        aiming=(.27*near-.16*(1-near))*(.32+.48*ease((i-484)/77)*ease((853-i)/67))
        slope=slope*.81+aiming+r(-.19,.16)
        shade=bound(value*(1.11-.19*stage)+r(-.19,.17)+.11*stage+.07+near*.085+bright,0,1.24)
        cool=silver(shade+r(-.27,.37))
        warm=metal(shade+r(-.13,.13))
        w=r(.57,1.12)*width*ratio
        length=(sqrt(b)+.68)*r(1.53,4.27)*(1+.25*near)
        if stage==3 and r(0,1)<loss:continue
        arc=w*r(-.79,.93)
        Mx=i+du;My=j+dv+400
        move=R.choice([-1,1])
        pts=[]
        for k in np.linspace(-.55,.53,6):
            v=length*k*move
            bias=r(-.17,.17)*w+arc*(1-cos(k*3.88))
            pts.append((Mx+v,My+slope*v+bias))
        hand=R.choice((['s','f','s','h','k','k'],['h','s','f','k','h','k'],['s','h','k','k','h','r'],['r','k','h','r','h'])[stage])
        if w>3:w=round(w)
        else:w=round(w*2)/2
        W=hand+str(max(w,1))
        spin=R.choice([1,-1])
        c=(('!' if r(0,1)<.83 else '')+warm+' '+cool)
        if r(0,1)>.52:c='!'+cool+' '+warm
        M(W,c,pts,P=(r(.09,.48),r(.58,.81),r(.32,.71),r(.03,.31)),d=r(.62,.97),u=.15-.036*stage,t=(r(0,68)*spin,r(-61,12)*spin,r(-22,57)*spin),l=(.53,-.56),b=r(81,144)*(1+.16*stage),S=r(.42,.97),a=r(.42,1.37),f=R.choice([0,1,1,2,3]),y=r(159,335))
        if r(0,1)<.23 and stage>0:
            u,v=pts[-1]
            M(W,None,u+r(-2,5),v+r(-3,4),u+length*r(.16,.66)*move,v+length*slope*move*.28+r(-4,4),P=(.41,.54,.08),t=(-58,29),a=.79,S=.51)
for stage in steps:
    n=e.n
    glitter(stage,globals().get('bright',0),globals().get('weight',1),globals().get('occupy',1))
    print(stage,e.n-n)
