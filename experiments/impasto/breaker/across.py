exec((folder/'reef.py').read_text())
from notes import Notes
t=bank_data()
b=Notes(e,(0,420,1200,340),lambda x,y:reflect(t,x,y,.41),step=4.3,seed=8745)
print(b.report())
b.run([22,26,29,24,'f37','m27','s38','h35','s24','f27','k26','s26','f20'],312,ratio=1.19,focus=1.81,fuzz=.17,body=100,curve=1.32,wild=.63,tack=.52,grace=2.67,ridge=.000114,tilt=1.18,density=.82,shear=.84)
