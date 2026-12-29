//! A pressed nickel ferrule and a turned, lacquered handle. The brushes
//! share the material textures even when a cut changes the camera.
use super::{Brush, Panel, grain, mottling, section, smooth_edge, tuft};
use bristle_relief::BrushPose;
use fframes::three_d::{
    Camera, Geometry, Material, Node, Quat, Rgb, Texture, Vec2, Vec3, vec2, vec3,
};
use std::{
    f32::consts::TAU,
    sync::{Arc, OnceLock},
};

// Closed rings around Y, from the working end towards the artist. The
// rolled seam shares normals but needs UVs at both ends of the wrap.
fn loft(
    rings: usize,
    sides: usize,
    point: impl Fn(usize, usize, f32) -> (Vec3, Rgb, f32),
) -> Geometry {
    let n = sides + 1;
    let mut positions = Vec::with_capacity(n * rings);
    let mut colors = Vec::with_capacity(n * rings);
    let mut uv = Vec::with_capacity(n * rings);
    let mut indices = Vec::with_capacity((rings - 1) * sides * 6);
    for j in 0..rings {
        for i in 0..n {
            let k = i % sides;
            let (p, color, v) = point(j, k, TAU * k as f32 / sides as f32);
            positions.push(p);
            colors.push(color.0.extend(1.));
            uv.push(vec2(i as f32 / sides as f32, v));
            if j > 0 && i < sides {
                let a = ((j - 1) * n + i) as u32;
                let b = a + 1;
                let next = n as u32;
                indices.extend_from_slice(&[a, a + next, b, b, a + next, b + next]);
            }
        }
    }
    let mut g = Geometry::new(positions, Vec::new(), uv, indices);
    g.colors = colors;
    for ring in g.normals.chunks_exact_mut(n) {
        let normal = (ring[0] + ring[sides]).normalize_or(ring[0]);
        ring[0] = normal;
        ring[sides] = normal;
    }
    g
}

fn nickel() -> &'static Material {
    static NICKEL: OnceLock<Material> = OnceLock::new();
    NICKEL.get_or_init(|| {
        const N: u32 = 512;
        let mut color = Vec::with_capacity((N * N * 4) as usize);
        let mut finish = Vec::with_capacity(color.capacity());
        let mut bump = Vec::with_capacity(color.capacity());
        for y in 0..N {
            for x in 0..N {
                let (u, v) = (x as f32 / N as f32, y as f32 / N as f32);
                let spot = mottling(u, v, 18, 12);
                let tarnish = mottling(u, v, 51, 44);
                let fleck = grain(x + N * y);
                let scratch = mottling(u, v, 417, 11);
                let scuff = mottling(u, v, 9, 487);
                // Old paint catches at the rolled lip. Include narrow runs
                // along the tool and scratches through an earlier colour.
                let run = mottling(u + v * 0.07, v, 112, 9);
                let edge = 0.014
                    + 0.056 * (0.51 * spot + 0.29 * tarnish + 0.2 * fleck)
                    + 0.13 * run.powi(9) * spot;
                let wear = smooth_edge(edge - v, 0.005);
                let dry = wear
                    * smooth_edge(
                        spot + 0.53 * tarnish + 0.31 * fleck + 0.3 * run - 1.12,
                        0.10,
                    );
                let old = Rgb::hex(0x20272a).lerp(Rgb::hex(0x507373), run);
                let light = Rgb::hex(0x724533).lerp(Rgb::hex(0xe6d29b), tarnish);
                let stain = old.lerp(light, smooth_edge(mottling(u, v, 12, 16) - 0.61, 0.18));
                let shine = 0.64 + 0.18 * scratch + 0.11 * scuff + 0.07 * fleck;
                let plate = Rgb::hex(0xe3dfd6).lerp(Rgb::hex(0xb69576), 0.24 * spot);
                let rgb = (plate * shine).lerp(stain, dry).to_srgb8();
                color.extend_from_slice(&[rgb[0], rgb[1], rgb[2], 255]);
                let rough = 0.20 + spot * 0.088 + scuff * 0.05 + fleck * 0.06 + dry * 0.28;
                finish.extend_from_slice(&[
                    0,
                    (255. * rough) as u8,
                    (237. * (1. - dry)) as u8,
                    255,
                ]);
                let du = (scratch - 0.5) * (0.085 + 0.24 * dry) + (spot - 0.5) * 0.048;
                let dv = (scuff - 0.5) * (0.054 + 0.21 * dry) + (tarnish - 0.5) * 0.026;
                bump.extend_from_slice(&[
                    (127.5 * (1. + du)) as u8,
                    (127.5 * (1. + dv)) as u8,
                    255,
                    255,
                ]);
            }
        }
        let mut material =
            Material::metal(Rgb::WHITE, 1.).map(Texture::from_rgba8(N, N, &color, true));
        material.metal_rough_map = Some(Texture::from_rgba8(N, N, &finish, false).into());
        material.normal_map = Some(Texture::from_rgba8(N, N, &bump, false).into());
        material
    })
}

fn varnish() -> &'static Material {
    static VARNISH: OnceLock<Material> = OnceLock::new();
    VARNISH.get_or_init(|| {
        let wood = Texture::from_fn(384, 512, |u, v| {
            let wave = u + 0.004 * (v * TAU + u * 5. * TAU).sin();
            let pore = mottling(wave, v, 311, 23);
            let streak = mottling(wave, v, 55, 3);
            let pores = (1. - pore).powi(5);
            Rgb::WHITE * (0.44 + 0.28 * pore + 0.27 * streak - 0.21 * pores)
        });
        let finish = Texture::from_fn_data(384, 512, false, |u, v| {
            let pore = mottling(u, v, 138, 14);
            let scuff = mottling(u, v, 44, 37);
            let r = 0.29 + 0.125 * scuff + 0.17 * (1. - pore).powi(3);
            [0, (255. * r) as u8, 0, 255]
        });
        let bump = Texture::from_fn_data(384, 512, false, |u, v| {
            let scratch = mottling(u + v * 0.03, v, 240, 15);
            let fleck = mottling(u, v, 130, 253);
            [
                ((scratch - 0.5) * 9. + 127.5) as u8,
                (fleck * 4. + 125.5) as u8,
                255,
                255,
            ]
        });
        let mut material = Material::standard(Rgb::WHITE)
            .map(wood)
            .roughness(1.)
            .clearcoat(0.46);
        material.metal_rough_map = Some(finish.into());
        material.normal_map = Some(bump.into());
        material.clearcoat_roughness = 0.248;
        material
    })
}

const SIDES: usize = 144;

// A tiny reflection probe for brushed metal. Gather over the cone of a
// rough reflection in linear light, fading to the studio beyond the canvas.
impl Panel<'_> {
    fn gather(&self, center: Vec2, blur: f32) -> (Vec3, f32) {
        let edge = center.min(self.size - center).min_element();
        let weight = smooth_edge(edge, blur * 1.4);
        if weight == 0. {
            return (Vec3::ZERO, 0.);
        }
        let mut sum = Vec3::ZERO;
        for v in -1..=1 {
            for u in -1..=1 {
                let uv =
                    (center + vec2(u as f32, v as f32) * blur).clamp(Vec2::ZERO, self.size - 1.);
                sum +=
                    self.rgb(uv.x as usize, uv.y as usize) * if u == 0 && v == 0 { 2. } else { 1. };
            }
        }
        (sum * 0.1, weight)
    }
}

impl Brush {
    // The canvas subtends a moving patch of the studio seen in the sleeve.
    // Replace just that part of the room lighting with returned pigment light.
    // Use the same eye, relief height and grip as the rasterizer. The surface
    // under the cone is broad enough to approximate by its local plane.
    pub(super) fn reflected(
        &self,
        panel: &Panel,
        camera: &Camera,
        rotation: Quat,
        base: Vec3,
        plane: f32,
    ) -> Node {
        const ROWS: usize = 64;
        let g = &self.sleeve.as_mesh().unwrap().geometry;
        let mut color = vec![[0, 0, 0, 255_u8]; ROWS * SIDES];
        let mut visible = vec![[255_u8; 4]; color.len()];
        let stride = SIDES + 1;
        let mut j = 0;
        let mut changed = false;
        for y in 0..ROWS {
            let v = (y as f32 + 0.5) / ROWS as f32;
            while j + 2 * stride < g.uvs.len() && v > g.uvs[j + stride].y {
                j += stride;
            }
            let t = ((v - g.uvs[j].y) / (g.uvs[j + stride].y - g.uvs[j].y)).clamp(0., 1.);
            for i in 0..SIDES {
                let k = j + i;
                let sample = |p: &[Vec3]| {
                    let top = p[k] + p[k + 1];
                    let bottom = p[k + stride] + p[k + stride + 1];
                    rotation * top.lerp(bottom, t) * 0.5
                };
                let point = base + sample(&g.positions);
                let normal = sample(&g.normals).normalize_or_zero();
                let incoming = if camera.ortho_height.is_some() {
                    camera.forward()
                } else {
                    (point - camera.position).normalize_or_zero()
                };
                let facing = -normal.dot(incoming);
                if facing < -0.08 {
                    continue;
                }
                let ray = incoming
                    .reflect(normal)
                    .lerp(normal, 0.085)
                    .normalize_or_zero();
                if ray.y >= -0.025 {
                    continue;
                }
                let distance = (plane - point.y).min(0.) / ray.y;
                let hit = point + distance * ray;
                let uv = panel.site(hit);
                let (rgb, covered) =
                    panel.gather(uv, 1. + 0.205 * distance / panel.replay.pitch_m());
                let weight = covered
                    * smooth_edge(-ray.y - 0.16, 0.13)
                    * smooth_edge(v - 0.06, 0.06)
                    * (0.49 + 0.51 * smooth_edge(facing - 0.20, 0.19));
                if weight < 0.004 {
                    continue;
                }
                changed = true;
                let index = y * SIDES + i;
                visible[index][0] = (255.5 - 255. * 0.74 * weight) as u8;
                let [r, g, b] = (rgb * (255. * weight)).to_array().map(|c| (c + 0.5) as u8);
                color[index] = [r, g, b, 255];
            }
        }
        let mut sleeve = self.sleeve.clone();
        if changed {
            let texture = |pixels: &[[u8; 4]]| {
                Texture::from_rgba8(SIDES as u32, ROWS as u32, pixels.as_flattened(), false)
            };
            let material = sleeve.material_mut().unwrap();
            material.ao_map = Some(texture(&visible).into());
            material.emissive_map = Some(texture(&color).into());
            material.emissive = Rgb::WHITE * 0.32;
        }
        sleeve
    }

    pub(super) fn new(pose: &BrushPose, pitch: f32, span: f32) -> Self {
        let w = pitch * pose.width;
        let flat = pose.head == "flat"
            || pose.head.starts_with("oil-flat")
            || pose.head.starts_with("rake");
        let round = pose.head.starts_with("round")
            || pose.head.starts_with("mop")
            || pose.head.starts_with("liner");
        let fan = pose.head.starts_with("fan");
        let lip = if round {
            [w * 0.405; 2]
        } else if fan {
            [w * 0.24, w * 0.09]
        } else {
            [w * 0.48, w * if flat { 0.113 } else { 0.22 }]
        };
        // Give a very fine writing tip a full-size barrel to hold.
        let r = (w * if round { 0.43 } else { 0.245 }).clamp(0.0165 * span, 0.068 * span);
        let length = (w * if pose.head.starts_with("liner") {
            5.2
        } else if round {
            2.45
        } else if fan {
            1.15
        } else {
            1.32
        })
        .max(r * 3.8);
        let collar = (w * 1.15).max(5.7 * r);
        let mut hardware = Vec::new();

        // Swaged nickel ferrule, rolled lip and two recessed crimp lines.
        let profile = [
            (0., 0., 0.945),
            (0.003, 0., 1.008),
            (0.013, 0., 1.018),
            (0.023, 0., 1.),
            (0.12, 0.06, 1.),
            (0.43, 0.5, 1.),
            (0.66, 0.92, 1.),
            (0.72, 1., 1.),
            (0.768, 1., 1.),
            (0.778, 1., 0.966),
            (0.789, 1., 0.956),
            (0.801, 1., 1.),
            (0.851, 1., 1.),
            (0.863, 1., 0.96),
            (0.874, 1., 0.96),
            (0.886, 1., 1.),
            (0.974, 1., 1.),
            (0.983, 1., 1.018),
            (0.996, 1., 1.018),
            (1., 1., 0.94),
        ];
        let sleeve = loft(profile.len(), SIDES, |j, i, a| {
            let (t, f, k) = profile[j];
            let (x, z) = section(a, flat);
            let band = if k < 0.99 { 0.45 } else { 1. };
            // Small waviness in the pressed side, fading at the rolled ends.
            let k = k * (1. + 0.0028 * (a * 12. + t * 4.).sin() * (t * 0.5 * TAU).sin());
            (
                vec3(
                    (x * lip[0] * (1. - f) + a.cos() * r * f) * k,
                    collar * t,
                    (z * lip[1] * (1. - f) + a.sin() * r * f) * k,
                ),
                Rgb::WHITE * (band * (0.93 + 0.07 * grain(i as u32))),
                0.012 + 0.976 * t,
            )
        });
        // A different part of the wrap faces the viewer on each tool.
        // Only change the transforms. The texels and mip chains are shared.
        let mut steel = nickel().clone();
        let seed = pose
            .name
            .bytes()
            .fold(0_u32, |k, b| k.wrapping_mul(31).wrapping_add(b.into()));
        for map in [
            &mut steel.map,
            &mut steel.metal_rough_map,
            &mut steel.normal_map,
        ]
        .into_iter()
        .flatten()
        {
            Arc::make_mut(map).offset.x = grain(seed);
        }
        let sleeve = Node::mesh(sleeve, steel);
        let handle = [
            (-0.12, 0.96),
            (0.15, 0.97),
            (0.68, 1.01),
            (1.35, 1.075),
            (2.35, 1.12),
            (3.9, 1.14),
            (6.0, 1.13),
            (9.0, 1.06),
            (14., 0.96),
            (24., 0.8),
            (56., 0.6),
            (94., 0.38),
        ];
        let (dark, light) = if round {
            (0x0d1013, 0x253942)
        } else if flat {
            (0x220e09, 0x852f16)
        } else {
            (0x3c1e0e, 0xba6a2c)
        };
        let lacquer = loft(handle.len(), 96, |j, i, a| {
            let (y, radius) = handle[j];
            let honey = grain(i as u32 + 25) * 0.32 + 0.42 * (a * 5. + y * 0.21).sin().powi(2);
            (
                vec3(a.cos() * radius * r, collar + y * r, a.sin() * radius * r),
                Rgb::hex(dark).lerp(Rgb::hex(light), honey),
                y / 12.,
            )
        });
        hardware.push(Node::mesh(lacquer, varnish().clone()));
        for (at, thickness, radius) in [(1.35, 0.13, 1.087), (1.62, 0.046, 1.1)] {
            let band = Geometry::cylinder(radius * r, radius * r, thickness * r, 96);
            hardware.push(Node::mesh(band, Material::metal(0xd4ac69, 0.39)).at(
                0.,
                collar + at * r,
                0.,
            ));
        }
        Self {
            sleeve,
            hardware,
            width: w,
            lip,
            collar,
            radius: r,
            length,
            tuft: tuft::Tuft::new(pose, flat, round, span / pitch),
        }
    }
}
