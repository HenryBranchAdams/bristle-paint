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
        (11.5, "hog", ((.09,.26,191),(.34,.46,173),(.72,.82,121)), ((2,-4),(1,-.8),(-2,4.3)), (.28,.57,.22), 8,.29,-.39),
        (10.5, "mop", ((.06,.19,155),(.26,.36,219),(.54,.68,179),(.74,.79,141)), ((0,-4),(-1,-1),(-1,5)), (.29,.54,.17), -12,.29,.27),
        (13.6, "hog", ((.16,.27,143),(.32,.39,206),(.58,.67,155),(.7,.81,88)), ((1,-5),(0,-1),(-2,4)), (.28,.46,.21), -21,.18,.41),
        (10.6, "hog", ((.07,.15,226),(.18,.32,194),(.38,.46,194),(.65,.87,106)), ((1,-3),(0,-1),(-2,4)), (.31,.44,.13), -23,.27,-.11),
        (14, "hog", ((.16,.31,161),(.37,.47,147),(.7,.79,101)), ((1,-5),(0,-2),(-2,5)), (.21,.41,.17), 11,.22,.31),
        (13, "mop", ((.21,.32,179),(.34,.43,123),(.64,.75,135)), ((1,-5),(-.3,-1),(-2,4)), (.21,.49,.22), -19,.26,.34),
        (12, "hog", ((.08,.19,111),(.23,.44,175),(.53,.58,122),(.65,.79,79)), ((-5,-1),(-1,-2),(3,-2)), (.37,.56,.23), -8,.19,-.21),
        (14, "scumble", ((.1,.34,281),(.4,.51,301),(.67,.94,233)), ((1,-4),(.3,-1),(-1,4)), (.91,.94,.68), -19,.13,.32),
        (13, "badger", ((.13,.36,234),(.42,.51,198),(.71,.79,136)), ((2,-5),(0,-1),(-1,5)), (.47,.71,.21), -19,.24,.26),
    )[study]
    if name not in p.brushes:
        p.brush(name,w,head)
    p.wipe(name)
    for start, end, depth in spans:
        p.dip({"white":1}, brush=name, body=depth, yield_pa=580, span=(start,end))
    p.stroke(*[(x+a,y+b) for a,b in points], brush=name, pressure=pressure, turn=turn,
             shear=shear, lean=lean, ms=93, tack=.37)


def ice(e, x=362, y=352):
    """Thin violet sky comes first. The light can only sit on top of it."""
    e.mark("f8","1b1f2b 252432 1c1921",x-11,y-5,x-4,y-3,x+5,y,
           p=(.18,.58,.19),b=27,m=.19,t=17,s=.16,clean=True)


def choose(e, path=None, *, trials=(None, 8, 9, 11, 13, 14, 15, 16, 17, 18, 19, 20, 21),
           commit=True):
    """Judge a catchlight on the real eye and a second time after moving it.

    Seek a short, broken light that reads across the room and keeps the
    warmth of the iris. Penalize puddles with a single tall peak. Prefer a
    load which survives the journey on the steel rather than grey mud.
    The intent here is specific to this head, its light and the cuff.
    """
    from copy import copy
    import json
    from pathlib import Path
    import numpy as np
    from scipy.ndimage import gaussian_filter

    p=e.p
    s=p.scale
    box=tuple(v*s for v in (338,328,48,48))
    cuff=tuple(v*s for v in (492,817,48,48))
    Y,X=(np.mgrid[:48*s,:48*s]+.5)/s-24

    def field(q, crop):
        a=np.asarray(q.field(crop=crop)).reshape(48*s,48*s,5)
        return a[:,:,:3] @ [.2126,.7152,.0722]

    def at_distance(y):
        # Optical spread occurs at the observer. It never touches the panel.
        value=gaussian_filter(y,4*s)
        return np.where(value>.008856,116*np.cbrt(value)-16,903.3*value)

    def depth(q, crop):
        return np.asarray(q.surface("white",crop=crop)).reshape(48*s,48*s)

    start=field(p,box)
    head=at_distance(start)
    sleeve=at_distance(field(p,cuff))
    nl=p.pitch_um**2/1e6
    rows=[]
    for study in trials:
        q=copy(e)
        with p.fork() as q.p:
            a=q.p
            if study is not None:
                panes(q,study=study)
            z=depth(a,box)
            fresh=field(a,box)
            change=np.maximum(fresh-start,0)
            strength=float(change.sum())+1e-14
            x=float((change*X).sum()/strength)
            y=float((change*Y).sum()/strength)
            signal=float((at_distance(fresh)-head).max())
            # Skin and lashes should envelop the white. Preserve the lower
            # third and inner rim. Only the eye turned to us gets this note.
            rim=float(change[(Y>6)|(X< -8)].sum()/strength)
            position=float(np.hypot(x+.7,y+.6))
            span=float(np.quantile(z[z>.5],.975)) if np.any(z>.5) else 0.
            # Long narrow furrows. Compare the transverse curvature of the
            # contact with that along the direction of travel.
            g=gaussian_filter(z,.48*s)
            transverse=float(np.abs(np.diff(g,n=2,axis=1)).sum())
            along=float(np.abs(np.diff(g,n=2,axis=0)).sum())
            grooves=(transverse-along)/(transverse+along+1e-9)
            white=nl*float(z.sum(dtype=np.float64))
            a.skim((362,342),(362,363),brush="steel")
            left=nl*float(depth(a,box).sum(dtype=np.float64))
            a.lay((513,838),(517,844),brush="steel")
            landed=nl*float(depth(a,cuff).sum(dtype=np.float64))
            echo=float((at_distance(field(a,cuff))-sleeve).max())
            near=15*grooves-.045*abs(span-119)-3*position-55*rim
            far=-abs(signal-47)-.52*abs(echo-31)
            delivery=6*(landed-left)/max(.001,white)
            rows.append(dict(study=study,score=near+far+delivery,near=near,far=far,
                             glint=signal,echo=echo,dx=x,dy=y,grooves=grooves,
                             depth_um=span,white_nl=white,left_nl=left,landed_nl=landed))
    pick=max(rows,key=lambda r:r["score"])["study"]
    if path:
        Path(path).write_text(json.dumps(dict(choice=pick,readings=rows),indent=2)+"\n")
    if commit and pick is not None:
        panes(e,study=pick)
    return pick,rows


def swatches(out, version=4, first=0):
    from .easel import RAKE, BACK, LIGHT
    from pathlib import Path
    import numpy as np
    out=Path(out)
    out.mkdir(parents=True,exist_ok=True)
    e = Easel(scale=4,pitch=52,w=64,h=64,seed=73313,paper="16121a",tooth=.6,steps=3,grind=2,
              _format=f"bristle-impasto-v{version}")
    q=e.p
    with q:
        e.mark(28,"251915 341d15 140e14",15,55,29,31,51,10,b=94,p=(.43,.76,.41),s=.21)
        e.mark("f19","100c12 161019 17131a",17,24,29,28,48,33,b=82,p=(.41,.81,.33),s=.21)
        q.dry()
        ice(e,32,32)
        for j in range(first,22):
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
    swatches(sys.argv[1],*map(int,sys.argv[2:]))

