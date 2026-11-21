"""Recover paint and bare-card spectra from co-registered, calibrated Delft scans."""
import argparse
import csv
import json
from pathlib import Path
import re
import zlib

import numpy as np
from PIL import Image
import tifffile

from delft_archive import DEST

ROOT = Path(__file__).resolve().parents[1]
PHYSICS = ROOT.parent / "paint-physics"
SOURCE = DEST / "paintout_measurements"


def rectangles(capture, side, backing):
    x = 188 if side == "left" else 342
    if side=="right" and capture in (860,870):
        # The paper edges near the middle are ambiguous here. Use the clear outer margin.
        x=482 if capture==860 else 450
    ys = (123, 153) if backing == "black" else (218, 247)
    if capture == 863 and side == "right":
        # The lower half of this patterned card contains adjacent solid black/white bands.
        ys = (216, 236) if backing == "black" else (281, 303)
    return [[x, y, 10, 10] for y in ys]


def extract(capture, recipes, archive_index):
    folder = SOURCE / str(capture)
    rel = f"paintout_measurements/{capture}/results/REFLECTANCE_{capture}"
    path = DEST / (rel + ".dat")
    header = (DEST / (rel + ".hdr")).read_text()
    for name, value in (("samples",512),("lines",512),("bands",204),("data type",4),
                        ("header offset",0),("interleave","bil"),("byte order",0)):
        assert re.search(rf"(?im)^{name}\s*=\s*{value}\s*$", header)
    waves = np.fromstring(re.search(r"wavelength\s*=\s*\{([^}}]+)", header, re.I).group(1), sep=",")
    expected_bytes, expected_crc = archive_index[rel + ".dat"]
    assert path.stat().st_size == expected_bytes
    with path.open("rb") as source:
        crc = 0
        for block in iter(lambda:source.read(4 << 20), b""):
            crc = zlib.crc32(block,crc)
    assert f"{crc:08x}" == expected_crc
    raw = np.memmap(path, dtype="<f4", mode="r", shape=(512,204,512))
    cube = np.rot90(raw.transpose(0,2,1), -1)
    labels = tifffile.imread(folder / f"sample_locations_{capture}.tif")
    preview = np.asarray(Image.open(folder / f"{capture}.png").convert("RGB"))
    rows = []
    pixels = {}
    for recipe in recipes:
        side = "left" if int(recipe["pixel_id_black"]) == 1 else "right"
        for backing in ("black","white"):
            label = int(recipe[f"pixel_id_{backing}"])
            selected = cube[labels == label]
            boxes = rectangles(capture, side, backing)
            cards = []
            for x,y,w,h in boxes:
                assert not np.any(labels[y:y+h,x:x+w])
                shade = preview[y:y+h,x:x+w].mean(2)
                assert shade.max()<35 if backing=="black" else shade.min()>175
                cards.append(cube[y:y+h,x:x+w].reshape(-1,len(waves)))
            bare = np.concatenate(cards)
            quantiles = np.percentile(selected,[16,84],axis=0)
            readings = dict(paint=selected.mean(axis=0),paint_scatter=(quantiles[1]-quantiles[0])/2,
                card=bare.mean(axis=0,dtype=float),card_first=cards[0].mean(axis=0,dtype=float),
                card_second=cards[1].mean(axis=0,dtype=float))
            pixels.update({f"mask{label}_paint":selected,f"mask{label}_card1":cards[0],f"mask{label}_card2":cards[1]})
            rows.append(dict(name=recipe["name"],fraction=float(recipe["ratio_pigment_to_white"]),
                backing=backing,capture=capture,side=side,label=label,paint_pixels=len(selected),boxes=boxes,
                bands={key:value.tolist() for key,value in readings.items()}))
    return waves,rows,pixels


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--captures",type=int,nargs="+",default=list(range(858,873)))
    args=parser.parse_args()
    with (SOURCE/"paintouts.csv").open(newline="") as source:
        recipes=list(csv.DictReader(source))
    index={}
    for line in (DEST/"members.txt").read_text().splitlines():
        name,_,size,crc=line.rsplit(" ",3)
        index[name]=(int(size),crc)
    with (PHYSICS/"sources/paintouts_reflectance.csv").open(newline="") as source:
        reader=csv.reader(source)
        published_bands=np.array(next(reader)[3:],dtype=float)
        published={(name,float(fraction),backing):np.array(values,dtype=float)
                   for name,fraction,backing,*values in reader}
    out=ROOT/"evidence/delft-cards"
    out.mkdir(parents=True,exist_ok=True)
    for capture in args.captures:
        relevant=[r for r in recipes if int(r["capture_id"])==capture]
        waves,rows,pixels=extract(capture,relevant,index)
        np.testing.assert_allclose(waves,published_bands,atol=.006)
        for row in rows:
            target=published[row["name"],row["fraction"],row["backing"]]
            error=float(np.max(abs(row["bands"]["paint"]-target)))
            assert error<3e-6,(capture,row["name"],error)
            row["max_abs_error_against_author_mean"]=error
        (out/f"{capture}.json").write_text(json.dumps(dict(wavelength_nm=waves.tolist(),
            recipes=relevant,rows=rows),allow_nan=False,separators=(",",":"))+"\n")
        np.savez_compressed(out/f"{capture}.npz",**pixels)
        with np.load(out/f"{capture}.npz",allow_pickle=False) as stored:
            assert set(stored)==set(pixels) and all(np.array_equal(stored[n],v) for n,v in pixels.items())
        print(capture,"paired paint regions",len(rows),flush=True)


if __name__=="__main__":
    main()
