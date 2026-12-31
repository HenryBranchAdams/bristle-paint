exec((folder/'foams.py').read_text())
def spray(x,y,color,w=21,speed=7.3,pulse=.43,angle=218,tilt=13,spread=12,height=19,body=134,yield_pa=172):
    name=e.brush(w)
    p.wipe(name)
    p.dip(paint(color),brush=name,body=body,yield_pa=yield_pa)
    return p.flick(x*z,y*z,brush=name,height_mm=height,spread=spread,tilt=tilt,bearing=angle,speed_m_s=speed,pulse_ms=pulse)
def marble(name,c):
    for x,y,w,d,aim,L,t,mess,spin in name:
        u,v=cos(radians(aim)),sin(radians(aim))
        P=[]
        for j in np.linspace(-.57,.48,max(int(d/(w*.93)),6)):
            dl=d*j+w*r(-.042,.052)
            cross=w*t*(.73-cos(j*4.4))+sin(j*7+.49)*.26*w+r(-.33,.34)*w*mess
            P.extend([x+u*dl-v*cross,y+v*dl+u*cross])
        col='!'+light(x-8,L-.31)+' '+light(x+16,L+.36)
        M(c+str(w),col,*P,P=(.28,.67,.44,.62,.03),t=(spin*r(14,75),-spin*53,-18,spin*57),d=.83,b=r(130,227),a=r(.5,1.48),u=.08,S=r(.19,.64),l=(.58,-.18,-.63),f=1)
