//! Relief of the ground below the resolution of a coarse recording.
//! A magnified shot can resolve extra weft and warp on the half-site
//! vertices. Precompute the slopes once, in the coordinates of the
//! painting, for the same bounded area as the fine mesh.
use super::{CloseUp, Primer, appearance};
use fframes::{
    rayon::prelude::*,
    three_d::{Vec3, vec3},
};

pub(super) struct Weave {
    left: usize,
    top: usize,
    stride: usize,
    threads: Vec<[i8; 2]>,
}
const STEPS: f32 = 500.;

impl Weave {
    pub(super) fn new(
        primer: &Primer,
        area: CloseUp,
        [w, h]: [usize; 2],
        [ox, oy]: [usize; 2],
        pitch: f32,
    ) -> Option<Self> {
        // Denser studies already resolve the weave with the native mesh.
        let gain = Primer::detail(0.5 * pitch) - Primer::detail(pitch);
        if gain <= 0. {
            return None;
        }
        let ground_scale = (appearance::fresh_oil().ground_relief_fraction as f32).recip();
        let stride = 2 * (area.right - area.left) + 1;
        let rows = 2 * (area.bottom - area.top) + 1;
        let threads = (0..stride * rows)
            .into_par_iter()
            .map(|i| {
                let u = 2 * area.left + i % stride;
                let v = 2 * area.top + i / stride;
                // Fade at the join to a coarser tile, including its shared
                // vertices. At the outer edge there is no join.
                if ((i % stride == 0 && area.left != 0)
                    || (i % stride == stride - 1 && area.right != w - 1))
                    || ((i < stride && area.top != 0)
                        || (i >= stride * (rows - 1) && area.bottom != h - 1))
                {
                    return [0; 2];
                }
                let site = v / 2 * w + u / 2;
                let row = |j: usize| {
                    let a = Vec3::from(primer.samples[j]);
                    if u.is_multiple_of(2) {
                        a
                    } else {
                        0.5 * (a + Vec3::from(primer.samples[j + 1]))
                    }
                };
                let value = if v.is_multiple_of(2) {
                    row(site)
                } else {
                    0.5 * (row(site) + row(site + w))
                };
                let amp = gain * STEPS * ((value.x.abs() + value.y.abs()) * 48.).min(1.);
                if amp == 0. {
                    return [0; 2];
                }
                let x = (0.5 * u as f32 + ox as f32) * pitch;
                let y = (0.5 * v as f32 + oy as f32) * pitch;
                let [a, b] = Self::spun(x, y, value.z * ground_scale);
                [(a * amp).round() as i8, (b * amp).round() as i8]
            })
            .collect();
        Some(Self {
            left: 2 * area.left,
            top: 2 * area.top,
            stride,
            threads,
        })
    }

    pub(super) fn slope(&self, u: usize, v: usize) -> Vec3 {
        let [a, b] = self.threads[(v - self.top) * self.stride + (u - self.left)];
        vec3(f32::from(a), 0., f32::from(b)) / STEPS
    }

    // Slight sideways movement of each spun yarn. Slubs run mostly along
    // one thread. The measured surface distorts both systems in the same
    // material coordinates, including on captures that start mid-panel.
    fn spun(x: f32, y: f32, ground: f32) -> [f32; 2] {
        let width = |a: f32, b: f32| {
            let mut k = (a as u32).wrapping_mul(0xe618223d) ^ (b as u32).wrapping_mul(0x9e3779b9);
            k ^= k >> 15;
            k = k.wrapping_mul(0x2c1b3c6d);
            k ^= k >> 12;
            (k >> 8) as f32 / 8388608. - 1.
        };
        let a = (0.0061 * x - 0.0021 * y + 1.52).sin();
        let b = (0.0030 * x + 0.0057 * y).sin();
        let c = (0.0145 * x + 0.0017 * y - 2.1).sin();
        let d = (0.0022 * x - 0.0117 * y + 0.86).sin();
        let u = x + 18. * a + 10. * c + 6. * d;
        let v = y + 19. * b + 9. * d + 5. * c;
        let [warp, weft] = Primer::thread_slope(u, v, ground);
        let one = width((u / 94. + 2.5).floor(), y / 267.);
        let two = width((v / 107. + 2.5).floor(), x / 283.);
        let fleck = width(x / 19., y / 19.);
        [
            warp * (0.73 + 0.24 * b + 0.27 * one) + 0.36 * fleck,
            weft * (0.69 - 0.24 * a + 0.29 * two) + 0.37 * width(y / 18., x / 17.),
        ]
    }
}
