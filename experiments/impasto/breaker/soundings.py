from cutbank import *
def U(x):
    return np.clip(x,0,1)
def fade(x):
    t=U(x);return t*t*(3.-2*t)
def lum(x):
    return x[...,None]
def mix(a,b,t):
    a=np.asarray(a);b=np.asarray(b)
    return a+(b-a)*lum(t)
def norm3(d):return np.sqrt(np.sum(d*d,axis=-1))
def normalize(d):return d/np.maximum(1.e-8,lum(norm3(d)))
def dot(a,b):return np.sum(a*b,axis=-1)
def refract(w,N,V):
    ndot=U(dot(N,V))
    cost=np.sqrt(1.-(1-ndot**2)/1.333**2)
    rs=(ndot-1.333*cost)/(ndot+1.333*cost)
    rp=(1.333*ndot-cost)/(1.333*ndot+cost)
    fresnel=.5*(rs**2+rp**2)
    through=-V/1.333+lum(ndot/1.333-cost)*N
    return fresnel,through
def illuminate(w,wet=.87,seed=45344,boost=.75,strength=.73):
    rng=np.random.default_rng(seed)
    x=w.hit_x;d=w.hit_d;t=w.t
    x0=w.X;y0=w.Y
    V=normalize(np.stack([-x,-d,2.9-t],axis=-1))
    sun=normalize(np.array([.24,1,.136]))
    shade=fade((359-x0)/160+.2*fade((614-y0)/279))
    # Advect small surface corrugations with the current.
    z=w.level
    gx=w.sx.copy();gd=w.sy.copy()
    A,B=w.u0,w.v0
    for k in [2.8,7.5,14,27,48,83,142]:
        for j in range(3):
            ang=rng.uniform(-.6,2.54)
            u,v=cos(ang),sin(ang)
            freq=k*rng.uniform(.87,1.37)
            amp=rng.uniform(.021,.063)*(8/k)**.18*strength
            wind=rng.uniform(-.37,.75)
            a=x-wind*A/freq
            b=d-wind*B/freq
            phase=np.cos((a*u+b*v)*freq+rng.uniform(0,2*pi))
            effect=phase*amp
            gx+=u*effect
            gd+=v*effect
    N=normalize(np.stack([-gx,-gd,np.ones_like(x)],axis=-1))
    fresnel,ray=refract(w,N,V)
    reflect=lum(2*(dot(N,V)))*N-V
    up=reflect[...,2]
    q=np.maximum(0,reflect[...,1])
    c=dot(reflect,sun)
    facing=dot(N,sun)
    shine=fade((x0-420)/284)*(.47+.53*fade((1105-x0)/290))
    glint=np.exp((c-1)*1625)*2.5+np.exp((c-1)*225)*.85+np.exp((c-1)*21)*.4
    glint*=shine
    rim=fade((x0-394)/322)*(.23+.77*fade((1218-x0)/262))
    # Outer arch reflects purple storm cloud and the lower band of copper.
    storm=mix([.064,.074,.138],[.21,.083,.071],rim)
    horizon=mix([.067,.091,.146],[1.85,.39,.046],rim)
    water0=mix([.006,.021,.047],[.008,.046,.033],fade((x0-268)/282))
    sky=mix(storm,horizon,np.exp(-((up-.18)/.35)**2)*q**.5)
    foreground=mix([.014,.039,.093],[.009,.071,.066],fade((reflect[...,0]+.39)*.7))
    sky=mix(foreground,sky,fade((up-.08)/.44))
    sky+=lum(glint)*[3.15,1.21,.22]
    # Bright through the thinnest water, shadow near both abutments
    ts=np.exp(-w.depth/1.02)
    interior=water0*lum(.8+1.6*ts+.34*facing)+lum(ts*shine*(.2+.45*U(facing)))*[.113,.065,.033]
    body=lum(fresnel)*sky+lum(1-fresnel)*interior
    body*=lum(.52+.74*fade((y0-486)/241))
    # Bronze facets of wet stone
    stone=mix([.004,.005,.013],[.024,.011,.014],fade(-N[...,0]+.18))
    stone+=lum((.46+.58*U(-N[...,0]))*U(N[...,2])**4)*[.014,.021,.038]
    stone+=lum(U(facing)*(.33+.63*rim))*[.098,.044,.016]
    stone+=lum(U(N[...,2])**3*U(-N[...,1])**.33)*[.017,.027,.046]
    sheen=fresnel*(.17+.9*fade((t+.1)/.36))*(.07+.78*ts)*U(-N[...,1]+.18)*U(dot(N,V)+.18)
    stone+=lum(sheen*wet)*(sky*1.9+lum(U(up))*[.15,.04,.06])
    # Cast shadow from lip of the foreground slabs. Rays toward fire.
    shadow=0.
    for r in np.geomspace(.09,1.51,13):
        target=w.at(w.bed,x+r*sun[0],d+r*sun[1])
        shadow=np.maximum(shadow,(target-(t+sun[2]*r))/r)
    stone*=lum(.6+.4*(1.-fade(shadow/.35)))
    body*=lum(.74+.26*(1.-fade(shadow/.55)))
    mass=fade((w.depth-.009)/.042)
    base=mix(stone,body,mass)
    # Churning body foam, distinct from the turbulent surface froth.
    sal=fade((w.sig-.17)/1.56)*mass
    pearl=mix([.11,.163,.212],[.58,.318,.152],rim*.87)
    pearl*=lum(.47+.4*U(facing)+.21*N[...,2])
    pearl+=lum((1-shade)*.43*U(facing)**2)*[.42,.238,.086]
    pearl+=lum(rim**2*((.72*U(facing))**2+.14)*np.maximum(0,1.-shadow))*[.61,.135,.019]
    bub=sal**.86
    layer=mix(base,pearl,bub*boost)
    def values(z,a=1):
        c=z*a
        return (c/(1.+c))**.465*255
    return dict(raw=values(base),wash=values(layer),rock=values(stone),light=values(pearl,1.85),foam=sal,
                face=facing,sparkle=glint,shadow=shadow,slip=mass,body=values(body))
def outside(w):
    return np.where(w.visible[...,None]>0,w.block(),[42,38,57])
def study(w,colors):
    return np.where(w.visible[...,None]>0,colors,[37,38,55]).astype('uint8')
if __name__=='__main__':
    w=World(sys.argv[1])
    for i in map(int,sys.argv[2:]):
        w.go(i).see(n=1080,m=324,lo=400)
        c=illuminate(w)
        Image.fromarray(study(w,c['wash'])).save(output/(f'sw{i}-lit.png'))
