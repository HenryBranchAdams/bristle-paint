exec((folder/'crawl.py').read_text())
def split(n,a,b,*xy,aim=None,hot=.24,broken=.4,act=.8,drag=.53,kick=1.):
    # Open and close the edge as the light runs along a ledge.
    s=e.path(*xy)
    x0,y0=s[0]
    x1,y1=s[-1]
    phi=degrees(atan2(y1-y0,x1-x0))
    if aim is None:aim=(phi+90+r(-52,52))%180
    size=R.choice(['k','h','h','k','s'] if r(0,1)<broken else ['k','k','k','h'])+str(max(1,round(n*r(.82,1.14))))
    name=e.brush(size);p.wipe(name,r(.82,1))
    p.dip(paint(b+' '+tone(a,b,.71)),brush=name,amount=r(.6,.96),body=r(86,144)*kick,
          yield_pa=237,folds=R.choice([0,1,2]),medium=.21)
    p.dip(paint(a),brush=name,span=(0,hot),amount=.97,body=r(131,239)*kick,yield_pa=349)
    T=sum(dist(u,v) for u,v in zip(s,s[1:]))*p.pitch_um*p.scale
    p.stroke(*s,brush=name,angle=(aim+r(-25,-4),aim,aim+r(5,26)),pressure=(r(.18,.49),r(.52,.83),r(.37,.78),r(.21,.43)),
          lean=(-r(.14,.73),r(-.42,.36),-r(.24,.73)),tack=r(.6,1.51)*act,shear=drag,ms=max(8,T/r(62,130)),
          timing=(0,r(.29,.44),r(.55,.82),1))
    e.n+=1
def chip(x,y,delta,along,w,a,b,n,hor=1.,bias=.22,alpha=1.):
    for j in range(n):
        L=r(1.,3.58)
        dt=delta+r(-18,16)
        u=cos(radians(dt));v=sin(radians(dt))
        s=r(.42,1.13)*w
        a0=along*r(-.73,.82)
        side=r(-1.31,1.37)*w
        px=x+u*a0-v*side
        py=y+v*a0+u*side
        if r(0,1)>hor:u,v=-v,u
        qx=px+u*s*L;qy=py+v*s*L
        split(s,tone(a,b,r(.0,.75)),tint(b,r(-14,12)),px,py,qx,qy,hot=r(.13,.61),broken=.54,kick=alpha)
