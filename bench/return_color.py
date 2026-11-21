"""Predict blue carried into a red-loaded half of the flat and its two impressions."""
import numpy as np
from PIL import Image, ImageDraw

from local_return import EXPORT, HOOKS, OUT, baseline, bind, check_ledger, geometry, kernel, path
from measurement import brush_inventory
from wet_tile import Engine,NATIVE_ID,save
from support_handoff import surface


def impression(x):
    return dict(op="stroke",brush="flat",points=[
        [0,x,207,.2,90],[40,x+8,207,.62,90],[210,x+79,207,.58,90],[250,x+91,207,0,90]])


def cross_half(lib,doc,offset,mirror,local,gap=60,speed=1,guard_scale=1):
    side=-1 if mirror else 1
    red_i=0 if mirror else 1
    target=[side*v for v in (3,14)]
    lo,hi=sorted(target)
    def inventory(b):
        group=brush_inventory(b,"flat",bins=2)["across"][red_i]
        return group["total"]["native_donor_volume"]
    with Engine(doc) as b:
        lib.trial_guard_scale(b.handle,guard_scale)
        lib.trial_arrivals(b.handle,False)
        lib.trial_return(b.handle,local,True,gap)
        halves=([.5,1],[0,.5]) if mirror else ([0,.5],[.5,1])
        for action,span,tag in zip((doc["actions"][0],doc["actions"][3]),halves,(1,0)):
            b.apply(dict(action,amount=.72,range=span,tracer=tag))
        loaded=inventory(b)
        # Signed relative to the two loaded halves. Negative heads toward blue.
        _,_,gesture=path(20,False,offset=offset*side)
        for point in gesture["points"]:
            point[0]/=speed
        at_turn=[]
        b.apply(gesture,observer=lambda ms:at_turn.append(inventory(b)) if ms==240/speed else None,interval_ms=.1)
        after=inventory(b)
        assert len(at_turn)==1
        _,error=check_ledger(b)
        bands=[]
        for x in (304,455):
            rect=[x+12,207+lo,60,hi-lo+1]
            assert not surface(b,"amount",[x-40,152,165,110]).any()
            b.apply(impression(x))
            m=surface(b,"amount",rect).sum(dtype=float)
            d=surface(b,"tracer",rect).sum(dtype=float)
            rgb=np.frombuffer(b.pixels(rect)[2],np.uint8).reshape(-1,3).mean(axis=0)
            bands.append(dict(donor=d,total=m,fraction=d/m,mean_rgb8=rgb.tolist()))
            _,err=check_ledger(b)
            error=max(error,err)
        rgb=b.pixels()[2]
        row=dict(offset_toward_red_px=offset,mirror=mirror,local=local,initial_blue_on_red=loaded,
                 at_turn=at_turn[0],after_return=after,impressions=bands,max_ledger_error=error)
        return row,Image.frombytes("RGB",(b.width,b.height),rgb)


def main():
    rows=[]
    out=Image.new("RGB",(3*164,381),"#f9f6f1")
    draw=ImageDraw.Draw(out)
    for fine in (False,True):
        steps=(("sweep / .72","sweep / .36"),("travel / .78f","travel / .39f")) if fine else ()
        with kernel(EXPORT,HOOKS+steps) as lib:
            bind(lib)
            for support in ("smooth","prepared"):
                doc=geometry(baseline(),support,True)
                doc["wet_rework"]["contact_boundary"]="lift_off"
                # Exercise the complete artist starter, including ridge leveling.
                for j,offset in enumerate((-18,0,18)):
                    for mirror in (False,True):
                        for local in (False,True):
                            row,image=cross_half(lib,doc,offset,mirror,local)
                            rows.append(dict(support=support,refined=fine,**row))
                            if support=="prepared" and not fine and not mirror:
                                x,y=164*j,135*int(local)
                                label="Trial" if local else "Starter"
                                direction={-18:"toward blue",0:"centered",18:"toward red"}[offset]
                                draw.text((x+3,y+2),f"{label} / {direction}",fill="black")
                                out.paste(image.crop((287,175,444,239)),(x+3,y+17))
                                band=image.crop((316,210,376,222)).resize((120,24),Image.Resampling.NEAREST)
                                out.paste(band,(x+3,y+84))
                                fraction=row["impressions"][0]["fraction"]
                                draw.text((x+3,y+111),f"Blue in band  {100*fraction:.2f}%",fill="black")
                                if local:
                                    draw.text((x+3,277),"Return on canvas",fill="black")
                                    out.paste(image.crop((87,59,199,139)),(x+3,294))
    save(OUT/"split-load.json",dict(kernel=NATIVE_ID,rows=rows,
        print_band="60 x 12 native pixels, 3 through 14 pixels toward the originally red half"))
    out.save(OUT/"Split-load.png")


if __name__=="__main__":
    main()
