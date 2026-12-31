exec((folder/'sand.py').read_text())
R.seed(15566)
# Skip the ferrule over the surface, opening up little windows of dark water.
def skip(hand,a,b,points,heat=.3,shove=.51,rough=1.,kick=1.):
    coord=np.array(pairs(points))
    if r(0,1)<.54:coord=coord[::-1]
    w=hand if isinstance(hand,int) else float(hand[1:])
    name=e.brush(hand);p.wipe(name,r(.71,1))
    p.dip(paint(b+' '+tone(a,b,.53)),brush=name,amount=r(.74,.99),medium=.16,body=r(88,129)*kick,folds=R.choice([0,1,1,2]),yield_pa=r(144,244))
    p.dip(paint(a),brush=name,amount=.93,body=r(144,266)*kick,yield_pa=r(218,396),span=(0,heat))
    dist=np.r_[0,np.hypot(*np.diff(coord,axis=0).T).cumsum()]
    n=round(dist[-1]/(w*r(.74,1.37)))
    n=max(len(coord)+1,min(48,n))
    pos=np.linspace(0,dist[-1],n)
    q=np.stack([np.interp(pos,dist,c) for c in coord.T],axis=1)
    alpha=r(.11,.42)
    wrist=R.choice([-1,1])*r(66,84)
    peak=r(.64,.79)
    speed=r(86,174)
    for j in range(len(q)):
        q[j]+=np.array([r(-.47,.41),r(-.48,.52)])*w*alpha*rough
    pulse=[];roll=[];t=[]
    for j in range(n):
        fast=r(0,1)
        if fast<.14:pressure=.0
        elif fast<.53:pressure=r(.08,.28)
        else:pressure=r(.36,peak)
        roll.append(r(-.76,.3))
        pulse.append(pressure)
        aim=R.choice([1,-1])*wrist if r(0,1)<.45 else wrist
        t.append(bound(aim+r(-27,24),-85,85))
    pulse[0]*=.58;pulse[-1]*=.29
    if max(pulse)<.4:pulse[n//2]=.54
    M(hand,None,q,P=pulse,t=t,l=roll,S=shove,V=speed,a=r(.81,1.49))
def skein(rows,weight=1,drive=.55,rough=1,lay=1.):
    for idx,(w,c,b,way) in enumerate(rows):
        rgen=R.getstate()
        if globals().get('skipsteps') and idx in skipsteps:continue
        shade=globals().get('damp',0)
        c=tone(c,b,shade)
        gain=globals().get('gain',1)
        adj=globals().get('cut',1)
        w=('h' if isinstance(w,int) else w[0])+str(round(adj*(w if isinstance(w,int) else float(w[1:]))))
        skip(w,c,b,way,r(.16,.48)*lay,r(.61,1.42)*drive,rough,weight*gain)
