exec((folder/'torn.py').read_text())
exec((folder/'tambour.py').read_text().split("if globals().get('proof',False):\n    j,i=np.mgrid[390")[0])
R.seed(34441)
# Reserve an opening for reflected cobalt below the blast.
y,x=np.mgrid[475:678:2,755:1195:2]
q,m,angle=crescendo(x,y,number,amp=1.44,season=1.27)
z,t,ang2=crescendo(x,y,3,amp=1.26,season=1.11)
prob=.51*m+.49*t
alpha=prob**.76
g=np.random.default_rng(8874)
for phase in phases:
    lo,hi,count,fall,boost,brighten,size1=(
        (7.,14.,56,1.53,.11,-36,1.31),
        (4.7,9.1,96,1.37,.25,-11,1.21),
        (2.8,10.,169,2.3,.41,34,1.19),
        (1.1,5.,113,2.4,.57,43,1.21))[phase]
    Q=prob**fall
    light0=np.clip(1.-np.abs(y-568)/97,0,1)
    Q*=1+boost*(q[:,:,0]+z[:,:,0]-300)/100
    Q*=np.clip((y-471)/87,.3,1)*np.clip((671-y)/38,0,1)
    Q=np.maximum(0,Q)
    for n in g.choice(x.size,count,replace=False,p=Q.ravel()/Q.sum()):
        i,j=np.unravel_index(n,x.shape)
        v=float(m[i,j])
        A=degrees(angle[i,j]) if v>g.uniform(0,1) else degrees(ang2[i,j])
        A+=r(-19,18)
        if y[i,j]>597 and r(0,1)<.6:A=r(-48,17)
        current=(q[i,j]*.67+z[i,j]*.33)
        target=current+brighten+g.normal(0,8,3)
        if r(0,1)<.31:target+=np.array([-6,8,17])
        else:target+=np.array([14.,2.1,-17.])
        if phase>0 and target[0]>145:
            target+=np.array([11.,7.,-5.])
        if y[i,j]>614:target-=[22.,2.,-3.]
        c=hex3(target)
        d=hex3(current+g.normal(0,13,3)+[11.,-4.,5.])
        froth(x[i,j],y[i,j],r(lo,hi),A,range1=(c,d),dryness=.61,spin=.88,load=r(112,160),
            h=.17,drag=size1,sway=.21,wild=1.12,dirty=.0)
