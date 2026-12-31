R.seed(732574)
dry()
slopes=np.load(output/'swell1.npz')
path=slopes['path'][:116,600:980]
Y,X=np.mgrid[:path.shape[0],:path.shape[1]]
def light(v,warm):
    if warm:stops=[(0,'b75a39'),(.2,'db803a'),(.51,'ffc85a'),(.7,'fff18f'),(1,'ffffd2')]
    else:stops=[(0,'76535b'),(.2,'ce7741'),(.45,'ffb03a'),(.67,'ffe47a'),(1,'ffffca')]
    return lane(v,stops)
def at(px,py):return path[int(bound(py-316,0,len(path)-1)),int(bound(px-600,0,379))]
# Pursue the glint only when it will survive the paint underneath it.
rng=np.random.default_rng(94251)
for high in range(3):
    n=[190,240,123][high]
    intent=path**(.53+.46*high)
    # Cover across, then follow the finest rays to their peaks.
    noise=rng.uniform(.32,1.17,intent.shape)
    fades=np.ones_like(intent)
    peak=intent*noise
    for j in range(n):
        y,x=np.unravel_index(np.argmax(peak*fades),peak.shape)
        hot=path[y,x]
        if hot<.024 and high==2:break
        m=.32+.68*min(1,y/92)
        w=r(1.7,3.4)*m if high==0 else r(.94,2.85)*m
        length=(r(6,19) if high==0 else r(3,13) if high==1 else r(.82,6.6))*(m+.48)
        yy=316.3+y+r(-.82,.67)*w
        xx=600.5+x+r(-.4,.4)*length
        fades[max(0,y-ceil(w+.31)):y+ceil(w+1),max(0,x-ceil(length*.56)):x+ceil(length*.6)]*=.042
        slope=r(-.19,.07)*m
        if y>=19:
            rect=np.s_[max(0,y-3):y+4,max(0,x-6):x+7]
            l=path[rect]
            u,v=X[rect]-x,Y[rect]-y
            slope+=bound(np.sum(l*u*v)/max(1,np.sum(l*u*u)),-.47,.41)
        length*=R.choice([1,1,-1])
        wanted=bound((hot**.67)*.74+.19*high+r(-.13,.05))
        raw=light(wanted,high==0)
        old=p.probe((xx,yy))[0]
        if sum(rgb(old.color))+32>=sum(rgb(raw)) and high<2:
            continue
        size=round(w*2)/2
        pen=R.choice(['k','k','','r',''])
        brush=pen+('%g'%max(.83,size)) if pen else max(.81,size)
        path0=[(xx+length*t,max(316.,yy+length*t*slope+r(-.24,.25)*w)) for t in (-.39,-.2,.07,.39,.66)]
        M(brush,'!'+raw,path0,P=(r(.14,.6),r(.48,.83),r(.37,.73),r(.06,.28)),l=(r(-.63,.42),r(-.33,.54)),
          t=(r(-39,27),r(-31,42),r(-67,71)),d=r(.72,.99),b=r(72,114)+high*r(43,89),S=r(.16,.6),a=r(.59,1.51),y=r(148,292))
        if r(0,1)<.23:
            x0=xx+length*.95;y0=max(316.4,yy+slope*length)
            M(brush,None,x0,y0,x0+length*.43,y0+slope*length*.37,P=(.48,.69,.07),t=(28,67),l=.21,S=.42,a=.89)
