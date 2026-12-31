from plumes import *
def plume(tag='jet9',seed=43891,count=19):
    q=np.load(output/(tag+'.npz'))['water']
    # Spend samples only where the water is broken into spray.
    x,d,h,u,v,w,m,phi,a,b=q.T
    I=(h>.09)&(x<-1.87)&(phi<.93)
    rng=np.random.default_rng(seed)
    vol=q[I]
    g=rng.normal
    norm=vol[:,6].copy()
    vol=vol.repeat(count,axis=0)
    vol[:,6]/=count
    # Dilute light parcels couple strongly to the wind after leaving the sheet.
    x,d,h,u,v,w,m,phi,a,b=vol.T
    age=np.maximum(0,np.minimum(.35,(h-.34)/np.maximum(4,w)))
    drag=np.exp(rng.uniform(-3.3,-.27,len(x)))
    tau=drag*(1.-np.exp(-age/drag))
    gain=np.exp(g(-1.,.57,len(x)))*.094
    age*=.71+g(.0,.24,len(x))
    fall=np.maximum(0,age-tau)*(.32+np.exp(-.71*phi))
    spread=g(.0,1,len(x))*gain
    x+=spread*(1+age*2.9)-(3.+.4*np.cos(d*3.36))*(fall*.85)+.14*age*u
    d+=g(0,1,len(x))*gain+1.16*fall
    h+=g(-.12,1.,len(x))*gain*(1+age*2.6)-.14*age*w-3*fall
    h+=.16*vort(x,d+h*.34,seed+1)
    u-=fall*19.
    # A small distortion after handoff: subdivisions still point along
    # the sheet except in the finest mist.
    mass=rng.lognormal(-.39,.82,len(vol)).astype('f')
    vol[:,6]=norm.repeat(count)*mass/(mass.reshape(-1,count).sum(axis=1).repeat(count))
    return vol
def film(prefix,tags,light=1,tau=2.63):
    w=np.vstack([plume(tag,43645+161*i,n) for i,(tag,n) in enumerate(tags)])
    print('size',w.shape,flush=True)
    p=air(w,unit=.028,power=tau)
    # Reduce the distant thread. It sits under the green.
    x,y=p[:,:2].T
    depth=np.clip((426-x)/205,0,1)*np.clip((y-236)/128,0,1)
    p[:,3]*=depth**2.1
    f=view(p,exposure=light,dust=1.34)
    f1=view(p,exposure=light*2.7,dust=5.03)
    first=f[:,:,:1]
    mask=f1[:,:,:1]
    d=.81*f+.19*f1
    col=d[:,:,1:4]/np.maximum(.00001,d[:,:,:1])
    y,x=np.mgrid[:690,:560]
    inside=blur(d[:,:,0],21)
    rim=(1.-inside)*.54+(1.-np.exp(-((x-123)*.015)**2-((y-398)*.011)**2))*.08
    high=np.clip((570-y)/166,0,1)
    warm=(.47+.52*np.clip((x+20)/184,0,1))
    # World color notes. Cool under the falling sheet. A thin hot edge
    # on the side of the sunset survives against blue.
    cool=np.array([74.,90.,115.])
    ambient=cool+(1.-inside[...,None])*[25,19,14]
    ambient+=(high*warm)[...,None]*[26,29,16]
    ambient+=(blur(col[...,0],8)-142)[...,None]*[.44,.29,.13]
    tone=np.clip((col-136)*[1.34,1.29,1.14]+[143.,146.,149.],0,254)
    halo=(.36*warm+.54*high+.33*rim).clip(0,1)
    shade=ambient*.6+tone*.4
    hot=np.exp(-((x-142)/89)**2-((y-436)/131)**2)
    shade+=high[...,None]*[14,15,13]+hot[...,None]*[37,35,26]
    shade+=.8*rim[...,None]*[23,12,16]
    angle=np.arctan2(d[:,:,5],d[:,:,4])
    alpha=d[:,:,0]
    rgb=shade*alpha[...,None]+[23,55,81]*(1-alpha[...,None])
    Image.fromarray(rgb[160:629,:427].clip(0,255).astype('uint8')).save(output/(prefix+'.png'))
    np.savez_compressed(output/(prefix+'.npz'),shade=shade.astype('f'),alpha=alpha,angle=angle,spray=f,coarse=f1)
if __name__=='__main__':
    film(sys.argv[1],list(zip(sys.argv[2::2],map(int,sys.argv[3::2]))),float(os.getenv("L",1)))
