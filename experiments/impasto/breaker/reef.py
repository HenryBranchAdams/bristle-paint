from scipy.ndimage import gaussian_filter as blur
def bank_data():
    return dict(np.load(output/'lull14.npz'))
def smooth(t):
    t=np.clip(t,0,1);return t*t*(3-2*t)
def plane(k):return k[...,None]
def reflect(d,x,y,stroke=0):
    xi=np.clip(x.astype(int),0,1199)
    yi=np.clip(y.astype(int)-400,0,359)
    def cell(what):return d[what][yi,xi].astype(float)
    lip=cell('seen')
    g=cell('slip')
    layer=cell('broad')
    art=cell('art')
    hue=smooth((x-506)/200)*(.68+.32*smooth((1198-x)/348))
    band=smooth((y-457)/114)*smooth((y-638)/75+(x-343)/563)
    warmth=smooth((x-321)/337)*smooth((663-y)/138)
    level=smooth((x-344)/214)
    ground=layer*(.94+.08*plane(level))
    # Run a cold stroke past each warm one. Darks are particularly blue where
    # the backlight never reaches into the trough.
    ground+=plane(g)*(-np.array([3.,9,7])+level[...,None]*[8,-1,-3])
    ground+=plane(warmth*g)*[6,-2,4]+plane((1.-level)*g)*[-8,4,7]
    ground+=plane(g*(.13+stroke*.8))*(art-layer)
    bright=smooth((ground[...,0]-87)/113)
    ground+=plane(bright*g)*[17,-3,-9]
    field=ground.clip(6,248)
    key0=cell('angle')
    key1=np.interp(x,[0,151,243,328,385,526,745,864,952,1059,1200],[.27,.36,.79,-.79,.22,.41,.33,-.26,.18,.07,-.27])
    diff=(key0-key1+pi*.5)%pi-.5*pi
    theta=key1+.33*diff
    cold=smooth((y-482)/96)*smooth((x-147)/246)
    chance=lip*g*(.47+.53*g)*(.57+.44*cold)
    chance=np.minimum(chance,1.24)
    return field,chance,theta
