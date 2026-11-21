"""Closed-film numerical controls for the exact kernel used during brush replay."""
import numpy as np
from film import evolve
from series import ROOT, engine, save
from curvature import curvatures


def waves():
    results = {}
    for wavevector in ((1,0),(1,2)):
        kx,ky = wavevector
        k2 = kx*kx+ky*ky
        errors = []
        for n in (40,80,160):
            dx = 2*np.pi/n
            y,x = (np.indices((n,n))+.5)*dx
            angle = kx*x + ky*y
            amplitude = 1.4/np.sqrt(k2)
            film = 3. + amplitude*np.cos(angle)
            state, stats = evolve(film*0.,film,[0.],dx=dx,ratio=1.,rate=.01)
            exact = k2*amplitude*np.cos(angle)/(1 + 1.4**2*np.sin(angle)**2)**1.5
            # The oblique periodic wave has nonzero wall slope. Score its interior.
            crop = np.s_[3:-3,3:-3]
            error = np.linalg.norm((state[0,2]-exact)[crop])/np.linalg.norm(exact[crop])
            errors.append(float(error))
            assert stats[0,3] == 0
        assert min(a/b for a,b in zip(errors,errors[1:])) > 3.3
        results[f"{kx},{ky}"] = errors
    return results


def ground_and_boundaries():
    rng = np.random.default_rng(12)
    bed = rng.integers(-8,9,(15,19)) / 16.
    flat = 1.-bed
    state, stats = evolve(bed, flat,[0.,1.],dx=.7,ratio=.3,rate=.01)
    assert np.array_equal(state[0],state[1]) and np.max(np.abs(state[1,2])) == 0 and stats[1,0] == 0
    result = {"flat_interface_motion":0., "pressure_on_flat_interface":0.}
    for name,crop in (("interior",np.s_[4:10,5:12]),("touching_walls",np.s_[:8,:7]),("whole",np.s_[:,:])):
        film = np.zeros_like(bed)
        film[crop] = flat[crop]+rng.random(film[crop].shape)
        state, stats = evolve(bed,film,[0.,.25],dx=.7,ratio=.3,rate=.01)
        errors = []
        for snapshot in state:
            physical = np.pad((bed+snapshot[0])*.3,3,mode="edge")
            independent = curvatures(physical,.7)[1][3:-3,3:-3]/.3
            errors.append(float(abs(snapshot[2]-independent).max()))
        assert max(errors) < 1e-10 and stats[:,3].max() == 0
        assert np.array_equal(state[0,0]>0,state[-1,0]>0)
        result[name] = dict(independent_pressure_max_abs=max(errors),active_solver_vs_export_max_abs=0.)
    return result


def flow():
    y,x = np.indices((18,24))
    film = 1.+.31*np.cos((x+.5)*np.pi/4) + .16*np.cos((y+.5)*np.pi/3)
    tag = ((x//3)%2).astype(float)
    bed = np.zeros_like(film)
    opts = dict(dx=.32,ratio=.48,rate=.018,tag=tag)
    result, depths = {}, {}
    for name,threshold,fraction in (("flow",0.,1.),("yield",.70,1.),("arrest",1e5,1.),
                                    ("half",.70,.5),("quarter",.70,.25)):
        state,stats = evolve(bed,film,[0.,.25,1.,3.],threshold=threshold,fraction=fraction,**opts)
        depths[name] = state[-1,0]
        mass_error = float(abs(state[:,0].sum(axis=(1,2))-film.sum()).max()/film.sum())
        tag_error = float(abs(state[:,1].sum(axis=(1,2))-(film*tag).sum()).max()/(film*tag).sum())
        assert mass_error < 1e-12 and tag_error < 2e-6 and state[:,0].min()>0 and stats[:,3].max()==0
        areas = []
        for height in state[:,0]:
            gy,gx = np.gradient(height*.48,.32)
            areas.append(float(np.sum(np.sqrt(1+gx*gx+gy*gy)-1)*.32**2))
        assert np.diff(areas).max() <= 0
        result[name] = dict(area_above_projection=areas,rel_volume_drift=mass_error,rel_tag_drift=tag_error,
                            min_film=float(state[:,0].min()),steps=int(stats[-1,0]),limited=int(stats[-1,1]))
    assert np.array_equal(depths["arrest"],film)
    assert result["flow"]["area_above_projection"][-1] < result["yield"]["area_above_projection"][-1] < result["arrest"]["area_above_projection"][-1]
    d1, d2 = (float(abs(depths[k]-depths["quarter"]).sum()/film.sum()) for k in ("yield","half"))
    assert 0 < d2 < d1
    result["time_convergence"] = dict(full_vs_quarter_relative_l1=d1,half_vs_quarter_relative_l1=d2)
    return result


def island():
    y,x = np.indices((5,13))
    plain = np.zeros(x.shape)
    plain[1:4,1:5] = [[1,.9,1,1],[1,1.2,1,1],[1,.9,1,1]]
    large = plain.copy()
    large[2,10] = 7.
    result = {}
    for faces in (False,True):
        snapshots = []
        for film in (plain,large):
            state, stats = evolve(plain*0,film,[0.,.8],dx=.5,ratio=.5,rate=.04,faces=faces)
            snapshots.append((state[-1,0,:,:6],int(stats[-1,0])))
        result["faces" if faces else "peak"] = dict(plain_steps=snapshots[0][1],
            with_island_steps=snapshots[1][1],remote_pool_depth_max_abs=float(abs(snapshots[1][0]-snapshots[0][0]).max()))
    assert result["faces"]["remote_pool_depth_max_abs"] == 0 and result["peak"]["with_island_steps"] > 10*result["peak"]["plain_steps"]
    return result


if __name__ == "__main__":
    save(ROOT/"evidence/solver-controls.json",dict(kernel=engine.NATIVE_ID,pressure_waves=waves(),
         sealed_boundaries=ground_and_boundaries(),yield_and_conservation=flow(),isolated_drop=island()))
