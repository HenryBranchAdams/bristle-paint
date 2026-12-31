from importlib import reload
import notes
reload(notes)
exec((folder/'bank.py').read_text().split("n=Notes")[0])
n=Notes(e,(0,0,1200,337),sun,step=4.5,seed=29245)
print(n.report())
n.run(['f35',31,29,'f25','m24',24,'f36'],202,ratio=1.22,focus=1.3,density=.97,body=82,tack=.25,grace=3,curve=.65,shear=.64,alternates=2,ridge=.00008)
