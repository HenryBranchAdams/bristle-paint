exec((folder/'jets.py').read_text())
def slash(count,x,y,dx,dy,w,aim,c0,c1,kw={}):
    for j in range(count):
        rad=r(0,2*pi)
        d=r(.15,1.3)
        xi=x+cos(rad)*d*dx
        yi=y+sin(rad)*d*dy
        a=aim+r(-31,31)
        froth(xi,yi,w*r(.4,1.24),a,range1=(tint(c0,r(-15,18)),tint(c1,r(-18,18))),**kw)
mass=dict(h=.22,load=132,spin=.87,sway=.23,dryness=.36,dirty=.34)
