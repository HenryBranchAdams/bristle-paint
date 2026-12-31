exec((folder/'torn.py').read_text())
def double(size,bright,shadow,way,soft=.71,power=1.,q=.41,dir=1,slant=14,drag=.54,wild=.64,bend=0,skip=0,load=.86,tool=None):
    # A flat with a knife of warm white driven into the toe.
    name=e.brush(size)
    p.wipe(name,r(.83,1))
    mid=tone(bright,shadow,r(.35,.72))
    core=r(.84,1.2)*power
    split=r(.25,.93)
    if dir<0:q=1.-q
    p.dip(paint(shadow+' '+mid),brush=name,span=(0,1),body=88*core,yield_pa=162,folds=2,medium=.22,amount=load)
    if skip<1:
        interval=(0,q) if dir>0 else (q,1)
        p.dip(paint(bright+' '+tint(mid,12)),brush=name,span=interval,amount=.9-.43*skip,
              body=203*core,yield_pa=r(222,446),folds=R.choice([0,1,1,1,2]),parts=(.78,.22),medium=.06)
    if tool is None:
        twist=r(24,63)*wild
        angles=tuple(90+slant+x*twist+r(-12,12) for x in (-.26,.93,-.83,.47,-1.))
    else:angles=tool
    P=(.36,.79,r(.36,.64),.72,r(.37,.62),.16)
    M(size,None,way,P=P,l=(-dir*.71,r(-.47,.45),dir*.4,-dir*.64),angle=angles,S=drag,a=r(.49,1.28),V=r(63,114))
