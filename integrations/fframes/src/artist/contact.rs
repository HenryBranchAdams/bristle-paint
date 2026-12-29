//! Two scales of indirect visibility. Hairs resting on the ridges block
//! light from the whole room. The raised handle only blocks part of the
//! window. Project both in the raster of the painting, outside the archive.
use super::smooth_edge;
use bristle_relief::Replay;
use fframes::three_d::{Scene, Texture, Vec2, Vec3, vec2};

struct Footprint {
    center: Vec2,
    radius: f32,
    blocked: f32,
    falloff: f32,
}

impl Footprint {
    fn overlaps(&self, start: Vec2, end: Vec2) -> bool {
        (self.center + self.radius).cmpgt(start).all()
            && (self.center - self.radius).cmplt(end).all()
    }
}

// As a lamp approaches grazing, a planar projection becomes ill-conditioned.
// Let the scene's depth-tested directional shadow take over progressively.
pub(crate) fn window_fraction(light: Vec3) -> f32 {
    smooth_edge(light.y - 0.28, 0.13)
}

#[derive(Default)]
pub(super) struct Contact {
    roots: Vec<Footprint>,
    window: Vec<Footprint>,
}

impl Contact {
    /// Sample the lower envelope of a curved lock. As it rises, its angular
    /// size shrinks and its penumbra spreads. All distances are in paint sites.
    pub fn sample(&mut self, replay: &Replay, point: Vec3, radius: f32, opacity: f32) {
        let [w, h] = replay.canvas_wh();
        let pitch = replay.pitch_m();
        let center = vec2(point.x, point.z) / pitch + vec2(w as f32, h as f32) * 0.5;
        let gap = ((point.y - replay.surface_at(center.x, center.y)) / pitch).max(0.);
        if gap >= 2. * radius {
            return;
        }
        let ratio = gap / radius;
        let blocked = opacity * (1. - 0.25 * ratio * ratio) / (1. + 4. * ratio * ratio);
        if blocked >= 1. / 255. {
            self.roots.push(Footprint {
                center,
                radius: radius + gap,
                blocked,
                falloff: 1.08,
            });
        }
    }

    /// Project cross sections on the local tangent plane. A section subtends
    /// less of the window the higher we lift it, right down to zero at infinity.
    pub fn cast(
        &mut self,
        replay: &Replay,
        light: Vec3,
        plane: f32,
        strength: f32,
        sections: &[(Vec3, f32)],
    ) {
        if strength == 0. {
            return;
        }
        let [w, h] = replay.canvas_wh();
        let pitch = replay.pitch_m();
        let project = |(point, radius): (Vec3, f32)| {
            let distance = (point.y - plane).max(0.) / light.y;
            let p = point - light * distance;
            let center = vec2(p.x, p.z) / pitch + vec2(w as f32, h as f32) * 0.5;
            let spread = 1.2 + 0.24 * distance / pitch;
            (center, radius / pitch, spread)
        };
        for pair in sections.windows(2) {
            let (a, r, s) = project(pair[0]);
            let (b, dr, ds) = project(pair[1]);
            let spacing = (0.37 * (r + s).min(dr + ds)).max(1.);
            let steps = (a.distance(b) / spacing).ceil().clamp(1., 64.) as usize;
            for i in 0..=steps {
                let t = i as f32 / steps as f32;
                let width = r + t * (dr - r);
                let blur = s + t * (ds - s);
                let radius = width + blur;
                let core = (width - blur).max(0.) / radius;
                let blocked = strength * (1.25 * width / blur).min(1.);
                if blocked > 1. / 255. {
                    self.window.push(Footprint {
                        center: a.lerp(b, t),
                        radius,
                        blocked,
                        falloff: (1. - core * core).recip(),
                    });
                }
            }
        }
    }

    pub fn shade(&self, scene: &mut Scene, replay: &Replay) {
        if self.roots.is_empty() && self.window.is_empty() {
            return;
        }
        let mut low = Vec2::splat(f32::INFINITY);
        let mut high = -low;
        for p in &self.roots {
            low = low.min(p.center - p.radius);
            high = high.max(p.center + p.radius);
        }
        // UVs of the native mesh are in raster sites, in scanline order.
        // Include neighboring texels so mip filters agree across tile seams.
        let ids: Vec<_> = scene
            .nodes()
            .take(replay.tile_count())
            .filter_map(|(id, node)| {
                let uv = &node.as_mesh()?.geometry.uvs;
                let start = uv.first()?.floor() - 16.;
                let end = uv.last()?.ceil() + 16.;
                let near = start.cmplt(high).all() && end.cmpgt(low).all();
                (near || self.window.iter().any(|p| p.overlaps(start, end)))
                    .then_some((id, start, end, near))
            })
            .collect();
        for (id, start, end, near) in ids {
            let material = scene.get_mut(id).unwrap().material_mut().unwrap();
            let extent = ((end - start) / 16.).ceil() * 16.;
            let step = if material.ao_map.is_some() || (near && (high - low).max_element() < 46.) {
                1.
            } else if near {
                2.
            } else {
                4.
            };
            let width = (extent.x / step) as usize;
            let height = (extent.y / step) as usize;
            let mut pixels = vec![[255_u8; 4]; width * height];
            // A union, not a sum: neighboring hairs hide the same light.
            for p in self
                .roots
                .iter()
                .chain(&self.window)
                .filter(|p| p.overlaps(start, end))
            {
                let c = (p.center - start) / step - 0.5;
                let r = p.radius / step;
                let lo = (c - r).ceil().max(Vec2::ZERO);
                let hi = (c + r).floor() + 1.;
                let inv_r2 = (r * r).recip();
                let x0 = lo.x as usize;
                let x1 = width.min(hi.x as usize);
                if x0 >= x1 {
                    continue;
                }
                for y in lo.y as usize..height.min(hi.y as usize) {
                    let row = &mut pixels[y * width..(y + 1) * width];
                    let center = 1. - (y as f32 - c.y).powi(2) * inv_r2;
                    for (i, pixel) in row[x0..x1].iter_mut().enumerate() {
                        let q = (center - ((x0 + i) as f32 - c.x).powi(2) * inv_r2).max(0.);
                        let q = (q * p.falloff).min(1.);
                        pixel[0] = pixel[0].min((255.5 - 255. * p.blocked * q * q) as u8);
                    }
                }
            }
            // Respect any existing ambient occlusion from the relief. The
            // registered maps and the archive itself stay immutable.
            if let Some(old) = replay.groove_map() {
                let [w, h] = replay.canvas_wh();
                let left = start.x as i32;
                let top = start.y as i32;
                for (y, row) in pixels.chunks_exact_mut(width).enumerate() {
                    let index = (top + y as i32).clamp(0, h as i32 - 1) as usize * w;
                    let source = &old[index..index + w];
                    for (x, pixel) in row.iter_mut().enumerate() {
                        let col = (left + x as i32).clamp(0, w as i32 - 1) as usize;
                        pixel[0] =
                            ((u16::from(pixel[0]) * u16::from(source[col][0]) + 127) / 255) as u8;
                    }
                }
            }
            let mut map =
                Texture::from_rgba8(width as u32, height as u32, pixels.as_flattened(), false);
            map.repeat = extent.recip();
            map.offset = -start * map.repeat;
            material.ao_map = Some(map.into());
        }
    }
}
