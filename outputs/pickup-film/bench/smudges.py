"""Measure the trail of a clean flat brush downstream of a wet oil donor."""
import argparse
from copy import deepcopy
import hashlib
import io
import json
from pathlib import Path
import sys
import zipfile

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
OVERNIGHT = HERE.parents[2] / 'work' / 'overnight'
ARCHIVE = OVERNIGHT / 'RealBrush.zip'
FOLDER = 'Dataset/smudge/oil0_smudging/'
EXPECTED_ARCHIVE = '24e582caf45d391982776c7ba761139fb8cd532a5166964fec0a11ffc1f16928'
CUTS = (.05, .12, .22)
ACROSS = np.linspace(-.65, .65, 85)
SAMPLES_PER_WIDTH = 32


def read_image(archive, member, mode):
    with Image.open(io.BytesIO(archive.read(member))) as image:
        return image.convert(mode)


def read_ribs(archive, stem):
    groups = []
    for line in archive.read(stem + '.txt').decode().splitlines():
        words = line.split()
        if not words:
            continue
        if len(words) == 2:
            groups.append([])
        else:
            groups[-1].append([float(v) for v in words])
    assert len(groups) == 2
    return [np.array(group).reshape(-1, 3, 2) for group in groups]


def path_geometry(ribs, size):
    pts = ribs * np.array(size)
    spine = pts[:, 1, :]
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(spine, axis=0), axis=1))]
    body = (s / s[-1] > .25) & (s / s[-1] < .65)
    width = float(np.median(np.linalg.norm(pts[body, 2] - pts[body, 0], axis=1)))
    return spine, s, max(2., min(200., width))


def stroke(brush, geom, pad, release_widths=0):
    spine, s, width = geom
    q = np.linspace(0, 1, max(12, int(np.ceil(s[-1] / 3))))
    xy = np.column_stack([np.interp(q, s / s[-1], axis) for axis in spine.T]) + pad
    dx, dy = np.gradient(xy, axis=0).T
    angle = np.rad2deg(np.unwrap(np.arctan2(dy, dx))) + 90
    release_fraction = max(.09, release_widths * width / s[-1])
    pressure = .85 * np.minimum(1, np.minimum(q/.055, (1-q)/release_fraction))
    poses = np.column_stack((q * max(150, s[-1] / .4), xy, pressure, angle))
    return dict(op='stroke', brush=brush, points=poses.round(4).tolist())


def scale_doc(doc, scale, calibrated):
    out = deepcopy(doc)
    if calibrated and scale != 1:
        out['canvas']['pixels_per_unit'] = scale
    for name in ('width','height'):
        out['canvas'][name] *= scale
    for name in out['brushes']:
        out['brushes'][name] *= scale
    for action in out['actions']:
        for point in action.get('points', []):
            point[1] *= scale
            point[2] *= scale
    return out


def raster(engine, crop, scale):
    w, h, raw = engine.pixels([v*scale for v in crop])
    image = Image.frombytes('RGB', (w, h), raw)
    if scale != 1:
        image = image.resize((crop[2], crop[3]), Image.Resampling.BOX)
    return np.asarray(image, dtype=float)


def sample(img, xy):
    # Bilinear sampling at pixel centers on both photographs and native images.
    x = xy[..., 0] - .5
    y = xy[..., 1] - .5
    inside = (x >= 0) & (x <= img.shape[1]-1) & (y >= 0) & (y <= img.shape[0]-1)
    x = x.clip(0, img.shape[1]-1)
    y = y.clip(0, img.shape[0]-1)
    ix, iy = x.astype(int), y.astype(int)
    jx, jy = np.minimum(ix+1,img.shape[1]-1), np.minimum(iy+1,img.shape[0]-1)
    fx, fy = x-ix, y-iy
    v = ((1-fx)*img[iy,ix]+fx*img[iy,jx])*(1-fy) + ((1-fx)*img[jy,ix]+fx*img[jy,jx])*fy
    return np.where(inside, v, np.nan)


def grid(geom, mask):
    spine, s, width = geom
    step = width/SAMPLES_PER_WIDTH
    t = np.arange(0, s[-1]+1e-7, step)
    path = np.column_stack([np.interp(t, s, c) for c in spine.T])
    dx, dy = np.gradient(path, axis=0).T
    n = np.column_stack((-dy, dx))/np.maximum(1e-9, np.hypot(dx,dy))[:,None]
    xy = path[:,None,:] + n[:,None,:] * ACROSS[None,:,None]*width
    donor = sample(mask.astype(float), xy) >= .5
    occupied = np.flatnonzero(donor[:,abs(ACROSS)<.25].mean(axis=1) >= .1)
    if not occupied.size:
        raise ValueError('the annotated center band never crossed the donor')
    return (t - t[occupied[-1]])/width, xy, donor, n


def signal(after, before, donor_strength):
    return np.clip(np.abs(after-before).max(axis=2) / max(1.,donor_strength), 0, 1)


def measurements(profile, distance):
    near = (distance>=.125) & (distance<=1.0)
    mid = (distance>1.0) & (distance<=2.0)
    center = abs(ACROSS) <= .40
    def summarize(rows):
        a = profile[rows]
        if not a.size or not np.isfinite(a).any():
            return None
        b = a[:,center]
        return dict(mean_signal=float(np.nanmean(b)), trans_change=float(np.nanmean(abs(np.diff(b,axis=1)))),
                    occupied_width={str(c): float(np.nanmean(np.where(np.isfinite(a), a>=c,np.nan)) * (ACROSS[-1]-ACROSS[0])) for c in CUTS})
    # A distal row is visible when three central samples exceed the cutoff.
    reaches = {}
    for c in CUTS:
        visible = (distance>0) & ((profile[:,center]>=c).sum(axis=1)>=3)
        reaches[str(c)] = float(distance[visible][-1]) if visible.any() else 0.
    return dict(near=summarize(near),mid=summarize(mid),reach=reaches,
                near_rows=int(near.sum()),mid_rows=int(mid.sum()))


def profile_errors(ref, model, distance):
    # Average within short longitudinal/transverse bins to score bulk film separately
    # from grain and sub-hair displacement. Ignore unobserved portions of the support.
    out={}
    for label,start,end in [('near',.125,1),('mid',1,2)]:
        bm,br=[],[]
        for lo in np.arange(start,end,.25):
            rows=(distance>=lo)&(distance<min(lo+.25,end))
            if not rows.any():
                continue
            for cols in np.array_split(np.arange(len(ACROSS)),9):
                r=ref[rows][:,cols]; m=model[rows][:,cols]
                ok=np.isfinite(r)&np.isfinite(m)
                if ok.any():
                    bm.append(np.mean(m[ok])); br.append(np.mean(r[ok]))
        out[label]=float(np.mean(np.abs(np.asarray(bm)-br))) if br else None
    return out


def case(idx, archive, args, engine_class):
    name='smudge'+str(idx)
    stem=FOLDER+name
    photo=read_image(archive,stem+'.png','RGB')
    ratio=min(1.,650/max(photo.size))*args.geometry
    size=tuple(max(2,round(v*ratio)) for v in photo.size)
    geoms=[path_geometry(ribs,size) for ribs in read_ribs(archive,stem)]
    pad=24
    doc=dict(format='bristle-paint/1',canvas=dict(width=size[0]+2*pad,height=size[1]+2*pad,paper='#eee9da',support='primed_canvas'),
             brushes={str(i):g[2] for i,g in enumerate(geoms)},seed=845,open_seconds=18,
             actions=[dict(op='load',brush='0',amount=.85,color=args.color),
                      stroke('0',geoms[0],pad),stroke('1',geoms[1],pad,args.release_widths)])
    doc=scale_doc(doc,args.scale,args.calibrated)
    with engine_class(doc) as engine:
        blank=raster(engine,[pad,pad,*size],args.scale)
        engine.apply(doc['actions'][0])
        engine.apply(doc['actions'][1])
        before=raster(engine,[pad,pad,*size],args.scale)
        engine.apply(doc['actions'][2])
        after=raster(engine,[pad,pad,*size],args.scale)
        ledger=engine.stats()
        exact=engine.canvas_amount()
        assert abs(exact-ledger['on_paper']) < max(.015,ledger['supplied']*1e-6)
        assert abs(ledger['balance_error']) < max(.015,ledger['supplied']*1e-6)
    observed=np.array(photo.resize(size,Image.Resampling.LANCZOS),dtype=float)
    prior=np.array(read_image(archive,stem+'_before.png','RGB').resize(size,Image.Resampling.LANCZOS),dtype=float)
    mask=np.asarray(read_image(archive,stem+'_backmask.png','L').resize(size,Image.Resampling.NEAREST))<128
    photo_ground=np.median(prior[~mask],axis=0)
    strength_obs=np.percentile(np.abs(prior-photo_ground).max(axis=2)[mask],90)
    strength_native=np.percentile(np.abs(before-blank).max(axis=2)[mask],90)
    distance,xy,donor,normals=grid(geoms[-1],mask)
    real_field=signal(observed,prior,strength_obs)
    real=sample(real_field,xy)
    sim=sample(signal(after,before,strength_native),xy)
    real[donor]=sim[donor]=np.nan
    shifts={}
    for offset in (-.04,.04):
        shifted_xy=xy+normals[:,None,:]*(offset*geoms[-1][2])
        shifted=sample(real_field,shifted_xy)
        shifted[sample(mask.astype(float),shifted_xy)>=.5]=np.nan
        shifts[str(offset)]=profile_errors(shifted,sim,distance)
    stats=dict(mark=name, scale=args.scale, calibrated=args.calibrated, crop_wh=size, widths=doc['brushes'],
               optics_normalizer=dict(scan=float(strength_obs),engine=float(strength_native)),
               film_errors=profile_errors(real,sim,distance), registration_offsets_bw=shifts,
               reference=measurements(real,distance),simulation=measurements(sim,distance), ledger=ledger)
    output=args.out/name
    output.mkdir(parents=True,exist_ok=True)
    for label,picture in [('scan',observed),('before',before),('after',after)]:
        Image.fromarray(picture.astype('uint8')).save(output/(label+'.png'))
    np.savez_compressed(output/'profiles.npz', distance=distance, across=ACROSS, reference=real, simulation=sim)
    (output/'gesture.json').write_text(json.dumps(doc,separators=(',',':')))
    (output/'result.json').write_text(json.dumps(stats,indent=2,allow_nan=False))
    return stats


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--engine',required=True,type=Path)
    parser.add_argument('--archive',type=Path,default=ARCHIVE)
    parser.add_argument('--out',required=True,type=Path)
    parser.add_argument('--cases',type=int,nargs='+',required=True)
    parser.add_argument('--scale',type=int,choices=(1,2,4),default=1)
    parser.add_argument('--geometry',type=float,default=1)
    parser.add_argument('--release-widths',type=float,default=0,
                        help='Sensitivity only. Minimum distance spent unloading the receiving brush, in brush widths.')
    parser.add_argument('--calibrated',action='store_true')
    parser.add_argument('--color',default='#2638af')
    args=parser.parse_args()
    assert hashlib.sha256(args.archive.read_bytes()).hexdigest()==EXPECTED_ARCHIVE
    sys.path.insert(0,str(args.engine.resolve()))
    from engine import Engine,NATIVE_ID
    args.out.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(args.archive) as archive:
        results=[case(idx,archive,args,Engine) for idx in args.cases]
    summary=dict(kernel=NATIVE_ID,results=results)
    (args.out/'results.json').write_text(json.dumps(summary,indent=2,allow_nan=False))
    for row in results:
        print(row['mark'],row['film_errors'],{k:round(v['near']['mean_signal'],3) if v['near'] else None
              for k,v in [('real',row['reference']),('sim',row['simulation'])]})

if __name__=='__main__':
    main()
