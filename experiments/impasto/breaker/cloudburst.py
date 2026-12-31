from scipy.ndimage import gaussian_filter as blur, map_coordinates as remap
import notes
burst=np.load(output/'white0.npz')
def pressure(x,y,seed=21):
    r=np.random.default_rng(seed)
    u,v=0,0
    for d,a in [(63,12),(33,7),(15,3.9),(6,1.4),(2,.55)]:
        u+=a*remap(r.normal(size=(680//d+4,450//d+4)),[y/d+1,x/d+1])
        v+=a*remap(r.normal(size=(680//d+4,450//d+4)),[y/d+1,x/d+1])
    return u,v
def storm(x,y,seed=21,scale=1):
    u,v=pressure(x,y,seed)
    y0=y-300
    rise=np.clip((475-y)/158,0,1)
    xx=x+.42*u+rise*(18-.23*(x-128))+20*np.exp(-((y-424)/102)**2)
    yy=y+v*.8+rise*15
    def near(field):
        if field.ndim==2:return remap(blur(field,scale),[yy,xx],order=1,mode='nearest')
        return np.stack([near(a) for a in field.transpose(2,0,1)],axis=-1)
    field=near(burst['spray'])
    other=near(burst['coarse'])
    raw=(field*.78+.22*other)
    shade=near(burst['shade'])
    a=raw[...,0]
    angle=np.arctan2(raw[...,5],raw[...,4])
    t=raw[...,1:4]/np.maximum(.001,raw[...,:1])
    # A second wave of white breaking behind it
    def cloud(cx,cy,rx,ry,k):
        return np.exp(-((x-cx+u*.87+k*(y-cy))/rx)**2-((y-cy+v)/ry)**2)
    occl=cloud(62,482,78,64,.41)+cloud(254,507,120,61,-.73)
    high=cloud(194,409,57,64,.03)+.53*cloud(46,424,96,46,-.93)
    rim=cloud(138,352,101,56,-.46)+.71*cloud(150,463,88,65,-.31)
    full=np.minimum(1,a*1.42)*(.42+.58*np.clip((613-y)/91,0,1))
    color=.47*t+.53*shade
    m=cloud(224,386,96,130,.4)*.61+cloud(76,411,76,90,-.63)*.56
    temp=(.268+high*.83+rim*.44-occl*.53)
    color-=np.array([20.,23.,12.])
    color+=temp[...,None]*[38,28,16]+np.clip((120-x)/116,0,1)[...,None]*[-24.,-8.,7.]
    color-=occl[...,None]*[36.,21.,8.]
    color+=np.clip((y-400)/93,0,1)[...,None]*[-13,-2,3]
    cold=np.clip((.71*occl+.8*np.maximum(0,(y-478)/123)),0,1)
    color=(1-cold[...,None])*color+cold[...,None]*([62,86,112]+high[...,None]*[32,50,55])
    ground=np.asarray(p.probe(*zip(x.ravel().tolist(),y.ravel().tolist())))[:,:3].reshape(x.shape+(3,))
    base=notes.srg(ground)
    cov=np.clip(full*.87,0,1)
    ideal=base+cov[...,None]*(color.clip(36,249)-base)
    return ideal,np.minimum(1,full*1.2)*np.clip((620-y)/100,0,1),angle
if globals().get('proof',False):
    j,i=np.mgrid[234:592,0:387]
    Image.fromarray(storm(i,j,key,.3)[0].clip(0,255).astype('uint8')).save(output/f'burst{key}.png')
else:
    n=notes.Notes(e,(0,243,376,345),lambda x,y:storm(x,y,key,3.2),step=3.5,seed=240)
    n.run(['m29',31,'f24','s31','s27',23,24,'f34','f26'],130,ratio=.81,focus=1.4,body=114,curve=1.42,fuzz=.23,shear=.71,density=.85,tack=.54,ridge=.0001,grace=2.1,tilt=1.2,blender=.05,alternates=2)
