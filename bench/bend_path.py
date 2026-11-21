"""Register a replay by the position of the simulated tuft at its commanded poses."""
import copy

import numpy as np

from engine import HAIR_FIELDS


def tip_path(doc, engine_factory, configure=None):
    stroke=doc["actions"][-1]
    times=[p[0] for p in stroke["points"]]
    samples=[]
    with engine_factory(doc) as brush:
        for action in doc["actions"][:-1]:
            brush.apply(action)
        if configure is not None:
            configure(brush)
        def observe(ms):
            hairs=np.array(brush.hair_states("flat")).reshape(-1,len(HAIR_FIELDS))
            samples.append((ms,*hairs[:,2:4].mean(axis=0,dtype=np.float64)))
        brush.apply(stroke,observer=observe,interval_ms=.1)
    t,x,y=np.asarray(samples).T
    return np.column_stack([np.interp(times,t,axis) for axis in (x,y)])


def match_tip_path(original, bent, engine_factory, configure=None):
    # The original gesture already uses the scanned spine. Estimate this extra
    # correction at fixed iteration count using only the simulated tip geometry.
    reference=tip_path(original, engine_factory)
    adjusted=copy.deepcopy(bent)
    rms=[]
    for step in range(3):
        difference=reference-tip_path(adjusted, engine_factory, configure)
        rms.append(float(np.sqrt(np.mean(np.sum(difference**2,axis=1)))))
        if step<2:
            for pose,delta in zip(adjusted["actions"][-1]["points"],difference):
                pose[1]+=float(delta[0])
                pose[2]+=float(delta[1])
    return adjusted,rms
