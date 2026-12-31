exec((folder/'shard.py').read_text())
def quiver(hand,c,q,b=1.,s=.59,spread=.26,miss=.13,wrist=None,rough=1.,adhere=1.):
    size=hand if isinstance(hand,int) else float(hand[1:])
    name=e.brush(hand)
    p.wipe(name,r(.81,1))
    pt=pairs(q)
    colors=c.split()
    side=R.choice([-1,1])
    def sidecut(u,v):return (u,v) if side<0 else (1-v,1-u)
    if len(colors)==3:a,h,g=colors
    else:
        a,g=colors
        h=tone(a,g,r(.39,.66))
    bright=tint(a,r(-7,7))
    p.dip(paint(g+' '+h),brush=name,folds=R.choice([1,1,2,2,3]),medium=.14,body=93*b,yield_pa=184,amount=.96)
    p.dip(paint(a+' '+h),brush=name,folds=1,medium=.06,body=163*b,yield_pa=233,amount=r(.73,.94),span=sidecut(.03,.68))
    p.dip(paint(bright),brush=name,body=268*b,yield_pa=346,amount=.96,span=sidecut(0.,r(.18,.45)))
    A=np.array(pt)
    seg=np.diff(A,axis=0)
    distance=np.hypot(*seg.T).cumsum()
    marks=max(4,round(distance[-1]/(size*r(.72,1.29))))
    d=np.linspace(0,distance[-1],marks+1)
    T=np.r_[0,distance]
    X=np.interp(d,T,A[:,0])
    Y=np.interp(d,T,A[:,1])
    angle=atan2(Y[-1]-Y[0],X[-1]-X[0])
    along=np.array([cos(angle),sin(angle)])
    across=np.array([-sin(angle),cos(angle)])
    center=np.array([X,Y]).T
    key=int(r(1,marks))
    base=degrees(angle)+90 if wrist is None else wrist
    pressure=[];lean=[];angle=[];timing=[0.]
    v=r(-1,1)
    for j in range(len(center)):
        if j:
            timing.append(timing[-1]+r(.37,1.36))
            center[j]+=(along*r(-.41,.41)+across*r(-1.,1.))*size*spread
        t=abs(j-key)/(marks+1)
        k=r(.32,.72)*(.89+(.58-t)*.5)
        if r(0,1)<miss:k*=r(.02,.28)
        if j==key:k=r(.64,.86)
        if j in [0,marks]:k*=r(.18,.84)
        pressure.append(k)
        v=-v*.83+r(-.48,.52)
        lean.append(bound(v*.67,-.79,.79))
        angle.append(base+r(-26,26)+v*46*rough)
    time=max(15,distance[-1]*p.pitch_um*p.scale/r(63,121))
    p.stroke(*e.path(center),brush=name,pressure=pressure,lean=lean,timing=[t/timing[-1] for t in timing],ms=time,angle=angle,tack=r(.79,1.48)*adhere,shear=s)
    e.n+=1
def curls(rows,weight=1,shake=.28,miss=.17,shove=.52,scatter=0.,rough=1.,adhere=1.):
    for i,(w,a,b,q) in enumerate(rows):
        if i in globals().get('omit',[]):continue
        if globals().get('shrink',1)!=1:
            w= ('h' if isinstance(w,int) else w[0]) +str(round(globals()['shrink']*(w if isinstance(w,int) else float(w[1:]))))
        if globals().get('damp',0):a=tone(a,b,damp)
        quiver(w,a+' '+b,q,b=r(.78,1.23)*weight,s=r(.67,1.15)*shove*globals().get('drag',1),spread=shake,miss=miss,rough=rough,adhere=adhere)
        if scatter>0:
            pts=pairs(q)
            rad=w if isinstance(w,int) else float(w[1:])
            for j in range(1,len(pts)-1):
                if R.random()>scatter:continue
                x,y=pts[j]
                di=degrees(atan2(pts[j+1][1]-pts[j-1][1],pts[j+1][0]-pts[j-1][0]))
                u=tone(a,b,r(.04,.66))
                froth(x+r(-.54,.56)*rad,y+r(-.84,.67)*rad,rad*r(.31,.85),di+r(-54,55),range1=(u,a if r(0,1)<.4 else b),load=166*weight,spin=.95,sway=.34,drag=r(.33,1.),h=.12,dirty=.24)
