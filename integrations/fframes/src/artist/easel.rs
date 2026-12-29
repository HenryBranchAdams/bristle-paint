//! The easel and the wall sit at different depths below the ground. The
//! support follows the physical size of the recorded canvas.
use super::{grain, mottling, smooth_edge};
use bristle_relief::Replay;
use fframes::three_d::{Geometry, Material, Node, Rgb, Texture, vec2, vec4};
use std::{f32::consts::TAU, sync::OnceLock};

pub(super) const SHADE: u32 = 0x191c1b;

fn wall(x: f32, z: f32, span: f32) -> Node {
    static WALL: OnceLock<Material> = OnceLock::new();
    let wall = WALL.get_or_init(|| {
        let texture = Texture::from_fn(768, 768, |u, v| {
            let (x, y) = ((u - 0.5) * 6., (v - 0.5) * 6.);
            let pane = |n: f32, extent: f32| smooth_edge(extent - n.abs(), 0.125);
            let light = pane(x + 1.04 - 0.24 * y, 0.72)
                * pane(y + 0.54, 0.97)
                * (1. - 0.72 * pane(x + 1.0 - 0.24 * y, 0.065))
                * (1. - 0.76 * pane(y + 0.39, 0.075));
            let value = (0.41 - 0.22 * x - 0.53 * y + 0.04 * (x * 4. + y).sin()).clamp(0., 1.);
            let shadow = Rgb::hex(SHADE);
            let shade = shadow.lerp(Rgb::hex(0x555a50), value);
            let plaster = grain((u * 768.) as u32 + ((v * 768.) as u32) * 768);
            let day = shade.lerp(Rgb::hex(0xaaa186), 0.59 * light) * (0.947 + 0.106 * plaster);
            shadow.lerp(day, smooth_edge(2.25 - x.abs().max(y.abs()), 0.69))
        });
        Material::unlit(Rgb::WHITE).map(texture)
    });
    Node::mesh(Geometry::plane(6. * x, 6. * z), wall.clone())
        .rotate_x(-0.25 * TAU)
        .at(0., -0.57 * span, 0.)
        .shadows(false, false)
}

// Sparse overlapping passes across the ledge, with a broken dry edge.
// The lines trail along the wood as if wiped off with the side of a rag.
fn smears(u: f32, v: f32, fibre: f32, noise: f32, mut tint: Rgb) -> Rgb {
    for (i, (left, middle, width, angle, depth, paint)) in [
        (0.017, 0.12, 0.076, -0.06, 0.095, 0x232518),
        (0.047, 0.04, 0.026, 0.17, 0.110, 0xd9c496),
        (0.063, 0.13, 0.041, -0.075, 0.066, 0xbd5d29),
        (0.188, 0.03, 0.082, 0.07, 0.09, 0x253a39),
        (0.233, 0.02, 0.022, 0.11, 0.30, 0x938c68),
        (0.297, 0.16, 0.12, -0.11, 0.085, 0x252a2c),
        (0.324, 0.19, 0.033, -0.09, 0.064, 0xab986d),
        (0.525, 0.12, 0.042, -0.05, 0.20, 0x142c39),
        (0.536, 0.12, 0.078, 0.02, 0.10, 0x5a7675),
        (0.705, 0.10, 0.067, 0.03, 0.16, 0xb59466),
        (0.773, 0.05, 0.12, 0.18, 0.21, 0x341e19),
        (0.799, 0.12, 0.023, 0.045, 0.15, 0xdbc797),
        (0.913, 0.06, 0.083, -0.04, 0.13, 0x183844),
        (0.937, 0.09, 0.042, 0.09, 0.17, 0x918f77),
    ]
    .into_iter()
    .enumerate()
    {
        let t = (u - left) / width;
        if !(0.0..1.0).contains(&t) {
            continue;
        }
        let lane = v - middle - angle * t;
        let stripe = mottling(t + i as f32 * 0.2, lane, 3, 58);
        let gaps = mottling(t, v, 13, 19);
        let edge = lane.abs() / depth;
        let load = 0.93 - (2. * t - 1.).powi(4) - edge
            + 0.76 * stripe
            + 0.6 * gaps
            + 0.44 * noise
            + 0.2 * fibre
            - 1.04;
        tint = tint.lerp(Rgb::hex(paint), 0.87 * smooth_edge(load - 0.26, 0.35));
    }
    tint
}

#[derive(Clone, Copy, PartialEq)]
enum Board {
    Post,
    Rail,
    Ledge,
}

fn oak(kind: Board) -> Material {
    static POST: OnceLock<Material> = OnceLock::new();
    static RAIL: OnceLock<Material> = OnceLock::new();
    static LEDGE: OnceLock<Material> = OnceLock::new();
    let cell = match kind {
        Board::Post => &POST,
        Board::Rail => &RAIL,
        Board::Ledge => &LEDGE,
    };
    cell.get_or_init(|| {
        let vertical = kind == Board::Post;
        let (w, h) = if vertical { (128, 768) } else { (1536, 128) };
        let texture = Texture::from_fn(w, h, |u, v| {
            let (u, v) = if vertical { (v, u) } else { (u, v) };
            let scratch = grain((u * 1536.) as u32 + (v * 128.) as u32 * 1536);
            let wave = v + 0.038 * (u * 8. + v * 3.).sin() + 0.012 * (u * 18. + v * 11.).cos();
            let fibre = grain(((wave + 1.) * 116.) as u32);
            let pore = grain((u * 160.) as u32 + ((wave + 1.) * 76.) as u32 * 331);
            let latewood = (0.5 + 0.5 * (wave * 47.).sin()).powi(6);
            let k = (0.24 + 0.25 * fibre - 0.11 * latewood + 0.10 * scratch - 0.14 * pore.powi(4)
                + 0.064 * (u * 8.).sin()
                + 0.19 * (2. * v - 1.).powi(6))
            .clamp(0., 1.);
            let weather = mottling(u, v, 6, 4);
            let rays = mottling(u, wave, 54, 67);
            let wear = (rays - 0.69).max(0.) * (weather + 0.1);
            let mut wood = Rgb::hex(0x1f1008).lerp(Rgb::hex(0xa16739), k * (0.48 + weather * 0.90));
            wood = wood.lerp(Rgb::hex(0xc9a27a), wear * 0.57);
            // Burnished arrises, and the dark track for the sliding jaw.
            if vertical {
                let slot = smooth_edge(0.073 - (v - 0.5).abs(), 0.011);
                let edge = smooth_edge((v - 0.5).abs() - 0.43, 0.04);
                let lip = smooth_edge(0.017 - (v - 0.407).abs(), 0.015);
                wood = wood * (1. - 0.74 * slot + 0.6 * lip + 0.28 * edge);
            }
            if kind == Board::Ledge {
                wood = smears(u, v, fibre, scratch, wood);
                let chips = grain((u * 596.) as u32) * (0.47 + 0.53 * pore);
                let nick = smooth_edge(0.026 * chips - v, 0.008);
                wood = wood.lerp(Rgb::hex(0xd3aa79), nick * chips * 0.61);
            }
            wood
        });
        let pores = Texture::from_fn_data(w, h, false, |u, v| {
            let (u, v) = if vertical { (v, u) } else { (u, v) };
            let cut = mottling(u, v + 0.012 * (u * 36.).sin(), 108, 81);
            let abrasion = mottling(u, v, 245, 40);
            let du = (abrasion - 0.5) * 0.083;
            let dv = (cut - 0.5) * 0.32;
            let (du, dv) = if vertical { (dv, du) } else { (du, dv) };
            [
                (127.5 * (1. + du)) as u8,
                (127.5 * (1. + dv)) as u8,
                255,
                255,
            ]
        });
        Material::standard(Rgb::WHITE)
            .map(texture)
            .normal_map(pores)
            .roughness(0.54)
            .clearcoat(0.112)
    })
    .clone()
}

fn wrap() -> Material {
    static CLOTH: OnceLock<Material> = OnceLock::new();
    CLOTH
        .get_or_init(|| {
            let cloth = Texture::from_fn(1024, 96, |u, v| {
                let warp = (u * TAU * 298. + v * 4.).sin();
                let weft = (v * TAU * 21. + 0.6 * warp).cos();
                let flax = grain((u * 298.) as u32) + grain((v * 21.) as u32 + 931);
                Rgb::hex(0xc4b99f) * (0.69 + 0.12 * warp + 0.07 * weft + 0.10 * flax)
            });
            Material::standard(Rgb::WHITE).map(cloth).roughness(0.91)
        })
        .clone()
}

// Mill a brush trough between the foot of the canvas and the raised
// front lip. Keep the long grain continuous around the moulding.
fn ledge(width: f32, span: f32) -> Node {
    let profile = [
        (-0.061, -0.110),
        (-0.0007, -0.110),
        (-0.0007, 0.004),
        (-0.012, 0.013),
        (-0.017, 0.020),
        (-0.017, 0.032),
        (-0.013, 0.040),
        (-0.003, 0.048),
        (0., 0.054),
        (0., 0.075),
        (-0.003, 0.082),
        (-0.039, 0.082),
        (-0.044, 0.077),
        (-0.044, 0.067),
        (-0.048, 0.059),
        (-0.057, 0.057),
        (-0.061, 0.053),
    ]
    .map(|(x, y)| vec2(x, y) * span);
    let mut rail = Geometry::extrude_segments(&profile, width, 0.0018 * span, 3);
    for (i, p) in rail.positions.iter().enumerate() {
        let depth = p.y / span;
        let lip = -p.x / span;
        rail.uvs[i] = vec2(0.5 + p.z / width, 19. * lip + 3.6 * (0.082 - depth));
        // Less skylight reaches the bottom of the trough and the small
        // rebate under the front bead. The inside catches reflected wood.
        let trough = smooth_edge(0.050 - depth, 0.013);
        let cut = smooth_edge(lip - 0.041, 0.006);
        let shade = 1.
            - trough * (0.35 + 0.24 * smooth_edge(lip - 0.006, 0.008))
            - (1. - trough) * cut * 0.52;
        rail.colors.push(vec4(shade, shade, shade, 1.));
    }
    Node::mesh(rail, oak(Board::Ledge)).rotate_y(0.25 * TAU)
}

// A countersunk brass screw in a dark washer. The upper clamp gets a
// knurled thumb nut with a narrower neck so the knob stands clear.
fn fastener(radius: f32, knob: bool) -> Geometry {
    let mut profile = vec![
        (0., -0.09),
        (1.27, -0.09),
        (1.28, 0.04),
        (1.19, 0.11),
        (1.01, 0.11),
        (0.97, 0.05),
        (0.9, 0.045),
    ];
    if knob {
        profile.extend([
            (0.79, 0.14),
            (0.60, 0.19),
            (0.59, 0.33),
            (0.68, 0.43),
            (0.94, 0.48),
            (1., 0.54),
            (1., 0.82),
            (0.91, 0.91),
            (0.77, 0.94),
            (0.68, 0.96),
            (0.52, 1.0),
            (0., 1.0),
        ]);
    } else {
        profile.extend([
            (0.92, 0.15),
            (0.87, 0.24),
            (0.67, 0.34),
            (0.41, 0.37),
            (0., 0.37),
        ]);
    }
    let points = profile
        .into_iter()
        .map(|(r, y)| vec2(r, y) * radius)
        .collect::<Vec<_>>();
    let mut screw = Geometry::lathe(&points, if knob { 96 } else { 40 });
    for (p, uv) in screw.positions.iter_mut().zip(&screw.uvs) {
        let y = p.y / radius;
        let mut patina = if y < 0.13 {
            0.18
        } else if knob && y < 0.45 {
            0.52
        } else {
            1.
        };
        if knob && (0.51..0.85).contains(&y) {
            let tooth = (uv.x * TAU * 24.).cos();
            p.x *= 1. + 0.034 * tooth;
            p.z *= 1. + 0.034 * tooth;
            patina *= 0.72 + 0.26 * tooth;
        }
        screw.colors.push(vec4(patina, patina, patina, 1.));
    }
    screw.compute_vertex_normals();
    screw.update_bounds();
    screw
}

pub(super) fn build(replay: &Replay) -> Vec<Node> {
    let bounds = replay.bounds(false);
    let (x, z) = (bounds.max.x, bounds.max.z);
    let s = 2. * x.min(z);
    let edge = bounds.min.y - 0.1 * replay.pitch_m();
    let mut parts = vec![wall(x, z, s)];
    parts.push(
        Node::mesh(
            Geometry::rounded_box(2. * x, 0.047 * s, 2. * z, 0.002 * s, 3),
            wrap(),
        )
        .at(0., edge - 0.0235 * s, 0.),
    );
    for (dx, width) in [(-0.68, 0.073), (0., 0.124), (0.68, 0.073)] {
        // Sky visibility falls where the rail and jaw meet each upright.
        let occlusion = Texture::from_fn_data(4, 512, false, |_, v| {
            let at = (v - 0.5) * (2. * z + 2. * s);
            let above = if dx == 0. { 0.054 } else { 0. };
            let separation = (at - z - 0.061 * s).max(-at - z - above * s) / s;
            let vis = 0.21 + 0.79 * (1. - (-32. * separation.max(0.)).exp());
            [(255. * vis) as u8, 0, 0, 255]
        });
        parts.push(
            Node::mesh(
                Geometry::rounded_box(width * s, 0.066 * s, 2. * z + 2. * s, 0.004 * s, 3),
                oak(Board::Post).ao_map(occlusion),
            )
            .at(dx * x, edge - 0.080 * s, 0.),
        );
    }
    let wood = oak(Board::Rail);
    parts.push(ledge(2. * x + 0.105 * s, s).at(0., edge, z));
    for (width, height, depth, y, at, mat) in [
        (
            0.295 * s,
            0.132,
            0.054,
            -0.031,
            -z - 0.027 * s,
            wood.clone(),
        ),
        (0.296 * s, 0.022, 0.042, 0.039, -z - 0.018 * s, wood),
    ] {
        parts.push(
            Node::mesh(
                Geometry::rounded_box(width, height * s, depth * s, 0.004 * s, 4),
                mat,
            )
            .at(0., edge + y * s, at),
        );
    }
    let brass = Material::metal(0xc08c46, 0.38);
    for (cx, cy, cz, radius, knob) in [
        (-0.68 * x, 0.082, z + 0.021 * s, 0.008, false),
        (0.68 * x, 0.082, z + 0.021 * s, 0.008, false),
        (0., 0.050, -z - 0.019 * s, 0.013, true),
    ] {
        let r = radius * s;
        let y = edge + cy * s;
        parts.push(Node::mesh(fastener(r, knob), brass.clone()).at(cx, y, cz));
        let slot = Geometry::rounded_box(1.48 * r, 0.065 * r, 0.167 * r, 0.026 * r, 2);
        parts.push(
            Node::mesh(slot, Material::standard(0x211710))
                .rotate_y(0.48 + cx / s)
                .at(cx, y + if knob { 1.01 } else { 0.38 } * r, cz),
        );
    }
    parts
}
