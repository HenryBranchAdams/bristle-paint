import foamnet,rake
from scipy.ndimage import gaussian_filter as blur
exec((folder/'sand.py').read_text())
d=dict(np.load(output/'lull14.npz'))
y,x=np.mgrid[400:760,0:1200]
def spot(u,v,w,h,m=0):return np.exp(-((x-u)/w)**2-((y-v-(x-u)*m)/h)**2)
mask=spot(396,673,90,68,-.83)+spot(444,728,96,43,-.48)*.69
mask+=spot(544,606,114,39,.21)*.97+spot(618,647,101,68,-.29)*.59+spot(643,731,71,34,.4)*1.29
mask+=spot(349,590,97,37,.23)*.81+spot(772,633,65,45,-.79)*1.18+spot(910,631,143,43,-.24)*1.04
mask+=spot(707,611,90,29,-.1)*1.1+spot(319,676,83,33,.03)*.69
mask*=np.clip((d['slip']+.4)/1.4,0,1)*(d['seen']*.7+.34)
ridge=np.maximum(.05,d['foam'])
a=mask*ridge**.71
light=np.clip(.5*d['face']+.76*d['jump']+.42*d['shimmer']**.58,-.68,1.7)
A=blur(a,(.72,1.23))
chroma=d['chalk']
def body(j,i):return d['art'][j,i].astype(float)
def strands(j,rad,x1,y1,L,P):
    wind=atan2(P[-1][1]-P[0][1],P[-1][0]-P[0][0])
    if len(P)<3 or R.random()<skip:return
    if x1>871 and y1>197 or x1>670 and y1>305:return
    if (x1-502)**2/82**2+(y1-204)**2/36**2<1 and r(0,1)<.73:return
    icy=x1<500
    near=bound((y1-170)/164)
    secret=r(.0,1)
    sens=R.choice([0,0,1,-1])
    quick=R.choice(['k','h','f','s','s','k'] if j<2 else ['k','h','r','r','f','k','h'])
    bmix=bound(.32+j*.13+float(light[y1,x1])*.32+r(-.24,.21)+bias+L*.28)
    rgb0=body(y1,x1)
    rgb1=chroma[y1,x1].astype(float)
    # Cool reflected light and the warm sun catch opposite edges.
    c=(rgb1-rgb0)*bmix+rgb0
    if x1<460:
        c*=np.array([.96,1.04,1.07])+r(-.06,.09)
        c+=np.array([.8,1,.84])*(7+24*near)
    elif x1>720:
        c+=np.array([.9,.56,.66])*r(-15,22)
    if 343<=x1<840:
        s=bound((x1-619)/85)
        c=c*(.9-.2*(1-s))+np.array([-3,25,24])*(1-s)
        if x1>=560:c=c*.78+np.array([.37,.26,.09])*r(31,86)
    a=hex3(c*((.86+r(-.06,.21))*(1+float(light[y1,x1])*.07)))
    b=hex3(c+np.array([19.,26.,21.])*r(.12,1.49))
    if secret<.29:a=hex3(rgb0*.91)
    width=rad*r(.56,1.34)*bite
    if quick=='r':width*=1.14
    w=quick+str(max(1.,round(width*2)*.5))
    name=e.brush(w)
    if r(0,1)<.64:p.wipe(name,r(.76,1))
    p.dip(paint(a+' '+b),brush=name,amount=r(.67,1),folds=R.choice([0,1,2]),medium=r(.01,.21),body=r(91,198),yield_pa=r(183,334))
    n=max(3,int(len(P)*.67))
    st=[r(-76,64) for _ in range(n)]
    adj=r(.72,1.14)
    norm=1./(L+.001)
    pull=R.choice([-1,1])*R.random()
    q=[];shape=[]
    for x,y,v in P:
        q.append((x,y+400))
        v=v*adj*r(.58,1.07)
        shape.append(bound(v*(.14 if r(0,1)<.23 else 1.),.012,.84))
    M(w,None,q,P=shape,t=st,l=(-pull*.69,.45*pull,-.47),a=r(.52,1.56),S=r(.49,1.35),V=r(58,137))
for j,(h,ms,s,c) in enumerate([(10,1.24,423,.36),(6,1.36,38530,.51),(3.5,1.5,5921,.48),(1.7,1.92,143,.56)]):
    if j in steps:
        R.seed(s)
        g=rake.paths(A,h,seed=s,floor=c*floor_scale,step=.88,length=9.47,spread=ms,shake=.14)
        print(j,len(g))
        for G in g:strands(j,*G)
