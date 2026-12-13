"""Prepare replayable timed poses on a common clock while bounding the change to the gesture."""
from bisect import bisect_left,bisect_right
import math
import sys

from .engine import BRUSH_STROKE_FIELDS, STROKE_FIELDS, config_of,fields,number,redundant_pose

MAX_POSES=8192


def read_path(points,canvas):
    if not isinstance(points,list) or not 1<=len(points)<=MAX_POSES:
        raise ValueError("a stroke needs one to 8192 timed poses")
    path=[]
    originals=[]
    extended=False
    previous=-1.
    previous_input_angle=0.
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
            fields(action,STROKE_FIELDS,"stroke")
            if "brush" in action and (not isinstance(action["brush"],str) or action["brush"] not in cfg["brushes"]):
                raise ValueError("unknown brush")
            prepared,check=prepare_points(action["points"],cfg["canvas"],hz)
            action=dict(action,points=prepared)
            checks.append(dict(revision=i,**check))
        output.append(action)
    return dict(doc,actions=output),dict(hz=hz,strokes=checks)


def set_pressure(stroke, config, peak):
    """Set peak pressure, preserving relative pressure throughout all contact runs."""
    if not isinstance(stroke, dict) or stroke.get("op") != "stroke":
        raise ValueError("provide a stroke to adjust")
    fields(stroke, BRUSH_STROKE_FIELDS, "stroke")
    if "brush" in stroke and (not isinstance(stroke["brush"], str) or stroke["brush"] not in config["brushes"]):
        raise ValueError("unknown brush")
    peak = number(peak, "peak pressure", 0, 1)
    original = stroke.get("points")
    read_path(original, config["canvas"])
    old_peak = max(point[3] for point in original)
    if not old_peak and peak:
        raise ValueError("an airborne path has no pressure profile to scale")
    points = [list(point) for point in original]
    if old_peak != peak:
        for point in points:
            point[3] = point[3] / old_peak * peak
    return dict(stroke, points=points), dict(previous_peak=old_peak, peak=peak)


def move_stroke(stroke, config, by_widths):
    """Translate the commanded path in canvas axes, using this brush's width as the unit."""
    if not isinstance(stroke, dict) or stroke.get("op") != "stroke":
        raise ValueError("provide a stroke to move")
    fields(stroke, BRUSH_STROKE_FIELDS, "stroke")
    brushes = config["brushes"]
    name = stroke.get("brush", "flat" if "flat" in brushes else next(iter(brushes)))
    if not isinstance(name, str) or name not in brushes:
        raise ValueError("unknown brush")
    if not isinstance(by_widths, (list, tuple)) or len(by_widths) != 2:
        raise ValueError("by_widths needs a signed horizontal and vertical displacement")
    canvas = config["canvas"]
    width = brushes[name]
    offsets = []
    for value, extent in zip(by_widths, (canvas["width"], canvas["height"])):
        limit = (extent+8192)/width
        offsets.append(number(value, "offset in brush widths", -limit, limit)*width)
    original = stroke.get("points")
    read_path(original, canvas)
    points = [list(row) for row in original]
    for row in points:
        if offsets[0]:
            row[1] = number(row[1]+offsets[0], "moved x", -4096, canvas["width"]+4096)
        if offsets[1]:
            row[2] = number(row[2]+offsets[1], "moved y", -4096, canvas["height"]+4096)
    return dict(stroke, points=points), dict(brush=name, by_widths=list(by_widths), offset_px=offsets)


def last_contact_distances(path):
    last=next((i for i in range(len(path)-1,-1,-1) if path[i][3]>0),None)
    if last is None: raise ValueError("the stroke needs a contact run")
    start=last
    while start and path[start-1][3]>0: start-=1
    stop=min(last+1,len(path)-1)
    start=max(0,start-1)
    remaining=[0.]*(stop+1)
    for i in range(stop-1,start-1,-1):
        remaining[i]=remaining[i+1]+math.dist(path[i][1:3],path[i+1][1:3])
    if remaining[start]==0: raise ValueError("a distance-based lift needs travel during the final contact run")
    return start,stop,remaining


def taper_stroke(stroke, config, widths, from_pressure=1.):
    """Limit pressure on the last contact run by path distance to lift-off."""
    if not isinstance(stroke,dict) or stroke.get("op")!="stroke":
        raise ValueError("provide a stroke to taper")
    fields(stroke,BRUSH_STROKE_FIELDS,"stroke")
    widths=number(widths,"lift distance in brush widths",1e-8,1e6)
    from_pressure=number(from_pressure,"pressure at start of lift",1e-8,1.)
    brushes=config["brushes"]
    name=stroke.get("brush","flat" if "flat" in brushes else next(iter(brushes)))
    if not isinstance(name,str) or name not in brushes: raise ValueError("unknown brush")
    original=stroke.get("points")
    _,path,extended=read_path(original,config["canvas"])
    start,stop,remaining=last_contact_distances(path)
    span=brushes[name]*widths
    cap=lambda i:from_pressure*remaining[i]/span
    output=list(original[:start])
    first=list(original[start]);first[3]=min(first[3],cap(start))
    output.append(first)
    for i in range(start+1,stop+1):
        a,b=path[i-1],path[i]
        cap_a,cap_b=cap(i-1),cap(i)
        d_a,d_b=a[3]-cap_a,b[3]-cap_b
        # The original command and the linear pressure ceiling can cross
        # between poses. Keep that intersection on the timed polyline.
        if (d_a < -1e-12 and d_b > 1e-12) or (d_a > 1e-12 and d_b < -1e-12):
            fraction=d_a/(d_a-d_b)
            ms=a[0]+fraction*(b[0]-a[0])
            if a[0]<ms<b[0]:
                knot=list(interpolate(a,b,ms))
                knot[4]=math.remainder(knot[4],360.)
                output.append(knot if extended else knot[:5])
        row=list(original[i])
        if d_b>0: row[3]=cap_b
        output.append(row)
    output.extend(original[stop+1:])
    if len(output)>MAX_POSES: raise ValueError("the tapered path exceeds the stroke pose limit")
    return dict(stroke,points=output),dict(brush=name,requested_widths=widths,
        available_widths=remaining[start]/brushes[name],from_pressure=from_pressure,lift_off_ms=path[stop][0],
        input_poses=len(original),output_poses=len(output))


def shape_lift(stroke, config, last_ms, exponent=1., hold_fraction=0., *, speed=1.):
    """Shape the final release, optionally changing how long that selected interval takes."""
    shaped, receipt = _shape_lift_pressure(stroke, config, last_ms, exponent, hold_fraction)
    rate = number(speed, "speed", 0, sys.float_info.max)
    if rate == 1.:
        return shaped, receipt
    original_stop = receipt["lift_off_ms"]
    timed, clock = retime_stroke(shaped, config, receipt["start_ms"], original_stop, rate)
    if "release_start_ms" in receipt:
        start = receipt["start_ms"]
        receipt["release_start_ms"] = start + (receipt["release_start_ms"] - start) / rate
    return timed, dict(receipt, original_lift_off_ms=original_stop, lift_off_ms=clock["new_end_ms"],
                       speed=rate, duration_ms=clock["duration_ms"])


def _shape_lift_pressure(stroke, config, last_ms, exponent, hold_fraction):
    if not isinstance(stroke,dict) or stroke.get("op")!="stroke":
        raise ValueError("provide a stroke with a final pressure release")
    fields(stroke,BRUSH_STROKE_FIELDS,"stroke")
    if "brush" in stroke and (not isinstance(stroke["brush"],str) or stroke["brush"] not in config["brushes"]):
        raise ValueError("unknown brush")
    last_ms=number(last_ms,"release duration in ms",0,3600000)
    exponent=number(exponent,"release exponent",0,1e6)
    hold_fraction=number(hold_fraction,"fraction of the release to hold",0,1)
    if hold_fraction==1:
        raise ValueError("leave part of the interval for pressure to fall to zero")
    if last_ms==0 or exponent==0:
        raise ValueError("release duration and exponent must be positive")
    original=stroke.get("points")
    _,path,extended=read_path(original,config["canvas"])
    last=next((i for i in reversed(range(len(path))) if path[i][3]>0),None)
    if last is None or last+1==len(path):
        raise ValueError("shape-lift needs positive pressure followed by a zero-pressure pose")
    begin=last
    while begin>0 and path[begin-1][3]>=path[begin][3]:
        begin-=1
    stop=path[last+1][0]
    start=max(path[begin][0],stop-last_ms)
    if not start<stop:
        raise ValueError("release duration is below the time resolution of the stroke")
    times=[row[0] for row in path]
    peak=sample(path,times,start)[3]
    if peak<=0: raise ValueError("no resolvable pressure in the release interval")
    receipt=dict(start_ms=start,lift_off_ms=stop,start_pressure=peak,exponent=exponent)
    if exponent==1 and hold_fraction==0:
        return stroke,receipt

    # Four linear chords in pressure space. Add their crossings to the
    # authored polyline so redundant input keyframes describe the same edit.
    knots={start}
    if exponent!=1:
        for i in range(max(1,bisect_right(times,start)),last+2):
            a,b=path[i-1],path[i]
            for q in (.25,.5,.75):
                level=peak*q
                if b[3]<level<a[3]:
                    t=a[0]+(b[0]-a[0])*(a[3]-level)/(a[3]-b[3])
                    if start<t<stop: knots.add(t)
    if hold_fraction:
        # Each original pressure breakpoint moves to a later time. Keep the
        # original timed knots too, so position, rotation and lean follow their
        # authored clocks even through corners and moving rolls.
        release=start+(stop-start)*hold_fraction
        if not start<release<stop:
            raise ValueError("the held release is below the time resolution of the stroke")
        source_times=sorted(knots | {t for t in times if start<t<stop})
        mapped=[release+(t-start)*(1-hold_fraction) for t in source_times]
        if mapped[-1]>=stop or any(b<=a for a,b in zip(mapped,mapped[1:])):
            raise ValueError("the held release cannot resolve its pressure breakpoints")
        knots={start,*mapped}
        receipt.update(hold_fraction=hold_fraction, release_start_ms=release)
    levels=[(q/4)**exponent for q in range(5)]
    edited=[]
    for t in sorted(set(times)|knots):
        i=bisect_left(times,t)
        if i<len(times) and times[i]==t:
            row=list(original[i])
        else:
            row=list(sample(path,times,t))
            row[4]=math.remainder(row[4],360.)
            if not extended: row.pop()
        if start<t<stop:
            if hold_fraction:
                source_t=start if t<=release else min(stop,start+(t-release)/(1-hold_fraction))
                row[3]=sample(path,times,source_t)[3]
            if exponent!=1:
                u=min(4.,max(0.,4*row[3]/peak))
                j=min(3,int(u))
                row[3]=peak*(levels[j]+(u-j)*(levels[j+1]-levels[j]))
        edited.append(row)
    if len(edited)>MAX_POSES: raise ValueError("the shaped lift exceeds the stroke pose limit")
    return dict(stroke,points=edited),receipt


def retime_stroke(stroke, config, start_ms, end_ms, speed):
    """Change the speed over an interval of the original stroke clock."""
    if not isinstance(stroke, dict) or stroke.get("op") != "stroke":
        raise ValueError("provide a stroke to retime")
    fields(stroke, BRUSH_STROKE_FIELDS, "stroke")
    if "brush" in stroke and (not isinstance(stroke["brush"], str) or stroke["brush"] not in config["brushes"]):
        raise ValueError("unknown brush")
    original = stroke.get("points")
    _, path, extended = read_path(original, config["canvas"])
    duration = path[-1][0]
    start = number(start_ms, "start_ms", 0, duration)
    stop = number(end_ms, "end_ms", 0, duration)
    rate = number(speed, "speed", 0, sys.float_info.max)
    if start >= stop or rate <= 0:
        raise ValueError("retime needs a positive speed and a nonempty interval")
    if rate == 1:
        return stroke, dict(start_ms=start, end_ms=stop, speed=rate, new_end_ms=stop, duration_ms=duration)
    new_stop = start + (stop - start) / rate
    new_duration = new_stop + (duration - stop)
    if new_duration > 3600000:
        raise ValueError("retimed stroke exceeds the one-hour duration limit")
    times = [row[0] for row in path]
    output = []
    for t in sorted(set(times) | {start, stop}):
        i = bisect_left(times, t)
        if i < len(times) and times[i] == t:
            row = list(original[i])
        else:
            row = list(sample(path, times, t))
            row[4] = math.remainder(row[4], 360.)
            if not extended:
                row.pop()
        if start < t < stop:
            row[0] = start + (t - start) / rate
        elif t >= stop:
            row[0] = new_stop + (t - stop)
        if output and row[0] <= output[-1][0]:
            raise ValueError("retimed poses coincide at this clock precision")
        output.append(row)
    if len(output) > MAX_POSES:
        raise ValueError("retimed stroke exceeds the pose limit")
    return dict(stroke, points=output), dict(start_ms=start, end_ms=stop, speed=rate,
                                            new_end_ms=new_stop, duration_ms=new_duration)
