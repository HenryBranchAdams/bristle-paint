from importlib import reload
import facets
reload(facets)
args=globals().get('fac',{})
z0=facets.Facets(e,**args)
slots=globals().get('slots',[0,1,2])
options=[
 (32,76,dict(focus=1.2,power=1.14,steel=.41,spin=.59,breaks=.07)),
 (23,143,dict(focus=1.6,power=1.11,steel=.53,spin=.61,breaks=.17,aim=.24)),
 (16,219,dict(focus=1.6,power=1.18,steel=.62,spin=.72,breaks=.13,aim=.24)),
 (11,245,dict(focus=1.4,power=1.21,steel=.67,spin=.38,breaks=.15,aim=.34,pull=.28)),
 (7,296,dict(focus=1.32,power=1.17,steel=.37,spin=.58,breaks=.23,aim=.46,pull=.45)),
 (4,378,dict(focus=1.59,power=1.39,steel=.56,spin=.39,breaks=.31,aim=.83,pull=.42)),
]
for slot in slots:
    w,n,kw=options[slot]
    kw.update(globals().get('custom',{}))
    z0.run(w,round(n*globals().get('num',1)),**kw)
