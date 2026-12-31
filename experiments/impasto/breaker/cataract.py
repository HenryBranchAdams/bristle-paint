from soundings import *
def motion(w):
    x=w.hit_x.copy()
    y=w.hit_d.copy()
    states=w.states
    terrain=w.bed
    jac=np.zeros_like(x)
    seed=np.zeros_like(x)
    advect=.82
    trans=np.ones_like(x)
    for step in range(w.frame,0,-1):
        h,q,s,f=states[step].transpose(2,0,1)
        u=q/np.maximum(h,.016);v=s/np.maximum(h,.016)
        mid_x=x-.5*w.span*w.at(u,x,y)*advect
        mid_y=y-.5*w.span*w.at(v,x,y)*advect
        h,q,s,_=states[step-1].transpose(2,0,1)
        u=.5*u+.5*q/np.maximum(h,.016);v=.5*v+.5*s/np.maximum(h,.016)
        div=np.gradient(u,w.dx,axis=1)+np.gradient(v,w.dx,axis=0)
        sig=w.at(blur(div,1.28),mid_x,mid_y)
        jac-=w.span*sig
        seed+=np.maximum(0,-sig-1.7)*w.span*trans*.84
        trans*=np.exp(-.44*w.span)*fade(w.at(h,mid_x,mid_y)/.04)
        x-=w.at(u,mid_x,mid_y)*w.span*advect
        y-=w.at(v,mid_x,mid_y)*w.span*advect
    return x,y,np.exp(np.clip(jac,-1.83,1.13)),seed
def cover(w,k,seed=721,delta=0,side=.18,brush=1.):
    x,y,jac,origin=motion(w)
    xx=w.X;yy=w.Y
    a=np.load(output/'film1.npz')['frames'].astype('f')
    b=np.load(output/'film0.npz')['frames'].astype('f')
    def at(d,cx,cy,scale,phase=0,smear=1.77):
        n=d.shape[0]/scale
        q=((cy+phase*.34)*n,(cx+phase*.89)*n)
        return map_coordinates(blur(d,smear,mode='wrap'),q,order=1,mode='grid-wrap')
    # Current streaks and islands of foam from a previous surge.
    f1=at(a[2],x+side*y,y,5.9,phase=1.9+delta)
    f2=at(b[2],x,y*1.1,4.4,phase=5.1+delta)
    f3=at(a[0],w.hit_x+w.hit_d*.22,w.hit_d,2.53,phase=delta,smear=2.3)
    group=at(b[0],x-.43*y,y,11.5,phase=delta-1.23,smear=19.)
    old=(1-np.exp(-f1*.22-.13*f2))*np.sqrt(jac.clip(.21,2.6))*group**.76
    new=(1-np.exp(-f3*.75))
    surf=fade((w.sig-.2)/1.62)
    phase=U(.84*old+.86*new*U(.63*origin+surf)+.19*U(origin))
    phase*=fade(w.depth/.049)
    exposed=fade((xx-432)/285)
    impact=U(1.61*origin-.86)
    brink=np.exp(-((w.t-.39)/.43)**2)*U(.31+np.abs(w.sy))
    lift=fade((yy-495+24*U(w.sy))/147)*.69+.31
    foam=U((phase*(.62+.54*lift)+impact*.34+.36*brink*new)*brush)
    foam*=k['slip']*w.visible
    return foam,origin
def keyed(w,c,dark=.8,**kw):
    # Keep most of the light back on the first layer.
    foam,edge=cover(w,c,**kw)
    t=w.t
    solid=c['slip']
    value=c['raw']
    x,y=w.X,w.Y
    pulse=np.exp(-((x-682)/246)**2-((y-642)/73)**2)
    right=fade((x-694)/249)
    base=mix(value,c['wash'],.42*(1-right*.55))
    base+=lum(solid)*[-4,2,7]
    base+=lum(solid*fade((665-y)/115)*fade((654-x)/233))*[-6,-4,-2]
    h=fade((x-424)/308)
    chalk=mix([94,112,141],[217,164,111],h)
    chalk=mix(chalk,[202,139,110],right)
    chalk=mix(chalk,c['light']*1.23,.21+U(c['face'])*.35)
    chalk+=lum(pulse*U(w.sig/1.43))*[57,42,6]
    chalk*=lum(.73+.32*U(.5+t)+.26*U(edge*1.11))
    strength=U(.86*foam**1.18+.14*fade(c['foam']*1.9))
    high=mix(base, chalk, strength)
    back=mix(base,high,.24+.61*fade((x-332)/527))
    return dict(base=base.clip(7,239),broad=back.clip(6,244),foam=foam,art=high.clip(5,254),chalk=chalk.clip(30,254),jump=edge)
def steer(w):
    # The normal to the advected velocity describes ridges across most
    # of the foreground. Follow terrace edges as the wave runs up rock.
    theta=np.arctan2(w.u0*.37,w.v0)
    backslope=.19-.38*fade((w.X-624)/344)
    off=((theta-backslope+pi*.5)%pi)-pi*.5
    return np.where(w.solid,np.where(w.X>600,-.31,.36),backslope+off*.48)
def layer(w,c,z):
    a=dict(blush=c['light'],shimmer=c['sparkle'],raw=c['raw'],slip=c['slip'],stone=c['rock'],face=c['face'])
    return dict(**a,**z,angle=steer(w),seen=w.visible,h=w.t,dx=w.sx,dy=w.sy,d=w.hit_d,vx=w.u0,vy=w.v0)
if __name__=='__main__':
    w=World(sys.argv[1])
    for i in map(int,sys.argv[2:]):
        w.go(i).see(n=1200,m=360,lo=400)
        c=illuminate(w,strength=1.25)
        z=keyed(w,c,delta=float(os.getenv('TIDE',0)),side=float(os.getenv('BOW',.18)))
        name=os.getenv('PREFIX','slap')+str(i)
        Image.fromarray(study(w,z['art'])).save(output/(name+'-survey.png'))
        if int(os.getenv('LOG','0')):
            np.savez_compressed(output/(name+'.npz'),**{k:v.astype('f') for k,v in layer(w,c,z).items()})
        print(name,np.mean(z['foam']),flush=True)
