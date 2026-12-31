"""Paint mutually exclusive continuations. Look both near and far before committing."""

from __future__ import annotations

import copy
from dataclasses import dataclass, asdict
import json
from pathlib import Path
from typing import Callable

import numpy as np
from scipy.ndimage import gaussian_filter

from .easel import Easel, LIGHT, archive


def luminance(panel, box, step):
    """Meter the actual stack in daylight, including all translucent passages.

    Measure area in linear light before applying the eye's response. The small
    quincunx has drawing coordinates so that the same judgement can be made
    on another simulation grid. No picture of a desired result exists.
    """
    x,y,w,h = box
    r,c = np.mgrid[y:y+h:step,x:x+w:step]
    v = np.zeros(r.size, np.float64)
    for u,t in ((.23,.66),(.39,.14),(.76,.29),(.65,.81),(.5,.5)):
        observations = panel.probe(*zip((c+step*u).ravel(),(r+step*t).ravel()))
        linear = np.asarray(observations)[:,:3]
        v += linear @ [.2126,.7152,.0722]
    v = np.maximum(0,v.reshape(r.shape)/5)
    return np.where(v>.008856,116*np.cbrt(v)-16,903.3*v)


@dataclass
class Reading:
    option: str
    near: float
    distant: float
    score: float
    measures: dict


def decide(e: Easel, label: str, choices: dict[str, Callable], meter: Callable,
           out=None, detail=None, repeat=True):
    """Every choice starts from the same material, including the tools.

    No edits go to the parent until the whole field of alternatives has
    been seen. A short list beats retaining a full set of live panels.
    """
    table = []
    folder = Path(out)/label if out else None
    if folder:
        folder.mkdir(parents=True,exist_ok=True)
        archive(e.p,folder/"source.json.gz")
    for name, gesture in choices.items():
        child = copy.copy(e)
        with e.p.fork() as child.p:
            gesture(child)
            row = meter(child.p, name)
            table.append(row)
            if folder:
                archive(child.p,folder/(name+".json.gz"))
                with child.p.plate() as plate:
                    plate.render(folder/(name+"-room.png"), size=(400,500), **LIGHT)
                    if detail:
                        crop=tuple(round(q*child.p.scale) for q in detail)
                        plate.render(folder/(name+"-near.png"),crop=crop,
                                     size=(540,round(540*detail[3]/detail[2])), **LIGHT)
    winner = max(table, key=lambda item: item.score)
    if folder:
        data = dict(choice=winner.option, candidates=[asdict(v) for v in table])
        (folder/"judgement.json").write_text(json.dumps(data,indent=2)+"\n")
    choices[winner.option](e)
    if repeat:
        # Same wet revision plus the chosen gesture should read the same.
        check = meter(e.p,winner.option)
        np.testing.assert_allclose([check.near, check.distant, check.score],
                                   [winner.near, winner.distant, winner.score], atol=1e-5, rtol=0)
    return winner,table


def cuff_meter(panel, name):
    # At arm's length seek an articulated, luminous diagonal. Up close I
    # like the cloth with a long bright hem and many short changes of plane.
    v = luminance(panel,(402,786,198,148),2)
    r,c = np.gradient(v,2)
    along = np.abs(.8*c-.6*r)
    across = np.abs(.6*c+.8*r)
    edge = float(np.quantile(across,.93))
    threads = float(np.quantile(along,.91))
    span = float(np.quantile(v,.95)-np.quantile(v,.1))
    near = .55*span + 1.8*edge + 1.1*threads
    # Step back. Evaluate high contrast islands against the *whole* field.
    # One main light on the brow. The little one on the linen should echo
    # that light but remain closer to the value of her hand than her brow.
    a = luminance(panel,(0,0,800,1000),10)
    broad = gaussian_filter(a,1.1)
    contrast = np.abs(broad-gaussian_filter(a,5.7))
    y,x = np.mgrid[5:1000:10,5:800:10]
    face = ((x-330)/131)**2 + ((y-381)/213)**2 < 1
    hand = ((x-403)/77)**2 + ((y-737)/66)**2 < 1
    cuff = ((x-497)/112)**2 + ((y-861)/70)**2 < 1
    highest = float(np.quantile(broad[face],.94))
    knuckles = float(np.quantile(broad[hand],.9))
    hem = float(np.quantile(broad[cuff],.94))
    rival = float(np.quantile(contrast[cuff],.98))
    focus = float(np.quantile(contrast[face],.98))
    # A little brighter than the knuckles, half the contrast of the face.
    distant = -1.45*abs(hem-(.7*knuckles + .3*highest)) - 1.65*abs(rival-.55*focus)
    distant -= .25*max(0,float(np.max(contrast[~face]))-focus)
    return Reading(name,near,distant,.34*near + distant,
                   dict(hem_edge=edge,cross_thread=threads,span=span,brow=highest,
                        hand=knuckles,cuff=hem,cuff_contrast=rival,face_contrast=focus))


def judge_cuff(e,out=None):
    def wait(q):
        q.p.settle(seconds=2.8,steps=8)

    def polish(q):
        q.mark("f12","beaa8b e5dbbc ccb793",446,875,474,851,502,835,
               p=(.36,.78,.21),b=88,t=22,s=.29,clean=True)
        q.mark("r5","a39776 d2bf9c",459,882,486,857,524,844,
               p=(.27,.69,.14),b=79,t=-16,s=.37,clean=True)

    def skim(q):
        blade=q.tool("k38")
        q.p.wipe(blade)
        q.p.skim((441,879),(505,828),brush=blade,pressure=.89,clearance_um=9,lean=.1)

    def soften(q):
        q.mark("b56",None,523,827,486,866,446,898,p=(.56,.89,.51),
               s=3.4,t=-32,clean=True)

    def sink(q):
        q.mark("f47","463c32 5e5342 564a3d",427,907,451,875,491,846,551,817,
               p=(.21,.79,.71,.23),b=36,d=.74,m=.3,t=-13,s=.57,clean=True)
        q.mark("b34",None,431,895,472,859,523,830,p=(.24,.81,.49),
               s=1.78,t=24,clean=True)

    return decide(e,"cuff",dict(leave=lambda q:None,wait=wait,polish=polish,skim=skim,
                                  soften=soften,glaze=sink),cuff_meter,out,(398,762,240,180))


def seam_meter(panel, name):
    # Compare hem to its neighbours. A single very hard step *along*
    # the hem, especially across several adjacent threads, reads as a cut.
    # Test two independent scales, keeping the same distant score.
    reading=cuff_meter(panel,name)
    coord=np.arange(-73,78,2,dtype=float)
    side=np.arange(-14,15,2,dtype=float)
    x=473+.78*coord[None,:]+.625*side[:,None]
    y=853-.625*coord[None,:]+.78*side[:,None]
    rgb=np.asarray(panel.probe(*zip(x.ravel(),y.ravel())))[:,:3]
    l=116*np.cbrt(rgb @ [.2126,.7152,.0722])-16
    hem=l.reshape(x.shape)
    section=gaussian_filter(hem.mean(axis=0),1.5)
    breakage=float(np.max(np.abs(np.diff(section,n=1))))
    balance=float(np.median(section[23:50])-np.mean(section[[13,58]]))
    near=reading.near - 2.3*breakage - .81*abs(balance)
    return Reading(name,near,reading.distant,.73*near+.5*reading.distant,
                   dict(reading.measures,breakage=breakage,interruption=balance))


def judge_seam(e, first, out=None):
    if first.option!="skim":
        return None
    def wipe(q):
        q.mark("b47",None,525,822,486,852,455,877,421,900,p=(.21,.88,.79,.47),
               s=3.4,t=-2,clean=True)

    def relay(q):
        q.p.lay((442,877),(503,822),brush="k38",pressure=.22,lean=-.5)

    def feather(q):
        q.p.lay((453,882),(502,826),brush="k38",pressure=.12,lean=.57)
        q.mark("f35",None,523,830,479,851,448,885,423,902,p=(.34,.79,.76,.28),
               f=0,s=1.93,t=-23,clean=True)
        wipe(q)

    def turn(q):
        q.mark("f36","564835 796958 645442",416,914,461,857,491,837,534,829,
               p=(.34,.77,.68,.34),t=17,s=.63,b=49,m=.18,clean=True)
        q.p.lay((440,885),(463,871),brush="k38",pressure=.14,lean=-.67)
        wipe(q)

    return decide(e,"seam",dict(leave=lambda q:None,drag=wipe,return_heel=relay,
                                  turn=turn,feather=feather),seam_meter,out,(398,762,240,180))


def inspect_hem(panel, name):
    """After the next passages, reject ruler-straight jumps across the weave."""
    reading=seam_meter(panel,name)
    # At each thread resolve which way the abrupt changes point. A nick
    # scores only where *many* threads all jump together. Local bright
    # stitches can survive. No preference for either particular cut end.
    along=np.arange(-66,66,.85)
    across=np.arange(-17,18,1.5)
    x=473+.782*along[None,:]+.623*across[:,None]
    y=853-.623*along[None,:]+.782*across[:,None]
    obs=np.asarray(panel.probe(*zip(x.ravel(),y.ravel())))
    light=116*np.cbrt(obs[:,:3] @ [.2126,.7152,.0722])-16
    def coherent_jump(signal):
        a=signal.reshape(x.shape)
        step=gaussian_filter(a,(0,1.15))-gaussian_filter(a,(0,4.1))
        return float(np.max(np.abs(step.mean(axis=0))))
    light_jump=coherent_jump(light)
    step_um=coherent_jump(obs[:,3])
    near=reading.near - 3.1*light_jump - .16*step_um
    return Reading(name,near,reading.distant,.83*near+.65*reading.distant,
                   dict(reading.measures,ruler=light_jump,ruler_um=step_um))


def judge_return(e, out=None):
    def fray(q):
        q.mark("s32","85725d 928469 635343",424,898,461,855,494,837,542,821,
               p=(.33,.73,.68,.41),s=.44,t=-23,b=47,d=.64,clean=True)
        q.mark("s21","4a3b32 5b4d42",449,912,478,874,525,839,p=(.17,.83,.34),
               s=.58,t=26,b=46,d=.78,clean=True)
        q.mark("b36",None,413,894,456,855,499,837,553,821,
               p=(.41,.78,.79,.33),s=2.81,t=-14,clean=True)

    def scuff(q):
        q.mark("f56",None,534,825,503,845,474,850,420,892,p=(.37,.84,.83,.44),
               s=2.82,f=0,t=-33,clean=True)
        q.mark("b47",None,405,913,435,878,497,833,550,828,
               p=(.29,.84,.75,.47),t=12,s=2.39,clean=True)

    def turn(q):
        scuff(q)
        q.mark("f23","8f7d68 998569 6c6457",421,889,447,861,478,845,525,822,
               p=(.24,.7,.71,.28),s=.43,t=17,b=54,d=.72,m=.25,clean=True)
        q.mark("f21","403832 423b33",440,911,470,874,506,856,549,848,
               p=(.31,.77,.71,.17),t=27,s=.46,b=45,d=.77,m=.19,clean=True)

    return decide(e,"hems",dict(leave=lambda q:None,fray=fray,scuff=scuff,turn=turn),
                  inspect_hem,out,(398,762,240,180))

