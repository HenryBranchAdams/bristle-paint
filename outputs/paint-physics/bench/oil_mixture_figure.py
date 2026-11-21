"""Display the two physically weighed red/blue mixtures and the same native crossing under each law."""
import json
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
import numpy as np
from PIL import Image

from oil_mixtures import OUT, RELEASE
sys.path.insert(0,str(RELEASE/"bench"))
from loaded_reference import Pair, archive, fitted


def main():
    data=json.loads((OUT/"evaluation.json").read_text())
    samples={r["recipe"]:r for r in data["samples"]}
    fig=plt.figure(figsize=(11.4,8.15),facecolor="#faf9f5")
    color="#202928"
    def label(x,y,txt,sz=11,**opts):
        fig.text(x,y,txt,fontsize=sz,color=opts.pop("color",color),**opts)
    label(.058,.943,"What red and blue oil make",25,weight="bold")
    label(.059,.900,"Winsor & Newton Winton  ·  Cadmium Red Deep Hue and Cobalt Blue Hue  ·  D65 daylight",11)
    columns=[(.282,"Measured oil","measured_spectrum_srgb"),(.518,"Engine mixture","native_srgb"),
             (.754,"Calibrated mixture","measured_tints_srgb")]
    for x,title,_ in columns:
        label(x,.835,title,13,weight="bold")
    for y,key,title,amount in [(.708,"74 CR 26 CB","26.0% blue","74.0% red by mass"),
                              (.552,"26.3 CR 73.7 CB","73.7% blue","26.3% red by mass")]:
        row=samples[key]
        label(.059,y+.073,title,16,weight="bold")
        label(.059,y+.038,amount,10)
        for x,_,name in columns:
            ax=fig.add_axes([x,y,.18,.102])
            ax.imshow(np.array([[row[name]]],dtype="uint8"),aspect="auto")
            ax.axis("off")
            if name!="measured_spectrum_srgb":
                method="native" if name=="native_srgb" else "measured_tints"
                label(x,y-.025,f"ΔE₀₀  {row['delta_e00'][method]:.1f}",9,color="#495754")
    label(.059,.461,"Both mixing laws on the same crossing",16,weight="bold")
    label(.059,.427,"The painted area and donor amount match cell for cell. The outlined area is enlarged beside each stroke.",10.1)
    fit=fitted()
    with archive() as z:
        pair=Pair(z,14,fit["source_widths"])
    # Use the same box for both views, through the release onto bare ground.
    xy=pair.wake_xy[(pair.distance>=-.45)&(pair.distance<1.35)]
    lo=np.maximum(np.floor(xy.min(axis=(0,1))-2).astype(int),0)
    hi=np.minimum(np.ceil(xy.max(axis=(0,1))+2).astype(int),pair.size)
    views = {key:np.asarray(Image.open(OUT/f"14-{key}-opaque.png").convert("RGB"))
             for key in ("native","calibrated")}
    painted_y,painted_x = np.nonzero(np.any(views["native"]<255,axis=2))
    x0,x1 = max(0,painted_x.min()-6),min(pair.size[0],painted_x.max()+7)
    y0,y1 = max(0,painted_y.min()-6),min(pair.size[1],painted_y.max()+7)
    for x,key,title in [(.059,"native","Engine mixture"),(.523,"calibrated","Calibrated mixture")]:
        full=views[key]
        detail=full[lo[1]:hi[1],lo[0]:hi[0]]
        overview=fig.add_axes([x,.105,.15,.265])
        overview.imshow(full[y0:y1,x0:x1],interpolation="nearest")
        overview.add_patch(Rectangle((lo[0]-x0-.5,lo[1]-y0-.5),*(hi-lo),
                                     fill=False,edgecolor="#18847e",linewidth=1.1))
        overview.set_anchor("W")
        overview.axis("off")
        ax=fig.add_axes([x+.19,.105,.22,.265])
        ax.imshow(detail,interpolation="nearest")
        ax.set_anchor("W")
        ax.axis("off")
        label(x,.385,title,10.5,weight="bold")
    label(.059,.055,"Top · Weighed Winton oils from Dichter (2023).    Bottom · The same paints assigned to a RealBrush path. The original tubes are unknown.",8.6,
          color="#495754")
    fig.savefig(OUT/"Weighed-red-and-blue.png",dpi=175,facecolor=fig.get_facecolor())
    plt.close(fig)


if __name__=="__main__":
    main()
