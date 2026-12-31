"""A window on the round of the cornea. An intentionally split load."""

from .easel import Easel


def panes(e, x=362, y=352, study=1):
    """Pull down the light, leaving a narrow patch of sky between two wet ridges."""
    p = e.p
    name = "north-light"
    w, head, spans, points, pressure, turn, shear, lean = (
        (8, "hog", ((.03,.46,275),(.57,.96,166)), ((0,-4),(-.6,-1),(-1,3)), (.47,.67,.24), -9,.16,.13),
        (11, "hog", ((.04,.46,303),(.61,.85,212)), ((1,-5),(0,-1),(-.3,4)), (.51,.74,.23), -14,.28,-.22),
        (11, "scumble", ((.05,.41,352),(.57,.93,296)), ((2,-4),(0,-1),(-.5,4)), (.51,.77,.36), 13,.21,.33),
        (9, "filbert", ((.09,.36,290),(.5,.9,238)), ((2,-6),(1,-2),(0,4)), (.57,.78,.42), -8,.12,-.24),
        (10, "round", ((.15,.39,255),(.45,.67,314),(.74,.98,185)), ((-2,-5),(-1,0),(1,4)), (.58,.7,.21), 17,.12,.1),
        (11, "mop", ((.05,.34,349),(.57,.93,216)), ((1,-5),(0,-.7),(-.3,4)), (.43,.71,.33), 9,.23,-.14),
        (10, "hog", ((.05,.21,257),(.35,.53,339),(.56,.76,260),(.86,1,135)), ((-4,2),(-.5,0),(4,-1)),
         (.41,.69,.23), -17,.16,.13),
        (12, "scumble", ((0,.43,329),(.57,.89,271)), ((1,-6),(0,-1),(-1,5)), (.61,.81,.19), 17,.42,-.11),
        (12, "hog", ((.13,.34,296),(.37,.48,313),(.64,.87,191)), ((1,-5),(0,-1),(-1,5)), (.36,.67,.29), -19,.26,.19),
        (8.5, "hog", ((.13,.35,197),(.4,.48,241),(.62,.88,133)), ((-1,-3.5),(-1,0),(-2,3.5)), (.33,.59,.22), -13,.22,.2),
        (8.5, "hog", ((.14,.36,198),(.38,.49,169),(.67,.86,146)), ((-5,1),(-1,-.5),(2,-1)), (.44,.65,.22), -9,.31,-.21),
        (9.5, "hog", ((.11,.36,195),(.53,.73,166),(.82,.91,95)), ((0,-5),(-.4,-1),(-1,3.4)), (.41,.67,.26), -22,.21,.18),
        (9.5, "filbert", ((.08,.38,193),(.64,.89,137)), ((1,-4),(.5,-.5),(-1,4)), (.37,.71,.17), 18,.14,-.27),
    )[study]
    if name not in p.brushes:
        p.brush(name,w,head)
    p.wipe(name)
    for start, end, depth in spans:
        p.dip({"white":1}, brush=name, body=depth, yield_pa=580, span=(start,end))
    p.stroke(*[(x+a,y+b) for a,b in points], brush=name, pressure=pressure, turn=turn,
             shear=shear, lean=lean, ms=93, tack=.37)


def swatches(out):
    from .easel import RAKE, BACK, LIGHT
    from pathlib import Path
    import numpy as np
    out=Path(out)
    out.mkdir(parents=True,exist_ok=True)
    e = Easel(scale=4,pitch=52,w=64,h=64,seed=73313,paper="16121a",tooth=.6,steps=3,grind=2)
    q=e.p
    with q:
        e.mark(28,"251915 341d15 140e14",15,55,29,31,51,10,b=94,p=(.43,.76,.41),s=.21)
        e.mark("f19","100c12 161019 17131a",17,24,29,28,48,33,b=82,p=(.41,.81,.33),s=.21)
        q.dry()
        for j in range(9):
            with q.fork() as p:
                e.p=p
                panes(e,32,32,j)
                area=p.pitch_um**2/1e6
                with p.plate() as plate:
                    for k, lamp in enumerate([RAKE,BACK,LIGHT]):
                        plate.render(out/f"{j}-{k}.png",crop=(64,64,128,128),size=(450,450),**lamp)
                d=np.asarray(p.surface("white")).reshape(p.height,p.width)
                v=d.sum(dtype=np.float64)*area
                p.skim((32,22),(32,43),brush="steel")
                rest=np.sum(p.surface("white"),dtype=np.float64)*area
                print(j, round(v,3),round(d.max(),2),round(rest,5),flush=True)
        e.p=q


if __name__ == "__main__":
    import sys
    swatches(sys.argv[1])

