"""Test how much resolved canvas relief changes a smooth oil highlight."""

import argparse
from hashlib import file_digest, sha256
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image, ImageDraw

from canvas_relighting import encoded, linear
from rework_trials import Engine, NATIVE_ID, ROOT, save
import backings
from material_grid import regrid
from prepared_ground import RECT, case_study, geometry
from thaw_shoreline import read_study
from tip_to_coat import setup


SOURCE_SHA = "c6da0810a76dbf8db3931f2d73109c9b48935fb9fb32ced22db14fbc2cdf2530"
ROI = (1669., 2439., 348., 1106.)
INCIDENCE = 60.
INDEX = 1.50
CASES = ("loaded", "light", "wet", "set")


def read_curves(source):
    with source.open("rb") as stream:
        if file_digest(stream, "sha256").hexdigest() != SOURCE_SHA:
            raise ValueError("use the National Diet Library scan of Nishi and Tominaga (2008)")
    with TemporaryDirectory() as folder:
        path = Path(folder) / "scan"
        subprocess.run(["pdfimages", "-f", "7", "-l", "7", "-png", str(source), str(path)], check=True)
        with Image.open(path.with_name("scan-000.png")) as page:
            ink = np.asarray(page.convert("L")) < 128
    left, right, top, bottom = ROI
    x = np.arange(int(left)+1, int(right))
    angles = (x-left)*160/(right-left)-80
    z = (bottom-np.arange(ink.shape[0]))*10/(bottom-top)
    board, canvas = [], []
    # Fig. 9. The tail of the 50-degree peak is below these windows.
    # The restricted upper edge also excludes the printed "60" label.
    for col, angle in zip(x, angles, strict=True):
        limits = []
        if 54 <= angle <= 77.2:
            limits.append((board, 3., 8.2 if angle < 58 else 9.83))
        if 64 <= angle <= 77.2:
            limits.append((canvas, 1.38, 2.88))
        for rows, low, high in limits:
            marks = z[ink[:, col] & (z > low) & (z < high)]
            if marks.size:
                # One contiguous trace per column in the canvas window.
                # Blank columns between printed dashes have no value.
                if rows is board:
                    gaps = np.flatnonzero(-np.diff(marks) > .04)+1
                    marks = max(np.split(marks, gaps), key=len)
                elif np.max(marks)-np.min(marks) > .20:
                    continue
                rows.append([float(angle), float(np.median(marks)), float(marks.min()), float(marks.max())])
    return np.asarray(board), np.asarray(canvas)


def direction(angle):
    r = np.deg2rad(angle)
    return np.stack((np.sin(r), np.zeros_like(r), np.cos(r)), axis=-1)


def fresnel(cosine, index=INDEX):
    ci = np.clip(cosine, 0., 1.)
    ct = np.sqrt(1.-(1.-ci**2)/index**2)
    s = ((ci-index*ct)/(ci+index*ct))**2
    p = ((index*ci-ct)/(index*ci+ct))**2
    return .5*(s+p)


def specular(normals, light, view, alpha):
    """Return pi times specular radiance for one unit of incident irradiance."""
    half = light+view
    half /= np.linalg.norm(half, axis=-1, keepdims=True)
    ni = np.einsum("...k,...k->...", normals, light)
    nv = np.einsum("...k,...k->...", normals, view)
    nh = np.maximum(0., np.einsum("...k,...k->...", normals, half))
    hv = np.sum(half*view, axis=-1)
    a2 = alpha**2
    pi_d = a2/(nh**2*(a2-1.)+1.)**2
    # Smith GGX. Cancel the viewing cosine analytically before multiplying.
    ci, cv = np.maximum(0., ni), np.maximum(0., nv)
    g_i = 2.*ci/(ci+np.sqrt(a2+(1.-a2)*ci**2))
    g_v_over_cos = 2./(cv+np.sqrt(a2+(1.-a2)*cv**2))
    return np.where((ni>0) & (nv>0), .25*fresnel(hv)*pi_d*g_i*g_v_over_cos, 0.)


def radiance_factor(normals, angles, alpha, strength, diffuse):
    light = direction(INCIDENCE)
    view = direction(-angles)[..., None, :]
    ns = np.asarray(normals)
    # Each height cell covers 1/Nz times its plan area. Weight by the visible
    # projected cell area. Surface slopes are resolved, without cast shadows.
    area = np.maximum(0., np.einsum("...k,...k->...", ns, view))/ns[..., 2]
    light_gain = np.maximum(0., np.einsum("...k,...k->...", ns, light))
    seen = diffuse*light_gain + strength*specular(ns, light, view, alpha)
    return (seen*area).sum(axis=-1)/np.maximum(1e-8, area.sum(axis=-1))/light[2]


def fit_board(board):
    # Fit the mirror lobe on the board. Hold a fixed index because this one
    # angular sweep cannot separately identify it and the lobe strength.
    angle, y = board[:, :2].T
    train = np.arange(len(angle)) % 4 != 0
    a = np.linspace(.035, .24, 103)[:, None, None]
    tilt = np.linspace(-5., 5., 101)[None, :, None]
    light, view = direction(INCIDENCE), direction(-angle[train])
    normal = direction(tilt)
    model = specular(normal, light, view, a)/light[2]
    # Solve a two-column least-squares problem for every roughness and tilt.
    mean = model.mean(axis=2, keepdims=True)
    centered = model-mean
    gains = (centered*y[train]).sum(axis=2)/np.square(centered).sum(axis=2)
    intercepts = y[train].mean()-gains*mean[:, :, 0]
    error = np.square(y[train]-intercepts[:, :, None]-gains[:, :, None]*model).mean(axis=2)
    # The overlapping off-highlight traces in the figure stay below 0.20.
    error[(intercepts < 0.) | (intercepts > .20) | (gains < 0.)] = np.inf
    i, j = np.unravel_index(error.argmin(), error.shape)
    if not np.isfinite(error[i,j]):
        raise ValueError("could not fit the smooth-board curve")
    diffuse_gain = np.dot(normal[0,j,0], light)/light[2]
    parameters = dict(alpha=float(a[i,0,0]), tilt_deg=float(tilt[0,j,0]),
                      relative_strength=float(gains[i,j]), diffuse=float(intercepts[i,j]/diffuse_gain))
    predicted = radiance_factor(direction([parameters["tilt_deg"]]), angle, parameters["alpha"],
                                parameters["relative_strength"], parameters["diffuse"])
    parameters["reserved_rmse"] = float(np.sqrt(np.square(predicted[~train]-y[~train]).mean()))
    return parameters, predicted, ~train


def normals(height, pitch_um):
    dy, dx = np.gradient(height, pitch_um)
    n = np.stack((-dx, -dy, np.ones_like(height)), axis=-1)
    return n/np.linalg.norm(n, axis=-1, keepdims=True)


def verify_reflection():
    n, lamp, viewer = direction(5.), direction(49.), direction(-47.)
    a = specular(n, lamp, viewer, .12)/(n@lamp)
    b = specular(n, viewer, lamp, .12)/(n@viewer)
    np.testing.assert_allclose(a,b,rtol=1e-12,atol=0.)
    assert specular(direction(90.),lamp,viewer,.12) == 0.
    np.testing.assert_allclose(fresnel(1.), ((INDEX-1.)/(INDEX+1.))**2)


def view(brush, height, depth, pitch, alpha):
    n = normals(height, pitch)
    # Two camera directions under the same lamp. The exposure and specular
    # gate are illustrative. Apply the dielectric response on paint sites.
    lamp = dict(azimuth_deg=0., elevation_deg=40., ambient=.55)
    rgb = np.frombuffer(brush.pixels(albedo=True)[2], dtype=np.uint8).reshape(*height.shape, 3)
    cosine = np.maximum(0., n @ direction(50.))
    diffuse = (.55+.45*cosine)[..., None]*linear(rgb)
    observed = brush.pixels(light=lamp)[2]
    np.testing.assert_allclose(encoded(diffuse), np.frombuffer(observed, dtype=np.uint8).reshape(rgb.shape), atol=1)
    images = [encoded(diffuse)]
    for camera in (-50., 50.):
        highlight = .034*specular(n, direction(50.), direction(camera), alpha)*(depth>0.)
        images.append(encoded(diffuse+highlight[...,None]))
    return images


def surfaces(alpha, output):
    base = read_study(ROOT/"studies/artist-flat.json")
    setup(base)
    chart = Image.new("RGB", (800, 8*138+8), "#f9f7f1")
    draw = ImageDraw.Draw(chart)
    results, profiles = {}, {}
    for support in ("smooth", "prepared"):
        for grid in (4, 8):
            ratio = grid//4
            x, y, w, h = [v*ratio for v in RECT]
            window = np.s_[y:y+h, x:x+w]
            for case in CASES:
                doc = regrid(case_study(geometry(base, support), case), grid)
                ground = doc["canvas"]["ground_map"]
                pitch = 1000.*ground["mm_per_unit"]/grid
                unit = ground["paint_unit_um"]
                with Engine(doc) as brush:
                    for action in doc["actions"]:
                        brush.apply(action)
                    state = brush.stats()
                    def field(label):
                        return np.asarray(brush.surface(label),dtype=float).reshape(brush.height,brush.width)
                    ground_z = field("ground_um")
                    free = field("free_surface_um")
                    depth = field("amount")*unit
                    view_effect = None
                    if grid == 4:
                        images = view(brush, free, depth, pitch, alpha)
                        assert state == brush.stats()
                        j = len(CASES)*int(support=="prepared")+CASES.index(case)
                        labels = ("Diffuse", "Oil interface toward mirror", "Oil interface away from mirror")
                        for col, (label, image) in enumerate(zip(labels, images, strict=True)):
                            tx, ty = 8+264*col, 8+138*j
                            draw.text((tx,ty), f"{support.capitalize()} · {case} · {label}", fill="#25231f")
                            chart.paste(Image.fromarray(image),(tx,ty+16))
                        delta = np.abs(images[1][window].astype(np.int16)-images[0][window]).max(axis=2)
                        visible = delta >= 5
                        thin = (depth[window]>0) & (depth[window]<=1.)
                        view_effect = dict(pixels_with_five_code_difference=int(visible.sum()),
                                           at_most_one_um_and_visibly_changed=int((thin&visible).sum()))
                    if case == "loaded":
                        examples = {"conforming coat": normals(ground_z,pitch)[window],
                                    "loaded oil": normals(free,pitch)[window]}
                        if grid == 8:
                            # Derive coarse normals from the same fine surface
                            # to separate measurement pitch from a new replay.
                            h2, w2 = free.shape
                            down = free.reshape(h2//2,2,w2//2,2).mean(axis=(1,3))
                            left, top, width, height = RECT
                            coarse = np.s_[top:top+height,left:left+width]
                            examples["loaded oil averaged to 50 µm"] = normals(down,2*pitch)[coarse]
                        profiles[support, grid] = examples
                    paired = backings.observe(doc, crop=(x, y, w, h))
                    _, visibility = backings.response(paired)
                    actual = depth[window]
                    np.testing.assert_array_equal(np.asarray(paired["amount"]), (actual/unit).astype(np.float32).ravel())
                    results[f"{support}/{grid}/{case}"] = dict(true_gap_fraction=float((actual==0).mean()),
                         average_thickness_um=float(actual.mean()), mean_diffuse_backing_contrast=float(np.mean(visibility)),
                         free_surface_span_um=float(np.ptp(np.quantile(free[window],[.05,.95]))),
                         paint_balance=state["balance_error"], amount_sha256=sha256(actual.tobytes()).hexdigest(),
                         illustrative_gloss_effect=view_effect)
    chart.save(output/"Oil-surface-comparison.png")
    return results, profiles


def plot_profiles(output, report):
    import matplotlib
    matplotlib.use("Agg")
    from matplotlib import pyplot as plt

    board, cloth = (np.asarray(report[field]) for field in ("board", "canvas"))
    fig, (left,right) = plt.subplots(1,2,figsize=(9.8,4.0),sharey=True,layout="constrained")
    left.fill_between(board[:,0],board[:,2],board[:,3],color="#b9cdd2",label="Digitized line width")
    left.plot(board[:,0],report["board_model"],color="#23495a",label="Board fit")
    held = np.asarray(report["reserved"])
    left.scatter(board[held,0],board[held,1],s=9,color="#ac532c",label="Reserved columns",zorder=3)
    left.set_title("Smooth board")
    left.set_ylabel("Radiance factor relative to the white reference")
    right.scatter(cloth[:,0],cloth[:,1],s=10,color="#ac532c",label="Held canvas observations",zorder=4)
    view_angles = np.asarray(report["sweep_angles_deg"])
    for grid, color, label in ((4,"#5688a0","50 µm"),(8,"#3e8065","25 µm")):
        rows = [r["sweep"] for r in report["support_predictions"] if
                (r["support"],r["grid"],r["surface"]) == ("prepared",grid,"loaded oil")]
        right.fill_between(view_angles,np.min(rows,axis=0),np.max(rows,axis=0),alpha=.22,
                           color=color,label=f"{label}, four orientations")
    right.set_title("Canvas comparison with the board fit fixed")
    right.plot(cloth[:,0],report["board_model_on_canvas_angles"],color="#385065",
               linewidth=1.4,linestyle="dashed",label="Smooth board prediction")
    for ax in (left,right):
        ax.set_xlim(54,79)
        ax.set_ylim(0,11)
        ax.set_xlabel("Viewing angle from the surface normal (°)")
        ax.grid(alpha=.16)
        ax.legend(loc="upper right",fontsize=8)
    fig.suptitle("Burnt Sienna under a 60° incident light")
    fig.savefig(output/"Angular-reflection.png",dpi=160)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paper", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    verify_reflection()
    board, canvas = read_curves(args.paper)
    fit, prediction, reserved = fit_board(board)
    controls, supports = surfaces(fit["alpha"], args.output)
    smooth = radiance_factor(direction([fit["tilt_deg"]]), canvas[:,0], fit["alpha"],
                             fit["relative_strength"], fit["diffuse"])
    angles = np.linspace(40., 79., 157)
    comparisons = []
    for (support, grid), examples in supports.items():
        for label, n in examples.items():
            for azimuth in (0, 90, 180, 270):
                # The source does not identify the weave azimuth or provide a scan.
                c, s = np.cos(np.deg2rad(azimuth)), np.sin(np.deg2rad(azimuth))
                rotated = np.stack((c*n[...,0]-s*n[...,1], s*n[...,0]+c*n[...,1], n[...,2]), axis=-1)
                response = radiance_factor(rotated.reshape(-1,3), np.r_[canvas[:,0], angles],
                                            fit["alpha"], fit["relative_strength"], fit["diffuse"])
                scored, sweep = response[:len(canvas)], response[len(canvas):]
                comparisons.append(dict(support=support, grid=grid, surface=label, azimuth_deg=azimuth,
                    canvas_curve_rmse=float(np.sqrt(np.square(scored-canvas[:,1]).mean())),
                    sweep=sweep.tolist(), peak_deg=float(angles[sweep.argmax()]),
                    peak=float(sweep.max())))
    report = dict(kernel=NATIVE_ID, source_sha256=SOURCE_SHA, plot_axes_px=ROI,
         index=INDEX, incidence_deg=INCIDENCE, board=board.tolist(), board_model=prediction.tolist(),
         reserved=reserved.tolist(), canvas=canvas.tolist(), board_model_on_canvas_angles=smooth.tolist(),
         smooth_fit=fit, sweep_angles_deg=angles.tolist(), support_predictions=comparisons, strokes=controls)
    save(args.output/"gloss.json",report)
    plot_profiles(args.output,report)


if __name__=="__main__":
    main()
