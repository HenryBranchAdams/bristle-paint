"""Evaluate the solid-contact decision along identical receiving-hair trajectories on coarse and fine relief."""
import ctypes as ct
import numpy as np
from interchange import ROOT, GROUND, coupons, engine, instrument, prepare, settings, save
from compare import coarse


def point_heights(tile, xy, scale):
    q=xy*scale-.5
    x=np.clip(q[...,0],0,tile.shape[1]-1);y=np.clip(q[...,1],0,tile.shape[0]-1)
    i=x.astype(int);j=y.astype(int);u=x-i;v=y-j
    i1=np.minimum(i+1,tile.shape[1]-1);j1=np.minimum(j+1,tile.shape[0]-1)
    return ((1-u)*(1-v)*tile[j,i]+u*(1-v)*tile[j,i1]+(1-u)*v*tile[j1,i]+u*v*tile[j1,i1])


def summarize(pressure_margin_coarse, pressure_margin_fine, weights, hair):
    left=pressure_margin_coarse[:,hair];right=pressure_margin_fine[:,hair]
    a=left>0;b=right>0
    def mean(x): return float(np.average(x.mean(axis=1),weights=weights))
    return dict(coarse_contact_fraction=mean(a),fine_contact_fraction=mean(b),
        fraction_fine_only=mean(b&~a),fraction_coarse_only=mean(a&~b),
        mean_abs_surface_height_discrepancy_um=mean(abs(left-right)),
        mean_abs_positive_overlap_discrepancy_um=mean(abs(left.clip(min=0)-right.clip(min=0))))


def bearing_area(low_bed, high_bed, track, nominal_radii, critical, duration, nr, na):
    # Integrate the original parabolic tip law over concentric circles. This
    # component fixture holds the nominal radius fixed as well as the trajectory.
    # s=(r/R)^2 gives a uniform area measure ds*dtheta up to a constant.
    roots,gauss=np.polynomial.legendre.leggauss(nr)
    s=(roots+1)*.5
    radial_weight=gauss*(1-s)
    angles=2*np.pi*(np.arange(na)[None,:]+.5*(np.arange(nr)[:,None]%2))/na
    offsets=np.stack((np.cos(angles),np.sin(angles)),axis=-1)*np.sqrt(s)[:,None,None]
    positions=track[:,:,None,None,:]+nominal_radii[None,:,None,None,None]*offsets[None,None,:,:,:]
    low=point_heights(low_bed,positions,1)-critical[None,:,None,None]
    high=point_heights(high_bed,positions,4)-critical[None,:,None,None]
    def signed_fraction(heights,film):
        bearing=((heights+film)>0).mean(axis=-1)@radial_weight
        return np.clip(np.average(bearing,axis=0,weights=duration),0,1).tolist()
    return {str(f):dict(coarse=signed_fraction(low,f),fine=signed_fraction(high,f)) for f in (0.,5.,20.)}


def run():
    lib=instrument()
    lib.experiment_geometry.argtypes=[ct.c_void_p,ct.POINTER(ct.c_float),ct.c_int]
    lib.experiment_geometry.restype=ct.c_int
    with np.load(GROUND/"evidence/cotton-grounds.npz") as f:
        bed=coupons.atlas(f["plain_relief_um"],3)
    coupons.SETTINGS=settings("graph","faces")
    doc=prepare(1,bed,"cell_integral")
    records={}
    with engine.Engine(doc) as brush:
        for a in doc["actions"][:4]: brush.apply(a)
        n=lib.experiment_geometry(brush.handle,None,0)
        data=(ct.c_float*(n*2))()
        assert lib.experiment_geometry(brush.handle,data,n)==n
        geom=np.asarray(data).reshape(n,2)
        # Positive margin indicates the modeled tip has penetrated the bare or
        # uniformly raised interface. Indentation is an assumed 500 µm per unit.
        threshold=(geom[:,0].astype(float)-.36)*500
        for stage,action in zip(("first","second"),doc["actions"][4:]):
            ms=[]; track=[]
            def visit(t):
                rows=np.asarray(brush.hair_states("flat")).reshape(-1,len(engine.HAIR_FIELDS))
                ms.append(t); track.append(rows[:,2:4].copy())
            brush.apply(action,observer=visit,interval_ms=.1)
            path=np.stack(track)
            time=np.array(ms)
            steps=np.diff(time)
            assert len(steps)>10 and np.all(steps>0)
            weights=.5*(np.r_[0,steps]+np.r_[steps,0])
            # Keep every moving tip at exactly the same observed x,y while only
            # the height sampling changes. This does not re-simulate the brush.
            coarse_bed=coarse(bed,4)
            low=point_heights(coarse_bed,path,1)-threshold
            high=point_heights(bed,path,4)-threshold
            result={}
            for layer in (0.,5.,20.):
                one=low+layer; four=high+layer
                result[str(layer)]={
                    name:summarize(one,four,weights,indices) for name,indices in (
                        ("all",np.arange(n)),("74_and_75",[74,75]),("74",[74]),("75",[75]))}
            ids=[74,75]
            areas={}
            for nr,na in ((6,24),(12,48)):
                areas[f"{nr}-rings-{na}-angles"]=bearing_area(coarse_bed,bed,path[:,ids,:],geom[ids,1],
                    threshold[ids],weights,nr,na)
            records[stage]=dict(path_samples=len(time),duration_ms=float(time[-1]),film_height_um=result,
                nominal_parabolic_tip_bearing_fraction=dict(hairs=ids,quadratures=areas))
    save(ROOT/"evidence/fixed-path-contact.json",dict(kernel=engine.NATIVE_ID,precision="bilinear tip-height decision",
         observed_paths="cell-integrated 1x wet crossing, subsequent landings, identical positions at both pitches",
         fine_height_input="digitized cotton topography, 50 µm sampling",hair_count=n,
         selected_hair_critical_height_um=threshold[[74,75]].tolist(),stages=records))


if __name__=="__main__":
    run()
