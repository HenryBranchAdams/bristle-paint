"""Exchange complete brush states after crossing and after landing, with clocks and canvas histories intact."""
import argparse
from replays import EVIDENCE, ROOT, apply_mode
import interchange


def run(mode):
    old_prepare = interchange.prepare
    def prepare(scale, bed, footprint):
        return apply_mode(old_prepare(scale,bed,footprint),mode)
    interchange.ROOT = ROOT  # Compile the diagnostic against this kernel.
    interchange.prepare = prepare
    interchange.run("cell_integral",[1,4],EVIDENCE/"swap"/mode)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode",choices=["source_tip","source_area"])
    run(p.parse_args().mode)
