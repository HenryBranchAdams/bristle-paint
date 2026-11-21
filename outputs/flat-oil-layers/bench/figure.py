"""Plot the registered oil crossing and a matched enlargement from each optical reading."""
from importlib.util import find_spec
from pathlib import Path
import sys

import numpy as np
from PIL import Image,ImageDraw,ImageFont

ROOT=Path(__file__).resolve().parents[1]
WORK=ROOT.parents[1]/"work/paint-physics/layer-studies"
sys.path.insert(0,str(ROOT.parent/"flat-oil-color-texture/bench"))
from loaded_reference import Pair, archive, fitted


def font(size,bold=False):
    root=Path(find_spec("matplotlib").origin).parent/"mpl-data/fonts/ttf"
    return ImageFont.truetype(str(root/("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf")),size)


def main():
    with archive() as z:
        pair=Pair(z,14,fitted()["source_widths"])
    cy,cx=np.median(np.argwhere(pair.front&pair.back),axis=0)
    width=pair.paths[1][2]
    close=tuple(round(v) for v in (cx-1.5*width,cy-width*.85,cx+1.45*width,cy+1.30*width))
    y,x=np.where(pair.front|pair.back)
    overview=(max(0,int(x.min())-12),max(0,int(y.min())-10),
              min(pair.size[0],int(x.max())+13),min(pair.size[1],int(y.max())+11))
    columns=[("photo","Scanned oil mark"),("artist","Saved color reference"),
             ("premixed","Delft oils · premixed"),("deposited","Delft oils · layered")]
    bg="#f5f3ed";ink="#202521";muted="#4f5750"
    sheet=Image.new("RGB",(1304,880),bg)
    draw=ImageDraw.Draw(sheet)
    draw.text((42,25),"Following blue through a wet crossing",font=font(40,True),fill=ink)
    draw.text((44,87),"The two Delft views use the same paint depth and the same amount of blue in every pixel.",
              font=font(22),fill=muted)
    draw.line((44,136,1260,136),fill="#b7bcb3",width=2)
    for i,(name,title) in enumerate(columns):
        left=44+306*i
        draw.text((left,155),title,font=font(21,True),fill=ink)
        with Image.open(WORK/(name+".png")) as src:
            im=src.convert("RGB").resize(pair.size,Image.Resampling.BOX)
        whole=im.crop(overview)
        scale=min(287/whole.width,341/whole.height)
        shown=whole.resize((round(whole.width*scale),round(whole.height*scale)),Image.Resampling.BICUBIC)
        xo=left+(287-shown.width)//2; yo=198+(341-shown.height)//2
        sheet.paste(shown,(xo,yo))
        rect=(round(xo+(close[0]-overview[0])*scale),round(yo+(close[1]-overview[1])*scale),
              round(xo+(close[2]-overview[0])*scale),round(yo+(close[3]-overview[1])*scale))
        draw.rectangle(rect,outline="#535e57",width=2)
        zoom=im.crop(close)
        zoom=zoom.resize((287,round(287*zoom.height/zoom.width)),Image.Resampling.NEAREST)
        sheet.paste(zoom,(left,574))
    draw.text((44,545),"Crossing detail",font=font(17,True),fill=muted)
    y=806
    draw.text((44,y),"Layer order changes color inside the crossing. The blue trail below it stays weaker than in the scan.",
              font=font(21),fill=ink)
    draw.text((44,y+37),"RealBrush oil overlap 14  ·  Delft lapis and red lake on a measured white card  ·  one assumed reference pass per engine depth unit",
              font=font(15),fill=muted)
    sheet.save(ROOT/"Crossing-and-layer-order.png",optimize=True)


if __name__=="__main__":
    main()
