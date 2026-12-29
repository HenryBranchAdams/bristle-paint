//! The handle and studio are display geometry. Only the observed hairs, the
//! amount and color on them and the relief underneath determine the contact.
use bristle_relief::{Replay, Result, Sample};
use fframes::three_d::{
    Aabb, Background, Camera, Environment, Mat4, Node, Rgb, Scene, SoftBox, Studio, Vec2, Vec3,
    vec2, vec3,
};
use std::{
    collections::HashMap,
    sync::{Arc, OnceLock},
};

mod contact;
mod easel;
mod fittings;
mod motion;
mod resolve;
mod tuft;

pub(super) use contact::window_fraction;
pub(super) use motion::{Flight, Gaze, Position, air_times, reveal_accents};
pub(super) use resolve::Pigment;

const WINDOW: Vec3 = Vec3::new(-0.956, 0.8, -0.292);

/// The top-left window is split by a mullion. A cooler clerestory above
/// and light returned by the canvas below soften the dark side of the metal.
/// These sources stay in the room as the camera and the painter's lamp move.
pub(super) fn daylight() -> Environment {
    Environment::Studio(Studio {
        sky: Rgb::linear(0.053, 0.062, 0.070),
        horizon: Rgb::linear(0.157, 0.141, 0.112),
        ground: Rgb::linear(0.38, 0.28, 0.19),
        softboxes: vec![
            SoftBox::new(WINDOW, 18., 54., Rgb::linear(3.40, 3.45, 3.54)),
            SoftBox::new(
                vec3(-0.777, 0.8, -0.629),
                18.,
                54.,
                Rgb::linear(3.05, 3.15, 3.33),
            ),
            SoftBox::new(
                vec3(0.57, 0.44, -1.),
                54.,
                10.,
                Rgb::linear(1.8, 1.96, 2.12),
            ),
            SoftBox::new(
                vec3(1., 0.12, 0.46),
                16.,
                68.,
                Rgb::linear(1.57, 1.28, 0.92),
            ),
            // A high transom reflected by the slopes of the wet ridges.
            SoftBox::new(vec3(0.42, 1.26, 1.), 38., 11., Rgb::linear(2.2, 2.16, 2.06)),
        ],
        intensity: 0.57,
        rotation: 0.,
    })
}

fn grain(index: u32) -> f32 {
    let mut x = index.wrapping_mul(0x9e3779b9);
    x ^= x >> 16;
    x = x.wrapping_mul(0x85ebca6b);
    ((x ^ (x >> 13)) >> 8) as f32 / 16777216.
}

// Periodic, smoothly varying mottling in material coordinates.
fn mottling(u: f32, v: f32, width: u32, height: u32) -> f32 {
    let a = u.rem_euclid(1.) * width as f32;
    let b = v.rem_euclid(1.) * height as f32;
    let k = smooth_edge(a.fract() - 0.5, 0.5);
    let t = smooth_edge(b.fract() - 0.5, 0.5);
    let row = |j: u32| {
        let value = |i: u32| grain(i % width + j % height * 1601);
        value(a as u32) * (1. - k) + value(a as u32 + 1) * k
    };
    row(b as u32) * (1. - t) + row(b as u32 + 1) * t
}

fn section(angle: f32, flat: bool) -> (f32, f32) {
    let (z, x) = angle.sin_cos();
    // A pressed ferrule is closer to a rounded rectangle than an ellipse.
    let squash = |v: f32| v.signum() * v.abs().powf(0.62);
    if flat { (squash(x), squash(z)) } else { (x, z) }
}

/// The same registered, linear-light palette feeds the wide nickel
/// reflections and the very local return of light between wet hairs.
struct Panel<'a> {
    replay: &'a Replay,
    size: Vec2,
    pixels: &'a [[u8; 4]],
    linear: &'static [f32; 256],
}

impl<'a> Panel<'a> {
    fn new(replay: &'a Replay) -> Self {
        static LINEAR: OnceLock<[f32; 256]> = OnceLock::new();
        let linear = LINEAR.get_or_init(|| std::array::from_fn(|i| Rgb::srgb8(i as u8, 0, 0).r()));
        let [w, h] = replay.canvas_wh();
        Self {
            replay,
            size: vec2(w as f32, h as f32),
            pixels: replay.pigment(),
            linear,
        }
    }

    fn site(&self, point: Vec3) -> Vec2 {
        vec2(point.x, point.z) / self.replay.pitch_m() + self.size * 0.5
    }

    fn height(&self, point: Vec3) -> f32 {
        let q = self.site(point);
        self.replay.surface_at(q.x, q.y)
    }

    fn rgb(&self, x: usize, y: usize) -> Vec3 {
        let [r, g, b, _] = self.pixels[y * self.size.x as usize + x];
        vec3(
            self.linear[r as usize],
            self.linear[g as usize],
            self.linear[b as usize],
        )
    }

    fn pigment(&self, point: Vec3) -> Rgb {
        // The centre of the first paint sample is half a site from the edge.
        let q = (self.site(point) - 0.5).clamp(Vec2::ZERO, self.size - 1.);
        let x = (q.x as usize).min(self.size.x as usize - 2);
        let y = (q.y as usize).min(self.size.y as usize - 2);
        let row = |j| self.rgb(x, j).lerp(self.rgb(x + 1, j), q.x - x as f32);
        Rgb(row(y).lerp(row(y + 1), q.y - y as f32))
    }
}

struct Brush {
    sleeve: Node,
    hardware: Vec<Node>,
    width: f32,
    lip: [f32; 2],
    length: f32,
    collar: f32,
    radius: f32,
    tuft: tuft::Tuft,
}

fn smooth_edge(x: f32, width: f32) -> f32 {
    let u = (0.5 + x / (2. * width)).clamp(0., 1.);
    u * u * (3. - 2. * u)
}

/// Exclude only boxes completely outside one of the four side planes.
pub(super) fn in_view(vp: Mat4, volume: Aabb, margin: f32) -> bool {
    let p = volume.corners().map(|p| vp * p.extend(1.));
    !(p.iter().all(|v| v.x > margin * v.w)
        || p.iter().all(|v| v.x < -margin * v.w)
        || p.iter().all(|v| v.y > margin * v.w)
        || p.iter().all(|v| v.y < -margin * v.w))
}

// One recording can have hundreds of cuts. Share the physical objects
// across views, including opposite hands, and skip all mesh construction
// when the user only wants the timing and cues.
#[derive(Default, Clone)]
pub(super) struct Workshop(Arc<OnceLock<Equipment>>);

struct Equipment {
    tools: HashMap<String, Brush>,
    stage: Vec<Node>,
}

impl Equipment {
    fn build(replay: &Replay) -> Self {
        let mut tools = HashMap::new();
        let [w, h] = replay.source_wh();
        let span = w.min(h) as f32 * replay.pitch_m();
        for pose in replay.samples().iter().filter_map(|s| s.brush.as_deref()) {
            if !tools.contains_key(&pose.name) {
                tools.insert(pose.name.clone(), Brush::new(pose, replay.pitch_m(), span));
            }
        }
        let stage = if replay.canvas_wh() == [w, h] {
            easel::build(replay)
        } else {
            Vec::new()
        };
        Self { tools, stage }
    }
}

pub(super) struct Artist {
    workshop: Workshop,
    tiles: usize,
    raster: [usize; 2],
    pitch: f32,
    height: u32,
    hand: f32,
    open_side: Vec3,
}

impl Artist {
    pub fn new(
        replay: &Replay,
        left_handed: bool,
        view_axis: Vec3,
        height: u32,
        workshop: Workshop,
    ) -> Result<Self> {
        if !replay.has_brush_track() {
            return Err(
                "artist view needs a brush track. Capture the journal with --record-brush".into(),
            );
        }
        let hand = if left_handed { -1. } else { 1. };
        let lateral = Vec3::Y.cross(view_axis);
        let open_side = if lateral.dot(vec3(0.80 * hand, 0., 0.57)) >= 0. {
            lateral
        } else {
            -lateral
        };
        Ok(Self {
            workshop,
            tiles: replay.tile_count(),
            raster: replay.canvas_wh(),
            pitch: replay.pitch_m(),
            height,
            hand,
            open_side,
        })
    }

    // When the painter is looking straight down the barrel, bring the
    // grip to the open side of the sight line. Keep the elevation above
    // the canvas and the actual locations of the working hairs. Use the
    // shot's azimuth to choose a side once, even as the stroke turns.
    fn wrist(&self, camera: &Camera, center: Vec3, shaft: Vec3) -> Vec3 {
        let eye = -camera.forward();
        let rest = vec3(0.8 * self.hand, 0.91, 0.57).normalize();
        let risk = smooth_edge(eye.dot(rest) - 0.811, 0.127);
        if risk == 0. {
            return shaft;
        }
        let side = self.open_side;
        let displacement =
            (camera.target - center).dot(side) / camera.position.distance(camera.target);
        let reach = 0.84 + displacement.clamp(-0.25, 0.38);
        let offset = risk * (reach - 0.80 * shaft.dot(side)).max(0.);
        (shaft + offset * side).normalize()
    }

    fn equipment(&self, replay: &Replay) -> &Equipment {
        self.workshop.0.get_or_init(|| Equipment::build(replay))
    }

    pub fn decorate(&self, scene: &mut Scene, replay: &Replay) {
        scene.background = Background::Color(Rgb::hex(easel::SHADE));
        for node in &self.equipment(replay).stage {
            scene.add(node.clone());
        }
    }

    pub fn frame(
        &self,
        scene: &mut Scene,
        camera: &Camera,
        aspect: f32,
        light: Vec3,
        receivers: Aabb,
    ) {
        // A tile beyond the crop may still shadow the frame or another tile.
        // Sweep its box down the lamp direction to the lowest receiver,
        // leaving room for the penumbra and for the normal/depth biases.
        let vp = camera.view_projection(aspect);
        let margin = receivers.size().length() * 12. / (1024. * light.y);
        let hidden: Vec<_> = scene
            .nodes()
            .take(self.tiles)
            .filter_map(|(id, node)| {
                let bounds = node.as_mesh()?.geometry.bounds();
                let shadow = light * ((bounds.max.y - receivers.min.y) / light.y);
                let volume = Aabb {
                    min: bounds.min - shadow.max(Vec3::ZERO) - margin,
                    max: bounds.max - shadow.min(Vec3::ZERO) + margin,
                };
                (!in_view(vp, volume, 1.)).then_some(id)
            })
            .collect();
        for id in hidden {
            scene.get_mut(id).expect("paint tile").visible = false;
        }
    }

    pub fn draw(
        &self,
        scene: &mut Scene,
        replay: &Replay,
        mut at: Position<'_>,
        camera: &mut Camera,
        light: Vec3,
    ) {
        // Only the grip and the airborne reach follow the painter's hand.
        // The journal owns the contact, roll and pigment order across the tip.
        at.offset.x *= self.hand;
        if at.roll != 0. {
            let (s, c) = (at.roll * self.hand).sin_cos();
            at.axis = vec3(
                at.axis.x * c - at.axis.z * s,
                0.,
                at.axis.z * c + at.axis.x * s,
            );
        }
        self.equipment(replay).tools[&at.pose.name].draw(scene, replay, at, self, camera, light);
    }

    pub fn paint(
        &self,
        scene: &mut Scene,
        replay: &Replay,
        sample: &Sample,
        camera: &mut Camera,
        light: Vec3,
    ) {
        if let Some(brush) = sample.brush.as_deref() {
            self.draw(scene, replay, Position::contact(brush), camera, light);
        }
    }
}
