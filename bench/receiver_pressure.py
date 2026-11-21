"""Change the first clean print's pressure after the same pickup. Keep print two fixed."""
import json
import numpy as np
from PIL import Image, ImageDraw

from support_handoff import (OUT, ROOT, NATIVE_ID, Engine, surface, geometry, blue_source,
                             bind_handoff, pickup, trial_library, save)


def main():
    source = json.loads((ROOT/"studies/artist-oil.json").read_text())
    source.pop("leveling")
    source["open_seconds"] = 86400
    clean = geometry(source,"smooth",large=True)
    with Engine(source) as brush:
        ground = surface(brush,"ground_um")
    low, high = np.percentile(ground,[25,75])
    bins = [ground<=low, ground>=high]
    rows = []
    plate = Image.new("RGB",(1074, 306),"white")
    labels = ImageDraw.Draw(plate)
    with trial_library() as lib:
        bind_handoff(lib)
        for i,(label,amount) in enumerate((("Loaded",.95),("Light",.20))):
            film, _ = blue_source(source,amount)
            for j,factor in enumerate((.5,1.,1.5)):
                row,tile = pickup(lib,film,source,clean,60,bins,first_pressure=factor)
                if j == 0:
                    original = row["stores"]
                assert row["stores"] == original
                rows.append(dict(donor=label,first_peak=.62*factor,held=row["held"],prints=row["net_prints"],
                                 after_two=row["brush_after_prints"],max_balance_error=row["max_balance_error"]))
                x,y = 6+357*j, i*150+8
                labels.text((x,y),f"{label} donor   |   first peak pressure {.62*factor:.2f}",fill="black")
                plate.paste(tile,(x,y+22))
    save(OUT/"receiver-pressure.json",dict(kernel=NATIVE_ID,second_peak=.62,rows=rows))
    plate.save(OUT/"Receiver-pressure.png")


if __name__ == "__main__":
    main()
