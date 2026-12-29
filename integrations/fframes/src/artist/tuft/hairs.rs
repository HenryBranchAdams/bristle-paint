//! One mesh per tuft. The body, free strands and wet locks are generated
//! in that order and share a single material and index buffer.
use super::{Grip, Panel, Path, Tuft, grain, smooth_edge};
use fframes::three_d::{
    Camera, Geometry, Material, Node, Quat, Rgb, Texture, Vec2, Vec3, Vec4, vec2,
};
use std::{f32::consts::TAU, ops::Range, sync::OnceLock};

const BODY: [f32; 20] = [
    0., 0.0035, 0.009, 0.016, 0.024, 0.050, 0.085, 0.13, 0.18, 0.24, 0.3, 0.36, 0.42, 0.48, 0.54,
    0.61, 0.69, 0.79, 0.9, 1.,
];
const STEPS: usize = 12;
const LOCK: [f32; 14] = [
    0., 0.0018, 0.0035, 0.005, 0.007, 0.010, 0.014, 0.019, 0.026, 0.043, 0.102, 0.164, 0.25, 0.36,
];
const SIDES: usize = 10;
// The fine flag splits off along the first eleven rings of a lock, then
// disappears back inside the tuft.
const FLAG: usize = 11;

// The V coordinate follows the oil line, so the specular highlight follows
// the pigment as the brush runs out. U runs around the ferrule. Mipmapping
// keeps individual hair streaks from sparkling when they get subpixel.
fn hair_material() -> &'static Material {
    static HAIR: OnceLock<Material> = OnceLock::new();
    HAIR.get_or_init(|| {
        let streaks = Texture::from_fn(1536, 128, |u, v| {
            let clump = grain((u * 128.) as u32);
            let i = (u * 1536. + 2. * (9. * v + 2. * clump).sin() + 2.) as u32;
            let stria = 0.30 + 0.56 * grain(i + 7) + 0.14 * clump;
            let opacity = 0.28 + 0.72 * smooth_edge(v - 0.45, 0.13);
            Rgb::WHITE * (1. - opacity * (1. - stria))
        });
        let roughness = Texture::from_fn_data(256, 128, false, |u, v| {
            let dry = smooth_edge(v - 0.45, 0.072);
            let r = 0.272 + 0.365 * dry + 0.093 * grain((u * 256.) as u32);
            [0, (255. * r) as u8, 0, 255]
        });
        let mut m = Material::standard(Rgb::WHITE).roughness(1.).map(streaks);
        m.metal_rough_map = Some(roughness.into());
        m
    })
}

/// A single indexed mesh for the whole tuft, including the loose hairs.
/// Avoid a mesh allocation, normal pass and draw call for every hair.
pub(super) struct Hairs {
    strands: Range<usize>,
    splits: Vec<Range<usize>>,
    points: Vec<Vec3>,
    colors: Vec<Vec4>,
    uv: Vec<Vec2>,
    triangles: Vec<u32>,
}

pub(super) struct Lock {
    pub tip: Vec3,
    pub radius: f32,
    pub id: u32,
    pub u: f32,
}

impl Hairs {
    pub(super) fn new(tuft: &Tuft, paths: &[Path], locks: usize, grip: &Grip, size: f32) -> Self {
        // Each closed body repeats its seam. Every second path adds a thin
        // four-sided strand. Reserve the whole mesh before writing vertices.
        let vertices = (paths.len() + tuft.teeth) * BODY.len()
            + paths.len().div_ceil(2) * 4 * (STEPS + 1)
            + locks * (SIDES * LOCK.len() + 4 * FLAG);
        let mut hair = Self {
            strands: 0..0,
            splits: Vec::with_capacity(locks),
            points: Vec::with_capacity(vertices),
            colors: Vec::with_capacity(vertices),
            uv: Vec::with_capacity(vertices),
            triangles: Vec::with_capacity(vertices * 6),
        };
        for (tooth, bundle) in paths.chunks_exact(tuft.sides).enumerate() {
            hair.body(bundle, tooth, tuft.teeth);
        }
        let first = hair.points.len();
        for i in (0..paths.len()).step_by(2) {
            hair.strand(&paths[i], i, grip, size, i as f32 / paths.len() as f32);
        }
        hair.strands = first..hair.points.len();
        hair
    }

    fn vertex(&mut self, point: Vec3, color: Rgb, u: f32, v: f32) {
        self.points.push(point);
        self.colors.push(color.0.extend(1.));
        self.uv.push(vec2(u, v));
    }

    fn connect(&mut self, columns: usize, rows: usize, seam: bool) {
        let start = self.points.len() - columns * rows;
        let n = columns as u32;
        for j in 0..rows - 1 {
            let row = (start + j * columns) as u32;
            for i in 0..columns - usize::from(seam) {
                let a = row + i as u32;
                let b = if i + 1 == columns { row } else { a + 1 };
                self.triangles
                    .extend_from_slice(&[a, a + n, b, b, a + n, b + n]);
            }
        }
    }

    // Sample more closely near the point where the heel lifts off the
    // canvas. Duplicate the closing vertex for the wrapped texture seam.
    fn body(&mut self, paths: &[Path], tooth: usize, teeth: usize) {
        let sides = paths.len();
        let start = self.points.len() as u32;
        for t in BODY {
            for (i, path) in paths.iter().chain(paths.first()).enumerate() {
                let u = (tooth as f32 + i as f32 / sides as f32) / teeth as f32;
                let (color, v) = path.finish(t);
                let p = path.point(t) + path.wick * (1. - t * 24.).max(0.).powi(3);
                self.vertex(p, color, u, v);
            }
        }
        self.connect(sides + 1, BODY.len(), true);
        // Join the two sides of the wet edge. Its underside is visible
        // while the brush turns in the air.
        for i in 0..sides as u32 / 2 {
            let a = start + i;
            let b = start + sides as u32 - i;
            self.triangles
                .extend_from_slice(&[a, a + 1, b, b, a + 1, b - 1]);
        }
    }

    fn strand(&mut self, path: &Path, index: usize, basis: &Grip, width: f32, u: f32) {
        let id = index as u32;
        let flag = grain(id + 841).powi(5);
        let bow = width * (0.003 + flag * (0.048 + 0.056 * basis.force));
        let thickness = width * (0.0009 + grain(id + 38) * 0.0015);
        let tangent = basis.shaft.cross(path.radial);
        let split = tangent * ((grain(id + 869) - 0.5) * width * 0.115);
        let end = (path.tip - path.toe).normalize_or(-basis.shaft);
        let splay = (end * (0.012 + 0.036 * flag) + path.radial * (0.04 * flag)) * width;
        let tint = 0.57 + grain(id + 47) * 0.86;
        let phase = TAU * grain(id + 391);
        let (sn, cs) = phase.sin_cos();
        let a = basis.wide * cs + basis.narrow * sn;
        let b = basis.narrow * cs - basis.wide * sn;
        for j in 0..=STEPS {
            let t = j as f32 / STEPS as f32;
            let s = 1. - t;
            let point = path.point(t)
                + (path.radial * bow + split * (t - 0.5)) * (6. * t * s * s)
                + splay.with_y(0.) * s.powi(6)
                + Vec3::Y * (width * 0.023 * flag * s.powi(4));
            let radius = thickness * (0.26 + 5. * t).min(1.) * (1. - t.powi(7));
            let (color, v) = path.finish(t);
            for n in [a, b, -a, -b] {
                self.vertex(point + radius * n, color * tint, u, v);
            }
        }
        self.connect(4, STEPS + 1, false);
    }

    /// Oil gathers neighboring tips into rounded locks. They part at the
    /// working edge and disappear inside the tuft just below the heel.
    pub(super) fn lock(&mut self, path: &Path, basis: &Grip, lock: Lock, panel: &Panel) {
        let Lock { tip, radius, id, u } = lock;
        let tangent = path.radial.cross(basis.shaft);
        // Two small groups of flags meet in the middle of a wet lock.
        // A shallow groove parts their highlights. Its orientation is fixed
        // to the hair, so a roll of the brush carries it around the shaft.
        let tint = 0.76 + 0.32 * grain(id + 211);
        let (sn, cs) = ((grain(id + 3041) - 0.5) * 1.85).sin_cos();
        let a = path.radial * cs + tangent * sn;
        let b = tangent * cs - path.radial * sn;
        let fork = 0.62 + 0.28 * grain(id + 741);
        let ring: [(Vec3, f32, f32); SIDES] = [
            (0.46, 0.),
            (0.69, 0.54),
            (0.25, 1.02),
            (-0.44, 0.91),
            (-0.68, 0.42),
            (-0.49, 0.),
            (-0.65, -0.54),
            (-0.30, -1.07),
            (0.41, -1.01),
            (0.73, -0.51),
        ]
        .map(|(x, y): (f32, f32)| {
            (
                a * x + b * y,
                y,
                if y == 0. {
                    0.74
                } else if y < 0. {
                    0.91
                } else {
                    1.
                },
            )
        });
        let crown = (path.radial + Vec3::Y * (0.62 * path.contact)).normalize_or(path.radial);
        let delta = tip - path.tip;
        let cap = smooth_edge(path.oil - 0.1, 0.08);
        let seated = path.contact * (0.48 + 0.52 * basis.force);
        let wet = smooth_edge(path.oil - 0.13, 0.11) * seated;
        // Close to the panel, a loaded lock flattens across the pull and
        // leaves a turned lip of oil. The film can only reach the plane
        // while the end is actually within one lock radius of the surface.
        let gap = tip.y - panel.height(tip);
        let seat = wet * (1. - smooth_edge(gap / radius.max(1e-9) - 0.45, 0.56));
        let along = (path.tip - path.toe).with_y(0.).normalize_or(-basis.wide);
        let turn = Quat::from_rotation_arc(basis.shaft, -along);
        let toward = (0.67 + 1.12 * grain(id + 283) + 0.33 * fork) * radius;
        let under = if seat > 0. {
            panel.pigment(tip + along * toward)
        } else {
            path.wet
        };
        let separated = grain(id + 8001);
        let phase = (grain(id + 373) * 2. - 1.) * 2.1;
        let (sin, cos) = phase.sin_cos();
        let split = (a * cos + b * sin).normalize_or(path.radial);
        let cross = b * cos - a * sin;
        let extension = radius * (0.18 + 1.85 * separated);
        let out = radius * (0.70 + 1.43 * separated) * (1. - 0.39 * cap + 0.32 * basis.force);
        let mut ends = [(Vec3::ZERO, 0., Rgb::BLACK, 0.); FLAG];
        for (j, t) in LOCK.into_iter().enumerate() {
            let s = 1. - t / LOCK[LOCK.len() - 1];
            let mut p = path.point(t)
                + delta * (s * s)
                + path.radial * radius * (0.16 * s - 1.23 * (1. - s));
            let foot = seat * (1. - smooth_edge(t - 0.017, 0.016));
            if foot > 0. {
                let reach = (1. - t * 44.).max(0.);
                p += along * (toward * foot * reach);
                let y = panel.height(p) + radius * (-0.22 + 0.62 * (1. - reach.powi(2)));
                p.y += (y - p.y) * foot;
            }
            let swell = 89. * t * (1. - 10. * t).max(0.).powi(3) * cap;
            p += crown * (radius * 0.91 * swell * fork * (1. - 0.73 * foot));
            let cut = (t * 54.).min(1.);
            let fullness = (t * 19.).min(1.);
            let r = radius * ((cut * s).sqrt() * (0.69 + 0.31 * fullness) + swell * 0.29);
            let (color, v) = path.finish(t);
            let toe = smooth_edge(t - 0.005, 0.005);
            let side = r * (1. - 0.19 * seated) + radius * foot * toe * (0.21 + 0.46 * fork);
            let depth = r * (1. - 0.57 * foot) + radius * foot * toe * 0.23;
            let drag = along * (1. - fork) * (radius * foot);
            if let Some(end) = ends.get_mut(j) {
                let fall = (1. - t / 0.13).powi(2);
                let dir = split.lerp(turn * split, foot * 0.7);
                let mut c = p
                    + dir * (out * fall + 0.31 * side)
                    + along * extension * (1. - t * 12.).max(0.).powi(3);
                let hair =
                    radius * (0.19 + 0.17 * grain(id + 1803)) * toe * (1. - t / 0.11).max(0.);
                if foot > 0. {
                    c.y += (panel.height(c) + hair * 0.8 - c.y) * foot;
                }
                *end = (c, hair, color * (0.54 + 0.38 * fork), v);
            }
            for (normal, across, shade) in ring {
                let n = normal.lerp(turn * normal, foot * 0.84);
                let offset = (n * side).with_y(n.y * depth) + drag * across;
                let return_light = (0.24 - 0.14 * n.y) * (1. - 36. * t).max(0.) * seat;
                let face =
                    color.lerp(under * 0.66, return_light) * (1. - foot * (0.31 - 0.25 * n.y));
                self.vertex(p + offset, face * (tint * shade), u + across * 0.004, v);
            }
        }
        self.connect(ring.len(), LOCK.len(), false);
        let start = self.points.len();
        for &(c, hair, color, v) in &ends {
            for n in [cross, split, -cross, -split] {
                self.vertex(c + n * hair, color, u + 0.003, v);
            }
        }
        self.connect(4, ends.len(), false);
        self.splits.push(start..self.points.len());
    }

    pub(super) fn mesh(self, camera: &Camera, height: u32) -> Node {
        // The ring builders emit complete, local triangles. Keep the
        // original index buffer all the way through to the GPU upload.
        debug_assert!(
            self.triangles
                .iter()
                .all(|&i| (i as usize) < self.points.len())
        );
        let mut g = Geometry::default();
        g.positions = self.points;
        g.colors = self.colors;
        g.uvs = self.uv;
        g.indices = self.triangles;
        g.compute_vertex_normals();
        shade_strands(&mut g, self.strands, camera, height);
        for range in self.splits {
            shade_strands(&mut g, range, camera, height);
        }
        g.update_bounds();
        Node::mesh(g, hair_material().clone())
    }
}

// A filament narrower than a pixel presents the whole lit half of its
// cylinder at once. Average the four normals by visible projected area,
// returning to the actual wall normal as the lens resolves the diameter.
// Preserve the full strand geometry for depth, silhouettes and shadows.
fn shade_strands(g: &mut Geometry, strands: Range<usize>, camera: &Camera, height: u32) {
    let back = -camera.forward();
    for i in strands.step_by(4) {
        let a = g.positions[i];
        let b = g.positions[i + 2];
        let p = (a + b) * 0.5;
        let diameter = camera.pixel_size(p, a.distance(b), height as f32);
        let blend = 0.93 * smooth_edge(2.4 - diameter, 1.6);
        if blend <= 0. {
            continue;
        }
        let v = if camera.ortho_height.is_some() {
            back
        } else {
            (camera.position - p).normalize_or(back)
        };
        let ring = &mut g.normals[i..i + 4];
        let n = ring
            .iter()
            .map(|&n| n * n.dot(v).max(0.))
            .sum::<Vec3>()
            .normalize_or(v);
        // The diffuse cosine averaged across the projected half-cylinder
        // is pi/4 for light along this mean normal. Leave some isotropic
        // fill and do not change coverage.
        let diffuse = 1. - 0.84 * (1. - TAU / 8.) * blend;
        for (normal, color) in ring.iter_mut().zip(&mut g.colors[i..i + 4]) {
            *normal = normal.lerp(n, blend).normalize_or(n);
            *color = (*color * diffuse).with_w(1.);
        }
    }
}
