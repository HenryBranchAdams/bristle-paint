use bristle_relief::appearance::{PANEL_MODEL, Profile, catalog, catalog_sha256, direction};
use bristle_relief::{Finish, Rect, Replay, Result, Sample, contains};
use fframes::{
    EncoderOptions, FFramesContext, FFramesLoggerVariant, FFramesMode, FrameScheduler,
    RenderOptions, SegmentWriter, TimeBase, VideoSize, YuvMatrix, concatenator,
    fframes_logger::make_logger,
    rayon::{self, prelude::*},
    three_d::{
        Aabb, Camera, Environment, Light, Node, Pixels, Renderer, Rgb, Scene, Shading, Shadow,
        ToneMapping, Vec3, vec3, vec4,
    },
};
use serde::{Deserialize, Serialize};
use serde_json::json;
use sha2::{Digest, Sha256};
use std::{
    fs,
    ops::RangeInclusive,
    path::{Path, PathBuf},
    time::Instant,
};

#[derive(Deserialize)]
struct ViewOptions {
    source: PathBuf,
    output: PathBuf,
    crop: Option<Rect>,
    long_edge: Option<u32>,
    light: Option<[f32; 2]>,
    profile: Option<String>,
    finish: Option<Finish>,
    tilt: f32,
    camera_azimuth: f32,
    cpu: bool,
    flat: bool,
    #[serde(default)]
    output_profile: StillOutput,
}

#[derive(Clone, Copy, Default, Deserialize, Serialize, PartialEq)]
#[serde(rename_all = "kebab-case")]
enum StillOutput {
    #[default]
    LegacyV1,
    SrgbStillV1,
    NativeGridV1,
}

impl StillOutput {
    fn antialias(self) -> bool {
        self != Self::NativeGridV1
    }

    fn receipt(self) -> serde_json::Value {
        let settings = json!({
            "id": self,
            "antialias": self.antialias(),
            "encoding": if self == Self::NativeGridV1 { "PNG/RGB8" } else { "PNG/RGBA8" },
            "transfer": "sRGB",
            "color_tag": if self == Self::LegacyV1 { None } else { Some("sRGB") },
            "sampling": if self == Self::NativeGridV1 { "direct native tiles, unlit sRGB" }
                else { "registered albedo filtering, antialiased" },
        });
        json!({"sha256": format!("{:x}", Sha256::digest(settings.to_string().as_bytes())),
               "settings": settings})
    }

    fn write(self, path: &Path, pixels: &[u8], [width, height]: [u32; 2]) -> Result<()> {
        if self == Self::LegacyV1 {
            image::save_buffer(path, pixels, width, height, image::ColorType::Rgba8)?;
        } else {
            let mut encoder = png::Encoder::new(
                std::io::BufWriter::new(fs::File::create(path)?),
                width,
                height,
            );
            let color = if self == Self::NativeGridV1 {
                png::ColorType::Rgb
            } else {
                png::ColorType::Rgba
            };
            encoder.set_color(color);
            encoder.set_depth(png::BitDepth::Eight);
            encoder.set_source_srgb(png::SrgbRenderingIntent::RelativeColorimetric);
            encoder.write_header()?.write_image_data(pixels)?;
        }
        Ok(())
    }
}

#[derive(Deserialize)]
#[serde(tag = "relief_op", rename_all = "lowercase")]
enum Command {
    Render {
        #[serde(flatten)]
        view: ViewOptions,
        #[serde(flatten)]
        motion: Motion,
        from_sample: Option<usize>,
        to_sample: Option<usize>,
        after: Option<usize>,
        at: Option<usize>,
        #[serde(default)]
        timing: Timing,
        fps: usize,
        speed: f64,
        hold: f64,
    },
    Still {
        #[serde(flatten)]
        view: ViewOptions,
        sample: Option<usize>,
        at: Option<usize>,
    },
}

#[derive(Default, Deserialize)]
struct Motion {
    tilt_to: Option<f32>,
    light_to: Option<[f32; 2]>,
    move_last: Option<f64>,
}

impl Motion {
    fn progress(&self, frames: usize, fps: usize) -> Result<impl Fn(usize) -> f32> {
        let last = frames - 1;
        let span = match self.move_last {
            Some(seconds) if seconds.is_finite() && seconds > 0. => {
                (seconds * fps as f64).round() as usize
            }
            Some(_) => return Err("move-last needs a positive number of seconds".into()),
            None => last,
        };
        let start = last.saturating_sub(span.max(1));
        Ok(move |frame: usize| {
            let t = frame.saturating_sub(start) as f32 / (last - start).max(1) as f32;
            t * t * (3. - 2. * t)
        })
    }
}

struct Framing {
    target: Vec3,
    height: f32,
    distance: f32,
    far: f32,
    tilts: [f32; 2],
    direction: Vec3,
}

impl Framing {
    fn camera(&self, progress: f32) -> Camera {
        let mut camera = if self.tilts == [0., 0.] {
            Camera::orthographic(self.height).position(self.target + Vec3::Y * self.distance)
        } else {
            let tilt = self.tilts[0] + (self.tilts[1] - self.tilts[0]) * progress;
            let arm = Vec3::Y * tilt.cos() + self.direction * tilt.sin();
            Camera::perspective(catalog().camera.perspective_fov_degrees)
                .position(self.target + arm * self.distance)
        }
        .look_at(self.target);
        camera.up = vec3(0., 0., -1.);
        camera.near = self.distance * 0.005;
        camera.far = self.far;
        camera
    }

    fn fit_motion(&mut self, aspect: f32, bounds: Aabb) -> Result<()> {
        // Fit the whole tilt before rendering, so the camera distance never changes mid-shot.
        for _ in 0..32 {
            if (0..=64).all(|step| covers(&self.camera(step as f32 / 64.), aspect, bounds)) {
                return Ok(());
            }
            self.distance *= 0.97;
        }
        Err(
            "the tilt does not fit inside the capture; try a wider capture or a shallower tilt"
                .into(),
        )
    }
}

fn covers(camera: &Camera, aspect: f32, bounds: Aabb) -> bool {
    let inverse = camera.view_projection(aspect).inverse();
    [-1., 1.].into_iter().all(|x| {
        [-1., 1.].into_iter().all(|y| {
            let near = inverse * vec4(x, y, 0., 1.);
            let far = inverse * vec4(x, y, 1., 1.);
            let origin = (near / near.w).truncate();
            let ray = (far / far.w).truncate() - origin;
            ray.y < 0.
                && [bounds.min.y, bounds.max.y].into_iter().all(|height| {
                    let t = (height - origin.y) / ray.y;
                    let p = origin + ray * t;
                    (0. ..=1.).contains(&t)
                        && p.x >= bounds.min.x
                        && p.x <= bounds.max.x
                        && p.z >= bounds.min.z
                        && p.z <= bounds.max.z
                })
        })
    })
}

fn light_direction([azimuth, elevation]: [f32; 2]) -> Result<Vec3> {
    if !azimuth.is_finite() || !(1.0..=90.0).contains(&elevation) {
        return Err("light needs a finite azimuth and an elevation from 1 to 90 degrees".into());
    }
    Ok(direction([azimuth.rem_euclid(360.), elevation]))
}

struct View {
    size: [u32; 2],
    framing: Framing,
    renderer: Renderer,
    light: [Vec3; 2],
    directions: [[f32; 2]; 2],
    profile: &'static Profile,
    finish: Finish,
    environment: Environment,
    light_bounds: Aabb,
    gpu: bool,
    flat: bool,
    footprint: f32,
}

impl View {
    fn new(
        replay: &mut Replay,
        options: &ViewOptions,
        motion: &Motion,
        video: bool,
    ) -> Result<Self> {
        let [x, y, w, h] = replay.view();
        let crop = options.crop.unwrap_or([0, 0, w, h]);
        if !contains([w, h], crop) {
            return Err(
                format!("crop {crop:?} must fit within the {w} × {h} px capture view").into(),
            );
        }
        let [cx, cy, cw, ch] = crop;
        let native = cw.max(ch) as u32;
        let longer = options.long_edge.unwrap_or(native);
        if !(2..=8192).contains(&longer) {
            return Err("output long edge must be between 2 and 8192 pixels".into());
        }
        let step = if video { 2 } else { 1 };
        let scaled = |n| {
            ((n as f64 * f64::from(longer) / f64::from(native * step)).round() as u32).max(1) * step
        };
        let size = [scaled(cw), scaled(ch)];
        let mut footprint = (cw as f32 / size[0] as f32).max(ch as f32 / size[1] as f32);
        let pitch = replay.pitch_m();
        let [raster_w, raster_h] = replay.canvas_wh();
        let center = |n, span: usize, full| (n as f32 + (span as f32 - full as f32) * 0.5) * pitch;
        // Older clients send a named appearance with no finish.
        let finish = options.finish.unwrap_or(if options.profile.is_some() {
            Finish::Profile
        } else {
            Finish::default()
        });
        let id = options.profile.as_deref().unwrap_or(match finish {
            Finish::Profile => "current-v1",
            Finish::FreshOilV1 | Finish::FreshOilV2 => {
                &bristle_relief::appearance::fresh_oil().studio
            }
        });
        let profile = catalog()
            .profiles
            .iter()
            .find(|profile| profile.id == id)
            .ok_or_else(|| format!("unknown appearance profile: {id}"))?;
        replay.set_finish(if profile.unlit {
            Finish::Profile
        } else {
            finish
        })?;
        let mut bounds = replay.bounds(false);
        bounds.min.y = bounds.min.y.min(0.);
        bounds.max.y = bounds.max.y.max(0.);
        let aspect = size[0] as f32 / size[1] as f32;
        let height = (ch as f32).min(cw as f32 / aspect) * pitch;
        let [a, b] = [options.tilt, motion.tilt_to.unwrap_or(options.tilt)];
        if ![a, b]
            .into_iter()
            .all(|angle| (-45.0..=45.0).contains(&angle))
            || !options.camera_azimuth.is_finite()
        {
            return Err(
                "camera tilt must be between -45 and 45 degrees with a finite azimuth".into(),
            );
        }
        let angle = options.camera_azimuth.rem_euclid(360.).to_radians();
        let target = vec3(
            center(x + cx, cw, raster_w),
            (bounds.max.y + bounds.min.y) * 0.5,
            center(y + cy, ch, raster_h),
        );
        let margin = (raster_w.max(raster_h) as f32 * pitch).max(1e-5);
        let depth = bounds.max.y - bounds.min.y;
        let distance = if a == 0. && b == 0. {
            margin + depth
        } else {
            height
                / (2.
                    * (catalog().camera.perspective_fov_degrees * 0.5)
                        .to_radians()
                        .tan())
        };
        let mut framing = Framing {
            target,
            height,
            distance,
            far: distance + 2. * margin + depth,
            tilts: [a.to_radians(), b.to_radians()],
            direction: vec3(angle.cos(), 0., angle.sin()),
        };
        if a != 0. || b != 0. {
            // Allow for perspective and foreshortening along the tilt.
            footprint *= 2.;
            let mut edge = bounds;
            edge.min.x += (x as f32 + 0.25) * pitch;
            edge.min.z += (y as f32 + 0.25) * pitch;
            edge.max.x = edge.min.x + (w as f32 - 0.5) * pitch;
            edge.max.z = edge.min.z + (h as f32 - 0.5) * pitch;
            framing.fit_motion(aspect, edge)?;
        }

        let direction = options.light.unwrap_or(profile.fframes.direction);
        let directions = [direction, motion.light_to.unwrap_or(direction)];
        let light = [
            light_direction(directions[0])?,
            light_direction(directions[1])?,
        ];
        let environment = match &profile.environment {
            Some(name) => catalog()
                .environments
                .get(name)
                .ok_or("unknown bundled environment")?
                .environment(
                    profile
                        .fframes
                        .environment_strength
                        .unwrap_or(profile.environment_strength),
                ),
            None => Environment::None,
        };
        if video && options.output_profile != StillOutput::LegacyV1 {
            return Err("a still output profile cannot be used for video".into());
        }
        let native_grid = options.output_profile == StillOutput::NativeGridV1;
        if native_grid && (!profile.unlit || a != 0. || b != 0. || longer != native) {
            return Err(
                "native-grid-v1 requires neutral-v1, a top-down view, and native output dimensions"
                    .into(),
            );
        }
        let mut light_bounds = bounds;
        light_bounds.max.y = light_bounds.max.y.max(light_bounds.min.y + pitch * 0.1);
        let tone_mapping = match profile.fframes.tone_mapping.as_str() {
            "linear" => ToneMapping::Linear,
            _ => return Err("unsupported FFrames tone mapping in the appearance catalog".into()),
        };
        let mut renderer = Renderer::new(size[0], size[1])
            .tone_mapping(tone_mapping)
            .exposure(profile.fframes.exposure);
        let gpu = !options.cpu && !native_grid && renderer.uses_gpu();
        if !gpu {
            renderer = renderer.cpu();
        }
        Ok(Self {
            renderer,
            size,
            framing,
            gpu,
            footprint,
            light,
            directions,
            profile,
            finish,
            environment,
            light_bounds,
            flat: options.flat,
        })
    }

    fn backend(&self) -> &'static str {
        if self.gpu { "wgpu" } else { "cpu" }
    }

    fn scene(&self, replay: &mut Replay, sample: usize) -> Result<Scene> {
        let mut scene = replay.scene_for_footprint(sample, self.flat, self.footprint)?;
        if self.profile.unlit || self.profile.clearcoat_roughness.is_some() {
            let nodes: Vec<_> = scene.nodes().map(|(id, _)| id).collect();
            for id in nodes {
                if let Some(material) = scene.get_mut(id).and_then(Node::material_mut) {
                    if self.profile.unlit {
                        material.shading = Shading::Unlit;
                    }
                    if let Some(roughness) = self.profile.clearcoat_roughness {
                        material.clearcoat_roughness = roughness;
                    }
                }
            }
        }
        Ok(scene)
    }

    fn moving(&self) -> bool {
        self.framing.tilts[0] != self.framing.tilts[1] || self.light[0] != self.light[1]
    }

    fn pixels(&self, mut scene: Scene, progress: f32) -> Result<Pixels> {
        let settings = &self.profile.fframes;
        if !self.profile.unlit {
            scene.environment = self.environment.clone();
            scene.add(Node::light(Light::ambient(Rgb::WHITE, settings.fill)));
            let light = self.light[0].lerp(self.light[1], progress).normalize();
            let key = Light::sun(Rgb::WHITE, settings.key, light);
            let key = if settings.shadow > 0. {
                key.with_shadow(Shadow {
                    map_size: 1024,
                    softness: 2.,
                    strength: settings.shadow,
                    bias: 2.1,
                    bounds: Some(self.light_bounds),
                })
            } else {
                key
            };
            scene.add(Node::light(key));
        }
        let mut pixels = self
            .renderer
            .render_pixels(&scene, &self.framing.camera(progress));
        for pixel in pixels.rgba.as_chunks_mut::<4>().0 {
            let alpha = u16::from(pixel[3]);
            if alpha == 255 {
                continue;
            }
            if alpha == 0 || self.gpu {
                return Err("the rendered view contains an uncovered pixel".into());
            }
            // The software rasterizer can miss individual subsamples along shared triangle edges.
            // Normalize the samples still covered by the opaque paint surface.
            for value in &mut pixel[..3] {
                *value = ((u16::from(*value) * 255 + alpha / 2) / alpha).min(255) as u8;
            }
            pixel[3] = 255;
        }
        Ok(pixels)
    }
}

#[derive(Clone, Copy, Default, Deserialize, Serialize, PartialEq)]
#[serde(rename_all = "lowercase")]
enum Timing {
    #[default]
    Painting,
    Native,
}

struct ExposurePlan {
    frames: Vec<usize>,
    skipped_wait_ms: f64,
    shortened_waits: usize,
}

/// Quantize the presentation clock. Every recorded sample, including time ties, gets a frame.
fn exposures(
    samples: &[Sample],
    fps: usize,
    speed: f64,
    hold: f64,
    timing: Timing,
) -> Result<ExposurePlan> {
    if samples.is_empty()
        || !(1..=240).contains(&fps)
        || !speed.is_finite()
        || speed <= 0.
        || !hold.is_finite()
        || hold < 0.
    {
        return Err(
            "choose a nonempty sample range, 1–240 fps, positive speed, and nonnegative hold"
                .into(),
        );
    }
    let start = samples[0].native_ms;
    let mut previous_frame = 0.;
    let mut skipped_wait_ms = 0.;
    let mut shortened_waits = 0;
    let mut dwell = Vec::with_capacity(samples.len());
    for pair in samples.windows(2) {
        let (before, after) = (&pair[0], &pair[1]);
        // A wait with no intermediate samples would hold one frozen image for the
        // entire drying time. Preserve sampled leveling and the state at wait-end.
        if timing == Timing::Painting
            && after.phase == "wait-end"
            && !(before.revision == after.revision && before.phase == "wait")
        {
            let idle_ms = after.native_ms - before.native_ms;
            let excess = idle_ms - 250. * speed;
            if excess > 0. {
                skipped_wait_ms += excess;
                shortened_waits += 1;
            }
        }
        let clock_ms = after.native_ms - start - skipped_wait_ms;
        let frame = (clock_ms / 1000. * fps as f64 / speed).round();
        dwell.push(frame - previous_frame);
        previous_frame = frame;
    }
    dwell.push((hold * fps as f64).round());
    let total: f64 = dwell.iter().map(|&value| value.max(1.)).sum();
    if !total.is_finite()
        || dwell.iter().any(|value| !value.is_finite())
        || total > f64::from(i32::MAX)
    {
        return Err("the selected replay is too long at this speed and frame rate".into());
    }
    Ok(ExposurePlan {
        frames: dwell
            .into_iter()
            .map(|value| value.max(1.) as usize)
            .collect(),
        skipped_wait_ms,
        shortened_waits,
    })
}

struct Timeline {
    samples: RangeInclusive<usize>,
    exposures: Vec<usize>,
    fps: usize,
}

impl Timeline {
    fn holds(&self) -> impl Iterator<Item = (usize, usize)> {
        self.samples.clone().zip(self.exposures.iter().copied())
    }

    // Preserve every frame on the presentation clock. Only the rasterization
    // can be shared between consecutive native samples with identical fields.
    fn still_holds(&self, samples: &[Sample]) -> Vec<(usize, usize)> {
        let mut runs: Vec<(usize, usize)> = Vec::new();
        for (index, hold) in self.holds() {
            if let Some((previous, count)) = runs.last_mut()
                && samples[*previous].same_surface(&samples[index])
            {
                *count += hold;
            } else {
                runs.push((index, hold));
            }
        }
        runs
    }
}

fn software_batch_size(view: &View, replay: &Replay) -> usize {
    if view.gpu {
        return 1;
    }
    // Limit simultaneous CPU raster work based on the larger of the native
    // mesh and the output image. Large frames keep the usual single-frame path.
    const WORKING_SET_SITES: usize = 384 * 1024;
    let [native_width, native_height] = replay.canvas_wh();
    let [width, height] = view.size;
    let sites = (native_width * native_height).max(width as usize * height as usize);
    (WORKING_SET_SITES / sites)
        .clamp(1, 4)
        .min(rayon::current_num_threads())
}

fn film(
    replay: &mut Replay,
    view: &View,
    timeline: &Timeline,
    motion: &Motion,
    scratch: &Path,
    output: &Path,
) -> Result<()> {
    let [width, height] = view.size;
    let total = timeline.exposures.iter().sum();
    let fps = timeline.fps;
    let progress = motion.progress(total, fps)?;
    let logger = make_logger(FFramesLoggerVariant::Compact);
    let options = RenderOptions {
        video_encoder_options: EncoderOptions {
            preferred_encoder: Some("libx264"),
            color_matrix: YuvMatrix::Bt709,
            // The rasterizer produces sRGB codes. YUV still uses the BT.709 matrix and primaries.
            codec_params: Some(&[
                ("preset", "veryfast"),
                ("crf", "15"),
                ("threads", "6"),
                ("color_trc", "iec61966-2-1"),
            ]),
            gop_size: (fps * 2) as i32,
            ..Default::default()
        },
        ..Default::default()
    };
    let writer = SegmentWriter::new(
        scratch,
        "mp4",
        (width as i32, height as i32, fps as i32),
        &options,
        &logger,
    );
    let scheduler = FrameScheduler::new(total, 1, fps * 8);
    let context = FFramesContext {
        time_base: TimeBase {
            fps,
            sample_rate: 48_000,
        },
        duration_in_frames: total,
        current_video_size: VideoSize::new_scaled(width as usize, height as usize, 1.),
        mode: FFramesMode::Renderer,
        scenes: None,
        font_source: None,
        media_source: None,
        abort_signal: None,
    };
    let timer = Instant::now();
    let submit = |rgba: &[u8]| -> Result<()> {
        let claim = scheduler
            .claim(0)
            .ok_or("FFrames scheduler ended before the replay")?;
        writer
            .submit(claim, rgba)
            .map_err(|e| format!("encoding frame {}: {e:?}", claim.frame))?;
        if claim.frame > 0 && claim.frame % (fps * 10) == 0 {
            eprintln!(
                "Frame {}/{} in {:.1}s",
                claim.frame,
                total,
                timer.elapsed().as_secs_f32()
            );
        }
        Ok(())
    };
    let moving = view.moving();
    let position = |frame| if moving { progress(frame) } else { 0. };
    let holds = if moving {
        timeline.holds().collect()
    } else {
        timeline.still_holds(replay.samples())
    };
    let mut next_frame = 0;
    for group in holds.chunks(software_batch_size(view, replay)) {
        // A held sample can cover many different camera or light positions.
        // Stream those frames instead of keeping all their pixels in memory.
        if group.len() == 1 || (moving && group.iter().any(|&(_, hold)| hold > 1)) {
            for &(index, hold) in group {
                let scene = view.scene(replay, index)?;
                let mut last_pixels: Option<(f32, Pixels)> = None;
                for _ in 0..hold {
                    let at = position(next_frame);
                    if last_pixels
                        .as_ref()
                        .is_none_or(|(previous, _)| *previous != at)
                    {
                        last_pixels = Some((at, view.pixels(scene.clone(), at)?));
                    }
                    submit(&last_pixels.as_ref().unwrap().1.rgba)?;
                    next_frame += 1;
                }
            }
            continue;
        }
        let mut scenes = Vec::with_capacity(group.len());
        for &(index, hold) in group {
            scenes.push((view.scene(replay, index)?, position(next_frame), hold));
            next_frame += hold;
        }
        let frames: Vec<Result<_>> = scenes
            .into_par_iter()
            .map(|(scene, at, hold)| Ok((view.pixels(scene, at)?, hold)))
            .collect();
        for frame in frames {
            let (pixels, hold) = frame?;
            for _ in 0..hold {
                submit(&pixels.rgba)?;
            }
        }
    }
    let segments = writer
        .finish()
        .map_err(|e| format!("finishing the encoder: {e:?}"))?;
    let staged = scratch.join("replay.mp4");
    // SegmentWriter creates every segment with the same codec, dimensions and timebase.
    unsafe {
        concatenator::concat_video_files_with_audio(
            &segments, &staged, None, &options, &context, &logger,
        )
    }
    .map_err(|e| format!("finalizing the replay: {e:?}"))?;
    fs::hard_link(staged, output)?;
    Ok(())
}

fn destination(path: &Path, extension: &str) -> Result<()> {
    if path.extension().is_none_or(|suffix| suffix != extension) || path.symlink_metadata().is_ok()
    {
        return Err(format!("choose a new .{extension} destination").into());
    }
    Ok(())
}

fn select_sample(
    replay: &Replay,
    index: Option<usize>,
    revision: Option<usize>,
    default: usize,
) -> Result<usize> {
    match (index, revision) {
        (Some(_), Some(_)) => {
            Err("choose a sample index or a journal revision for this bound".into())
        }
        (Some(index), None) if index >= replay.samples().len() => {
            Err(format!("sample {index} is outside 0–{}", replay.samples().len() - 1).into())
        }
        (Some(index), None) => Ok(index),
        (None, Some(revision)) => replay.sample_at_revision(revision),
        (None, None) => Ok(default),
    }
}

fn run(command: Command, scratch: &Path) -> Result<()> {
    match command {
        Command::Render {
            view,
            motion,
            from_sample,
            to_sample,
            after,
            at,
            timing,
            fps,
            speed,
            hold,
        } => {
            destination(&view.output, "mp4")?;
            let mut replay = Replay::open_with_finish(&view.source, Finish::Profile)?;
            if after.zip(at).is_some_and(|(start, end)| start > end) {
                return Err("the starting revision must not follow the ending revision".into());
            }
            let from_sample = select_sample(&replay, from_sample, after, 0)?;
            let end = select_sample(&replay, to_sample, at, replay.samples().len() - 1)?;
            if from_sample > end {
                return Err(
                    format!("starting sample {from_sample} follows ending sample {end}").into(),
                );
            }
            let samples = &replay.samples()[from_sample..=end];
            let plan = exposures(samples, fps, speed, hold, timing)?;
            let timeline = Timeline {
                samples: from_sample..=end,
                exposures: plan.frames,
                fps,
            };
            // An opening journal state shows the existing painting before the first new gesture.
            let strokes = samples
                .iter()
                .skip(usize::from(after.is_some()))
                .filter(|s| s.phase == "stroke-end")
                .count();
            let frame_count: usize = timeline.exposures.iter().sum();
            let native_seconds = (samples.last().unwrap().native_ms - samples[0].native_ms) / 1000.;
            let duration_seconds = frame_count as f64 / fps as f64;
            let play_seconds = (native_seconds - plan.skipped_wait_ms / 1000.) / speed;
            let rounded = (play_seconds * fps as f64).round() + (hold * fps as f64).round();
            let revision_range = [samples[0].revision, samples.last().unwrap().revision];
            let extra_frames = frame_count.saturating_sub(rounded as usize);
            let projection = View::new(&mut replay, &view, &motion, true)?;
            let backend = projection.backend();
            eprintln!(
                "FFrames {backend}: {native_seconds:.2}s native over {} samples. \
                 Output {duration_seconds:.2}s ({frame_count} frames at {fps} fps).",
                timeline.exposures.len()
            );
            if extra_frames > 0 {
                eprintln!(
                    "The one-frame-per-sample minimum adds {extra_frames} frames at {speed}×."
                );
            }
            if plan.shortened_waits > 0 {
                eprintln!(
                    "Shortened {} unsampled drying waits by {:.2}s of native time.",
                    plan.shortened_waits,
                    plan.skipped_wait_ms / 1000.
                );
            }
            film(
                &mut replay,
                &projection,
                &timeline,
                &motion,
                scratch,
                &view.output,
            )?;
            println!(
                "{}",
                json!({
                    "renderer": backend, "video": view.output, "size": projection.size, "fps": fps,
                    "frames": frame_count, "from_sample": from_sample, "to_sample": end,
                    "samples": timeline.exposures.len(), "stroke_endings": strokes,
                    "sample_revision_range": revision_range, "timing": timing,
                    "shortened_waits": plan.shortened_waits, "skipped_wait_seconds": plan.skipped_wait_ms / 1000.,
                    "native_seconds": native_seconds, "duration_seconds": duration_seconds,
                    "minimum_extra_frames": extra_frames,
                    "appearance": projection.profile, "appearance_catalog_sha256": catalog_sha256(),
                    "finish": projection.finish, "ground_f32le_sha256": replay.finish_ground_sha256(),
                    "restored_ground_f32le_sha256": replay.restored_ground_sha256(),
                    "light_directions": projection.directions,
                    "environment_model": projection.profile.environment.as_ref().map(|_| PANEL_MODEL),
                    "registration": replay.registration(view.crop),
                    "output_encoding": {"id": "h264-srgb-bt709-v2", "matrix": "bt709",
                                        "primaries": "bt709", "transfer": "iec61966-2-1",
                                        "pixel_format": "yuv420p", "range": "limited"},
                })
            );
        }
        Command::Still { view, sample, at } => {
            destination(&view.output, "png")?;
            let mut replay = Replay::open_with_finish(&view.source, Finish::Profile)?;
            let index = select_sample(&replay, sample, at, replay.samples().len() - 1)?;
            let projection = View::new(&mut replay, &view, &Motion::default(), false)?;
            let (pixels, backend) = if view.output_profile == StillOutput::NativeGridV1 {
                (replay.native_rgb(index, view.crop)?, "native-tiles")
            } else {
                let pixels = projection.pixels(projection.scene(&mut replay, index)?, 0.)?;
                (pixels.to_straight_rgba(), projection.backend())
            };
            let staged = scratch.join("still.png");
            view.output_profile
                .write(&staged, &pixels, projection.size)?;
            fs::hard_link(staged, &view.output)?;
            println!(
                "{}",
                json!({
                    "renderer": backend, "image": view.output, "size": projection.size,
                    "sample": index, "revision": replay.samples()[index].revision,
                    "requested_revision": at, "flat": view.flat,
                    "appearance": projection.profile, "appearance_catalog_sha256": catalog_sha256(),
                    "finish": projection.finish, "ground_f32le_sha256": replay.finish_ground_sha256(),
                    "restored_ground_f32le_sha256": replay.restored_ground_sha256(),
                    "light_directions": projection.directions,
                    "environment_model": projection.profile.environment.as_ref().map(|_| PANEL_MODEL),
                    "registration": replay.registration(view.crop),
                    "output_profile": view.output_profile.receipt(),
                })
            );
        }
    }
    Ok(())
}

fn main() -> Result<()> {
    let scratch = std::env::args_os()
        .nth(1)
        .ok_or("invoke this renderer through paint.py relief-replay")?;
    if scratch == "--protocol-version" {
        println!("bristle-relief-cli/2");
        return Ok(());
    }
    if scratch == "--replay-features" {
        println!("fresh-oil-restoration-v1\nfresh-oil-ground-v2");
        return Ok(());
    }
    if scratch == "--supported-finishes" {
        println!("profile\nfresh-oil-v1\nfresh-oil-v2");
        return Ok(());
    }
    let command = serde_json::from_reader(std::io::stdin().lock())?;
    run(command, Path::new(&scratch))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn exposure_keeps_time_ties_and_short_deposits() {
        let samples: Vec<Sample> = [0, 0, 5, 45, 1000]
            .iter()
            .map(|time| {
                serde_json::from_value(json!({
                    "revision": 1, "phase": "stroke", "native_ms": time, "tiles": [],
                }))
                .unwrap()
            })
            .collect();
        assert_eq!(
            exposures(&samples, 60, 3., 0.5, Timing::Painting)
                .unwrap()
                .frames,
            [1, 1, 1, 19, 30]
        );
    }

    #[test]
    fn still_holds_merge_only_consecutive_identical_tile_slots() {
        let samples: Vec<Sample> = [[7, 8], [5, 9], [5, 9], [9, 5], [5, 9]]
            .into_iter()
            .enumerate()
            .map(|(index, tiles)| {
                serde_json::from_value(json!({
                    "revision": index, "phase": "stroke", "native_ms": index, "tiles": tiles,
                }))
                .unwrap()
            })
            .collect();
        let timeline = Timeline {
            samples: 1..=4,
            exposures: vec![2, 3, 1, 4],
            fps: 24,
        };
        assert_eq!(timeline.still_holds(&samples), [(1, 5), (3, 1), (4, 4)]);
    }

    #[test]
    fn painting_time_shortens_only_an_unsampled_wait_at_the_selected_speed() {
        let samples: Vec<Sample> = [
            (3, "start", 0),
            (4, "wait-end", 840000),
            (5, "stroke-end", 840000),
            (6, "wait", 841000),
            (6, "wait-end", 842000),
            (7, "wait-end", 842200),
        ]
        .iter()
        .map(|(rev, phase, time)| {
            serde_json::from_value(json!({
                "revision": rev, "phase": phase, "native_ms": time, "tiles": [],
            }))
            .unwrap()
        })
        .collect();
        let cut = exposures(&samples, 20, 2., 0., Timing::Painting).unwrap();
        assert_eq!(cut.frames, [5, 1, 10, 10, 2, 1]);
        assert_eq!(cut.shortened_waits, 1);
        assert_eq!(cut.skipped_wait_ms, 839500.);
        let native = exposures(&samples, 20, 2., 0., Timing::Native).unwrap();
        assert_eq!(native.frames, [8400, 1, 10, 10, 2, 1]);
        assert_eq!(native.skipped_wait_ms, 0.);
        let passage = exposures(&samples[3..], 20, 2., 0., Timing::Painting).unwrap();
        assert_eq!(passage.frames, [10, 2, 1]);
    }
}
