from importlib import reload
import rig
reload(rig)
cutter=rig.Cutter(x=965,d=70.4,z=.43,course=13.2,heel=17.5,trim=6.4,rake=2.6,s=.909)
q=cutter.to_xy
plot=cutter.plot
sail=cutter.sail
edge=cutter.edge
rail=cutter.rail
def rope(s,c,*pts,b=95,P=(.32,.69,.43,.17),d=.89,t=(-12,13,-9),S=.5,**kw):
    if len(pts)==1:
        pts=plot(pts[0]) if isinstance(pts[0],str) else pts[0]
    else:
        pts=[q(pt) if isinstance(pt,str) else pt for pt in pts]
    return M(s,c,pts,b=b,P=P,d=d,t=0 if 'angle' in kw else t,S=S,**kw)
