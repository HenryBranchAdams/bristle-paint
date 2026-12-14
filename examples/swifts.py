"""Swifts. Turn the sky brush on edge and finish the wings with a round."""

from functools import partial

from bristle_paint import Panel, create


def swifts(panel: Panel) -> None:
    flat = partial(panel.stroke, brush="flat")
    tip = partial(panel.stroke, brush="tip")
    cover = (.72, .84, .76, .52)
    lift = (.86, .79, .47, .13, .01)

    # Leave a little of the low sun in the weave.
    flat((-16, 11), (142, -1), (263, 23), (403, 6), color="#13345d", pressure=cover)
    flat((-19, 49), (115, 29), (268, 51), (404, 38), color="#365f91", pressure=cover)
    flat((-14, 91), (124, 68), (221, 83), (402, 65), color="#86a9b8", pressure=cover)
    flat((-15, 133), (174, 94), (272, 110), (401, 84), color="#ffdfad", pressure=cover)
    flat((410, 122), (291, 134), (164, 126), (-11, 177), color="#ffe591", pressure=cover)
    flat((412, 145), (195, 151), (72, 184), (-14, 212), color="#ffad62", pressure=cover)
    flat((425, 177), (279, 178), (129, 205), (0, 253), color="#ea8058", pressure=cover)
    flat((410, 208), (323, 201), (173, 231), (115, 270), color="#9d5154", pressure=cover)
    flat((-14, 56), (22, 50), (85, 47), (159, 55), color="#677a97", pressure=lift)
    flat((402, 47), (374, 46), (302, 82), (212, 136), color="#ffd79b", pressure=lift)
    flat((411, 96), (351, 89), (307, 114), (252, 133), color="#cc7f70", pressure=lift)
    flat((-12, 244), (51, 217), (154, 210), color="#ab595f", pressure=lift)
    flat((427, 240), (290, 195), (201, 209), (173, 218), color="#593852", pressure=lift)
    flat((389, 200), (307, 157), (236, 166), (129, 215), color="#75475e", pressure=lift)
    tip((183, 149), (217, 135), (242, 132), color="#ffe499")
    tip((246, 126), (305, 105), (340, 91))
    flat((-18, 103), (21, 99), (120, 74), color="#ffd297", pressure=lift)
    flat((400, 158), (303, 143), (224, 166), (129, 209), color="#ee7647", pressure=lift)
    flat((398, 245), (304, 220), (198, 266), color="#263448", pressure=cover)
    flat((-9, 19), (90, 4), (198, 22), (309, 23), color="#1a426b", pressure=lift)
    # Leave the sky slightly tacky so the wing edges pick up a little light.
    panel.wait(4 * 86400)

    # The far bird. Omit the color to carry one load across both wings.
    tip((266, 58), (279, 47), (298, 47), (307, 50), color="#232436", pressure=lift)
    tip((265, 60), (274, 78), (294, 90), pressure=lift)
    tip((250, 61), (264, 59), (289, 69), color="#261e2e")
    tip((264, 61), (275, 66), (284, 73))
    tip((259, 62), (263, 61), (273, 64), color="#64444b")

    # Turn the same flat on edge to lay in the near bird.
    flat((129, 92), (111, 70), (81, 59), (53, 60), color="#141e30", turn=61, lean=.24, pressure=lift)
    flat((133, 120), (130, 137), (110, 160), (86, 177), color="#1c1928", turn=-62, lean=-.15, pressure=lift)

    # Use the round to pull out the tips of the wings and fork the tail.
    tip((119, 74), (80, 56), (51, 56), (12, 67), color="#1b2132", pressure=lift)
    tip((127, 145), (103, 174), (78, 186), (46, 197), color="#251d2a", pressure=lift)
    tip((116, 147), (96, 172), (80, 182), (49, 196), pressure=lift)

    tip((112, 72), (131, 91), (139, 106), color="#171425", pressure=cover)
    tip((143, 103), (142, 127), (133, 149), pressure=lift)
    tip((165, 93), (149, 99), (115, 117), (96, 120), color="#151421", pressure=cover)
    tip((141, 106), (112, 119), (85, 138), pressure=lift)
    tip((149, 101), (127, 111), (104, 114), (81, 110), color="#171928", pressure=lift)
    tip((108, 118), (95, 128), (84, 137), color="#161729", pressure=lift)
    tip((108, 116), (95, 114), (79, 110), pressure=lift)
    tip((166, 96), (159, 99), (153, 100), color="#f0b170", pressure=(.02, .3, .025))
    tip((143, 116), (140, 132), (124, 155), color="#7d3d35")

    # Let the last bit of light in the clouds catch the wing.
    tip((299, 154), (230, 159), (167, 182), color="#ffdb91")
    tip((109, 74), (76, 56), (41, 61), (18, 69), color="#222638", pressure=lift)
    tip((107, 169), (81, 184), (43, 193), color="#271828", pressure=lift)
    tip((67, 62), (43, 64), (18, 69), color="#141927", pressure=lift)
    tip((113, 72), (90, 58), (50, 56), color="#484d63")
    tip((142, 124), (136, 144), (124, 159), color="#bd6544", pressure=(.03, .23, .01))
    tip((119, 115), (146, 105), (161, 94), color="#18151d")
    tip((140, 103), (151, 95), (157, 93), (167, 94), color="#1b1625")


if __name__ == "__main__":
    print("Starting Swifts on cotton…", flush=True)
    with create("work/swifts.sqlite", 384, 240, paper="#e4bc85",
                brushes={"flat": 46, "tip": (6, "round-v2")}) as painting:
        swifts(painting)
        painting.render("work/swifts.png")
    print("Saved work/swifts.png and work/swifts.sqlite")
