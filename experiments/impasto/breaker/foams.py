# Palettes keyed to the angle of the wave.
def shade(u):
    return lane(u,[(0,'414765'),(101,'474e68'),(223,'40566b'),(317,'4a6873'),(420,'61786d'),(489,'657862'),(568,'848051'),(633,'995833'),(715,'814732')])
def shell(u):
    return lane(u,[(0,'756879'),(124,'817285'),(211,'91858e'),(277,'8c8d9c'),(330,'949895'),(393,'a69680'),(456,'a09c80'),(519,'c6905d'),(614,'cf7d3a'),(725,'c45d29')])
def glow(u):
    return lane(u,[(0,'ab8990'),(107,'ac8b94'),(183,'cb958c'),(269,'d5a299'),(317,'e9ac8c'),(387,'ffbc72'),(451,'ffc659'),(533,'ffc953'),(644,'ffb237'),(713,'ff9d31')])
def spark(u):
    return lane(u,[(0,'cfb2a9'),(161,'e3c0b1'),(266,'f6d4b3'),(333,'ffe4bb'),(391,'ffe994'),(449,'fff5b7'),(514,'fff59a'),(607,'fff684'),(685,'ffcb55')])
def light(x,u):
    return tone(shade(x),shell(x),u) if u<1 else tone(shell(x),glow(x),u-1) if u<2 else tone(glow(x),spark(x),u-2)
def froth(x,y,w,aim=0,lit=1.5,temp=.64,dryness=.35,spin=.6,load=123,range1=None,h=.1,shape=None,dirty=0,sway=0,hand=None,wild=1,drag=1):
    # Angles in degrees. Roll a broken band down towards the shadow.
    aim+=r(-19,19)*wild
    length=w*r(1.17,2.47)*drag
    sweep=R.choice((-1,1))
    twist=spin*sweep*r(.27,1.46)
    u=cos(radians(aim));v=sin(radians(aim))
    arc=r(.16,.82)*w
    path=[]
    for j in np.linspace(-.57,.52,5):
        line=length*j+w*r(-.073,.073)
        cross=sweep*arc*(1-cos(j*3.57))*1.1*wild+w*r(-.11,.11)+sway*w*sin(5.5*j)
        path.append((x+u*line-v*cross,y+v*line+u*cross))
    c0=light(x+r(-36,40),lit+r(-.23,.26)) if range1 is None else range1[0]
    c1=light(x+r(-52,78),lit+r(-.14,.29)+temp*sweep) if range1 is None else range1[1]
    if hand is None:
        hand=R.choice(['f','h','k','h','f','f'])
        if r(0,1)<dryness: hand='s'
    w=max(.76,w*r(.76,1.21))
    size=hand+str(round(w) if w>2.8 else round(w,1))
    c=('!' if r(0,1)>dirty else '')+tint(c0,r(-8,8))+' '+tint(c1,r(-7,8))
    pressure=(r(.07,.51),r(.42,.81),r(.45,.78),r(.11,.52))
    if shape:pressure=shape
    turn=(bound(12+twist*46,-81,81),bound(-twist*38,-67,67),bound(twist*72,-81,81))
    M(size,c,path,P=pressure,b=bound(load*r(.73,1.41),9,400),d=r(.63,.95),S=r(.32,.9),
      t=turn,l=(sweep*.51,-sweep*r(.14,.77)),y=r(147,412),f=R.choice([0,1,1,2,3]),u=h,a=r(.43,1.35))
