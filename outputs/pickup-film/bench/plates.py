"""Place scanned specimens, real footage and native engine marks on matched scales."""
import argparse
import json
from pathlib import Path
import zipfile

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

from smudges import ARCHIVE, FOLDER, HERE, grid, path_geometry, read_image, read_ribs

BG = '#f8f7f3'
INK = '#202321'
MUTED = '#555e58'
RULE = '#d6d7d0'
OUTSIDE = '#d6d7d4'


def font(size, bold=False):
    files = ['/System/Library/Fonts/Supplemental/Arial' + (' Bold' if bold else '') + '.ttf',
             'DejaVuSans-Bold.ttf' if bold else 'DejaVuSans.ttf']
    for file in files:
        try:
            return ImageFont.truetype(file, size)
        except OSError:
            pass
    return ImageFont.load_default(size=size)


def write(canvas, xy, label, size, bold=False, color=INK):
    ImageDraw.Draw(canvas).text(xy,label,font=font(size,bold),fill=color,anchor='lt')


def panel(canvas, tile, xy):
    canvas.paste(tile,xy)
    x,y = xy
    ImageDraw.Draw(canvas).rectangle((x,y,x+tile.width-1,y+tile.height-1),outline=RULE)


def registered_crop(image, center, tangent, normal, width, size, x_range, center_y=0):
    # This is a single rigid rotation, translation and uniform display scaling.
    # A curved swipe is still curved; gray pixels fall outside the available crop.
    step = (x_range[1] - x_range[0]) * width / size[0]
    origin = center + tangent * x_range[0] * width + normal * (center_y * width - .5 * step * size[1])
    matrix = (step*tangent[0],step*normal[0],origin[0],step*tangent[1],step*normal[1],origin[1])
    return image.convert('RGB').transform(size,Image.Transform.AFFINE,matrix,
                                         resample=Image.Resampling.BICUBIC,fillcolor=OUTSIDE)


def specimen_geometry(archive, mark, size):
    stem = FOLDER+'smudge'+str(mark)
    geom = path_geometry(read_ribs(archive,stem)[1],size)
    mask = np.asarray(read_image(archive,stem+'_backmask.png','L').resize(size,Image.Resampling.NEAREST)) < 128
    distance, xy, _, normals = grid(geom,mask)
    exit_index = np.argmin(abs(distance))
    n = normals[exit_index]
    return xy[exit_index,xy.shape[1]//2], np.array([n[1],-n[0]]), n, geom[2]


def data_dirs(work, i):
    folders = ('v4-held','new-held') if 2 <= i <= 9 else ('v4-dev','final-dev')
    return [work / folder / f'smudge{i}' for folder in folders]


def film_plate(archive, work, out):
    width = 1380
    colw, gap, margin = 432,16,26
    xcols = [margin + j*(colw+gap) for j in range(3)]
    block, tile_h = 249,189
    rows = [
        (10,'Original study','The scanned film stays dense after the brush clears the blue stripe.'),
        (4,'Held out','The new brush fills the pale gaps that v4 leaves down the center.'),
        (8,'Held out','The real swipe narrows and fades early. The new brush lays down too much blue.'),
        (11,'Original study','Very little paint clears this stripe in the scan. Both simulations carry too much.')]
    im = Image.new('RGB',(width,175+len(rows)*block+40),BG)
    write(im,(margin,23),'The first brush width after pickup',43,True)
    write(im,(margin,82),'Each stroke travels left to right. The tick below each crop marks where the brush clears the original stripe.',22,color=MUTED)
    for x,title in zip(xcols,('Scanned oil  /  RealBrush','Before  /  Bristle Paint 4','After  /  new pickup film')):
        write(im,(x,130),title,25,True)
    for j,(mark,cohort,note) in enumerate(rows):
        y = 169+j*block
        write(im,(margin,y),f'{mark:02d}    {cohort}',20,True)
        write(im,(260,y),note,20,color=MUTED)
        d0,d1 = data_dirs(work,mark)
        files = [d1/'scan.png',d0/'after.png',d1/'after.png']
        with Image.open(files[0]) as raw:
            geom = specimen_geometry(archive,mark,raw.size)
        xr = (-.52,2.08)
        for x,file in zip(xcols,files):
            with Image.open(file) as src:
                tile = registered_crop(src,*geom,(colw,tile_h),xr)
            top=y+32
            panel(im,tile,(x,top))
            tick = round(x + colw*(-xr[0])/(xr[1]-xr[0]))
            ImageDraw.Draw(im).line((tick,top+tile_h,tick,top+tile_h+6),fill=INK,width=2)
    write(im,(margin,im.height-28),'Every row uses the same estimated gesture in both engines. Color is shown as recorded or rendered.',17,color=MUTED)
    im.save(out/'Film-after-pickup.png')


def whole_marks(work, out):
    # All eight untouched examples, without rotating the gesture or trimming the source frame.
    im = Image.new('RGB',(1304,1628),BG)
    write(im,(24,24),'Eight oil smudges held back from tuning',39,True)
    write(im,(24,79),'Each group shows the full image in its original orientation.',20,color=MUTED)
    for i in range(2,10):
        gridcol, row = (i-2)%2, (i-2)//2
        x, y = 24+gridcol*643, 124+row*374
        write(im,(x,y),f'Mark {i:02d}',22,True)
        old,new = data_dirs(work,i)
        for j,(name,file) in enumerate([('Scanned oil',new/'scan.png'),('Bristle Paint 4',old/'after.png'),('New film',new/'after.png')]):
            xx = x+j*207
            write(im,(xx,y+36),name,18,color=MUTED)
            with Image.open(file) as raw:
                tile = ImageOps.contain(raw.convert('RGB'),(196,267),Image.Resampling.LANCZOS)
            im.paste(tile,(xx+(196-tile.width)//2,y+68+(267-tile.height)//2))
    im.save(out/'Eight-oil-smudges.jpg',quality=95,subsampling=0)


def resolution_plate(archive,work,out):
    root=work/'material-scale'
    scores=json.loads((out/'evidence/scores.json').read_text())['resolution']
    mark=10
    im=Image.new('RGB',(1336,736),BG)
    write(im,(26,22),'One gesture at three render resolutions',39,True)
    write(im,(26,80),'Same displayed brush width. Each image was painted at its own native resolution and area-averaged for comparison.',20,color=MUTED)
    size=(411,185)
    cols=[26,462,898]
    for x,n in zip(cols,(1,2,4)):
        write(im,(x,128),f'{n}× native resolution',23,True)
    for r,(name,mode) in enumerate([('Bristle Paint 4','v4'),('New pickup film','new')]):
        y=182+r*246
        write(im,(26,y),name,22,True)
        for x,n in zip(cols,(1,2,4)):
            d=root/f'{mode}-{n}'/f'smudge{mark}'
            with Image.open(d/'after.png') as src:
                geom=specimen_geometry(archive,mark,src.size)
                tile=registered_crop(src,*geom,size,(-.44,2.25))
            panel(im,tile,(x,y+33))
    text = f"Across all 12 marks, median film change from 1× to 4× was {scores['v4']['4']['median']:.3f} in v4 and {scores['new']['4']['median']:.3f} in the new engine."
    write(im,(26,681),text,21,color=MUTED)
    im.save(out/'Render-resolution.png')


def loaded_crossing(work,out,baseline):
    evidence=baseline/'evidence'
    src=json.loads((evidence/'sources.json').read_text())
    real=src['references']['filmed_oil']
    doc=json.loads((baseline/'studies/wet-crossing-canvas.json').read_text())
    native_line=np.array(doc['actions'][-1]['points'])[:,1:3]
    film_line=np.array(real['centerline_xy'])
    film_origin=np.array(real['after']['source_crop_xyxy'][:2])
    im=Image.new('RGB',(1400,596),BG)
    write(im,(26,21),'A loaded blue brush crosses wet yellow',39,True)
    write(im,(26,80),'MoMA’s filmed stroke and three reconstructions. Each panel uses the same displayed nominal brush width.',20,color=MUTED)
    columns=[('Filmed oil  /  MoMA',evidence/'oil-after.png',True),
             ('Before  /  Bristle Paint 4',evidence/'after-canvas.png',False),
             ('After  /  new film',work/'final-rim/rolling.png',False),
             ('Bizarro’s Brushes',evidence/'bizarro.png',False)]
    for j,(name,file,is_real) in enumerate(columns):
        x=26+342*j
        write(im,(x,126),name,22,True)
        line=film_line if is_real else native_line
        for row,(title,key,xrange,dy) in enumerate([('Leaving the yellow stripe','yellow_far_edge_x',(-.65,1.65),0),
                                                     ('End of the rolling lift','lift_x',(-1.32,.72),-.04)]):
            y=165+row*188
            if j==0:
                write(im,(26,y),title,19,True)
            data=real if is_real else src['gesture']
            xx=data[key]
            ctr=np.array([xx,np.interp(xx,line[:,0],line[:,1])]) - (film_origin if is_real else 0)
            with Image.open(file) as raw:
                tile=registered_crop(raw,ctr,np.array([1,0]),np.array([0,1]),
                                     data['nominal_width_px'],(324,144),xrange,dy)
            panel(im,tile,(x,y+29))
    write(im,(26,553),'The slow lift still prints a continuous dark rim in both native engines. The filmed rim breaks into separate patches.',20,color=MUTED)
    im.save(out/'Loaded-crossing.png')


def main(work,out,archive_path,baseline):
    out.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(archive_path) as archive:
        film_plate(archive,work,out)
        resolution_plate(archive,work,out)
    whole_marks(work,out)
    loaded_crossing(work,out,baseline)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('work',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--archive',type=Path,default=ARCHIVE)
    p.add_argument('--baseline',type=Path,default=HERE.parents[1]/'bristle-paint-v4')
    args=p.parse_args()
    main(args.work,args.out,args.archive,args.baseline)
