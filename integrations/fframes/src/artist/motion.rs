//! Placement of the brush and the artist's eye between native samples.
use bristle_relief::{BrushPose, Replay, Sample};
use fframes::three_d::{Camera, Vec3, vec3};
use std::f32::consts::TAU;

pub(crate) struct Position<'a> {
    pub(super) pose: &'a BrushPose,
    pub(super) center: Vec3, // Raster coordinates. All world geometry is in metres.
    pub(super) axis: Vec3,
    pub(super) offset: Vec3,
    pub(super) lift: f32,
    pub(super) lean: f32,
    pub(super) follow_through: Option<(&'a BrushPose, f32)>,
    pub(super) roll: f32,
    pub(super) swing: f32,
    pub(super) support: f32,
}

impl<'a> Position<'a> {
    pub(super) fn contact(pose: &'a BrushPose) -> Self {
        Self {
            pose,
            center: vec3(pose.center[0], 0., pose.center[1]),
            axis: vec3(pose.axis[0], 0., pose.axis[1]),
            offset: Vec3::ZERO,
            lift: 0.,
            lean: pose.lean,
            follow_through: None,
            roll: 0.,
            swing: 0.,
            support: 0.,
        }
    }
}

/// A small, damped head movement toward the work, independent of frame rate.
/// Follow the point of contact, not the off-screen hand during a reload.
#[derive(Default)]
pub(crate) struct Gaze {
    pub(super) offset: Vec3,
    velocity: Vec3,
}

impl Gaze {
    pub fn follow(&mut self, replay: &Replay, at: Option<&Position<'_>>, fps: usize) -> Vec3 {
        let [w, h] = replay.canvas_wh().map(|n| n as f32);
        let span = w.min(h) * replay.pitch_m();
        let target = at.map_or(Vec3::ZERO, |p| {
            let center = p.follow_through.map_or(p.center, |(b, u)| {
                p.center.lerp(vec3(b.center[0], 0., b.center[1]), u)
            });
            let x = (center.x / w - 0.5).clamp(-0.5, 0.5);
            let z = (center.z / h - 0.5).clamp(-0.5, 0.5);
            vec3(x, 0., z) * (0.052 * span * (1. - p.lift))
        });
        // Exact critically damped response over a single exposure.
        let dt = 1. / fps as f32;
        let rate = 8.;
        let decay = (-rate * dt).exp();
        let error = self.offset - target;
        let step = (self.velocity + rate * error) * dt;
        self.offset = target + (error + step) * decay;
        self.velocity = (self.velocity - rate * step) * decay;
        // Let long, motionless holds reuse the last rendered frame.
        if error.length() + self.velocity.length() / rate < span * 1e-5 {
            self.offset = target;
            self.velocity = Vec3::ZERO;
        }
        self.offset
    }
}

/// No paint is deposited in flight. The film holds the last real canvas state
/// while a gesture ends, the brush turns in air, or another brush comes in.
pub(crate) struct Flight<'a> {
    from: Option<&'a BrushPose>,
    to: Option<&'a BrushPose>,
    pressing: Option<&'a BrushPose>,
    departure: Vec3,
    approach: Vec3,
    seconds: f32,
    carry: bool,
}

// A short continuation along the measured tangent. Use the nearest
// samples of this pull only. A stationary dab has no preferred direction.
fn momentum(samples: &[Sample], i: usize, start: bool) -> Vec3 {
    let Some(current) = samples.get(i) else {
        return Vec3::ZERO;
    };
    let Some(p) = current.brush.as_deref() else {
        return Vec3::ZERO;
    };
    let mut drift = Vec3::ZERO;
    for step in 1..=4 {
        let Some(other) = samples.get(if start {
            i + step
        } else {
            i.wrapping_sub(step)
        }) else {
            break;
        };
        if other.revision != current.revision {
            break;
        }
        let Some(q) = other.brush.as_deref() else {
            break;
        };
        let ms = (current.native_ms - other.native_ms).abs() as f32;
        if ms > 0. {
            // On entry go *back* from the touchdown, on exit go *on*
            // from the release. Both vectors point away from the panel mark.
            drift = vec3(p.center[0] - q.center[0], 0., p.center[1] - q.center[1]) / ms;
        }
        if ms >= 9. {
            break;
        }
    }
    drift
}

impl<'a> Flight<'a> {
    pub fn at(samples: &'a [Sample], i: usize) -> Self {
        let s = &samples[i];
        let release = s.phase == "stroke-end";
        // A cut opens on the saved panel, even when the previous shot ended
        // on a different tool. A lone held state is a view of the painting.
        let from = if i == 0 && release {
            None
        } else {
            s.brush.as_deref()
        };
        // A short stroke can spend several frames on a single paint state.
        // Follow the measured wrist movement up to the next sample of that
        // stroke. Large gaps have no support for a credible bristle bend.
        let pressing = from.and_then(|a| {
            let next = samples.get(i + 1)?;
            let b = next.brush.as_deref()?;
            let gap = (a.center[0] - b.center[0]).hypot(a.center[1] - b.center[1]);
            let aligned = a.axis[0] * b.axis[0] + a.axis[1] * b.axis[1];
            (!release
                && s.revision == next.revision
                && a.name == b.name
                && gap <= 0.35 * a.width
                && aligned > 0.82
                && (gap > 0. || a.axis != b.axis || a.pressure != b.pressure || a.lean != b.lean))
                .then_some(b)
        });
        let to = samples
            .get(i + 1)
            // Single-pose dabs have a release but no separate touchdown.
            .filter(|next| {
                next.phase == "stroke-start"
                    || (next.phase == "stroke-end" && next.revision != s.revision)
            })
            .and_then(|s| s.brush.as_deref());
        // Unseen journal operations between strokes can wipe or reload
        // even the same brush. Change tools or colors below the easel.
        let carry = from.zip(to).is_some_and(|(a, b)| {
            a.name == b.name && s.revision.checked_add(1) == Some(samples[i + 1].revision)
        });
        let seconds = match (from, to) {
            (Some(a), Some(b)) if carry => {
                let d = (a.center[0] - b.center[0]).hypot(a.center[1] - b.center[1]);
                (0.125 + 0.055 * (d / a.width).sqrt()).min(0.52)
            }
            (Some(_), Some(_)) => 0.56,
            (None, Some(_)) => 0.29,
            (Some(_), None) if release => 0.35,
            _ => 0.,
        };
        Self {
            from,
            to,
            pressing,
            departure: if release {
                momentum(samples, i, false)
            } else {
                Vec3::ZERO
            },
            approach: if to.is_some() {
                momentum(samples, i + 1, true)
            } else {
                Vec3::ZERO
            },
            seconds,
            carry,
        }
    }

    pub fn duration(&self, hold: usize, fps: usize) -> usize {
        if self.seconds == 0. {
            return 0;
        }
        if self.to.is_none() {
            hold.saturating_sub(1)
                .min((self.seconds * fps as f32).ceil() as usize)
        } else {
            hold.saturating_sub(1)
        }
    }

    pub fn flexes(&self) -> bool {
        self.pressing.is_some()
    }

    pub fn position(
        &self,
        replay: &Replay,
        frame: usize,
        ticks: usize,
        hold: usize,
    ) -> Option<Position<'a>> {
        if frame == 0 || ticks == 0 {
            let mut at = Position::contact(self.from?);
            if frame > 0
                && let Some(next) = self.pressing
            {
                at.follow_through = Some((next, frame as f32 / hold as f32));
            }
            return Some(at);
        }
        if frame >= ticks {
            return self.to.map(Position::contact);
        }
        self.travel(replay, frame as f32 / ticks as f32)
    }

    // Only an interior point of a lift can have a shutter interval. Estimate
    // screen travel over a frame. Bound the distance between sub-exposures
    // to keep a fast ferrule from breaking up into separate sharp copies.
    pub fn shutter(
        &self,
        replay: &Replay,
        artist: &super::Artist,
        camera: &Camera,
        frame: usize,
        ticks: usize,
        gpu: bool,
    ) -> impl Iterator<Item = Position<'a>> {
        debug_assert!(frame > 0 && frame < ticks);
        let sample = move |offset| self.travel(replay, (frame as f32 + offset) / ticks as f32);
        let project = |p: Position<'_>| {
            let [w, h] = artist.raster;
            let mut center = vec3(p.center.x - w as f32 * 0.5, 0., p.center.z - h as f32 * 0.5);
            center *= artist.pitch;
            center.y = p.support;
            center += p.offset.with_x(p.offset.x * artist.hand);
            // A square viewport with the same height keeps both pixel
            // scales. The horizontal origin cancels in the difference.
            let edge = artist.height as f32;
            camera
                .project(center, edge, edge)
                .map(|q| (q.truncate(), p.lift))
        };
        let mut samples = 1;
        let mut width = 0.;
        if let (Some((a, h)), Some((b, k))) = (
            sample(-0.5).and_then(project),
            sample(0.5).and_then(project),
        ) {
            let speed = a.distance(b);
            let exposure = 0.23 * super::smooth_edge(h.min(k) - 0.115, 0.105);
            // The CPU keeps all HDR subframes in memory at once. Shorten
            // the shutter there so three samples suffice. GPU moments
            // accumulate into one buffer and can use up to seven.
            let span = (speed * exposure).min(if gpu { 16. } else { 6. });
            if span > 1.3 {
                width = span / speed;
                samples = ((span / 2.4).ceil() as usize | 1).max(3);
            }
        }
        // There is already a sharp central moment for the reference camera.
        (0..samples)
            .filter(move |&i| i != samples / 2)
            .filter_map(move |i| sample(((i as f32 + 0.5) / samples as f32 - 0.5) * width))
    }

    fn travel(&self, replay: &Replay, t: f32) -> Option<Position<'a>> {
        let [w, h] = replay.source_wh();
        let span = w.min(h) as f32;
        let unit = span * replay.pitch_m();
        let height = |p: &BrushPose| replay.surface_at(p.center[0], p.center[1]);
        let smooth = |x: f32| x * x * (3. - 2. * x);
        if let (Some(a), Some(b)) = (self.from, self.to)
            && self.carry
        {
            let (first, last) = (Position::contact(a), Position::contact(b));
            let u = smooth(t);
            let arc = 4. * t * (1. - t);
            // Roll about the short arc, releasing spring tension before the turn.
            let angle = |v: Vec3| v.z.atan2(v.x);
            let turn =
                (angle(last.axis) - angle(first.axis) + 0.5 * TAU).rem_euclid(TAU) - 0.5 * TAU;
            let theta = angle(first.axis) + turn * u;
            let radius = ((first.center - last.center).length() * replay.pitch_m() * 0.15
                + 0.06 * unit)
                .min(0.22 * unit);
            let tangent =
                (self.departure * (1. - t) + self.approach * t).clamp_length_max(span / 18.);
            return Some(Position {
                pose: if t < 0.5 { a } else { b },
                axis: vec3(theta.cos(), 0., theta.sin()),
                center: first.center.lerp(last.center, u) + 5. * arc * tangent,
                lift: smooth(arc),
                lean: a.lean + (b.lean - a.lean) * u,
                follow_through: None,
                offset: vec3(0.27, 1., -0.17) * radius * arc.powi(2),
                swing: 0.49 * arc,
                roll: 0.11 * arc * (1. - 2. * t),
                support: height(a) * (1. - u) + height(b) * u,
            });
        }
        let (p, away, tangent) = match (self.from, self.to) {
            (Some(a), Some(_)) if t < 0.46 => (a, t / 0.46, self.departure),
            (Some(_), Some(b)) if t > 0.54 => (b, (1. - t) / 0.46, self.approach),
            (Some(_), Some(_)) => return None,
            (Some(a), None) => (a, t, self.departure),
            (None, Some(b)) => (b, 1. - t, self.approach),
            _ => return None,
        };
        let mut at = Position::contact(p);
        // Unload the springs before the wrist rolls. Clear the surface
        // gently, then follow an arc below the rail for a change of paint.
        at.lift = smooth((1.85 * away).min(1.));
        at.support = height(p);
        let panel_y = replay.source_origin()[1] as f32 + at.center.z;
        let sweep = away * (1. - away).powi(3);
        at.center += (tangent * 46.).clamp_length_max(span * 0.31) * (3. * sweep);
        at.swing = 4. * away * (1. - away);
        at.roll = (0.32 + 0.13 * p.lean) * at.swing;
        let travel = ((h as f32 - panel_y).max(0.) * replay.pitch_m() + 0.47 * unit) * away.powi(2);
        at.offset = vec3(
            0.54 * travel + 0.075 * unit * at.lift,
            0.205 * unit * at.lift,
            travel,
        );
        Some(at)
    }
}

/// Keep a quick accent legible at the easel. Use up to a fifth of a
/// second at 1×, never inventing or repeating intermediate paint states.
/// Apply before adding travel so a long lift cannot hide a short mark.
pub(crate) fn reveal_accents(samples: &[Sample], frames: &mut [usize], fps: usize, speed: f64) {
    let target = (0.2 * fps as f64 / speed).round() as usize;
    let mut start = None;
    for (i, s) in samples.iter().enumerate() {
        if s.brush.is_none() {
            start = None;
        } else if s.phase == "stroke-start" {
            start = Some(i);
        } else if s.phase == "stroke-end"
            && let Some(a) = start.take()
            && s.revision == samples[a].revision
        {
            let ticks = target.min(i - a);
            let pull = &mut frames[a..i];
            if ticks > pull.iter().sum() {
                pull.fill(0);
                crate::thin_pull(&samples[a..=i], ticks, |j| pull[j] = 1);
            }
        }
    }
}

/// Allocate only the air time, independently of contact sampling density.
/// An edit borrows from a fixed shot budget. A continuous replay adds time.
pub(crate) fn air_times(samples: &[Sample], fps: usize, speed: f64, limit: usize) -> Vec<usize> {
    let span = samples.len() - 1;
    let seconds = |i| Flight::at(samples, i).seconds as f64;
    let total = (0..span).map(seconds).sum::<f64>();
    let rate = (fps as f64 / speed).min(limit as f64 / total.max(f64::EPSILON));
    let mut time = 0.;
    let mut previous = 0;
    let mut frames = vec![0; samples.len()];
    for (i, f) in frames[..span].iter_mut().enumerate() {
        time += seconds(i);
        let end = ((time * rate).round() as usize).min(limit);
        *f = end - previous;
        previous = end;
    }
    frames
}
