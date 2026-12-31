exec((folder/'coppers.py').read_text().split("for stage in steps:")[0])
y,x=np.mgrid[400:760,0:1200]
def area(u,v,w,h,m=0):return np.exp(-((x-u)/w)**2-((y-v-(x-u)*m)/h)**2)
filtering=area(711,579,109,24,-.19)*1.11+area(782,543,82,21,-.44)*.71+area(702,612,65,17,-.13)*.63
filtering+=area(671,678,92,27,.27)*.76+area(703,710,76,17,.26)*.91+area(668,719,50,14,.09)*.2
filtering+=area(577,651,94,19,.42)*.53+area(560,615,36,24,.48)*.48
filtering+=area(746,622,56,37,-.48)*.61+area(553,555,65,12,.31)*.32
data['shimmer']*=np.minimum(1.3,filtering)
def silver(v):
    return lane(v,[(0,'083848'),(.21,'19203c'),(.42,'52364b'),(.68,'97594c'),(.96,'ee8641'),(1.21,'ffc255'),(1.43,'ffdf84')])
for stage in steps:
    n=e.n
    glitter(stage,globals().get('bright',0),globals().get('weight',1),globals().get('occupy',1))
    print(stage,e.n-n)
