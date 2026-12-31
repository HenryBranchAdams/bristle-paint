exec((folder/'jets.py').read_text())
import net
m=globals().get('mode',0)
k,idx,scale,kw=[
        ('film1',3,6.7,{}),('film0',1,4.6,dict(reach=2.8,shear=1.35,rx=-.7,ry=.47)),('film1',2,7.7,dict(reach=3.85,shear=-1.7,rx=.9,ry=.5))][m]
f,att=net.field(k,idx,scale,**kw)
R.seed(14185)
def flare(x,y,s):
    crest=225+(.00116*(x-364)**2 if x<=360 else .00194*(x-364)**2)
    temp=bound((y-crest-11)/73)
    pale=lane(x,[(0,"4b4767"),(160,"394a63"),(203,"2a495f"),(308,"235e61"),(408,"477d58"),(469,"5c894e"),(591,"7b7d42"),(663,"895632"),(758,"81432a")])
    olive=lane(x,[(23,"736579"),(160,"797d93"),(212,"638096"),(318,"709b8a"),(382,"80b17a"),(452,"bfdb6e"),(534,"d4af52"),(631,"eb9948"),(697,"e18332")])
    blush=lane(x,[(16,"a77976"),(132,"b68385"),(205,"c9978f"),(275,"d3b29a"),(354,"edcf82"),(436,"f5de7c"),(496,"ffdb67"),(575,"ffc862"),(632,"ffb751"),(729,"ff9934")])
    p0=tone(shade(x),pale,temp)
    b1=tone(shell(x),olive,temp)
    b2=tone(glow(x),blush,temp)
    return tone(p0,b1,s) if s<1 else tone(b1,b2,s-1) if s<2 else tone(b2,spark(x),s-2)
def gesture(j,g):
    size,x,yi,strength,pts=g
    y=yi+125
    path=[(a,b+125) for a,b,h in pts]
    pressure=[h for a,b,h in pts]
    illum=bound((x-264)/195)
    gold=bound((x-412)/125)
    high=bound((255-y+.00135*(x-338)**2)/59)
    level=globals().get('key',0)+r(-.46,.4)+.54*illum+.34*high+.43*gold+globals().get('fade',0)*(1-high)
    level+=.62*min(1.42,strength)+[-.51,-.07,.35,.62][j]
    miss=globals().get('miss',.11)
    if r(0,1)<miss+(.19 if j==3 else 0):return
    size*=r(.74,1.41)*globals().get('wt',1.)
    kind=R.choice((['s','f','h','s','s','k'],['h','k','s','h','f'],['k','f','r','h','h'],['f','r','r','h','k'])[j])
    c1=flare(x,y,level)
    c2=flare(x+32,y,level+r(-.55,.58))
    w=kind+str(max(.9,round(size*2)/2))
    turn=(-49,28,51) if r(0,1)<.38 else (r(-52,68),r(-63,51),r(-58,39))
    M(w,('!' if r(0,1)<.8 else '')+c1+' '+c2,path,P=pressure,b=r(80,181)*(1+(j-1.5)*.15),d=r(.59,.97),u=[.21,.16,.085,.052][j],S=r(.31,1.),l=(r(-.7,.7),r(-.72,.6)),t=turn,y=r(162,337),a=r(.38,1.38),f=R.choice([0,1,2]))
for j,g in enumerate(net.bands(f)):
    for note in g:gesture(j,note)
