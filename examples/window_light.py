"""Amber and petrol. Six gestures printed twice on the same cotton panel."""
from bristle_paint import Panel, create


def paint(p: Panel) -> None:
    ivory = dict(white=32, yellow=1)
    deep = dict(blue=8, umber=3, red=1)
    ochre = dict(yellow=5, red=3, umber=.25)
    turquoise = dict(blue=2, white=2, yellow=.55)
    p.stroke((16, 135), (93, 111), (177, 118), (265, 167), (360, 164), brush="flat",
             color=deep, medium=.22, pressure=(.04, .78, .86, .72, .07), lean=(-.28, .24))
    p.stroke((66, 194), (127, 119), (203, 70), (255, 37), brush="light",
             color=ivory, pressure=(.23, .84, .85, .61, .05), lean=(.5, -.18))
    p.stroke((38, 48), (97, 65), (171, 95), (248, 63), (318, 40), (365, 63), brush="ribbon",
             color=(ochre, turquoise), turn=(-19, 12, 4, -32), pressure=(.04, .8, .9, .71, .1))
    # Plane a strip off the wet paint. The blade starts empty.
    p.stroke((296, 49), (249, 97), (200, 158), (193, 190), brush="blade",
             pressure=(.18, .91, .93, .06), turn=(22, -12, 9), lean=(.96, .85, .22))
    p.stroke((230, 113), (281, 127), (338, 100), (354, 81), brush="light",
             color=ivory, amount=.12, pressure=(.05, .43, .23, .03))
    p.stroke((291, 35), (280, 54), (285, 70), (310, 84), brush="tip",
             color=dict(red=5, yellow=2), amount=1, pressure=(.15, .96, .83, .05), ms=250)


if __name__ == "__main__":
    kit = {"flat": (67, "oil-flat-v4"), "light": (53, "filbert-v1"), "ribbon": (47, "oil-flat-v4"),
           "blade": (35, "knife"), "tip": (14, "round-v3")}
    with create("work/amber.sqlite", 384, 224, paper="#b4aa99", brushes=kit, palette="winton-v1") as panel:
        paint(panel)
        panel.render("work/amber-studio.png")
        panel.render("work/amber-window.png", window_light=True)
