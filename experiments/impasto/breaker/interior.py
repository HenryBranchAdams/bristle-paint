from shoal import *
def read(name):
    x=np.fromfile(output/(name+'.lighting'),'f')
    d=round(sqrt(1200*640*14/len(x)))
    a=x.reshape(640//d,1200//d,14)
    return a
def show(name):
    x=read(name)
    shade=x[:,:,:3]
    wet=x[:,:,4]>.05
    v=np.clip(blur(shade,(.67,.67,0)),0,24)
    f=np.clip((v/(1+v))**.54,0,1)
    bg=np.array([.26,.21,.24])
    f[~wet]=bg
    Image.fromarray((255*f).astype('uint8')).save(output/(name+'-light.png'))
    for tag,k in [('foam',11),('distance',13),('phase',10)]:
        field=x[:,:,k]
        if k==13:field=1.4-np.log1p(field)*.54
        elif k==10:field=field/5.4
        v1=(np.clip(field[:,:,None],0,1)*np.array([180,214,255])).astype('uint8')
        v1[~wet]=np.uint8(bg*255)
        Image.fromarray(v1).save(output/(name+'-'+tag+'.png'))
if __name__=='__main__':
    for n in sys.argv[1:]:show(n)
