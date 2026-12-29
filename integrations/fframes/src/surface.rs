//! Reconstruct the visible surface and locate brush contacts on its triangles.
//! A native site is at the center of a cell. Subdivision adds samples between
//! measurement sites only, without modifying the native color or height data.
use super::{Finish, Region, Replay, TILE, appearance};
use fframes::{
    rayon::prelude::*,
    three_d::{Aabb, Geometry, Vec3, vec2, vec3},
};

mod weave;
use weave::Weave;

/// A fixed set of whole tiles for a magnified shot. Using the same
/// tessellation through a camera move avoids changes of silhouette.
#[derive(Clone, Copy, PartialEq, Eq)]
pub struct CloseUp {
    left: usize,
    right: usize,
    top: usize,
    bottom: usize,
}

impl CloseUp {
    fn contains(self, region: &Region) -> bool {
        let [x, y, _, _] = region.vertices;
        (self.left..self.right).contains(&x) && (self.top..self.bottom).contains(&y)
    }

    // Where the fine grid meets a coarse tile, keep the half-samples on
    // that tile's straight edge. At the canvas perimeter there is no join.
    fn join(self, fine: &mut [f32], region: &Region, canvas: [usize; 2]) {
        let [sx, sy, sw, _] = region.samples;
        let [x, y, w, h] = region.vertices;
        let stride = 2 * sw - 1;
        let first = 2 * ((y - sy) * stride + x - sx);
        let mut link = |origin: usize, offset: usize, n: usize| {
            for j in 0..n - 1 {
                let i = origin + (2 * j + 1) * offset;
                fine[i] = 0.5 * (fine[i - offset] + fine[i + offset]);
            }
        };
        if x > 0 && x == self.left {
            link(first, stride, h);
        }
        if y > 0 && y == self.top {
            link(first, 1, w);
        }
        if x + w < canvas[0] && x + w - 1 == self.right {
            link(first + 2 * (w - 1), stride, h);
        }
        if y + h < canvas[1] && y + h - 1 == self.bottom {
            link(first + 2 * (h - 1) * stride, 1, w);
        }
    }
}

impl Replay {
    /// Bound the extra vertex and triangle buffers independently of the
    /// recording dimensions. A broad view uses the native grid throughout.
    pub fn close_up(&self, visible: impl Fn(Aabb) -> bool) -> Option<CloseUp> {
        if self.finish != Finish::FreshOilV2 {
            return None;
        }
        let [w, h] = self.canvas_wh();
        let pitch = self.pitch_m();
        let bounds = self.bounds(false);
        let mut area = CloseUp {
            left: w,
            right: 0,
            top: h,
            bottom: 0,
        };
        for region in &self.archive.manifest.regions {
            let [x, y, n, m] = region.vertices;
            let corner = |i: usize, j: usize, z: f32| {
                vec3(
                    (i as f32 - 0.5 * w as f32) * pitch,
                    z,
                    (j as f32 - 0.5 * h as f32) * pitch,
                )
            };
            if visible(Aabb {
                min: corner(x, y, bounds.min.y),
                max: corner(x + n, y + m, bounds.max.y),
            }) {
                area.left = area.left.min(x);
                area.right = area.right.max(x + n - 1);
                area.top = area.top.min(y);
                area.bottom = area.bottom.max(y + m - 1);
            }
        }
        let sites = area.right.saturating_sub(area.left) * area.bottom.saturating_sub(area.top);
        (1..=512 * 1024).contains(&sites).then_some(area)
    }
}

/// Evaluate a shape preserving cubic at the midpoint of each pair of
/// samples. Reversals flatten the tangent, so interpolation never raises
/// a peak or digs a new valley between measurements.
fn half_samples(row: &[f32], stride: usize, out: &mut [f32], step: usize, n: usize) {
    let tangent = |a: f32, b: f32| if a * b > 0. { 2. * a * b / (a + b) } else { 0. };
    let mut last = 0.;
    for i in 0..n - 1 {
        let v = row[i * stride];
        let w = row[(i + 1) * stride];
        let next = if i + 2 < n {
            tangent(w - v, row[(i + 2) * stride] - w)
        } else {
            0.
        };
        out[2 * i * step] = v;
        out[(2 * i + 1) * step] = ((v + w) * 0.5 + (last - next) * 0.125).clamp(v.min(w), v.max(w));
        last = next;
    }
    out[2 * (n - 1) * step] = row[(n - 1) * stride];
}

fn subdivide(samples: &[f32], w: usize, h: usize) -> Vec<f32> {
    let stride = 2 * w - 1;
    let mut across = vec![0.; stride * h];
    for (row, dest) in samples.chunks_exact(w).zip(across.chunks_exact_mut(stride)) {
        half_samples(row, 1, dest, 1, w);
    }
    let mut fine = vec![0.; stride * (2 * h - 1)];
    for x in 0..stride {
        half_samples(&across[x..], stride, &mut fine[x..], stride, h);
    }
    fine
}

pub(super) fn geometry(
    region: &Region,
    [cw, ch]: [usize; 2],
    pitch_um: f32,
    heights: &[f32],
    flat: bool,
    primer: Option<&Primer>,
) -> Geometry {
    if let Some(area) = primer
        .and_then(|p| p.close)
        .filter(|area| area.contains(region))
    {
        let [_, _, sw, sh] = region.samples;
        let mut fine = subdivide(heights, sw, sh);
        area.join(&mut fine, region, [cw, ch]);
        grid::<2>(region, [cw, ch], pitch_um, &fine, false, primer)
    } else {
        grid::<1>(region, [cw, ch], pitch_um, heights, flat, primer)
    }
}

fn grid<const K: usize>(
    region: &Region,
    [cw, ch]: [usize; 2],
    pitch_um: f32,
    heights: &[f32],
    flat: bool,
    primer: Option<&Primer>,
) -> Geometry {
    let [x, y, w, h] = region.vertices;
    let [sx, sy, sw, sh] = region.samples;
    let (sw, sh) = (K * (sw - 1) + 1, K * (sh - 1) + 1);
    let left_pad = usize::from(x == 0);
    let top_pad = usize::from(y == 0);
    let step = 1. / K as f32;
    let columns = K * (w - 1) + 1 + left_pad + usize::from(x + w == cw);
    let rows = K * (h - 1) + 1 + top_pad + usize::from(y + h == ch);
    let pitch = pitch_um * 1e-6;
    let pitch_um = pitch_um * step;
    let elevation = |u, v| if flat { 0. } else { heights[v * sw + u] };
    let mut positions = Vec::with_capacity(columns * rows);
    let mut normals = Vec::with_capacity(columns * rows);
    let mut uvs = Vec::with_capacity(columns * rows);
    for j in 0..rows {
        for i in 0..columns {
            // Native pixels are samples at cell centers. Extend the outside edge by half a cell.
            let axis = |i: usize, pad: usize, n: usize| {
                let t = i.saturating_sub(pad).min((n - 1) * K);
                let delta = if i < pad {
                    -1.
                } else if i > pad + t {
                    1.
                } else {
                    0.
                };
                (t, t as f32 * step, t as f32 * step + delta)
            };
            let (dxi, cx, col) = axis(i, left_pad, w);
            let (dyi, cy, row) = axis(j, top_pad, h);
            let (u, v) = ((x - sx) * K + dxi, (y - sy) * K + dyi);
            let (a, b) = (u.saturating_sub(1), (u + 1).min(sw - 1));
            let (c, d) = (v.saturating_sub(1), (v + 1).min(sh - 1));
            let dx = (elevation(b, v) - elevation(a, v)) / (pitch_um * (b - a) as f32);
            let dz = (elevation(u, d) - elevation(u, c)) / (pitch_um * (d - c) as f32);
            positions.push(vec3(
                (x as f32 + (cx + col) * 0.5 - (cw - 1) as f32 * 0.5) * pitch,
                elevation(u, v) * 1e-6,
                (y as f32 + (cy + row) * 0.5 - (ch - 1) as f32 * 0.5) * pitch,
            ));
            let mut n = vec3(-dx, 1., -dz);
            if let Some(primer) = primer {
                // Estimate the tangent on both sides of the ridge. Scharr's
                // transverse weights keep a turning mark equally legible
                // through the horizontal, vertical and diagonal directions.
                let dxz = elevation(b, d) - elevation(a, c);
                let dzx = elevation(a, d) - elevation(b, c);
                n.x = -(dx * 0.625 + (dxz - dzx) * 0.1875 / (pitch_um * (b - a) as f32));
                n.z = -(dz * 0.625 + (dxz + dzx) * 0.1875 / (pitch_um * (d - c) as f32));
                let site = (sy + v / K) * cw + sx + u / K;
                let at = |index: usize| primer.slope(index, elevation(u, v));
                let blend = |i| {
                    if u % K == 0 {
                        at(i)
                    } else {
                        0.5 * (at(i) + at(i + 1))
                    }
                };
                let slope = if v % K == 0 {
                    blend(site)
                } else {
                    0.5 * (blend(site) + blend(site + cw))
                };
                n -= slope.with_y(0.);
                if K == 2
                    && let Some(weave) = &primer.weave
                {
                    n -= weave.slope(sx * K + u, sy * K + v) * slope.y;
                }
            }
            normals.push(n.normalize());
            uvs.push(vec2(x as f32 + cx + 0.5, y as f32 + cy + 0.5));
        }
    }
    let mut indices = Vec::with_capacity((columns - 1) * (rows - 1) * 6);
    for j in 0..rows - 1 {
        for i in 0..columns - 1 {
            let a = (j * columns + i) as u32;
            let b = a + columns as u32;
            // On a diagonal ridge, follow the closer pair of heights.
            // The dead band leaves nearly planar cells on the old split.
            let gap = |j: u32, k: u32| (positions[j as usize].y - positions[k as usize].y).abs();
            if primer.is_some() && gap(a, b + 1) + 0.014 * pitch < 0.90 * gap(a + 1, b) {
                indices.extend_from_slice(&[a, b, b + 1, a, b + 1, a + 1]);
            } else {
                indices.extend_from_slice(&[a, b, a + 1, a + 1, b, b + 1]);
            }
        }
    }
    // Both index loops are bounded by the same closed grid. Move the
    // buffers directly into FFrames, without filtering and copying every
    // triangle again for each changed tile.
    debug_assert!(indices.iter().all(|&i| (i as usize) < positions.len()));
    let mut grid = Geometry::default();
    grid.positions = positions;
    grid.normals = normals;
    grid.uvs = uvs;
    grid.indices = indices;
    grid.update_bounds();
    grid
}

/// Additional lighting detail in the artist's view. Take the slope of the
/// actual prepared ground, without moving any surface vertices. The scan is
/// constant within each measurement cell, often two or three native sites
/// wide. A separable derivative over five sites avoids lighting the steps
/// between cells. Compute it once per recording, spanning tile boundaries.
pub(super) struct Primer {
    samples: Vec<[f32; 3]>,
    loaded: f32,
    close: Option<CloseUp>,
    weave: Option<Weave>,
}

impl Primer {
    // Model fine crossed fibres inside the larger scanned texture. The
    // alternating over/under term tilts successive crossings in opposite
    // directions. Slight distortion comes from the height of the actual
    // thread bed. The coordinates are absolute even on a cropped take.
    fn thread_slope(x: f32, y: f32, height: f32) -> [f32; 2] {
        use std::f32::consts::PI;
        let (s, u) = (PI * (x + 0.019 * y + 0.91 * height) / 94.).sin_cos();
        let (t, v) = (PI * (y - 0.017 * x - 0.66 * height) / 107.).sin_cos();
        let (a, b) = (u * u, v * v);
        [
            -s * (2. * u + 0.78 * v * (3. * a - b)),
            -t * (2. * v + 0.78 * u * (a - 3. * b)),
        ]
    }

    fn detail(pitch: f32) -> f32 {
        0.068 * ((45. - pitch) / 23.).clamp(0., 1.)
    }

    fn new(ground: &[f32], [w, h]: [usize; 2], [ox, oy]: [usize; 2], pitch: f32) -> Self {
        let oil = appearance::fresh_oil();
        let scale = 0.23 / (32. * pitch);
        // Suppress the finer weave on undersampled recordings.
        let detail = Self::detail(pitch);
        let samples = (0..ground.len())
            .into_par_iter()
            .map(|i| {
                let x = i % w;
                let y = i / w;
                let left = x.saturating_sub(1);
                let right = (x + 1).min(w - 1);
                let up = y.saturating_sub(1);
                let down = (y + 1).min(h - 1);
                let row = |y| {
                    let read = |u: usize| ground[y * w + u];
                    read((x + 2).min(w - 1)) - read(x.saturating_sub(2))
                        + 2. * (read(right) - read(left))
                };
                let col = |x| {
                    let read = |v: usize| ground[v * w + x];
                    read((y + 2).min(h - 1)) - read(y.saturating_sub(2))
                        + 2. * (read(down) - read(up))
                };
                let dx = (row(up) + 2. * row(y) + row(down)) * scale;
                let dz = (col(left) + 2. * col(x) + col(right)) * scale;
                // Smooth boards stay smooth.
                let amplitude = detail * ((dx.abs() + dz.abs()) * 48.).min(1.);
                let [warp, weft] =
                    Self::thread_slope((x + ox) as f32 * pitch, (y + oy) as f32 * pitch, ground[i]);
                [
                    dx + amplitude * warp,
                    dz + amplitude * weft,
                    ground[i] * oil.ground_relief_fraction as f32,
                ]
            })
            .collect();
        Self {
            samples,
            loaded: oil.loaded_depth_um,
            close: None,
            weave: None,
        }
    }

    fn exposed(&self, site: usize, height: f32) -> f32 {
        let datum = self.samples[site][2];
        let coat = ((height - datum) / self.loaded).clamp(0., 1.);
        // Fine grain fills first. At full coverage only the recorded
        // relief of the film determines the lighting normal.
        (1. - coat * coat * (3. - 2. * coat)) / (1. + 36. * coat * coat)
    }

    fn slope(&self, site: usize, height: f32) -> Vec3 {
        let [x, z, _] = self.samples[site];
        // Carry the exposed fraction through the same interpolation.
        vec3(x, 1., z) * self.exposed(site, height)
    }
}

impl Replay {
    /// Restore fine shading on exposed primer in the low-relief oil finish.
    /// Disable when returning from a painter's close-up to a gallery view.
    pub fn set_artist_surface(&mut self, enabled: bool, close: Option<CloseUp>) {
        let origin = self.source_origin();
        let Some(oil) = self.oil.as_mut() else { return };
        let use_scan = enabled && oil.finish == Finish::FreshOilV2;
        let m = &self.archive.manifest;
        if use_scan != oil.primer.is_some() {
            oil.primer = use_scan.then(|| {
                Primer::new(
                    oil.restored.as_deref().unwrap_or(&oil.original),
                    m.canvas_wh,
                    origin,
                    m.pitch_um,
                )
            });
            self.meshes.fill(None);
        }
        if let Some(primer) = &mut oil.primer
            && primer.close != close
        {
            for (entry, region) in self.meshes.iter_mut().zip(&m.regions) {
                if [primer.close, close]
                    .into_iter()
                    .flatten()
                    .any(|area| area.contains(region))
                {
                    *entry = None;
                }
            }
            primer.close = close;
            primer.weave =
                close.and_then(|area| Weave::new(primer, area, m.canvas_wh, origin, m.pitch_um));
        }
    }

    /// Height of the displayed triangles (including the selected ground finish).
    /// Call after building the scene, before loading another sample.
    pub fn surface_at(&self, x: f32, y: f32) -> f32 {
        let [w, h] = self.canvas_wh();
        let u = (x - 0.5).clamp(0., (w - 1) as f32);
        let v = (y - 0.5).clamp(0., (h - 1) as f32);
        let i = (u as usize).min(w - 2);
        let j = (v as usize).min(h - 2);
        let slot = (j / TILE) * (w - 1).div_ceil(TILE) + (i / TILE);
        let region = &self.archive.manifest.regions[slot];
        let [left, top, width, _] = region.vertices;
        let detail = self
            .oil
            .as_ref()
            .and_then(|oil| oil.primer.as_ref())
            .and_then(|p| p.close);
        let k = 1 + usize::from(!self.flat && detail.is_some_and(|area| area.contains(region)));
        let stride = k * (width - 1) + 1 + usize::from(left == 0) + usize::from(left + width == w);
        let (u, v) = (u * k as f32, v * k as f32);
        let x = (u as usize).min(k * (w - 1) - 1);
        let y = (v as usize).min(k * (h - 1) - 1);
        let a =
            (y - k * top + usize::from(top == 0)) * stride + x - k * left + usize::from(left == 0);
        let Some((_, mesh)) = &self.meshes[slot] else {
            return 0.;
        };
        let z = |index: usize| mesh.positions[index].y;
        let (fx, fy) = (u - x as f32, v - y as f32);
        // Use the exact split chosen by the displayed mesh.
        let cell = a - a / stride;
        if mesh.indices[cell * 6 + 2] as usize == a + stride + 1 {
            z(a) * (1. - fx.max(fy))
                + z(a + stride + 1) * fx.min(fy)
                + if fx > fy {
                    z(a + 1) * (fx - fy)
                } else {
                    z(a + stride) * (fy - fx)
                }
        } else if fx + fy <= 1. {
            z(a) * (1. - fx - fy) + z(a + 1) * fx + z(a + stride) * fy
        } else {
            z(a + 1 + stride) * (fx + fy - 1.) + z(a + 1) * (1. - fy) + z(a + stride) * (1. - fx)
        }
    }
}
