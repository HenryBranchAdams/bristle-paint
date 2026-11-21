"""Make a common-camera comparison from existing physical and native stroke captures."""
import json
import sys

from PIL import Image, ImageDraw

from experiment import COLOR, OUT, PREVIOUS, ROOT
sys.path.insert(1,str(PREVIOUS/"bench"))
from sheet import font


def main():
    mode = "discharge"
    photos = COLOR/"evidence/loaded-crossings/photographs"
    columns = [("Scanned oil",photos,"scan"), ("Previous brush",PREVIOUS/"evidence/contact/2x","before"),
               ("Metered brush",OUT/mode/"2x","after")]
    report = json.loads((OUT/f"{mode}-crossings-2x.json").read_text())["equal_mark_means"]
    page = Image.new("RGB",(1024,1050),"#f4f2ec")
    draw = ImageDraw.Draw(page)
    ink, muted, line = "#252923","#50584f","#c5c9bf"
    xs = [32,361,690]
    width = 302
    def label(x,y,value,size=18,bold=False,color=ink):
        draw.text((x,y),value,font=font(size,bold),fill=color)
    def panel(im,x,y):
        draw.rectangle((x-1,y-1,x+im.width,y+im.height),outline=line)
        page.paste(im,(x,y))
    label(31,14,"How far a flat brush carries wet blue",39,True)
    label(32,72,"Red crosses wet blue and lifts onto bare ground. Both replays use the same gesture and colors.",19,color=muted)
    for x,(name,folder,key) in zip(xs,columns):
        label(x,115,name,24,True)
        with Image.open(folder/"14-crossing.png") as src:
            normal = src.convert("RGB")
        assert normal.size == (256,352)
        panel(normal,x+(width-256)//2,166)
        for mark,bounds,y in [(14,(55,129,151,167),570),(27,(128,421,200,446),750)]:
            with Image.open(folder/f"{mark}-crossing.png") as source:
                detail = source.crop(bounds).convert("RGB")
            detail = detail.resize((width,round(width*detail.height/detail.width)),Image.Resampling.NEAREST)
            panel(detail,x,y)
    label(32,527,"Immediately after crossing the blue stripe",21,True)
    label(804,532,"RealBrush 14",16,color=muted)
    label(32,707,"The lift on a longer stroke",21,True)
    label(804,712,"RealBrush 27",16,color=muted)
    draw.line((32,876,992,876),fill=line)
    label(32,886,"Across 13 oil strokes",22,True)
    label(32,930,"Pale samples at the end",17,color=muted)
    label(32,968,"Blue one to two widths past the stripe",17,color=muted)
    for x,(name,folder,key) in zip((500,676,856),columns):
        label(x,897,name,16,True)
        label(x,925,f"{report['path'][-1]['pale'][key]:.1%}",24,True)
        label(x,964,f"{report['far']['blue'][key]:.3f}",24,True)
    label(32,1014,"Equal weight per stroke. Blue is a camera signal relative to the paint colors. Scale and crops match.",16,color=muted)
    page.save(ROOT/"Brush-feed.png",optimize=True)


if __name__ == "__main__":
    main()
