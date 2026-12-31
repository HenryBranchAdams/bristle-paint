from scipy.ndimage import gaussian_filter as blur
a=np.load(output/'ledge5.npz')
x,y=np.meshgrid(np.arange(1200),np.arange(481,760))
R.seed(643)
# Find coherent gleams reflected in the water which sits on the shelves.
hot=a['spec'][:,:,0]*a['mask']
avoid=(y-481)<np.interp(x,[0,25,67,103,128,143,185,214,233,259,296,451,613,639,676,704,739,799,816,891,960,1059,1127,1178,1200],
    [19,51,67,50,51,89,130,166,215,231,251,327,274,260,253,255,260,250,222,186,163,132,115,101,98])
hot=np.where(avoid,.05*hot,hot)
def streak(side,factor,bias):
    raw=np.where(side,hot,0)
    grain=blur(raw,1.)
    shade=blur(raw,2.8)
    base=hot*.19+grain*.46+shade*.35
    wgt=np.clip((base/factor-.39)*1.46,0,2.)**2.61*side
    wgt*=R.uniform(.84,1.14)
    wgt*=np.random.default_rng(8823).uniform(.32,1,side.shape)
    for n in range(bias):
        if wgt.max()<.032:break
        k=np.unravel_index(wgt.argmax(),x.shape)
        i,j=k
        q=np.s_[max(0,i-13):i+14,max(0,j-17):j+18]
        dx=x[q]-x[k];dy=y[q]-y[k]
        plane=base[q]
        lit=hot[k]
        c=.56*lit+.44*base[k]
        mask=np.clip(plane/plane[i-max(0,i-13),j-max(0,j-17)]-.44,0,1)**2
        score=mask*np.exp(-dx*dx/48.-dy*dy/27.)
        a0=np.sum((dx*dx-dy*dy)*score)
        b0=np.sum(dx*dy*score)*2
        a=.5*atan2(b0,a0)+r(-.17,.17)
        forward=dx*cos(a)+dy*sin(a)
        across=dy*cos(a)-dx*sin(a)
        S=score.sum()+.001
        variance=sqrt(np.sum(forward*forward*score)/S)
        thickness=sqrt(np.sum(across*across*score)/S)
        l=bound(variance*r(1.42,3.5),2,16)
        w=bound(thickness*r(.34,1.09),.77,3.2)
        wgt[q]*=1-np.exp(-2.52*(forward/l)**2-.52*(across/max(2.65,w))**2)
        if r(0,1)<.41:a+=pi
        path=[]
        u,v=cos(a),sin(a)
        for pct in (-.56,-.12,.34,.47):
            f=pct*l*r(.89,1.15)
            g=r(-.27,.27)*w
            path.append((x[k]+u*f-v*g,y[k]+v*f+u*g))
        color=lane(float(c),[(0,'673036'),(71,'9a4a2c'),(109,'de7232'),(168,'ffac47'),(211,'ffcb60'),(244,'fff6b3')])
        if j<400:
            if i<104 and r(0,1)>.38:color=tone('6b7293','f8d3b7',bound(float(c-47)/173))
            else:color=tone('5c3844','fb8643',bound(float(c-73)/124))
        col2=tone(color,R.choice(['541d20','5c3838','eb4025','945331']),r(.32,.96))
        if j<370 and r(0,1)<.21:col2='414366'
        turn=(r(-45,44),r(-25,34),r(-61,61))
        hand=R.choice(['s','k','k','f','h','k','h'])
        size=hand+str(round(w*r(.61,.94),1))
        M(size,('!' if r(0,1)>.24 else '')+color+' '+col2,path,t=turn,l=(-.55,.22,-.63),b=r(91,146)*globals().get('bite',1),S=.29,y=r(271,410),
            P=(r(.22,.53),r(.6,.86),r(.33,.74),.16),a=r(.67,1.52),V=r(69,142),f=R.choice([0,1]),w=(.47,.53),d=.89)
if globals().get('fixed',False):dry()
w=globals().get('wt',.74)
streak(x<363,72,round(93*w))
streak((x>=596)&(x<856),136,round(69*w))
streak(x>=856,147,round(246*w))
