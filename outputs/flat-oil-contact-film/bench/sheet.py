"""Display the scanned oil and two direct engine renders on the same image grid."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT.parent/"flat-oil-color-texture/evidence/loaded-crossings"
FONT=Path("/System/Library/Fonts/Avenir Next.ttc")


def font(size,bold=False):
    try:
        return ImageFont.truetype(str(FONT),size,index=2 if bold else 7)
    except OSError:
        return ImageFont.truetype("DejaVuSans.ttf",size)


def main():
    bg="#f5f3ef"
    ink="#26241f"
    muted="#5f5b53"
    image=Image.new("RGB",(928,756),bg)
    draw=ImageDraw.Draw(image)
    draw.text((34,16),"Carrying wet blue through a red stroke",fill=ink,font=font(32,True))
    draw.text((36,61),"RealBrush oil study 14   /   same gesture and starting colors in both replays",fill=muted,font=font(17))
    images=(("Scanned oil paint",BASE/"photographs/14-crossing.png"),
            ("Previous engine",BASE/"after/2x/14-crossing.png"),
            ("Revised engine",ROOT/"evidence/contact/2x/14-crossing.png"))
    for col,(label,path) in enumerate(images):
        im=Image.open(path).convert("RGB")
        assert im.size==(256,352)
        x=36+col*300
        draw.text((x,99),label,fill=ink,font=font(22,True))
        draw.rectangle((x-1,135,x+256,488),outline="#d2cec6")
        image.paste(im,(x,136))
        # Both detail rows share identical source coordinates across all panels.
        # The middle crop includes clean ground downstream of the original blue bar.
        for cy,bounds in ((528,(55,129,151,167)),(660,(12,241,108,268))):
            region=im.crop(bounds)
            h=round(region.height*256/region.width)
            detail=region.resize((256,h),Image.Resampling.NEAREST)
            draw.rectangle((x-1,cy-1,x+256,cy+h),outline="#d2cec6")
            image.paste(detail,(x,cy))
    draw.text((36,499),"Just past the blue stripe",fill=muted,font=font(17))
    draw.text((36,634),"As the brush lifts",fill=muted,font=font(17))
    image.save(ROOT/"Wet-blue-crossing.png",optimize=True)


if __name__=="__main__":
    main()
