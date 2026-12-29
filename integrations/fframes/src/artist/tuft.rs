//! Hair, wetting and contact. A brush has a permanent arrangement of fibres.
//! Every frame deforms the same fibres against the observed contact patch.
use super::{Brush, Panel, Position, contact::Contact, grain, section, smooth_edge};
use bristle_relief::{BrushPose, Bundle, Hair, Replay};
use fframes::three_d::{Camera, Mat3, Node, Quat, Rgb, Scene, Vec3, vec3};
use std::f32::consts::TAU;

mod hairs;
use hairs::{Hairs, Lock};

pub(super) struct Tuft {
    fibres: Vec<Fibre>,
    roots: Vec<[f32; 2]>,
    sides: usize,
    teeth: usize,
    round: bool,
    fan: bool,
    filbert: bool,
}

/// Coordinates across the footprint and the mouth of the ferrule are
/// different on a rake. Each of its six hanks has its own closed perimeter.
struct Fibre {
    guide: usize,
    across: f32,
    mouth: f32,
    root_depth: f32,
    local: f32,
    depth: f32,
    lock: f32,
    tip: f32,
    stray: f32,
    dry: Rgb,
}

impl Fibre {
    // Bind by permanent position in the ferrule. A spreading tuft cannot
    // exchange the colours of two fibres that cross on the panel.
    fn closest(hairs: &[Hair], across: f32, depth: f32) -> usize {
        let mut closest = f32::INFINITY;
        let mut ordinal = 0;
        for (i, hair) in hairs.iter().enumerate() {
            let distance = (across - hair.across).powi(2) + (0.09 * (depth - hair.front)).powi(2);
            if distance < closest {
                closest = distance;
                ordinal = i;
            }
        }
        ordinal
    }

    // The body sees some paint from neighbouring hairs in the same lock.
    fn streak(&self, pose: &BrushPose, tip: &mut Tip, same_roots: bool) {
        if pose.hair_paint.len() <= pose.tips.len() {
            return;
        }
        let ordinal = if same_roots {
            self.guide
        } else {
            Self::closest(&pose.hairs, self.across, self.depth)
        };
        let paint = &pose.hair_paint[ordinal];
        let amount = paint.load * 0.72;
        tip.load = amount + 0.28 * tip.load;
        if tip.load > 0. {
            let pigment = Rgb::srgb8(paint.red, paint.green, paint.blue);
            tip.pigment = tip.pigment.lerp(pigment, amount / tip.load);
        }
    }

    // The axial reach of the coat varies slightly with the lock. Allow
    // the actual load to run out independently on neighbouring filaments.
    fn coating(&self, load: f32, pigment: Rgb) -> (f32, Rgb) {
        let oil = (0.60 * load.sqrt() + 0.145 * (self.lock - 0.5) + 0.09 * (self.tip - 0.5))
            .clamp(0., 0.68);
        let wet = if load > 0. { pigment } else { self.dry * 0.62 };
        (oil, wet * (0.90 + 0.16 * self.lock + 0.055 * self.tip))
    }
}

impl Tuft {
    pub(super) fn new(pose: &BrushPose, flat: bool, round: bool, span: f32) -> Self {
        let teeth = if pose.head.starts_with("rake") { 6 } else { 1 };
        let fan = pose.head.starts_with("fan");
        let filbert = pose.head.starts_with("filbert");
        let sides = if teeth > 1 {
            48
        } else if pose.width < 0.025 * span {
            112
        } else if pose.width < 0.080 * span {
            208
        } else {
            384
        };
        let mut fibres = Vec::with_capacity(sides * teeth);
        // Spend about as many vertices per mm in the wide face of a flat
        // as in the turned edges. A simple power of the cosine leaves a
        // wide, shiny polygon across the centre of a pressed ferrule.
        let aspect = if round {
            1.
        } else if flat && teeth == 1 {
            0.235
        } else {
            0.45
        };
        let point = |t: f32| section(t * TAU, flat);
        let mut length = vec![0.];
        let steps = 8 * sides;
        let mut last = point(0.);
        for i in 1..=steps {
            let p = point(i as f32 / steps as f32);
            length.push(length[i - 1] + (p.0 - last.0).hypot(aspect * (p.1 - last.1)));
            last = p;
        }
        for id in 0..sides * teeth {
            let d = length[steps] * (id % sides) as f32 / sides as f32;
            let j = length.partition_point(|&a| a <= d).min(steps);
            let t = (d - length[j - 1]) / (length[j] - length[j - 1]);
            let (x, z) = point((j as f32 - 1. + t) / steps as f32);
            let (across, mouth) = if teeth == 1 {
                (x, x)
            } else {
                let tooth = (id / sides) as f32;
                let center = 0.90 * (2. * tooth / (teeth - 1) as f32 - 1.);
                (center + 0.10 * x, (2. * tooth + 1. + x) / teeth as f32 - 1.)
            };
            let k = id as u32;
            let lock = 0.7 * grain(k / 5 + 238) + 0.3 * grain(k / 13 + 44);
            let tint = 0.39 * grain(k + 3137) + 0.49 * lock + 0.05;
            let dry = if round || filbert {
                Rgb::hex(0x362119).lerp(Rgb::hex(0xaa6738), tint)
            } else {
                Rgb::hex(0x603820).lerp(Rgb::hex(0xfde0a6), tint)
            };
            // A rake's six oval roots share one pressed sleeve. Conform
            // the outer tufts to its curved corners, including at the back.
            let root_depth = if teeth > 1 {
                z * (1. - mouth.abs().powf(2. / 0.62)).max(0.).powf(0.31)
            } else {
                z
            };
            fibres.push(Fibre {
                guide: Fibre::closest(&pose.hairs, across, z),
                across,
                mouth,
                root_depth,
                local: x,
                depth: z,
                lock,
                tip: grain(k + 11979),
                stray: grain(k + 74).powi(9),
                dry,
            });
        }
        Self {
            fibres,
            roots: pose.hairs.iter().map(|h| [h.across, h.front]).collect(),
            sides,
            teeth,
            round,
            fan,
            filbert,
        }
    }

    // Match a recorded hair to the front or back of its own hank. The
    // arc-length sampling is monotone on each half of the perimeter.
    fn nearest(&self, hair: &Hair, first: f32, last: f32) -> usize {
        let half = self.sides / 2;
        let tooth = if self.teeth == 1 {
            0
        } else {
            (((hair.across + 0.90) / 1.80 * (self.teeth - 1) as f32).round() as usize)
                .min(self.teeth - 1)
        };
        let start = tooth * self.sides;
        let u = if self.teeth == 1 {
            2. * (hair.across - first) / (last - first).max(1e-5) - 1.
        } else {
            hair.across
        };
        if hair.front >= 0. {
            let edge = &self.fibres[start..start + half];
            start + edge.partition_point(|f| f.across > u)
        } else {
            let edge = &self.fibres[start + half..start + self.sides];
            start + (half + edge.partition_point(|f| f.across < u)) % self.sides
        }
    }
}

/// Convert the small number of recorded swatches to linear light once,
/// before sampling them along the perimeter of the tuft.
#[derive(Clone, Copy)]
struct Tip {
    u: f32,
    point: Vec3,
    contact: f32,
    load: f32,
    pigment: Rgb,
}

impl From<Bundle> for Tip {
    fn from(b: Bundle) -> Self {
        Self {
            u: b.across,
            point: vec3(b.x, 0., b.y),
            contact: b.contact,
            load: b.load,
            pigment: Rgb::srgb8(b.red, b.green, b.blue),
        }
    }
}

fn lane(tips: &[Tip], u: f32) -> Tip {
    let i = tips.partition_point(|b| b.u < u);
    if i == 0 || i == tips.len() {
        return tips[i.saturating_sub(1)];
    }
    let a = tips[i - 1];
    let b = tips[i];
    let t = ((u - a.u) / (b.u - a.u).max(1e-5)).clamp(0., 1.);
    // Interpolate through the observed centres. The bisector at a lock is
    // short when the next lock turns back, avoiding spikes on split filberts.
    let tangent = |k: usize| {
        if k == 0 || k + 1 == tips.len() {
            return b.point - a.point;
        }
        let left = tips[k].point - tips[k - 1].point;
        let right = tips[k + 1].point - tips[k].point;
        let length = (left.length() + right.length()).max(1e-5);
        (left * right.length() + right * left.length()) / length
    };
    let s = 1. - t;
    let point = a.point.lerp(b.point, t * t * (3. - 2. * t))
        + (tangent(i - 1) * s - tangent(i) * t) * (t * s);
    Tip {
        u,
        point,
        contact: a.contact + (b.contact - a.contact) * t,
        load: a.load + (b.load - a.load) * t,
        pigment: a.pigment.lerp(b.pigment, t),
    }
}

/// An elastic line from a wet tip to a root clamped by the ferrule.
struct Path {
    tip: Vec3,
    wick: Vec3,
    toe: Vec3,
    heel: Vec3,
    root: Vec3,
    radial: Vec3,
    bead: Vec3,
    dry: Rgb,
    wet: Rgb,
    oil: f32,
    contact: f32,
}

impl Path {
    fn point(&self, t: f32) -> Vec3 {
        let s = 1. - t;
        // A loaded lock rounds over just above the contact, then tapers
        // into the dry body. The coat stays on the tool through the lift.
        let coating = t * (1. - 4. * t).max(0.).powi(3);
        self.tip * (s * s * s)
            + self.toe * (3. * t * s * s)
            + self.heel * (3. * t * t * s)
            + self.root * (t * t * t)
            + self.bead * coating
    }

    fn finish(&self, t: f32) -> (Rgb, f32) {
        let q = t - self.oil;
        let dry = smooth_edge(q, 0.062);
        // Oil wicks farther up the fibres than the opaque coat. Keep a
        // narrow darker stain at its edge, and shade under the metal lip.
        let stain = 0.55 + 0.45 * smooth_edge(q - 0.08, 0.11);
        let pigment = self.wet.lerp(self.dry * stain, dry);
        let pocket = self.contact * (1. - 17. * t).max(0.).powi(2);
        let shade = 1. - 0.68 * t.powi(9) - 0.26 * pocket;
        (pigment * shade, (0.45 + q * 0.78).clamp(0.025, 0.975))
    }
}

struct Grip {
    base: Vec3,
    shaft: Vec3,
    wide: Vec3,
    narrow: Vec3,
    force: f32,
    pull: Vec3,
    plane: f32,
    target: Vec3,
}

impl Position<'_> {
    fn surface(&self, replay: &Replay, point: Vec3) -> Vec3 {
        let [w, h] = replay.canvas_wh();
        let pitch = replay.pitch_m();
        // Once free of the canvas, a tip no longer traces the relief
        // below it. Carry a single reference height through the air.
        let y = replay.surface_at(point.x, point.z);
        vec3(
            (point.x - w as f32 * 0.5) * pitch,
            y + (self.support - y) * self.lift,
            (point.z - h as f32 * 0.5) * pitch,
        ) + self.offset
    }
}

impl Grip {
    fn rotation(&self) -> Quat {
        Quat::from_mat3(&Mat3::from_cols(self.wide, self.shaft, self.narrow))
    }

    // The moving ferrule twists and bends the strands. Keep the tips on
    // the current surface until the next recorded deposition.
    fn toward(&self, next: Self, u: f32) -> Self {
        let rotation = self.rotation().slerp(next.rotation(), u);
        Self {
            base: self.base.lerp(next.base, u),
            shaft: rotation * Vec3::Y,
            wide: rotation * Vec3::X,
            narrow: rotation * Vec3::Z,
            force: self.force + (next.force - self.force) * u,
            pull: self.pull.lerp(next.pull, u),
            target: self.target.lerp(next.target, u),
            plane: self.plane,
        }
    }
}

impl Brush {
    fn grip(
        &self,
        replay: &Replay,
        at: &Position<'_>,
        artist: &super::Artist,
        camera: &Camera,
    ) -> Grip {
        let hand = artist.hand;
        let p = at.pose;
        let original = vec3(p.center[0], 0., p.center[1]);
        let axis = vec3(p.axis[0], 0., p.axis[1]);
        let mut pull = Vec3::ZERO;
        let mut height = 0.;
        for t in &p.tips {
            pull += original + axis * (0.5 * t.across * p.width) - vec3(t.x, 0., t.y);
            height += replay.surface_at(t.x, t.y);
        }
        let n = p.tips.len() as f32;
        // The recorded displacement of the hairs gives the pull, including
        // a reversal. Rest the ferrule over the whole patch, not one ridge.
        pull = (pull / (n * p.width)).clamp_length_max(0.32) * (1. - at.lift);
        let mut center = at.surface(replay, at.center);
        center.y += (height / n + at.offset.y - center.y) * (1. - at.lift);
        let panel_x = replay.source_origin()[0] as f32 + at.center.x;
        let panel_y = replay.source_origin()[1] as f32 + at.center.z;
        let reach = (panel_x / replay.source_wh()[0] as f32 - 0.5).clamp(-0.7, 0.7);
        let down = (panel_y / replay.source_wh()[1] as f32 - 0.5).clamp(-0.7, 0.7);
        let force = p.pressure * (1. - at.lift);
        let shaft = (vec3(
            (0.80 - 0.17 * at.swing) * hand - 0.56 * reach,
            0.92 - force * 0.26 + at.swing * 0.13,
            0.57 - 0.36 * down + 0.19 * at.swing,
        ) + at.axis * (at.lean * (0.30 - 0.12 * at.lift))
            + pull * 0.35)
            .normalize();
        let shaft = artist.wrist(camera, center - at.offset, shaft);
        let wide = (at.axis - shaft * at.axis.dot(shaft)).normalize();
        let narrow = wide.cross(shaft);
        let base = center + shaft * self.length * (1. - 0.18 * force);
        let target = center - at.offset - pull * (p.width * replay.pitch_m());
        Grip {
            base,
            shaft,
            wide,
            narrow,
            force,
            pull,
            target,
            plane: height / n,
        }
    }

    // Deform the same set of root-to-tip curves for each pose. The visible
    // tuft, thin stray fibres and the shadows all use these paths.
    fn paths(&self, replay: &Replay, at: &Position<'_>, grip: &Grip, tips: &[Tip]) -> Vec<Path> {
        let p = at.pose;
        let pitch = replay.pitch_m();
        let original = vec3(p.center[0], 0., p.center[1]);
        let Grip {
            shaft,
            wide,
            narrow,
            force,
            ..
        } = *grip;
        let tuft = &self.tuft;
        let drag = vec3(-at.axis.z, 0., at.axis.x);
        // Native tools retain their roots across the recording. Check once
        // per pose so mixed captures can still change sampling density.
        let same_roots = tuft
            .roots
            .iter()
            .copied()
            .eq(p.hairs.iter().map(|h| [h.across, h.front]));
        let mut paths = Vec::with_capacity(tuft.fibres.len());
        for f in &tuft.fibres {
            let u = if tuft.teeth == 1 {
                let first = tips[0].u;
                first + (tips[tips.len() - 1].u - first) * (0.5 * f.across + 0.5)
            } else {
                f.across
            };
            let mut b = lane(tips, u);
            f.streak(p, &mut b, same_roots);
            let x = f.local;
            let z = f.depth;
            let root = grip.base
                + shaft * (0.016 * self.collar)
                + (wide * (f.mouth * self.lip[0]) + narrow * (f.root_depth * self.lip[1])) * 0.94;
            let relaxed = if tuft.round {
                0.05
            } else if tuft.fan {
                0.47
            } else {
                0.385
            };
            let taper = (1. - b.contact) * (1. - at.lift);
            let bed = at.center
                + (b.point - original).lerp(at.axis * (p.width * relaxed * f.across), at.lift);
            let depth = if tuft.fan {
                0.014
            } else if tuft.round {
                0.093
            } else {
                0.036
            };
            let foot = bed
                + drag
                    * p.width
                    * (z * depth * (1. - 0.52 * p.pressure * (1. - at.lift))
                        + (f.tip - 0.5) * 0.008
                        + (f.lock - 0.5) * 0.019);
            let shape = if tuft.fan {
                x * x * 0.085
            } else if tuft.filbert || tuft.round {
                x * x * 0.18
            } else {
                0.
            };
            let away = f.tip * 0.005 + 0.044 * taper + 0.013 * f.stray;
            let tip = at.surface(replay, foot)
                + Vec3::Y * (self.width * away - pitch * 0.12)
                + shaft * (self.width * shape * (at.lift + taper) + self.length * 0.026 * taper);
            let radial = (wide * x + narrow * z).normalize();
            let scale = if tuft.teeth > 1 { 0.32 } else { 1. };
            let fullness = 0.009 + 0.032 * f.lock + 0.008 * f.tip + 0.012 * f.stray;
            let spread = radial * (self.width * scale * fullness);
            // As pressure increases, the loaded end lies along the panel
            // before curling up. Its heel stays nearly axial under the lip.
            let tangent =
                vec3(shaft.x, shaft.y * (0.86 - 0.76 * force), shaft.z) + grip.pull * 1.06;
            // Sable and filberts keep a fuller belly above the wet point.
            // Let the compressed side give way as the tuft bears down.
            let belly = if tuft.round {
                let volume = (0.86 + 0.26 * f.lock) * (1. - 0.29 * force);
                radial * volume * 0.363
            } else if tuft.filbert {
                wide * (0.075 * x) + narrow * (0.116 * z)
            } else {
                Vec3::ZERO
            } * self.width;
            let bend = grip.pull * (self.width * force * if tuft.round { 0.76 } else { 0.92 });
            let toe = tip + tangent * (self.length * 0.31) + spread + belly * 0.20 + bend;
            let heel = root - shaft * (self.length * 0.36) + spread * 0.78 + belly + bend * 0.51;
            let (oil, wet) = f.coating(b.load, b.pigment);
            let fullness = (if tuft.round { 1.62 } else { 0.86 }) * b.load.sqrt();
            let mut bead = radial * (fullness * scale * self.width * (0.75 + 0.5 * f.lock));
            bead.y = bead.y.max(0.);
            // Between the wet locks, a thin veil of oil curves out to
            // meet the panel. Carry the height change under it as well.
            let contact = b.contact * (1. - at.lift);
            let seal = contact * smooth_edge(oil - 0.11, 0.1);
            let trail = (-tangent).with_y(0.).normalize_or_zero()
                * (seal * (0.48 + f.lock * 0.82) * (0.13 * p.width).min(1.4));
            let wick = if seal > 0. {
                let seat = at.surface(replay, foot + trail);
                (seat - tip - Vec3::Y * (pitch * 0.15)) * seal
            } else {
                Vec3::ZERO
            };
            paths.push(Path {
                tip,
                wick,
                toe,
                heel,
                root,
                radial,
                bead,
                dry: f.dry,
                wet,
                oil,
                contact,
            });
        }
        paths
    }

    fn cast(
        &self,
        replay: &Replay,
        light: Vec3,
        at: &Position<'_>,
        grip: &Grip,
        paths: &[Path],
        contact: &mut Contact,
    ) {
        let Grip {
            base,
            shaft,
            wide,
            narrow,
            ..
        } = *grip;
        let drag = vec3(-at.axis.z, 0., at.axis.x);
        // Across the projected brush, a pressed ferrule can show a whole
        // face to the window or turn almost edge-on. Its shadow follows suit.
        let heel = base + shaft * self.collar;
        let bristle = |t| {
            paths
                .iter()
                .step_by(8)
                .map(|path| path.point(t))
                .sum::<Vec3>()
                / paths.len().div_ceil(8) as f32
        };
        let (low, high) = (bristle(0.18), bristle(0.5));
        let mut cast = |light: Vec3, strength| {
            let across = shaft.cross(light).normalize_or(wide);
            let scale = (across.x.hypot(across.z)).max(0.4).recip();
            let mouth =
                (self.lip[0] * wide.dot(across)).hypot(self.lip[1] * narrow.dot(across)) * scale;
            let radius = self.radius * scale;
            let belly = self.width
                * scale
                * if self.tuft.round {
                    0.13
                } else {
                    (0.43 * at.axis.dot(across)).hypot(0.058 * drag.dot(across))
                };
            contact.cast(
                replay,
                light,
                grip.plane,
                strength,
                &[
                    (low, belly * 0.73),
                    (high, (belly + mouth) * 0.5),
                    (base, mouth),
                    (base.lerp(heel, 0.38), mouth * 0.95),
                    (heel, radius),
                    (heel + shaft * self.radius * 4., radius * 1.14),
                    (heel + shaft * self.radius * 14., radius * 0.96),
                    (heel + shaft * self.radius * 56., radius * 0.6),
                    (heel + shaft * self.radius * 94., radius * 0.38),
                ],
            );
        };
        // The window stays put even as the lamp moves around the easel.
        cast(light, 0.60 * super::window_fraction(light));
        cast(super::WINDOW.normalize(), 0.36);
    }

    pub(super) fn draw(
        &self,
        scene: &mut Scene,
        replay: &Replay,
        at: Position<'_>,
        artist: &super::Artist,
        camera: &mut Camera,
        light: Vec3,
    ) {
        let mut grip = self.grip(replay, &at, artist, camera);
        if let Some((next, u)) = at.follow_through {
            grip = grip.toward(
                self.grip(replay, &Position::contact(next), artist, camera),
                u,
            );
        }
        let Grip { base, shaft, .. } = grip;
        // Keep focus at the working edge and let the eye rest on the
        // panel during a reload.
        let contact = grip.target;
        let shift = (contact - camera.target).dot(camera.forward());
        if let Some(focus) = &mut camera.focus {
            let limit = 0.16 * focus.distance;
            focus.distance += 0.88 * (1. - at.lift).powi(2) * shift.clamp(-limit, limit);
        }
        let panel = Panel::new(replay);
        let rotation = grip.rotation();
        let hardware = scene.add(Node::group().with_position(base).with_rotation(rotation));
        scene.add_to(
            hardware,
            self.reflected(&panel, camera, rotation, base, grip.plane),
        );
        for part in &self.hardware {
            scene.add_to(hardware, part.clone());
        }

        let pitch = replay.pitch_m();
        let p = at.pose;
        let tips: Vec<_> = p.tips.iter().copied().map(Tip::from).collect();
        let original = vec3(p.center[0], 0., p.center[1]);
        let tuft = &self.tuft;
        let paths = self.paths(replay, &at, &grip, &tips);
        let locks = if p.hairs.is_empty() {
            paths.len() / 4
        } else {
            p.hairs.len()
        };
        let mut contact = Contact::default();
        for bundle in paths.chunks_exact(tuft.sides) {
            let width = p.width * if tuft.teeth > 1 { 0.25 } else { 1. };
            for fibre in bundle.iter().step_by((bundle.len() / 44).max(1)) {
                contact.sample(replay, fibre.tip, 0.162 * width + 1.65, 0.96);
                contact.sample(replay, fibre.point(0.11), 0.32 * width + 1.5, 0.58);
                contact.sample(replay, fibre.point(0.27), 0.48 * width + 1.5, 0.33);
            }
        }
        self.cast(replay, light, &at, &grip, &paths, &mut contact);
        let size = self.width * if tuft.teeth > 1 { 0.57 } else { 1. };
        let mut hair = Hairs::new(tuft, &paths, locks, &grip, size);
        let mut lock = |i: usize, tip: Vec3, radius: f32, id: u32, seat: f32| {
            let mut seated = Path {
                contact: seat,
                ..paths[i]
            };
            let mut radius = radius;
            if let Some(c) = p.hair_paint.get(id as usize) {
                let pigment = Rgb::srgb8(c.red, c.green, c.blue);
                (seated.oil, seated.wet) = tuft.fibres[i].coating(c.load, pigment);
            }
            if !p.hairs.is_empty() {
                radius *= 0.69 + 0.75 * seated.oil;
            }
            let lock = Lock {
                tip,
                radius,
                id,
                u: i as f32 / paths.len() as f32,
            };
            hair.lock(&seated, &grip, lock, &panel);
        };
        if p.hairs.is_empty() {
            // Older captures give the centres of locks. Seat each
            // splayed end on its own triangle.
            for i in (1..paths.len()).step_by(4) {
                let path = &paths[i];
                let id = i as u32;
                let reach = 0.004 + 0.024 * grain(id + 397);
                let extension = (path.tip - path.toe).normalize_or(-shaft) * reach;
                let skew = path.radial.cross(shaft) * (0.03 * (grain(id + 51) - 0.5));
                let mut end = path.tip + size * (extension + skew).with_y(0.);
                let y = panel.height(end);
                end.y += (y - end.y) * path.contact.powi(3);
                let radius = size * (0.003 + 0.008 * grain(id + 1876)) * (0.45 + 1.6 * path.oil);
                lock(i, end, radius, id, path.contact);
            }
        } else {
            // The engine releases the individual flags at stroke-end. The
            // colour bundles still specify how the very last mark was seated.
            let released =
                p.hairs.iter().all(|h| h.contact == 0) && tips.iter().any(|b| b.contact > 0.);
            for (id, guide) in p.hairs.iter().enumerate() {
                let i = tuft.nearest(guide, tips[0].u, tips[tips.len() - 1].u);
                let path = &paths[i];
                let radius = (guide.radius * pitch * 0.63).min(size * 0.075);
                let seat = match guide.contact {
                    0 if released => path.contact,
                    0 => 0.,
                    2 => 0.42 * (1. - at.lift),
                    _ => 1. - at.lift,
                };
                let gap = match guide.contact {
                    1 => -0.07 * radius,
                    2 => 0.31 * radius,
                    3 => -0.4 * radius,
                    _ if released => size * 0.028 * (1. - path.contact),
                    _ => size * 0.028,
                };
                let point = vec3(guide.x, 0., guide.y);
                let mut tip = at.surface(replay, at.center + (point - original)) + Vec3::Y * gap;
                tip = tip.lerp(path.tip, at.lift);
                if guide.contact > 0 {
                    contact.sample(replay, tip, 3.1 * radius / pitch + 1.25, 0.94);
                }
                lock(i, tip, radius, id as u32, seat);
            }
        }
        contact.shade(scene, replay);
        scene.add(hair.mesh(camera, artist.height));
    }
}
