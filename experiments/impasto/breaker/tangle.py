import foamnet
exec((folder/'jets.py').read_text())
a=foamnet.gesture(dict(np.load(output/'lull14.npz')))
R.seed(37741)
def gleam(x,y,L):
    dark=lane(x,[(24,'123151'),(193,'253d5a'),(263,'173a54'),(335,'0f3650'),(412,'214551'),(467,'194852'),(515,'194756'),(626,'294947'),(687,'3b3a37'),(754,'424337'),(833,'2d463d'),(904,'444242'),(960,'4b4148'),(1100,'60342e')])
    cold=lane(x,[(0,'514963'),(133,'555b7a'),(216,'4d617c'),(261,'566d82'),(338,'547084'),(425,'61818e'),(488,'658885'),(552,'858780'),(623,'a4947b'),(704,'bd8b56'),(810,'877657'),(897,'907061'),(989,'8f5e59'),(1104,'753c33')])
    pink=lane(x,[(0,'826473'),(216,'987e8f'),(288,'968799'),(356,'9896a6'),(442,'ada3a1'),(517,'caa798'),(628,'e6aa76'),(699,'f7b967'),(806,'e3a15d'),(923,'d07b4a'),(1008,'c37750'),(1100,'b45731')])
    lime=lane(x,[(0,'bf9c92'),(179,'c2a79d'),(255,'d4bbaf'),(329,'e2c6ad'),(436,'efd0ae'),(529,'ffd49d'),(634,'ffe278'),(722,'ffd378'),(821,'ffbe76'),(914,'ffaf68'),(978,'ffb15b'),(1084,'fda455')])
    return tone(dark,cold,L) if L<1 else tone(cold,pink,L-1) if L<2 else tone(pink,lime,L-2)
def piece(j,g):
    rad,i,iy,strength,s=g
    x=i;y=iy+400
    direction=bound((x-417)/261)
    right=ease((x-744)/126)
    noon=exp(-((x-661)/136)**2-((y-709)/58)**2)
    near=bound((y-570)/153)
    level=(-.14,.12,.48,.95,1.26)[j]+strength*.84+direction*.22+noon*.59+near*.18+r(-.33,.36)
    if x<254:level-=.16
    if y>666 and x>330:level-=.07
    level+=globals().get('bias',0)
    dots=R.choice((['m','f','h','h','s'],['s','h','h','f','k','s'],['k','f','h','h','s','f'],['f','s','h','r','h','k'],['r','h','k','r','h'])[j])
    col=gleam(x,y,level)
    pale=gleam(x+r(-44,39),y,level+r(-.51,.74))
    w=rad*globals().get('bite',1)*r(.76,1.34)
    if w>3.4:w=round(w)
    else:w=max(1,round(w*2)*.5)
    B=r(89,172)*(.71+.14*j)
    carry=r(0,1)<.23
    if r(0,1)<globals().get('skip',0):return
    if r(0,1)<.036 and j<=1:
        M('b'+str(w),'!',[(xx,yy+400) for xx,yy,_ in s],P=[v for _,_,v in s],V=127,S=2.7,t=(-43,28))
        return
    F=R.choice([0,1,1,2,3])
    c=('' if carry else '!')+col+' '+pale
    M(dots+str(w),c,[(xx,yy+400) for xx,yy,_ in s],P=[v for _,_,v in s],d=r(.67,.97),b=B,u=r(.04,.2),a=r(.44,1.45),f=F,S=r(.41,1.03),t=(r(-53,47),r(-53,53),r(-36,48)),l=(r(.34,.73),r(-.78,-.12)),y=r(161,344))
for j,g in enumerate(foamnet.bands(a,globals().get('mask',1))):
    R.seed(357421+392*j)
    if j in steps:
        for pt in g:piece(j,pt)
