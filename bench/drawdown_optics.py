"""Read known-thickness, two-backing specimens through the actual native coating path."""
import ctypes
import json

import numpy as np
from loaded_body import OUT
from relief_displacement import kernel
from rework_trials import Engine,ROOT,save
from backings import linear,neutral


def main():
    source=ROOT/"outputs/flat-oil-contact-film/evidence/optical-lift/measured-hiding.json"
    archived=json.loads(source.read_text())
    rows=[]
    # Place a uniform film directly into the native wet slot. Its geometry is
    # prescribed by the measured thickness; no brush delivery is estimated.
    fixture="""
extern "C" void trial_slab(Engine *e,int base,int gray,float depth) {
    Cell &c=e->canvas[0];
    float bg=float(base)/255.f;
    c.base={bg,bg,bg};
    float g=float(gray)/255.f;
    c.pass={};
    c.pass.add(depth,pigment({g,g,g}));
}
extern "C" float trial_read_slab(Engine *e) { return e->surface_color(e->canvas[0],0).r; }
"""
    with kernel(fixture) as lib:
        lib.trial_slab.argtypes=[ctypes.c_void_p,ctypes.c_int,ctypes.c_int,ctypes.c_float]
        lib.trial_slab.restype=None
        lib.trial_read_slab.argtypes=[ctypes.c_void_p]
        lib.trial_read_slab.restype=ctypes.c_float
        for r in archived["records"]:
            opaque,rate=r["results"]["native_neutral"]["parameters"]
            settings=dict(original=1.,double=2.,formulation=rate*40/3.9)
            for name,gain in settings.items():
                doc=dict(format="bristle-paint/2",canvas=dict(width=32,height=32,paper="#ffffff"),brushes={"flat":8},
                         seed=11,open_seconds=60,optical_depth_scale=gain)
                estimates=[]
                with Engine(doc) as b:
                    for um in r["held_depth_um"]:
                        value=[]
                        for backing in (.053,.75):
                            lib.trial_slab(b.handle,neutral(backing),neutral(opaque),um/40)
                            # Directly sample the uniform coat without introducing an artificial edge light.
                            code=round(255*lib.trial_read_slab(b.handle))
                            value.append(linear(code))
                        estimates.append(value[0]/value[1])
                observed=np.asarray(r["held_observed"])
                rows.append(dict(formulation=r["formulation"],setting=name,scale=gain,opaque_neutral_srgb=neutral(opaque),
                    held_depth_um=r["held_depth_um"],observed_ratio=r["held_observed"],predicted_ratio=estimates,
                    rmse=float(np.mean((observed-estimates)**2)**.5)))
    save(OUT/"drawdowns.json",dict(source=archived["source"],training="Previously fitted neutral end reflectance and rate; no refit here",
         readout="Neutral equivalent of luminance only; 40 micrometres per native depth unit",
         rows=rows))


if __name__=="__main__":
    main()
