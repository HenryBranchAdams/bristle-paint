R.seed(45312)
study=np.load(output/'swell1.npz')
from scipy.ndimage import gaussian_filter1d
# Edge of each occluding wave. The long stroke passes from the
# summit down the forward slope, breaking with the reflected sky.
depths=study["depth"]; levels=study["height"]; gradient=study['slope']
glints=study['path']; sea=study['sea']
rows={}
def line(d):
    if d not in rows:rows[d]=316+gaussian_filter1d((depths<d).argmax(axis=0).astype(float),sigma=1.35)
    return rows[d]
def get(v,x,y):
    return v[int(bound(y-316,0,len(v)-1)),int(bound(x,0,1199))]
def reflect(x,y):
    return exp(-((x-727)/(57+max(y-316,0)*.85))**2)
def shadow(x,y):
    col=lane(y,[(316,'773840'),(326,'583442'),(341,'423142'),(355,'2d2435'),(394,'201e2f'),(420,'19192a'),(470,'172839')])
    c=lane(y,[(316,'d97736'),(327,'915342'),(338,'653640'),(352,'422739'),(397,'41303a'),(458,'251f2c')])
    return tone(col,c,reflect(x,y))
def color(x,y,a=.5):
    d=get(depths,x,y)
    c=shadow(x,y)
    light=tone('605067','ae5755',bound((d-19)/74))
    high=tone(light,'ffae51',reflect(x,y))
    return tone(c,high,a)
def pick(w,s=None):
    head=s if s is not None else R.choice(['f','','','k','s',''])
    size=int(bound(round(w),2,19))
    if size>8:size=size//2*2
    return head+str(size) if head else size
def track(x,d,dx,w,shift=0):
    at=line(d)
    pts=[]
    for i in range(6):
        q=i/5
        xx=x+q*dx
        a=at[int(bound(xx,0,1199))]
        yy=a+shift+(r(-.33,.31)+sin(q*3.4)*.1)*w
        pts.append((xx,yy))
    return pts
def crest(d,k,n):
    row=line(d)
    for i in range(n):
        x=r(569,1222)
        y=row[int(bound(x,0,1199))]
        u=reflect(x,y)
        w=r(.68,1.56)*k
        dx=r(4.5,16)*copysign(1,r(-.57,.74))*w
        c0=shadow(x,y)
        c=color(x,y,r(-.16,.04))
        if d<57 and r(0,1)<.31:
            c=tone(c,'123139',.32)
        shape=track(x,d,dx,w,w*r(.31,.68))
        M(pick(w),('!' if r(0,1)>.14 else '')+c+' '+tint(c0,r(-6,6)),shape,
          d=r(.58,1),b=r(53,109),f=R.choice([0,1,2,3]),l=(r(-.68,.15),r(-.21,.43)),t=(r(-46,36),r(-18,24),r(-50,43)),P=(r(.19,.61),.66,.74,r(.06,.32)),S=r(.43,.94),a=r(.21,.69))
    for i in range(round(n*1.12)):
        x=r(560,1228);y=row[int(bound(x,0,1199))]
        w=r(.34,.89)*k
        dx=r(2.8,11)*copysign(1,r(-.76,.69))*w
        q=r(.08,.46)*(.72+.51*reflect(x,y))
        c=color(x,y,q)
        if d<56 and r(0,1)<.22:
            c=tone(c,R.choice(['3d4557','78565e','697080','4e525e']),.4)
        width=pick(w, R.choice(['','k','s','f','']))
        M(width,('!' if r(0,1)<.83 else '')+c,track(x,d,dx,w,w*r(-.22,.6)),
         P=(.13,r(.54,.83),r(.31,.7),.06),d=r(.58,.97),l=(r(-.64,.04),r(.05,.68)),t=(r(-62,41),r(-39,47),r(-61,59)),b=r(51,117),a=r(.24,.73),S=r(.4,1))
        if r(0,1)<.3:
            M(width,None,track(x+dx*r(.33,.74),d,dx*.71,w,w*r(.71,2.3)),P=(.23,.63,.12),t=(r(-43,-5),r(31,77)),l=(.46,-.39))
for d,k,n in [
  (340,2,22),(166,3,23),(121,4,19),(91,6,21),(69,7,19),(55,8,18),(42,9,16),(34,9,17),(21,11,19),(18,12,17),(16,13,13),
]:crest(d,k,n)
