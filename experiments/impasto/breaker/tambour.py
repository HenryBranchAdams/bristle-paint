from cascade import image
from scipy.ndimage import gaussian_filter as blur, map_coordinates as at
import notes
def sprayfield(idx,prefix):
    if not (output/f'{prefix}.npz').exists():
        w=np.load(output/f'volley{idx}.npz')['water']
        fine=image(w,prefix,.63,1.34)
        broad=image(w,prefix,.82,3.27)
        np.savez_compressed(output/f'{prefix}.npz',z=fine,b=broad)
    return dict(np.load(output/f'{prefix}.npz'))
def crescendo(x,y,idx=3,amp=1.0,season=1,adjust=.39):
    w=sprayfield(idx,'coast'+str(idx))
    delta=pressure((x-690)*.81,y-220,seed=1846)
    sx=x+delta[0]*.67
    sy=y+delta[1]*.61
    qi=sx-700
    qj=sy-309
    def field(q):
        return np.stack([at(t,[qj,qi],order=1,mode='nearest') for t in q.transpose(2,0,1)],axis=-1)
    data=field((.8*w['z']+.2*w['b']))
    smooth=field(w['b'])
    melt=data[...,0]
    angle=np.arctan2(smooth[...,5],smooth[...,4])
    col=data[...,1:4]/np.maximum(.01,data[...,:1])
    sun=np.clip((col[...,0]-188)/44,0,1)
    flicker=np.maximum(0,(col[...,1]-160)/60)
    shadow=np.clip((y-581)/83,0,1)
    lip=field(blur(w['b'],(9.,8.,0)))[:,:,0]
    # A sheet, low and warm on the blue. Amber light comes through
    # the outside of the crest, separated by the shadow below a curled cap.
    wave=.39*np.sin(x*.051-y*.043)+.22*np.sin(x*.11+y*.055)+.32*np.cos(x*.064+y*.063)
    upper=np.clip((603-sy+.28*(sx-978))/86,0,1)
    under=shadow*(.54+.45*lip)+.21*np.clip(wave-.16,0,1)
    mist=season*((.41+.36*(1.-lip))*sun+(.46-.37*shadow)*flicker+.34*upper)
    warm=np.clip(.2+.23*(1.-under)+.57*sun+.26*wave-.24*lip,0,1)
    red=np.clip((sx-978)/156,0,1)
    cast=np.exp(-((sx-946)/117)**2-((sy-573)/66)**2)
    flank=np.exp(-((sx-1077)/91)**2-((sy-534)/77)**2)
    bright=(1.-under)*(.37+.72*mist)*(cast*.93+flank*.3)
    blue=([70,68,78]+red[...,None]*[13,-14,-7]+warm[...,None]*[71,32,14])
    middle=blue+mist[...,None]*[29,19,6]-under[...,None]*[31,2,0]
    middle+=bright[...,None]*[83,58,20]
    middle+=np.minimum(1,(warm+.51*mist))[...,None]*[22,13,6]
    middle+=wave[...,None]*[9,5,8]
    # Let a few strokes crossing the lower face dissolve among the rocks.
    contour=np.interp(x,[719,780,840,911,950,986,1028,1065,1112,1158,1200],[706,712,676,657,652,621,619,604,594,581,578])
    hidden=np.clip((y-contour+8)/38,0,1)
    region=np.minimum(1,np.clip((1146-x)/107,0,1)**1.3+np.clip((y-486)/323,0,1)*.53)
    hot=np.clip((x-793)/76,0,1)**.71
    coverage=np.minimum(.96,melt**.8*amp*(.84+.12*upper))*hot*region*(1-hidden*.88)
    current=notes.srg(np.asarray(p.probe(*zip(x.ravel().tolist(),y.ravel().tolist())))[:,:3].reshape(x.shape+(3,)))
    ideal=current+(middle-current)*coverage[...,None]
    return ideal.clip(10,249),coverage,angle
exec((folder/'cloudburst.py').read_text().split('if globals().get')[0])
if globals().get('proof',False):
    j,i=np.mgrid[390:733,700:1200]
    C,W,A=crescendo(i,j,number,amp=1.12,season=season)
    Image.fromarray(C.astype('uint8')).save(output/f'cres{number}.png')
