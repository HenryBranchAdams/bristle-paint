//! Direct cuts on one recording. A shot spends a fixed number of display
//! frames on real samples. The native clock and the archive are read-only.
use super::{
    Clip, Motion, StillOutput, Timeline, View, ViewOptions, destination, film, select_sample,
};
use bristle_relief::{Finish, Rect, Replay, Result, Sample};
use serde::Deserialize;
use serde_json::json;
use std::{
    fs,
    ops::RangeInclusive,
    path::{Path, PathBuf},
};

fn passage(
    replay: &Replay,
    after: Option<usize>,
    at: Option<usize>,
) -> Result<RangeInclusive<usize>> {
    if after.zip(at).is_some_and(|(a, b)| a > b) {
        return Err("the starting revision must not follow the ending revision".into());
    }
    Ok(select_sample(replay, None, after, 0)?
        ..=select_sample(replay, None, at, replay.samples().len() - 1)?)
}

#[derive(Deserialize)]
pub(super) struct Board {
    source: PathBuf,
    output: PathBuf,
    after: Option<usize>,
    at: Option<usize>,
    crop: Option<Rect>,
    count: usize,
}

impl Board {
    pub fn run(self, scratch: &Path) -> Result<()> {
        use image::{Rgb, RgbImage, imageops};
        destination(&self.output, "png")?;
        if !(2..=64).contains(&self.count) {
            return Err("choose 2–64 thumbnails".into());
        }
        let replay = Replay::open_with_finish(&self.source, Finish::Profile)?;
        let range = passage(&replay, self.after, self.at)?;
        let start = *range.start();
        let ends: Vec<_> = range
            .filter(|&i| i == start || replay.samples()[i].phase.ends_with("-end"))
            .collect();
        let [_, _, vw, vh] = replay.view();
        let rect = self.crop.unwrap_or([0, 0, vw, vh]);
        let [_, _, w, h] = rect;
        if !bristle_relief::contains([vw, vh], rect) {
            return Err("choose a crop within the capture".into());
        }
        let n = ends.len().min(self.count);
        let cols = (n as f64).sqrt().ceil() as u32;
        let rows = (n as u32).div_ceil(cols);
        let digits = replay.samples()[*ends.last().unwrap()]
            .revision
            .to_string()
            .len();
        let width = (240 * w / w.max(h)).max(1) as u32;
        let cell_w = width.max(8 * digits as u32);
        let cell_h = (240 * h / w.max(h)).max(1) as u32;
        let mut board = RgbImage::from_pixel(
            (cell_w + 8) * cols + 8,
            (cell_h + 24) * rows + 8,
            Rgb([27, 27, 26]),
        );
        let mut revisions = vec![];
        for k in 0..n {
            let index = ends[k * (ends.len() - 1) / (n - 1).max(1)];
            let revision = replay.samples()[index].revision;
            revisions.push(revision);
            let rgb = replay.native_rgb(index, self.crop)?;
            let img = RgbImage::from_raw(w as u32, h as u32, rgb).ok_or("invalid native frame")?;
            let thumb = imageops::thumbnail(&img, width, cell_h);
            let x = 8 + (cell_w + 8) * (k as u32 % cols);
            let y = 8 + (cell_h + 24) * (k as u32 / cols);
            imageops::replace(
                &mut board,
                &thumb,
                (x + (cell_w - thumb.width()) / 2).into(),
                y.into(),
            );
            // Three by five digits keep revision labels available without a font or display server.
            let digits = [
                0o75557, 0o26227, 0o71747, 0o71717, 0o55711, 0o74717, 0o74757, 0o71111, 0o75757,
                0o75717,
            ];
            for (j, ch) in revision.to_string().bytes().enumerate() {
                for b in 0..15 {
                    if digits[(ch - b'0') as usize] & (1 << (14 - b)) != 0 {
                        for u in 0..2 {
                            for v in 0..2 {
                                board.put_pixel(
                                    x + 8 * j as u32 + 2 * (b % 3) + u,
                                    y + cell_h + 4 + 2 * (b / 3) + v,
                                    Rgb([236, 233, 224]),
                                );
                            }
                        }
                    }
                }
            }
        }
        let staged = scratch.join("board.png");
        StillOutput::NativeGridV1.write(&staged, &board, [board.width(), board.height()])?;
        fs::hard_link(staged, &self.output)?;
        println!(
            "{}",
            json!({"image":self.output,"view":replay.view(),"columns":cols,
                               "revisions":revisions,"available_states":ends.len(),"unlit":true})
        );
        Ok(())
    }
}

#[derive(Deserialize)]
pub(super) struct Edit {
    source: PathBuf,
    shots: PathBuf,
    shot: Option<usize>,
    output: Option<PathBuf>,
    long_edge: Option<u32>,
    studio_light: [f32; 2],
    fps: usize,
    cpu: bool,
    cues: bool,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Shot {
    name: Option<String>,
    after: Option<usize>,
    at: Option<usize>,
    seconds: f64,
    #[serde(default)]
    hold: f64,
    crop: Option<Rect>,
    crop_to: Option<Rect>,
    tilt: Option<f32>,
    #[serde(default)]
    artist_view: bool,
    #[serde(default)]
    left_handed: bool,
    #[serde(default)]
    motion_blur: bool,
    tilt_to: Option<f32>,
    camera_azimuth: Option<f32>,
    light: Option<[f32; 2]>,
    light_to: Option<[f32; 2]>,
    move_last: Option<f64>,
    #[serde(default)]
    softbox: bool,
    #[serde(default)]
    groove_shadows: bool,
}

/// Turn durations into exact frame counts. Keep at least one tick for
/// each boundary, and round the running clock only once per boundary.
fn allocate(durations: &[f64], budget: usize) -> impl Iterator<Item = usize> + '_ {
    let total: f64 = durations.iter().sum();
    let n = durations.len();
    let mut elapsed = 0.;
    let mut previous = 0;
    durations.iter().enumerate().map(move |(i, &duration)| {
        elapsed += duration;
        let fraction = if total > 0. {
            elapsed / total
        } else {
            (i + 1) as f64 / n as f64
        };
        let now =
            ((fraction * budget as f64).round() as usize).clamp(previous + 1, budget - (n - 1 - i));
        let frames = now - previous;
        previous = now;
        frames
    })
}

/// Assign frames to gestures before looking inside them. A finer recording
/// of a stroke must never buy it more screen time at its neighbours' expense.
pub(super) fn fit(samples: &[Sample], frames: usize, hold: usize) -> Result<Vec<usize>> {
    let last = samples.len() - 1;
    if last == 0 {
        return Ok(vec![frames]);
    }
    let ticks = frames.saturating_sub(hold.max(1));
    if ticks == 0 {
        return Err("leave at least one frame each for the opening and the final state".into());
    }
    let mut dwell = vec![0; samples.len()];
    dwell[last] = frames - ticks;
    let bounds: Vec<_> = (0..=last)
        .filter(|&i| i == 0 || i == last || samples[i].phase.ends_with("-end"))
        .collect();
    let gestures = bounds.len() - 1;
    if ticks <= gestures {
        // Time-lapse by whole gestures, including the opening and closing states.
        for t in 0..ticks {
            dwell[bounds[t * gestures / ticks]] = 1;
        }
        return Ok(dwell);
    }
    let spans: Vec<_> = bounds
        .windows(2)
        .map(|pair| {
            let (a, b) = (pair[0], pair[1]);
            // Painting beats take precedence over drying. A shot of the wait
            // alone can still give sampled leveling its own screen time.
            if samples[b].phase == "wait-end" {
                0.
            } else {
                samples[b].native_ms - samples[a].native_ms
            }
        })
        .collect();
    for (pair, count) in bounds.windows(2).zip(allocate(&spans, ticks)) {
        let (a, b) = (pair[0], pair[1]);
        let pull = &samples[a..=b];
        if count < b - a {
            super::thin_pull(pull, count, |i| dwell[a + i] = 1);
        } else if b == a + 1 {
            dwell[a] = count;
        } else {
            let intervals: Vec<_> = pull
                .windows(2)
                .map(|w| w[1].native_ms - w[0].native_ms)
                .collect();
            for (value, t) in dwell[a..b].iter_mut().zip(allocate(&intervals, count)) {
                *value = t;
            }
        }
    }
    Ok(dwell)
}

impl Edit {
    pub fn run(self, scratch: &Path) -> Result<()> {
        if let Some(output) = &self.output {
            destination(output, "mp4")?;
        }
        let shots: Vec<Shot> = serde_json::from_slice(&fs::read(&self.shots)?)?;
        if shots.is_empty() || !(1..=240).contains(&self.fps) {
            return Err("use a nonempty JSON list of shots and 1–240 fps".into());
        }
        if let Some(n) = self.shot
            && !(1..=shots.len()).contains(&n)
        {
            return Err(format!("choose a shot from 1 to {}", shots.len()).into());
        }
        let mut replay = Replay::open_with_finish(&self.source, Finish::Profile)?;
        let workshop = super::artist::Workshop::default();
        let mut clips = Vec::new();
        let mut summary = Vec::new();
        let mut size = None;
        let mut frame = 0;
        let fps = self.fps;
        for (i, shot) in shots.into_iter().enumerate() {
            let name = shot.name.unwrap_or_else(|| format!("Shot {}", i + 1));
            let frames = (shot.seconds * fps as f64).round() as usize;
            let hold = (shot.hold * fps as f64).round() as usize;
            if frames == 0
                || frames > i32::MAX as usize - frame
                || !(0. ..=shot.seconds).contains(&shot.hold)
            {
                return Err(format!(
                    "{name}: use positive seconds, with hold included in that time"
                )
                .into());
            }
            let range =
                passage(&replay, shot.after, shot.at).map_err(|e| format!("{name}: {e}"))?;
            let samples = &replay.samples()[range.clone()];
            let mut air_frames = 0;
            let exposures = if shot.artist_view {
                let gestures = samples
                    .iter()
                    .skip(1)
                    .filter(|s| s.phase.ends_with("-end"))
                    .count();
                let ticks = frames.saturating_sub(hold.max(1));
                let budget = (ticks / 4).min(ticks.saturating_sub(gestures * 2));
                let moves = super::artist::air_times(samples, fps, 1., budget);
                air_frames = moves.iter().sum();
                let mut dwell =
                    fit(samples, frames - air_frames, hold).map_err(|e| format!("{name}: {e}"))?;
                for (f, extra) in dwell.iter_mut().zip(moves) {
                    *f += extra;
                }
                dwell
            } else {
                fit(samples, frames, hold).map_err(|e| format!("{name}: {e}"))?
            };
            let mut strokes = 0;
            let mut skipped = 0;
            let mut missing = 0;
            for j in 1..samples.len() {
                if samples[j].phase == "stroke-end" {
                    strokes += 1;
                    skipped += usize::from(exposures[j] == 0);
                    missing += usize::from(samples[j - 1].phase != "stroke");
                }
            }
            let timeline = Timeline {
                samples: range,
                exposures,
                fps,
            };
            let motion = Motion {
                crop_to: shot.crop_to,
                tilt_to: shot.tilt_to,
                light_to: shot.light_to,
                move_last: shot.move_last,
            };
            let _ = motion.progress(frames, fps)?;
            let view = View::new(
                &mut replay,
                &ViewOptions {
                    output_size: size,
                    long_edge: self.long_edge,
                    crop: shot.crop,
                    artist_view: shot.artist_view,
                    left_handed: shot.left_handed,
                    motion_blur: shot.motion_blur,
                    tilt: shot.tilt,
                    camera_azimuth: shot.camera_azimuth,
                    studio_light: Some(self.studio_light),
                    light: shot.light,
                    softbox: shot.softbox,
                    groove_shadows: shot.groove_shadows,
                    cpu: self.cpu || self.output.is_none(),
                    ..Default::default()
                },
                &motion,
                true,
                workshop.clone(),
            )
            .map_err(|e| format!("{name}: {e}"))?;
            size = Some(view.size);
            if self.shot.is_some_and(|n| n != i + 1) {
                continue;
            }
            eprintln!(
                "{name}: {frame} + {frames} frames. {strokes} strokes, {missing} without recorded motion, {skipped} endings skipped."
            );
            let mut receipt = json!({"name":name, "frame":frame, "frames":frames, "strokes":strokes,
                "artist_view":shot.artist_view,"left_handed":shot.left_handed,
                "brush_travel_frames":air_frames,"without_motion":missing, "skipped_endings":skipped, "light_directions":view.directions,
                "from_sample":timeline.samples.start(), "to_sample":timeline.samples.end(),
                "cues":self.cues.then(||timeline.cues(&replay,frame))});
            view.artist_receipt(&mut receipt, &replay.samples()[timeline.samples.clone()]);
            summary.push(receipt);
            frame += frames;
            clips.push(Clip {
                view,
                timeline,
                motion,
            });
        }
        if let Some(output) = &self.output {
            film(&mut replay, &clips, scratch, output)?;
        }
        println!(
            "{}",
            json!({"video":self.output, "size":size,"fps":fps,
            "renderer":self.output.as_ref().map(|_|clips[0].view.backend()),
            "recorded_roughness":replay.uses_recorded_roughness(),
            "frames":frame, "seconds":frame as f64 / fps as f64, "shots":summary})
        );
        Ok(())
    }
}
