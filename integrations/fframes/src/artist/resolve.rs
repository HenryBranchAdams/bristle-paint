//! On a dense, tilted mesh the multisample centroid derivatives can give a
//! reversed face at a single pixel. A lit render then contains isolated dark
//! points even on uniform primer. Reject only outliers with a smooth ring,
//! matching chromaticity and locally uniform underlying pigment.
use super::Artist;
use fframes::{
    rayon::prelude::*,
    three_d::{Camera, Pixels, Scene, Texture, Vec2, vec2},
};

use std::sync::Arc;

type Pixel = [u8; 4];

fn isolated(p: &[Pixel], i: usize, w: usize) -> Option<Pixel> {
    let ring = [
        i - w - 1,
        i - w,
        i - w + 1,
        i - 1,
        i + 1,
        i + w - 1,
        i + w,
        i + w + 1,
    ];
    let mut mean = [255; 4];
    for c in 0..3 {
        let mut lo = 255;
        let mut hi = 0;
        let mut sum = 0_u16;
        for j in ring {
            lo = lo.min(p[j][c]);
            hi = hi.max(p[j][c]);
            sum += u16::from(p[j][c]);
        }
        if hi - lo > 12 {
            // A smooth gradient along a thread can span more than twelve
            // codes. Opposite pairs should still give the same midpoint.
            if hi - lo > 28 {
                return None;
            }
            let pairs =
                [0, 1, 2, 3].map(|j| u16::from(p[ring[j]][c]) + u16::from(p[ring[7 - j]][c]));
            let low = *pairs.iter().min().unwrap();
            let high = *pairs.iter().max().unwrap();
            if high - low > 10 {
                return None;
            }
        }
        mean[c] = ((sum + 4) / 8) as u8;
    }
    let ratio = (p[i][1] as f32 + 14.) / (mean[1] as f32 + 14.);
    if !(0.55..0.95).contains(&ratio) {
        return None;
    }
    for c in [0, 2] {
        if ((mean[c] as f32 + 14.) * ratio - (p[i][c] as f32 + 14.)).abs() > 15. {
            return None;
        }
    }
    Some(mean)
}

/// Keep only pigment textures and their native extents for the final
/// visibility test. The decoder may already be on the following stroke.
struct Tile {
    start: Vec2,
    end: Vec2,
    map: Arc<Texture>,
}

pub(crate) struct Pigment {
    tiles: Vec<Tile>,
    raster: [usize; 2],
    pitch: f32,
}

fn uniform(tiles: &[Tile], uv: Vec2) -> bool {
    for tile in tiles {
        if uv.cmplt(tile.start).any() || uv.cmpgt(tile.end).any() {
            continue;
        }
        let map = &tile.map;
        let center = map.sample(uv);
        return [Vec2::X, Vec2::Y, -Vec2::X, -Vec2::Y]
            .iter()
            .all(|step| (center - map.sample(uv + *step)).abs().max_element() < 0.028);
    }
    false
}

impl Artist {
    pub(crate) fn pigment(&self, scene: &Scene) -> Pigment {
        let tiles = scene
            .nodes()
            .take(self.tiles)
            .filter(|(_, n)| n.visible)
            .filter_map(|(_, n)| {
                let mesh = n.as_mesh()?;
                let uv = &mesh.geometry.uvs;
                Some(Tile {
                    start: *uv.first()?,
                    end: *uv.last()?,
                    map: mesh.material.map.clone()?,
                })
            })
            .collect();
        Pigment {
            tiles,
            raster: self.raster,
            pitch: self.pitch,
        }
    }
}

impl Pigment {
    pub(crate) fn resolve(&self, camera: &Camera, pixels: &mut Pixels) {
        let (w, h) = (pixels.width as usize, pixels.height as usize);
        if w < 3 || h < 3 {
            return;
        }
        let plane = camera.target.y;
        let right = camera.right();
        let up = camera.up_vector();
        let scale = camera
            .ortho_height
            .unwrap_or_else(|| 2. * (camera.fov.to_radians() * 0.5).tan())
            / h as f32;
        let offset = vec2(self.raster[0] as f32, self.raster[1] as f32) * 0.5;
        let p = pixels.rgba.as_chunks_mut::<4>().0;
        // Check the recorded color near the projection onto the panel.
        // Collect first, so no repaired pixel influences a neighbor.
        let repairs: Vec<_> = (1..h - 1)
            .into_par_iter()
            .fold(Vec::new, |mut out, y| {
                let row = y * w;
                for i in row + 1..row + w - 1 {
                    let threshold = p[i][1].saturating_add(13);
                    if p[i - 1][1].min(p[i + 1][1]) <= threshold {
                        continue;
                    }
                    let Some(mean) = isolated(p, i, w) else {
                        continue;
                    };
                    out.push((i, mean));
                }
                out
            })
            .flatten()
            .collect();
        for (i, color) in repairs {
            let dx = (i % w) as f32 + 0.5 - w as f32 * 0.5;
            let dy = h as f32 * 0.5 - (i / w) as f32 - 0.5;
            let shift = (right * dx + up * dy) * scale;
            let (eye, ray) = if camera.ortho_height.is_some() {
                (camera.position + shift, camera.forward())
            } else {
                (camera.position, camera.forward() + shift)
            };
            let a = eye + ray * ((plane - eye.y) / ray.y);
            if uniform(&self.tiles, offset + vec2(a.x, a.z) / self.pitch) {
                p[i] = color;
            }
        }
    }
}
