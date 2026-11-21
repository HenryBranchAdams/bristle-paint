"""Check the RGB photometer against D65 luminance from measured Delft card and oil spectra."""
import sys
import numpy as np

from lift_photometry import ROOT, DEST, backings, save

sys.path.append(str(ROOT.parent / "flat-oil-layers/bench"))
from finite_cards import cie, records


def run():
    wavelengths, specimens, _ = records()
    observer = cie.daylight(wavelengths)
    rows=[]
    for (name, fraction), sample in sorted(specimens.items()):
        y, arms = {}, {}
        clipped = False
        for arm, backing in (("dark","black"), ("light","white")):
            arms[arm] = {}
            for stage, region in (("bare","card"), ("coated","paint")):
                xyz = observer @ sample[backing][region]
                signal = cie.srgb(xyz)
                clipped |= bool(((signal < 0) | (signal > 1)).any())
                arms[arm][stage] = np.rint(255*np.clip(signal,0,1)).astype("u1").tobytes()
                y[arm, stage] = float(xyz[1])
        rgb_ratio, rgb_remaining = backings.response(dict(arms=arms))
        ratio = y["dark","coated"] / y["light","coated"]
        residual = ((y["light","coated"]-y["dark","coated"]) / (y["light","bare"]-y["dark","bare"]))
        rows.append(dict(pigment=name, paint_fraction=fraction, any_clipped_rgb_channel=clipped,
            measured_spectral_ratio=ratio, rgb_ratio=rgb_ratio[0],
            measured_spectral_backing_difference=residual, rgb_backing_difference=rgb_remaining[0]))
    summary={}
    for k in ("ratio","backing_difference"):
        errors=np.array([abs(r["rgb_"+k]-r["measured_spectral_"+k]) for r in rows])
        worst=rows[int(np.argmax(errors))]
        summary[k]=dict(mean_absolute_difference=float(errors.mean()), maximum=float(errors.max()),
            worst=[worst["pigment"], worst["paint_fraction"]])
    assert len(rows)==29
    save(DEST/"delft-instrument.json",dict(source="https://github.com/rubenwiersma/painting_tools",
        records=rows, summary=summary, clipped_specimens=sum(r["any_clipped_rgb_channel"] for r in rows),
        description="The direct reference integrates the measured spectra against CIE Y and D65. The public tool reads 8-bit RGB derived from the same samples. The two paint regions and their adjacent bare cards were scanned after drying."))
    print(summary)


if __name__=="__main__":
    run()
