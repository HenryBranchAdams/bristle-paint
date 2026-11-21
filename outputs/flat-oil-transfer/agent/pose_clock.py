"""Prepare replayable timed poses on a common clock while bounding the change to the gesture."""
from bisect import bisect_left,bisect_right
import math

from engine import config_of,fields,number,redundant_pose

MAX_POSES=8192


def read_path(points,canvas):
    if not isinstance(points,list) or not 1<=len(points)<=MAX_POSES:
        raise ValueError("a stroke needs one to 8192 timed poses")
    path=[]
    originals=[]
    extended=False
    previous=-1.
    for row in points:
        if not isinstance(row,(list,tuple)) or len(row) not in (5,6):
            raise ValueError("expected a five- or six-component pose")
        ms=number(row[0],"time in ms",0,3600000)
        if (not path and ms!=0) or ms<=previous:
            raise ValueError("pose times start at zero and increase strictly")
        previous=ms
        x=number(row[1],"x",-4096,canvas["width"]+4096)
        y=number(row[2],"y",-4096,canvas["height"]+4096)
        p=number(row[3],"pressure",0,1)
        theta=number(row[4],"angle",-36000,36000)
        lean=number(row[5],"lean",-1,1) if len(row)==6 else 0
        # The native solver takes the shortest signed rotation on each segment.
        if path:
            theta=path[-1][4]+math.remainder(theta-previous_input_angle,360)
        previous_input_angle=row[4]
        pose=(ms,x,y,p,theta,lean)
        path.append(pose)
        originals.append(pose)
        extended|=len(row)==6
        while len(path)>=3 and redundant_pose(*path[-3:]):
            path.pop(-2)
    return path,originals,extended


def interpolate(a,b,t):
    q=(t-a[0])/(b[0]-a[0])
    return (t,*(v+q*(w-v) for v,w in zip(a[1:],b[1:])))


def sample(path,times,t):
    i=bisect_left(times,t)
    if i<len(times) and t==times[i]:
        return path[i]
    return interpolate(path[i-1],path[i],t)


def important(a,b,c):
    # A real stop and an off-surface interval carry elapsed physical time.
    ab=(b[1]-a[1],b[2]-a[2])
    bc=(c[1]-b[1],c[2]-b[2])
    len_ab,len_bc=math.hypot(*ab),math.hypot(*bc)
    if (len_ab==0)!=(len_bc==0) or (a[1:]==b[1:])!=(b[1:]==c[1:]):
        return True
    if b[3]==0 and (a[3]>0 or c[3]>0):
        return True
    if b[3]>0 and a[3]==c[3]==0:
        return True
    return bool(len_ab and len_bc and ab[0]*bc[0]+ab[1]*bc[1]<.8660254037844386*len_ab*len_bc)


def errors(a,b):
    return (math.hypot(a[1]-b[1],a[2]-b[2]),abs(a[3]-b[3]),abs(a[4]-b[4]),abs(a[5]-b[5]))


def prepare_points(points,canvas,hz):
    hz=number(hz,"pose clock Hz",1,1000)
    path,originals,extended=read_path(points,canvas)
    times=[v[0] for v in path]
    scale=canvas.get("pixels_per_unit",1)
    tolerances=(.02*scale,.001,.1,.002)
    anchors={times[0],times[-1]}
    for i in range(1,len(path)-1):
        if important(path[i-1],path[i],path[i+1]):
            anchors.add(times[i])
    anchored=sorted(anchors)
    for t in times[1:-1]:
        # A straight segment only needs clock ticks bracketing its bends.
        # This also works for a one-hour hold without creating idle frames.
        left=math.floor(t*hz/1000)
        for index in (left,left+1):
            tick=index*1000/hz
            if 0<tick<times[-1]:
                j=bisect_left(anchored,tick)
                if all(abs(v-tick)>max(1e-9,8*math.ulp(tick)) for v in anchored[max(0,j-1):j+1]):
                    anchors.add(tick)
    ordered=sorted(anchors)
    candidate={t:sample(path,times,t) for t in ordered}
    pending=list(zip(ordered,ordered[1:]))
    while pending and len(candidate)<=MAX_POSES:
        left,right=pending.pop()
        a,b=candidate[left],candidate[right]
        pivot=None
        if abs(b[4]-a[4])>179.9999:
            pivot=(left+right)/2
        else:
            worst=1.
            for i in range(bisect_right(times,left),bisect_left(times,right)):
                p=path[i]
                score=max(e/limit for e,limit in zip(errors(p,interpolate(a,b,p[0])),tolerances))
                if score>worst:
                    worst,pivot=score,p[0]
        if pivot is not None and left<pivot<right:
            candidate[pivot]=sample(path,times,pivot)
            pending.extend(((left,pivot),(pivot,right)))
    fallback=len(candidate)>MAX_POSES
    if not fallback:
        prepared=[]
        for t in sorted(candidate):
            prepared.append(candidate[t])
            while len(prepared)>=3 and redundant_pose(*prepared[-3:]):
                prepared.pop(-2)
    maximum=[0.]*4
    if fallback:
        output=points
    else:
        # Wrapping a large unwrapped angle to the serializer's allowed range
        # can reverse the sign of an exact 180-degree IEEE remainder.
        def encoded_angle(angle):
            return angle if -36000<=angle<=36000 else math.remainder(angle,360)
        safe=[prepared[0]]
        for a,b in zip(prepared,prepared[1:]):
            native_turn=math.remainder(encoded_angle(b[4])-encoded_angle(a[4]),360)
            if abs(native_turn-(b[4]-a[4]))>1e-8:
                safe.append(interpolate(a,b,(a[0]+b[0])/2))
            safe.append(b)
        if len(safe)>MAX_POSES:
            return points,dict(input_poses=len(points),output_poses=len(points),used_original_at_pose_limit=True,
                maximum_position_error_material_units=0.,maximum_pressure_error=0.,
                maximum_angle_error_degrees=0.,maximum_lean_error=0.)
        prepared_times=[p[0] for p in safe]
        for pose in originals:
            found=sample(safe,prepared_times,pose[0])
            maximum=[max(old,e) for old,e in zip(maximum,errors(pose,found))]
        output=[]
        for row in safe:
            v=list(row)
            v[4]=encoded_angle(v[4])
            output.append(v if extended else v[:5])
    receipt=dict(input_poses=len(points),output_poses=len(output),used_original_at_pose_limit=fallback,
                 maximum_position_error_material_units=maximum[0]/scale,maximum_pressure_error=maximum[1],
                 maximum_angle_error_degrees=maximum[2],maximum_lean_error=maximum[3])
    return output,receipt


def prepare_study(doc,hz):
    hz=number(hz,"pose clock Hz",1,1000)
    cfg=config_of(doc)
    acts=doc.get("actions",[])
    if not isinstance(acts,list):
        raise ValueError("study actions must be an array")
    output=[]
    checks=[]
    for i,action in enumerate(acts,1):
        if not isinstance(action,dict):
            raise ValueError("each action must be an object")
        if action.get("op")=="stroke":
            fields(action,("op","brush","points"),"stroke")
            if "brush" in action and (not isinstance(action["brush"],str) or action["brush"] not in cfg["brushes"]):
                raise ValueError("unknown brush")
            prepared,check=prepare_points(action["points"],cfg["canvas"],hz)
            action=dict(action,points=prepared)
            checks.append(dict(revision=i,**check))
        output.append(action)
    return dict(doc,actions=output),dict(hz=hz,strokes=checks)
