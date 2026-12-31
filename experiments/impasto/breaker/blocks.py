from importlib import reload
import rig
reload(rig)
ship=rig.Cutter(**rig.options[mode])
q=ship.to_xy
M(15,'!241626 302031',ship.rail(z=-.64),P=(.42,.81,.67,.21),t=(18,-12,24))
M("k4",'!361928',ship.plot("stern bow sprit"))
M(2.1,'!281b27',ship.plot('heel peak'))
M('r1','!341b20',ship.plot('peak sprit'))
M('r1','!381d26',ship.plot('stern top tip throat'))
for kind,n,a,b,w in [('main',6,'822218','5c1421',18),('stay',4,'682628','68212b',13),('fore',5,'f2b266','e98739',10)]:
    for i in range(n):
        s=(i+.5)/n
        color=tone(a,b,s)
        points=ship.edge(kind,[(s,.017),(s,.956)])
        M(w,'!'+color,points,P=(.71,.79,.6,.18 if kind!="main" else .44),S=.41,t=(-4,17))
    M(3,'!'+b,ship.edge(kind,[(0,1),(0,0),(1,0),(1,1)]),P=(.21,.66,.32))
M('r2','!d23d16',ship.plot('peak')+[(q('peak')[0]-29,q('peak')[1]+5)])
