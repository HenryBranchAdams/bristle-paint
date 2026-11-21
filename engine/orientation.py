"""Edit in-plane ferrule rotation on an existing timed gesture."""
import math

from engine import fields, number
from pose_clock import read_path


def orient_stroke(stroke, config, fraction):
    """Retain a fraction of each commanded in-plane turn about the initial orientation."""
    if not isinstance(stroke,dict) or stroke.get("op")!="stroke":
        raise ValueError("provide a stroke to orient")
    fields(stroke,("op","brush","points"),"stroke")
    brushes = config["brushes"]
    name = stroke.get("brush","flat" if "flat" in brushes else next(iter(brushes)))
    if not isinstance(name,str) or name not in brushes:
        raise ValueError("unknown brush")
    fraction = number(fraction,"rotation fraction",0,1)
    original = stroke.get("points")
    _,path,_ = read_path(original,config["canvas"])
    initial = path[0][4]
    points = [list(row) for row in original]
    if fraction != 1:
        for point,pose in zip(points,path):
            angle = initial+fraction*(pose[4]-initial)
            point[4] = angle if abs(angle)<=36000 else math.remainder(angle,360)
    return dict(stroke,points=points),dict(brush=name,rotation_fraction=fraction,
        original_net_degrees=path[-1][4]-initial,revised_net_degrees=fraction*(path[-1][4]-initial))
