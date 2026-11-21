"""Convert the measured physical scales of a Bingham film to the native ridge settings."""
import argparse
import json
import math
from pathlib import Path


def coefficients(mm_per_unit, um_per_depth, tension_n_m, plastic_viscosity_pa_s, yield_pa):
    quantities = (mm_per_unit, um_per_depth, tension_n_m, plastic_viscosity_pa_s, yield_pa)
    if not all(math.isfinite(v) for v in quantities) or min(quantities[:4]) <= 0 or yield_pa < 0:
        raise ValueError("the scales, surface tension and viscosity must be finite and positive, and yield stress finite and nonnegative")
    length = mm_per_unit * 1e-3
    height = um_per_depth * 1e-6
    # p = -sigma laplacian(z). A face can yield when h |grad p| exceeds tau.
    return dict(capillary_rate=tension_n_m * height**3 / (3 * plastic_viscosity_pa_s * length**4),
                yield_threshold=yield_pa * length**3 / (tension_n_m * height**2))


def verify():
    # These values exercise dimensional conversions. They describe no measured paint.
    settings = coefficients(.2, 40, .03, 2, 3)
    length, height, tension, eta = .0002, .000040, .03, 2
    k = 2 * math.pi / .002
    t_si = 3*eta / (tension * height**3 * k**4)
    t_engine = 1 / (settings["capillary_rate"] * (k*length)**4)
    wall_stress_unit = tension * height**2 / length**3
    assert math.isclose(t_si,t_engine) and math.isclose(settings["yield_threshold"]*wall_stress_unit,3)
    return dict(synthetic=True,settings=settings,ripple_time_seconds_si=t_si,ripple_time_seconds_engine=t_engine)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="op",required=True)
    p=sub.add_parser("convert")
    p.add_argument("--specimen",required=True)
    p.add_argument("--mm-per-unit",type=float,required=True)
    p.add_argument("--um-per-depth",type=float,required=True)
    p.add_argument("--surface-tension-n-m",type=float,required=True)
    p.add_argument("--plastic-viscosity-pa-s",type=float,required=True)
    p.add_argument("--yield-pa",type=float,required=True)
    p.add_argument("output",type=Path)
    sub.add_parser("verify")
    a=parser.parse_args()
    if a.op=="verify":
        print(json.dumps(verify(),indent=2))
    else:
        s=coefficients(a.mm_per_unit,a.um_per_depth,a.surface_tension_n_m,a.plastic_viscosity_pa_s,a.yield_pa)
        record=dict(specimen=a.specimen,mm_per_material_unit=a.mm_per_unit,
                    above_ground_um_per_depth=a.um_per_depth,surface_tension_n_m=a.surface_tension_n_m,
                    plastic_viscosity_pa_s=a.plastic_viscosity_pa_s,yield_pa=a.yield_pa,leveling=s)
        a.output.write_text(json.dumps(record,indent=2,allow_nan=False)+"\n")
