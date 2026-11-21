"""Observe previously printed sites that leave all local transfer footprints during a turn."""
import ctypes as ct

import numpy as np

from relief_displacement import kernel
from return_contact import OUT, TURN, baseline, geometry, save, simulate
from wet_tile import NATIVE_ID


# Read the realized footprints after the ground and wet height checks, before
# any one hair exchanges paint. A global sample index groups overlapping hairs.
PROBE=(
    ("    float rubbed = 0;", "    size_t trial_last_sample = 0;\n    double trial_gap = 0;\n    float rubbed = 0;"),
    ("    bool split_at_lift = false;", """    bool split_at_lift = false;
    std::vector<double> trial_times{0};
    std::vector<double> trial_gap_ms;"""),
    ("        current_pose_ms = start_ms + p.ms;", """        current_pose_ms = start_ms + p.ms;
        trial_times.push_back(current_pose_ms);"""),
    ("                expose(c, t, distance, width);\n                float exposed_tooth", """                expose(c, t, distance, width);
                size_t step=trial_times.size()-1, prev=c.trial_last_sample;
                if (prev!=step) {
                    // Lower bound from the first missed sample to the last.
                    c.trial_gap = c.pass.amount>0 && prev && prev+2 < step ? trial_times[step-1]-trial_times[prev+1] : 0;
                    c.trial_last_sample=step;
                }
                if (c.trial_gap>0 && c.pass.amount>0 && pickup_shape>0 && current_pose_ms>240) {
                    if (trial_gap_ms.empty()) trial_gap_ms.resize(canvas.size());
                    size_t site=size_t(&c-canvas.data());
                    trial_gap_ms[site]=std::max(trial_gap_ms[site],c.trial_gap);
                }
                float exposed_tooth""")
)
EXPORT="""
extern "C" void trial_footprint_gaps(Engine *e, double *out) {
    if (!e->trial_gap_ms.empty()) std::copy(e->trial_gap_ms.begin(),e->trial_gap_ms.end(),out);
}
"""


def main():
    assert TURN==240  # Native probe starts measuring on the return leg.
    rows=[]
    for refined in (False,True):
        travel=(("sweep / .72","sweep / .36"),("travel / .78f","travel / .39f")) if refined else ()
        with kernel(EXPORT, PROBE+travel) as lib:
            lib.trial_footprint_gaps.argtypes=[ct.c_void_p,ct.POINTER(ct.c_double)]
            lib.trial_footprint_gaps.restype=None
            def inspect(b):
                gaps=np.zeros((b.height,b.width),np.float64)
                lib.trial_footprint_gaps(b.handle,gaps.ctypes.data_as(ct.POINTER(ct.c_double)))
                return dict(maximum_ms=float(gaps.max()),counts={
                    str(ms):int((gaps>ms).sum()) for ms in (0,10,30,60,100)})
            for support in ("smooth","prepared"):
                doc=geometry(baseline(),support,True)
                doc.pop("leveling")
                doc["wet_rework"]["contact_boundary"]="lift_off"
                for mode in ("continuous","straight"):
                    row,_=simulate(doc,20,mode,inspect=inspect)
                    rows.append(dict(support=support,refined=refined,**row))
    save(OUT/"local-revisits.json",dict(kernel=NATIVE_ID,threshold_units="ms",rows=rows))


if __name__=="__main__":
    main()
