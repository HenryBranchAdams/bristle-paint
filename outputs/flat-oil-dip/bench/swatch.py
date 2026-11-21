"""Historical comparison plate. Make a matched-size comparison of real oil, the two brush preparations and Bizarro."""
import sys
from PIL import Image, ImageDraw
from preparation import FEED, OUT, ROOT, experiment
sys.path.insert(1,str(experiment.PREVIOUS/"bench"))
from sheet import font


def run():
    base=experiment.COLOR/"evidence/loaded-crossings"
    columns=(("Scanned oil","Princeton RealBrush",base/"photographs"),
             ("Previous engine","Paint inside the blue brush",FEED/"evidence/discharge/2x"),
             ("Wet bristle contact","Same weight on the blue brush",OUT/"film/2x"),
             ("Bizarro","Digital brush reference",base/"bizarro"))
    bg,ink,muted,line="#f6f4ee","#282820","#606354","#cfcec2"
    page=Image.new("RGB",(1144,1080),bg)
    d=ImageDraw.Draw(page)
    def text(x,y,s,size=17,bold=False,color=ink):
        d.text((x,y),s,font=font(size,bold),fill=color)
    text(29,15,"A red brush crossing wet blue",41,True)
    text(31,76,"The third column moves some blue onto the outside of the brush and lets that wet film reach between thread crowns.",18,color=muted)
    def panel(im,x,y):
        d.rectangle((x-1,y-1,x+im.width,y+im.height),outline=line)
        page.paste(im,(x,y))
    for col,(title,sub,folder) in enumerate(columns):
        x=31+col*276
        text(x,119,title,23,True)
        text(x,153,sub,15,color=muted)
        with Image.open(folder/"14-crossing.png") as source:
            im=source.convert("RGB")
            assert im.size==(256,352)
            panel(im,x,185)
        for index,box,y in ((14,(137,88,225,127),584),(14,(65,130,153,169),747),(23,(53,121,141,160),910)):
            with Image.open(folder/f"{index}-crossing.png") as source:
                crop=source.convert("RGB").crop(box)
            panel(crop.resize((256,113),Image.Resampling.NEAREST),x,y)
    text(31,543,"Stroke 14  ·  The square canvas pattern breaks up in the blue stripe.",21,True)
    text(31,706,"Stroke 14  ·  More blue reaches the red tracks after the crossing.",21,True)
    text(31,869,"Stroke 23  ·  The same change carries too much blue into this passage.",21,True)
    text(31,1037,"Identical crops across each row. Both oil scans record the finished mark. The Bizarro column uses its own brush mechanics.",15,color=muted)
    page.save(ROOT/"Wet-blue-carry.png",optimize=True)


if __name__=="__main__":
    run()
