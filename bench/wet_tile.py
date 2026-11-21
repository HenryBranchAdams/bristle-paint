"""Test subcell coverage and relative wet depths at fixed coarse paint volume."""
import ctypes as ct
import json

import numpy as np
from PIL import Image, ImageDraw

from brush_exchange import trial_library
from lift_gesture_replay import receiver_actions
from live_squeeze import EVENT
from subcell_coat import blocks
from support_handoff import Engine, NATIVE_ID, ROOT, bind_handoff, check_ledger, save, surface, with_firm_bed

OUT = ROOT / "outputs/paint-physics/evidence/wet-tiles"
# Every comparison uses fixed case definitions and the same quantizer. The
# return stroke bends back under its own wet paint before the brush lifts.
RETURN = [[0,34,82,.25,86],[55,64,84,.72,88],[210,141,91,.57,64],
          [320,203,105,.40,43],[390,179,115,.27,-22],[515,136,126,0,-54]]


def baseline():
    """Freeze the artist setup as shipped at 2171519."""
    return with_firm_bed(json.loads((ROOT/"studies/contact-clock-flat.json").read_text()))


def donor(doc, case):
    blue = dict(doc["actions"][0], amount=.86 if case=="loaded" else .20)
    path = doc["actions"][4] if case!="return" else dict(doc["actions"][4],points=RETURN)
    if case=="lift":
        path=json.loads((ROOT/"outputs/paint-physics/evidence/edge-lift/corner-follow.json").read_text())["actions"][1]
    with Engine(doc) as b:
        b.apply(blue)
        if case=="depleted":
            # Three pulls from the same charge outside the measured area.
            drain=dict(path,points=[[t,x+295,y+130,p,a] for t,x,y,p,a in path["points"]])
            for _ in range(3):
                b.apply(drain)
        before=surface(b,"amount")
        stock=b.stats()["brushes"]["flat"]["load"]
        b.apply(path)
        film=surface(b,"mobile")
        assert not before[:178,:290].any()
        film[178:]=0
        film[:,290:]=0
        return film, stock


def pack(depth, side, bits):
    """Little-endian tile volume and a fixed number of bits per fine site."""
    h,w = depth.shape
    assert h%side==w%side==0 and bits in (0,1,2,4)
    tile = blocks(depth,side).astype(float)
    volume = tile.sum(axis=1).astype("<f4")
    if not bits:
        return volume.tobytes(), b""
    max_code = (1<<bits)-1
    peak = tile.max(axis=1,keepdims=True)
    relative=np.divide(tile,peak,out=np.zeros_like(tile),where=peak>0)
    # Square-root companding spends more levels on the thin tracks. Code zero
    # always denotes a material gap. The volume sets the decoded depth scale.
    code=np.where(tile>0,np.maximum(1,np.rint(max_code*np.sqrt(relative))),0).astype(np.uint8)
    sites=(code[:,:,None] >> np.arange(bits,dtype=np.uint8)) & 1
    return volume.tobytes(),np.packbits(sites.ravel(),bitorder="little").tobytes()


def unpack(encoded, shape, side, bits, rotate=False):
    volume=np.frombuffer(encoded[0],dtype="<f4").astype(float)
    if bits:
        raw=np.unpackbits(np.frombuffer(encoded[1],np.uint8),bitorder="little")
        entries=raw[:len(volume)*side**2*bits].reshape(-1,side**2,bits)
        codes=entries @ (1<<np.arange(bits))
        if rotate:
            # Preserve every stored value and its multiplicity, but move each
            # one to a neighboring fine site inside the same coarse cell.
            codes=np.roll(codes.reshape(-1,side,side),1,axis=2).reshape(-1,side**2)
        weights=codes.astype(float)**2
    else:
        weights=np.ones((len(volume),side**2))
    total=weights.sum(axis=1)
    assert np.all(total[volume>0]>0)
    scale=np.divide(volume,total,out=np.zeros_like(volume),where=total>0)
    decoded=weights*scale[:,None]
    h,w=shape
    image=decoded.reshape(h//side,w//side,side,side).transpose(0,2,1,3).reshape(h,w).astype("<f4")
    np.testing.assert_allclose(blocks(image,side).sum(axis=1,dtype=float),volume,rtol=1e-7,atol=1e-12)
    return image


def receiver(x, pressure):
    return dict(op="stroke",brush="flat",points=[[0,x,56,.225*pressure,0],[45,x,74,.65*pressure,0],
                  [140,x+1,112,pressure,8],[220,x-2,137,.70*pressure,-11],[282,x-8,158,0,-24]])


def readout(lib,doc,film,x,set_blue=False,cover=None,pressure=.4,motion=None):
    with Engine(doc) as b:
        assert lib.trial_seed_wet_blue(b.handle,film.ctypes.data_as(ct.POINTER(ct.c_float)),film.size,0x22499b)
        b.tracer_in_use=True
        if set_blue:
            b.apply(dict(op="wait",seconds=13*doc["open_seconds"]))
            assert not surface(b,"mobile_tracer").any()
        if cover is not None:
            assert lib.trial_seed_fresh_cover(b.handle,cover.ctypes.data_as(ct.POINTER(ct.c_float)),
                                             cover.size,0xba4926)
            np.testing.assert_array_equal(surface(b,"tracer"),film)
            np.testing.assert_allclose(surface(b,"amount"),film+cover,rtol=2e-7)
        b.apply(dict(doc["actions"][3],amount=.2))
        b.apply(motion or receiver(x,pressure))
        held,err=check_ledger(b)
        gross=b.stats()["tracer"]["last_picked_up"]
        maps=[]
        prints=[]
        for act in receiver_actions(doc):
            bed=surface(b,"amount")
            previous=surface(b,"tracer")
            def clean(chunk):
                e=np.frombuffer(chunk,dtype=EVENT)
                assert not bed[e["y"],e["x"]].any()
            b.apply(act,transfer_sink=clean)
            current=surface(b,"tracer")
            gain=current.astype(float)-previous
            assert gain.min()>-1e-6
            gain=np.maximum(gain,0.)
            maps.append(gain)
            prints.append(float(gain.sum()/b.pixels_per_unit**2))
            remaining,error=check_ledger(b)
            err=max(err,error)
            assert abs(held-remaining-sum(prints))<3e-4
        return dict(blue_at_lift=held,gross_pickup=gross,prints=prints,max_balance_error=err),maps


def main():
    doc=baseline()
    doc.pop("leveling")
    rows=[]
    controls=[]
    samples={}
    with trial_library() as lib:
        bind_handoff(lib)
        for case in ("loaded","depleted","return","lift"):
            if case=="lift":
                doc["brushes"]["flat"]=50
            reference,stock=donor(doc,case)
            positions=(142,202) if case!="return" else (147,183)
            if case=="lift":
                positions=(122,130)
            def motion(position):
                if case!="lift":
                    return receiver(position,.4)
                return dict(op="stroke",brush="flat",points=[
                    [0,43,position,0,0],[45,60,position,.10,0],
                    [155,103,position,.10,0],[215,127,position,0,0]])
            variants=[("native",1,32,reference,reference.nbytes)]
            for side in (2,4):
                for bits in (0,1,2,4):
                    encoded=pack(reference,side,bits)
                    data_bytes=sum(map(len,encoded))
                    decoded=unpack(encoded,reference.shape,side,bits)
                    if bits:
                        np.testing.assert_array_equal(decoded>0,reference>0)
                    variants.append((f"{bits} bits",side,bits,decoded,data_bytes))
                    if bits==4:
                        moved=unpack(encoded,reference.shape,side,bits,rotate=True)
                        variants.append(("shifted 4 bits",side,bits,moved,data_bytes))
            for x in positions:
                expected,reference_maps=readout(lib,doc,reference,x,motion=motion(x))
                assert min(expected["prints"])>0
                for label,side,bits,field,size in variants:
                    if label=="native":
                        actual,maps=expected,reference_maps
                    else:
                        actual,maps=readout(lib,doc,field,x,motion=motion(x))
                    assert not np.any((reference>0)&(field<=0)) or label=="shifted 4 bits"
                    actual["print_map_l1"]=[float(np.abs(a-b).sum()/b.sum()) for a,b in zip(maps,reference_maps)]
                    actual["donor_depth_l1"]=float(np.abs(field.astype(float)-reference).sum()/reference.sum(dtype=float))
                    actual["added_sites"]=int(np.count_nonzero((field>0)&(reference==0)))
                    actual["lost_sites"]=int(np.count_nonzero((field==0)&(reference>0)))
                    rows.append(dict(case=case,initial_brush_volume=stock,receiver_coordinate=x,receiver=motion(x),method=label,pitch_um=side*50,
                                     payload_bytes=size,reference_wet_sites=int(np.count_nonzero(reference)),**actual))
                    if side in (1,4) and x==positions[1] and case=="depleted":
                        samples[label]=(field.copy(),maps[0])
            control,_=readout(lib,doc,reference,positions[1],set_blue=True,motion=motion(positions[1]))
            assert control["blue_at_lift"]==0 and control["prints"]==[0,0]
            controls.append(dict(case=case,**control))
    save(OUT/"transfer.json",dict(kernel=NATIVE_ID,source="artist-flat at 2171519 (contact-clock-flat plus firm_at_touchdown)",rows=rows,set_controls=controls))
    plate(samples)


def plate(samples):
    labels=[("native","50 µm reference"),("0 bits","Cell average"),("1 bits","Wet sites"),("2 bits","2 bits/site"),("4 bits","4 bits/site"),("shifted 4 bits","4 bits, shifted")]
    sheet=Image.new("RGB",(210*len(labels),292),"#f7f4ed")
    pen=ImageDraw.Draw(sheet)
    # Same exposure in each column, including errors. Show scalar donor
    # depth under a gamma curve to make the faint sites legible.
    for row,(title,crop) in enumerate((("Donor",(171,65,236,104)),("First clean print",(308,145,373,184)))):
        x0,y0,x1,y1=crop
        peak=np.quantile(samples["native"][row][y0:y1,x0:x1],.995)
        assert peak>0
        for i,(key,name) in enumerate(labels):
            x,y=i*210+5,row*146+4
            values=samples[key][row][y0:y1,x0:x1]
            ink=np.clip(values/peak,0,1)**.45
            pic=(np.array([246,242,230])-(np.array([205,172,89])*ink[:,:,None])).astype(np.uint8)
            pen.text((x,y),title+" / "+name,fill="black")
            sheet.paste(Image.fromarray(pic).resize((195,117),Image.Resampling.NEAREST),(x,y+18))
    sheet.save(OUT/"Donor-and-print.png")


if __name__=="__main__":
    main()
