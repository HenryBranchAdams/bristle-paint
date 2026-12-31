exec((folder/'knuckle.py').read_text())
# Lead change, then load into the midstroke and let the toe fly.
def whip(size,c,xy,ang,hot=.28,d=1.,light=1.,lean=-1,spin=1,shove=.37,skate=1.,speed=1.,scallop=0,follow=False):
    w=e.brush(size);p.wipe(w,r(.89,1))
    colors=c.split()
    if len(colors)==2:colors.insert(1,tone(*colors,r(.32,.58)))
    bright,mid,shadow=colors
    tilt=lean
    def turn(lo,hi):return (lo,hi) if tilt<0 else (1-hi,1-lo)
    p.dip(paint(mid+' '+shadow),brush=w,body=104*d,yield_pa=174,folds=2,medium=.13,parts=(.6,.4),amount=r(.71,.95))
    p.dip(paint(mid+' '+bright),brush=w,span=turn(.07,min(1.,hot+r(.16,.37))),body=145*d,yield_pa=234,medium=.11,folds=R.choice([0,1,2]),amount=.83)
    p.dip(paint(bright),brush=w,span=turn(0,hot),amount=.96,body=253*light,yield_pa=317)
    path=e.path(*xy)
    ms=max(12,sum(dist(a,b) for a,b in zip(path,path[1:]))*p.pitch_um*p.scale/(r(72,103)*speed))
    t=[0,.24,.44,.76,.91,1.]
    if R.random()<.48:t=[0,.23,.66,.76,.84,1.]
    if R.random()<.41:t=[0,.11,.29,.49,.87,1.]
    wrist=tuple(a+spin*r(-11,11) for a in ang)
    phases=len(ang)
    profile=[r(.14,.54)]
    l=[tilt*r(.32,.78)]
    for i in range(1,phases-1):
        profile.append(bound(r(.57,.81)+r(-.3,.2)*scallop,.085,.96))
        l.append(tilt*r(-.76,.8))
    l.append(-tilt*.7);profile.append(.09)
    p.stroke(*path,brush=w,ms=ms,timing=t,pressure=profile,lean=l,shear=shove,tack=r(.7,1.45)*skate,**({'turn':wrist} if follow else {'angle':wrist}))
    e.n+=1
