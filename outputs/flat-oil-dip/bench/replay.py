"""Exercise the nonzero preparation on A–F and weighed two-landing fixtures at matched scale."""
import argparse
import json
from preparation import FEED, OUT, ROOT, TIP, donor_selection, engine
import gestures
import joined


def run(scale,group):
    feed = json.loads((FEED/"evidence/development.json").read_text())["selected"]
    fraction = donor_selection()
    if group=="joined":
        joined.run(scale,release=ROOT,source=TIP/f"evidence/joined/{scale}x",
                   brush_feed=feed,tip_fraction=1,coat_fraction=fraction,wet_exchange="coated_contact")
    else:
        gestures.run(scale,group,implementation=engine,destination=OUT/"coated-contact",brush_feed=feed,
                     tip_fraction=1,coat_fraction=fraction,wet_exchange="coated_contact")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("scale",type=int,choices=(1,2,4))
    p.add_argument("groups",nargs="+",choices=("strokes","rest","controls","joined"))
    a=p.parse_args()
    for group in a.groups:
        run(a.scale,group)
