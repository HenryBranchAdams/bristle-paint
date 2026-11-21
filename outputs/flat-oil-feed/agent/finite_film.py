"""Read the ordered paint in a measurement as finite, diffuse optical layers."""
from array import array
import ast
import json
import math
from pathlib import Path
import struct
import sys
import zipfile

from engine import atomic_write, png


def vector(archive, name, code, descriptor):
    with archive.open(name + ".npy") as stream:
        if stream.read(8) != b"\x93NUMPY\x01\x00":
            raise ValueError(f"unexpected NPY version for {name}")
        length=stream.read(2)
        if len(length)!=2:
            raise ValueError(f"missing NPY header for {name}")
        try:
            header=ast.literal_eval(stream.read(struct.unpack("<H",length)[0]).decode("ascii").strip())
        except (UnicodeError,SyntaxError,ValueError) as error:
            raise ValueError(f"invalid NPY header for {name}") from error
        if not isinstance(header,dict):
            raise ValueError(f"invalid NPY descriptor for {name}")
        shape = header.get("shape")
        if (header.get("descr") != descriptor or header.get("fortran_order") is not False
                or not isinstance(shape,tuple) or len(shape)!=1 or type(shape[0]) is not int or shape[0]<0):
            raise ValueError(f"invalid layer vector {name}")
        result = array(code)
        result.frombytes(stream.read())
        if len(result) != shape[0]:
            raise ValueError(f"invalid layer count in {name}")
        if sys.byteorder != "little":
            result.byteswap()
        return result


def read_stack(path):
    with zipfile.ZipFile(path) as archive:
        meta = json.loads(archive.read("metadata.json"))
        if meta.get("layers",{}).get("format") != "bristle-layer-stack/1":
            raise ValueError("export the selected crop with measure --layers")
        w,h = meta["crop_xywh"][2:]
        offsets = vector(archive,"layer_offsets","Q","<u8")
        amount = vector(archive,"layer_amount","d","<f8")
        donor = vector(archive,"layer_donor","d","<f8")
    if (len(offsets)!=w*h+1 or offsets[0]!=0 or offsets[-1]!=len(amount) or len(donor)!=len(amount)
            or any(b<a for a,b in zip(offsets,offsets[1:]))):
        raise ValueError("inconsistent layer offsets")
    for depth, tag in zip(amount,donor):
        if not (math.isfinite(depth) and depth>0 and math.isfinite(tag) and 0<=tag<=depth*(1+2e-7)):
            raise ValueError("invalid material depth")
    return w,h,offsets,amount,donor


class Material:
    def __init__(self, description, tagged, untagged, ground="white"):
        if description.get("format")!="bristle-finite-paint/1":
            raise ValueError("unexpected finite paint calibration format")
        if ground not in description["backings"]:
            raise ValueError(f"unknown backing {ground}")
        self.ground = list(description["backings"][ground])
        self.weights = description["spectrum_to_linear_srgb"]
        paints = description["paints"]
        if tagged not in paints or untagged not in paints:
            raise ValueError("choose paint names from this calibration: "+", ".join(paints))
        kd,sd = (paints[tagged][key] for key in ("absorption","scattering"))
        k,s = (paints[untagged][key] for key in ("absorption","scattering"))
        n = len(self.ground)
        if (n==0 or len(self.weights)!=3 or any(len(row)!=n for row in [*self.weights,kd,sd,k,s])
                or any(not (0<=v<=1) for v in self.ground)
                or any(not math.isfinite(v) or v<0 for row in (kd,sd,k,s) for v in row)
                or any(not math.isfinite(v) for row in self.weights for v in row)):
            raise ValueError("invalid optical spectra or color weights")
        self.bands = list(zip(k,s,[a-b for a,b in zip(kd,k)],[a-b for a,b in zip(sd,s)]))

    def coat(self, backing, fraction, depth):
        out = []
        for g,(k,s,dk,ds) in zip(backing,self.bands):
            absorption = max(0.,k+dk*fraction)
            scatter = max(0.,s+ds*fraction)
            b = math.sqrt(absorption*(absorption+2*scatter))
            z = b*depth
            e = math.exp(-z)
            u = -.5*math.expm1(-2*z)/b if b else depth
            den = .5*(1+e*e)+(absorption+scatter)*u
            r,t = scatter*u/den,e/den
            out.append(r+(t*t*g/(1-r*g) if r*g<1 else 0.))
        return out

    def rgb(self, spectrum):
        result = bytearray()
        for row in self.weights:
            linear = sum(w*r for w,r in zip(row,spectrum))
            channel = 12.92*linear if linear<=.0031308 else 1.055*linear**(1/2.4)-.055
            result.append(round(255*min(1,max(0,channel))))
        return bytes(result)


def project(bundle, palette, output, pair, passes_per_depth, order="deposited", ground="white"):
    if not math.isfinite(passes_per_depth) or passes_per_depth<=0:
        raise ValueError("passes per unit of engine depth must be positive and finite")
    if order not in ("deposited","premixed","reversed"):
        raise ValueError("unknown layer order")
    if Path(output).resolve() in (Path(bundle).resolve(),Path(palette).resolve()):
        raise ValueError("use a separate destination for the optical proof")
    paint = Material(json.loads(Path(palette).read_text()),*pair,ground=ground)
    w,h,offsets,amount,donor = read_stack(bundle)
    pixels = bytearray(paint.rgb(paint.ground)*(w*h))
    for cell in range(w*h):
        start,end = offsets[cell:cell+2]
        if start==end:
            continue
        spectrum = paint.ground
        if order=="premixed":
            depth = sum(amount[start:end])
            fraction = min(1.,sum(donor[start:end])/depth)
            spectrum = paint.coat(spectrum,fraction,depth*passes_per_depth)
        else:
            layers = range(start,end) if order=="deposited" else range(end-1,start-1,-1)
            for i in layers:
                fraction=min(1.,donor[i]/amount[i])
                spectrum=paint.coat(spectrum,fraction,amount[i]*passes_per_depth)
        pixels[cell*3:cell*3+3] = paint.rgb(spectrum)
    atomic_write(output,png((w,h,pixels)))
    return dict(image=str(Path(output).resolve()),pair=list(pair),backing=ground,order=order,
                nominal_passes_per_unit_of_engine_depth=passes_per_depth)
