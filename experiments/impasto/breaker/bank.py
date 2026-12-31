from notes import Notes
from scipy.ndimage import map_coordinates
study=np.load(output/'cloud2.npz')['layers'][-1]
def sun(x,y):
    shade=np.stack([map_coordinates(s,(y/1.5-.5,x/1.5-.5),order=1,mode='nearest') for s in study.transpose(2,0,1)],axis=-1).clip(0,255)
    # Push the extremes, let the storm lead us out to the light.
    shade[:,:,:]+=(shade-133)*[.07,.08,.052]
    c=np.clip(.95-(y-315).clip(0)*.036,.12,1.)
    t=np.where((x<290)&(y>183),-.91,-.075-.47*np.exp(-((x-601)/177)**2-((y-87)/95)**2))
    return shade.clip(3,255),c,t
n=Notes(e,(0,0,1200,337),sun,step=6,seed=3425)
print(n.report())
n.run(['f58',51,54,'m44','f50',38],87,ratio=1.16,focus=1.85,body=88,tack=.29,grace=3)
