"""Measure how much of a registered paint surface follows the bare ground."""

import numpy as np


def axis_bands(ground, surface, valid, pitch_mm, wavelength_bands):
    lines = valid.all(axis=1)
    line_count = int(lines.sum())
    width = ground.shape[1]
    frequencies = np.fft.rfftfreq(width, d=pitch_mm)
    index = np.arange(width, dtype=float) - (width-1)/2
    window = np.hanning(width)
    # A real FFT stores positive modes once. DC is excluded and an even
    # line's Nyquist mode has no distinct negative counterpart.
    weights = np.full(len(frequencies), 2.)
    if width%2 == 0:
        weights[-1] = 1.

    def spectrum(field):
        field = field[lines]
        slope = (field@index) / (index@index)
        flat = field-field.mean(axis=1,keepdims=True)-slope[:,None]*index
        return np.fft.rfft(flat*window, axis=1)

    if line_count:
        bare, painted = (spectrum(field) for field in (ground,surface))
        normalization = width*(window@window)*line_count

    rows = []
    for low,high in wavelength_bands:
        select = (frequencies <= 1/low) & (frequencies > 1/high)
        count = int(select.sum())
        band = dict(wavelength_mm=[low,high],frequency_bins=count,ground_rms_um=None,
                    surface_rms_um=None,ground_aligned_gain=None,unaligned_surface_rms_um=None)
        if line_count and count:
            a,b,w = bare[:,select], painted[:,select], weights[select]
            base = float((w*np.square(np.abs(a))).sum()/normalization)
            total = float((w*np.square(np.abs(b))).sum()/normalization)
            band.update(ground_rms_um=base**.5,surface_rms_um=total**.5,unaligned_surface_rms_um=total**.5)
            if base>1e-18:
                cross = float((w*np.real(a.conj()*b)).sum()/normalization)
                band.update(ground_aligned_gain=cross/base,
                            unaligned_surface_rms_um=max(0.,total-cross*cross/base)**.5)
        rows.append(band)
    transitions = np.flatnonzero(np.diff(np.r_[False,lines,False]))
    return dict(lines=line_count,line_ranges=transitions.reshape(-1,2).tolist(),
                length_mm=width*pitch_mm,bands=rows)


def measure(ground, surface, valid, pitch, spec):
    if not isinstance(spec,dict) or spec.keys()!={"crop_xywh_px","bands_mm"}:
        raise ValueError("ground_texture requires crop_xywh_px and bands_mm")
    rect = spec["crop_xywh_px"]
    if not isinstance(rect,(list,tuple)) or len(rect)!=4 or any(type(n) is not int for n in rect):
        raise ValueError("ground texture crop must give four integer pixel coordinates")
    x,y,w,h = rect
    if x<0 or y<0 or min(w,h)<4 or x+w>ground.shape[1] or y+h>ground.shape[0]:
        raise ValueError("ground texture crop must lie inside the scan and span at least four pixels in each axis")
    bands = spec["bands_mm"]
    if (not isinstance(bands,(list,tuple)) or not bands or any(
            not isinstance(band,(list,tuple)) or len(band)!=2 or
            not all(type(v) in (int,float) and np.isfinite(v) for v in band) or
            not 0<band[0]<band[1] for band in bands)):
        raise ValueError("ground texture bands must be ordered pairs of positive wavelengths in millimetres")
    roi = np.s_[y:y+h,x:x+w]
    fields = (ground[roi],surface[roi],valid[roi])
    return dict(crop_xywh_px=list(rect),valid_pixels=int(fields[2].sum()),
                x=axis_bands(*fields,pitch[0],bands),
                y=axis_bands(*(field.T for field in fields),pitch[1],bands))
