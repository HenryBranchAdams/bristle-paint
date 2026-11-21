"""Locate subcell errors in a tagged undercoat versus its fresh covering layer."""
import ctypes as ct

import numpy as np

from wet_tile import (NATIVE_ID, OUT, baseline, bind_handoff, donor, pack, readout, save,
                      trial_library, unpack)


def variants(field):
    result={"native":field}
    for bits in (0,1,2,4):
        encoded=pack(field,4,bits)
        result[str(bits)]=unpack(encoded,field.shape,4,bits)
        if bits==4:
            result["shifted"]=unpack(encoded,field.shape,4,bits,rotate=True)
    return result


def main():
    doc=baseline()
    doc.pop("leveling")
    blue,_=donor(doc,"return")
    red,_=donor(doc,"depleted")
    # A quarter-depth version of a measured simulated field supplies the thin
    # cover at fixed age and volume. Its pigment remains separately reachable.
    blue=variants(blue)
    red=variants(.25*red)
    rows=[]
    with trial_library() as lib:
        bind_handoff(lib)
        lib.trial_seed_fresh_cover.argtypes=[ct.c_void_p,ct.POINTER(ct.c_float),ct.c_size_t,ct.c_uint32]
        lib.trial_seed_fresh_cover.restype=ct.c_int
        for x in (147,183):
            for pressure in (.12,.65):
                base,maps=readout(lib,doc,blue["native"],x,cover=red["native"],pressure=pressure)
                assert min(base["prints"])>0
                for b,r in (("native","native"),("0","0"),("1","1"),("2","2"),("4","4"),
                            ("0","native"),("native","0"),("shifted","native"),("native","shifted")):
                    actual,prints=(base,maps) if b==r=="native" else readout(
                        lib,doc,blue[b],x,cover=red[r],pressure=pressure)
                    errors=[float(abs(v-ref).sum()/ref.sum()) for v,ref in zip(prints,maps)]
                    rows.append(dict(undercoat=b,cover=r,receiver_x=x,pressure=pressure,**actual,print_map_l1=errors))
    save(OUT/"two-layers.json",dict(kernel=NATIVE_ID,coarse_pitch_um=200,rows=rows))


if __name__=="__main__":
    main()
