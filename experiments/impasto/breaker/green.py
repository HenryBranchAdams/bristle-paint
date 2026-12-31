from importlib import reload
import notes,ebb
reload(notes);reload(ebb)
n=notes.Notes(e,(0,179,1198,431),ebb.deep,step=3.9,seed=7992)
print(n.report())
outside=(n.y<ebb.profile()[n.x.astype(int)]+1)
n.lab[outside]=n.value[outside]
n.target[outside]=n.wash[outside]
n.conf[outside]=0
n.run(['f27','f32',29,31,38,36,'m31','f27',21,'f39'],300,ratio=1.08,focus=2.,body=99,curve=.81,fuzz=.083,shear=.59,density=.94,alternates=2,tack=.12,ridge=.00013,grace=2.8,tilt=1.21)
