R.seed(8025)
def shelf(points,n,high,low,dim,wd=17,vertical=1,large=True):
    # broken horizontal streaks and pitched dabs curling about the ledge
    line=pairs(points)
    length=0
    track=[0]
    for a,b0 in zip(line,line[1:]):
        length+=dist(a,b0)
        track.append(length)
    def at(s):
        if s<0:s=0
        j=0
        while j<len(line)-2 and s>track[j+1]:j+=1
        f=(s-track[j])/(track[j+1]-track[j])
        x,y=line[j]
        a,b0=line[j+1]
        return lerp(x,a,f),lerp(y,b0,f),atan2(b0-y,a-x)
    for layer in range(3):
        for i in range(n if layer==1 else n//2):
            d=r(0,length)
            x,y,t=at(d)
            k=r(.46,1.38)*wd
            if layer==2:k*=r(.17,.64)
            elif layer==1:k*=.74
            shape=R.choice(['f','','','f','s','f',''])
            size=max(2,int(k))
            if (zsize:=round(size*.5)*2)>=4:size=zsize
            if not large and size>11:size=10
            a=t+r(-.26,.33)
            if cos(a)<0:t+=pi
            dy=vertical*((-wd*.33,0,wd*.35)[layer]+r(-.44,.27)*k)
            x+=r(-.19,.33)*k
            y+=dy
            if layer==0:
                c=tone(dim,low,r(.09,.54))
                ink=tone(c,dim,r(.01,.79))
                b=r(53,101)
            elif layer==1:
                c=tone(dim,low,r(.4,1.05))
                ink=tone(c,high,r(-.23,.39))
                b=r(61,125)
            else:
                c=tone(high,low,r(-.04,.76))
                ink=tone(c,high,r(.19,1.1))
                b=r(72,157)
            U=r(-.56,.58)
            if R.random()<.37:a+=pi
            stretch=r(1.14,3.5)*k
            if layer==2 and R.random()<.38:stretch*=1.92
            shapepts=[]
            for q,s in ((-.44,.73),(-.28,-.1),(.04,-.31),(.44,.38),(.64,.79)):
                L=q*stretch
                D=(s*U+r(-.23,.23))*k
                shapepts.append((x+L*cos(a)-D*sin(a),y+L*sin(a)+D*cos(a)))
            P=(r(.08,.48),r(.46,.82),r(.32,.77),r(.01,.24))
            t0=r(-46,47)
            F=r(.56,1.18)
            M(shape+str(size) if shape else size,("!" if R.random()<.72 else "")+c+" "+ink,shapepts,P=P,l=(r(-.5,.3),r(-.23,.68)),
               t=(t0,r(-48,42),t0+r(-42,37)),b=b,d=r(.62,.99),u=r(0,.24),F=F,
               S=r(.41,1.19),y=r(91,263),a=r(.11,.64),f=R.choice([0,1,2,3]))
        for i in range(int(n*(.36 if layer==0 else .21 if layer==1 else .069))):
            s=r(.06,.98)*length
            x,y,t=at(s)
            size=int(bound(wd*r(.9,2.36),6,26))
            fields=[]
            for j in range(-2,3):
                x,y,t=at(s+j*size*r(.61,.91))
                fields.append((x,y+r(-.51,.37)*size))
            M('b'+str(size),'!',fields,P=(.12,.58,.68,.52,.15),S=r(1.45,2.83),t=(38,-12,15),V=122)
