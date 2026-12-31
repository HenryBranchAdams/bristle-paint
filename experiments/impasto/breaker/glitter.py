exec((folder/'trough.py').read_text().split('for d,k,n in [')[0])
from scipy.ndimage import gaussian_filter,maximum_filter
R.seed(6411)
r=R.uniform
# Integrate incident light over the brush footprint on a reflecting swell.
# Opposite edges of the knife take on different temperatures.
def flashes(stage):
    fine=stage==2
    mag=stage==0
    rng=np.random.default_rng(7538+stage)
    a=glints[:159,560:1199]**(.32 if mag else .76 if fine else .48)
    b=gaussian_filter(a,((2.1,5.8) if mag else (.39,1.5) if fine else (.7,3.1)))
    u=b*rng.uniform(.51,1.33,b.shape)
    count=(116,190,155)[stage]
    prior=(1.44,.96,1.11)[stage]
    pool=np.where( (u==maximum_filter(u,size=((4,10) if mag else (2,3) if fine else (3,5)))) & (u>.071 if fine else u>.078))
    weights=np.power(b[pool],prior)
    select=rng.choice(len(pool[0]),min(len(pool[0]),count),replace=False,p=weights/weights.sum())
    places=sorted([(b[pool[0][i],pool[1][i]],pool[0][i],pool[1][i]) for i in select])
    for score,j,i in places:
        m=bound((j+3)/110)
        # The axis of a flash comes from nearby reflected rays.
        uy=slice(max(0,j-6),j+7)
        ux=slice(max(0,i-16),i+17)
        patch=a[uy,ux]
        Y,X=np.mgrid[0:patch.shape[0],0:patch.shape[1]]
        X=X+ux.start-i;Y=Y+uy.start-j
        f=patch**1.84*np.exp(-.5*((X/(5+8*m))**2+(Y/(1.35+2*m))**2))
        q=f.sum()+.0001
        mx=np.sum(f*X)/q
        my=np.sum(f*Y)/q
        cov=np.sum(f*(X-mx)*(Y-my))
        var=np.sum(f*(X-mx)**2)+.001
        sy=sqrt(np.sum(f*(Y-my)**2)/q)
        slope=bound(cov/var,-.72,.63)*(m*.68+.33)
        w=(.83+.95*sy)*(r(1.4,3.7) if mag else r(.41,1.13) if fine else r(.83,2.3))
        w=bound(w*(.32+.24*m if mag else .47+.13*m),.70,7.4)
        length=(1.7+sqrt(var/q))*(r(2.81,8.8) if mag else r(.46,2.58) if fine else r(1.62,4.04))
        x=i+560+r(-.6,.6)*w
        y=316.9+j+r(-.45,.57)*w
        k=r(.96,1.04)
        w*=k
        size=int(bound(round(w),1,10))
        if mag:size=max(1,size)
        if fine and w<1.2:size=1
        dir=R.choice([-1,1])
        step=length*dir
        T=slope+r(-.17,.15)*m
        if mag:
            rad=bound(score*1.44+r(.03,.21))
            colors=[(0,color(x,y,.17)),(.22,'9f5039'),(.42,'cc6d3d'),(.74,'f48b39'),(1,'ffac39')]
        elif fine:
            rad=bound(score*1.16+r(.12,.26))
            colors=[(0,'c8713d'),(.17,'ff963e'),(.41,'ffbc5c'),(.76,'ffe484'),(1,'fffddc')]
        else:
            rad=bound(score*1.54+r(.02,.24))
            colors=[(0,color(x,y,.36)),(.18,'b96442'),(.38,'e88239'),(.66,'ffa944'),(.92,'ffd576'),(1,'ffe396')]
        col=lane(rad,colors)
        cool=lane(rad-.13,colors)
        if mag:lst=['f','','s','','k','','k']
        elif fine:lst=['','r','k','','','r','k']
        else:lst=['','k','k','s','f','','k','']
        ink='!'+col
        if w>1.67 and r(0,1)<.62:ink+=' '+cool
        tip=R.choice(lst)
        pts=[]
        curve=r(-.44,.45)
        for t in (-.53,-.2,.04,.23,.57):
            sideways=(r(-.18,.18)+curve*t*t*4)*w
            pts.append((x+step*t,max(316.25,y+step*t*T+sideways)))
        width=tip+str(size) if tip else size
        thick=(r(44,83) if mag else r(126,221) if fine else r(61,127))
        M(width,ink,pts,P=(r(.05,.51),r(.49,.87),r(.33,.78),r(.02,.31)),t=(r(-57,61),r(-21,26),r(-55,52)),
          d=r(.69,1),l=(r(-.58,.42),r(-.21,.75)),a=r(.28,1.25),b=thick,S=r(.16,.75),y=r(158,331),f=R.choice([0,1,2]))
        if (fine or not mag) and r(0,1)<.37:
            xx=x+step*r(.62,1.07)
            yy=y+T*step*r(.54,1.3)+r(-1.53,2.51)
            if yy>317:M(width,None,xx,yy,xx+step*r(.11,.63),yy+step*T*.37,P=(.39,.67,.04),l=.52,t=(36,74),a=.88,S=.29)
for stage in range(3):flashes(stage)
