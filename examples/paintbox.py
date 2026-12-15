"""See what a filbert picks up from the same stripe wet and dry."""
from bristle_paint import Panel, create


def crossing(p: Panel) -> None:
    p.stroke((22, 111), (94, 124), (160, 96), (214, 70),
             brush="tip", color={"blue": 1}, amount=.22, pressure=(.5, .79, .89, .8, .74))
    # Lift, move across the gap, then touch down with the same paint.
    p.stroke((269, 86), (330, 85), (397, 64), (457, 105),
             brush="tip", pressure=(.55, .8, .81, .59, .01))


if __name__ == "__main__":
    kit = {"flat": (81, "oil-flat-v4"), "tip": (38, "filbert-v1")}
    with create("work/paintbox.sqlite", 496, 184, paper="#b4a78f", palette="winton-v1", brushes=kit) as p:
        p.stroke((162, 32), (160, 67), (147, 148), color={"yellow": 1}, pressure=(.6, .82, .86, .75))
        p.stroke((147, 149), (148, 91), (159, 33), color={"yellow": 1}, pressure=(.74, .82, .86, .77))
        with p.fork() as study:
            study.dry()
            crossing(study)
            study.render("work/dry.png")
        crossing(p)
        p.render("work/wet.png")
        p.render("work/side.png", light_turn=115)
