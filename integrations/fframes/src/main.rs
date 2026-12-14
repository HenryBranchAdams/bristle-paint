use bristle_relief::appearance::{PANEL_MODEL, Profile, catalog, catalog_sha256, direction};
use bristle_relief::{Finish, Rect, Replay, Result, Sample, contains};
use fframes::{
    EncoderOptions, FFramesContext, FFramesLoggerVariant, FFramesMode, FrameScheduler,
    RenderOptions, SegmentWriter, TimeBase, VideoSize, YuvMatrix, concatenator,
    fframes_logger::make_logger,
    three_d::{
        Aabb, Camera, Environment, Light, Node, Pixels, Renderer, Rgb, Scene, Shading, Shadow,
        SoftBox, ToneMapping, Vec3, vec3, vec4,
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
    studio_light: Option<[f32; 2]>,
    #[serde(default)]
    softbox: bool,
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

#[derive(Clone, Copy, PartialEq, Serialize)]
enum Studio {
    #[serde(rename = "studio-meter-v1")]
    Gallery,
    #[serde(rename = "studio-softbox-v1")]
    Softbox,
}

impl Studio {
    // Exposure scales reflections too. Restore the diffuse pigment separately,
    // leaving a little highlight headroom for the brighter lamp.
    fn exposure(self) -> f32 {
        match self {
            Self::Gallery => 1. / 8.,
            Self::Softbox => 0.75,
        }
    }

    fn tint(self) -> f32 {
        let diffuse = match self {
            Self::Gallery => 1.,
            Self::Softbox => 0.98,
        };
        diffuse / self.exposure()
    }

    fn meter(self, camera: &Camera, light: Vec3, room: &mut Environment) -> (f32, f32) {
        use std::f32::consts::{PI, TAU};
        // Back off the key near a direct reflection. A glossy lobe's peak
        // scales as 1/alpha². Keep some sheen even when looking straight at it.
        let mirror = (camera.target - camera.position)
            .normalize()
            .reflect(Vec3::Y);
        let alignment = mirror.dot(light);
        let alpha = bristle_relief::appearance::fresh_oil().loaded_alpha;
        let key = TAU * (1. - alignment.max(0.).powi(2)).max(alpha.powi(2));
        // A wide strip reflected in the ridges. Fade it near a direct reflection
        // from the level panel. Meter the remaining key and fill *after* the box.
        let key_fraction = if self == Self::Softbox
            && let Environment::Studio(env) = room
        {
            let (w, h) = (42_f32, 14_f32);
            let solid_angle = 4. * (0.5 * w.to_radians()).sin() * (0.5 * h.to_radians()).sin();
            let glare = ((alignment - 0.86) / 0.14).clamp(0., 1.).powi(2);
            let power = 2.2 * (1. - 0.92 * glare) / (env.intensity * solid_angle);
            env.softboxes
                .push(SoftBox::new(light, w, h, Rgb::linear(power, power, power)));
            0.08
        } else {
            1.
        };
        // Meter against a level, diffuse white card. FFrames divides key and
        // fill by pi, and reserves 4% of normal-incidence light for reflection.
        let available = PI * (1. - room.irradiance(Vec3::Y).x);
        let gain = 0.96 * light.y;
        let key = key.min(available / gain) * key_fraction;
        (key, (available - key * gain).max(0.))
    }
}

struct View {
    size: [u32; 2],
    framing: Framing,
    renderer: Renderer,
    light: [Vec3; 2],
    directions: [[f32; 2]; 2],
    metering: Option<Studio>,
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

        let (metering, lamp, exposure) = if let Some(default) = options.studio_light {
            if options.profile.is_some() || finish == Finish::Profile {
                return Err("metering requires the fresh oil studio".into());
            }
            let studio = if options.softbox {
                Studio::Softbox
            } else {
                Studio::Gallery
            };
            (
                Some(studio),
                replay.light_direction().unwrap_or(default),
                studio.exposure(),
            )
        } else {
            if options.softbox {
                return Err("the softbox requires the fresh oil studio".into());
            }
            (None, profile.fframes.direction, profile.fframes.exposure)
        };
        let direction = options.light.unwrap_or(lamp);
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
            .exposure(exposure);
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
            metering,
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
        if self.metering.is_some()
            || self.profile.unlit
            || self.profile.clearcoat_roughness.is_some()
        {
            let nodes: Vec<_> = scene.nodes().map(|(id, _)| id).collect();
            for id in nodes {
                if let Some(material) = scene.get_mut(id).and_then(Node::material_mut) {
                    if let Some(studio) = self.metering {
                        material.color = material.color * studio.tint();
                    }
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
        let camera = self.framing.camera(progress);
        let settings = &self.profile.fframes;
        if !self.profile.unlit {
            scene.environment = self.environment.clone();
            let light = self.light[0].lerp(self.light[1], progress).normalize();
            let (key, fill) = if let Some(studio) = self.metering {
                studio.meter(&camera, light, &mut scene.environment)
            } else {
                (settings.key, settings.fill)
            };
            scene.add(Node::light(Light::ambient(Rgb::WHITE, fill)));
            let key = Light::sun(Rgb::WHITE, key, light);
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
        let mut pixels = self.renderer.render_pixels(&scene, &camera);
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

/// Fit a fully sampled pull between the opening state and release. When there
/// are too many samples, pick the nearest real paint state at each display tick.
fn fit_pull(samples: &[Sample], dwell: &mut [f64], fps: usize, speed: f64) {
    let end = dwell.len();
    let t0 = samples[0].native_ms;
    let ms = samples[end].native_ms - t0;
    let ticks = (ms * fps as f64 / (1000. * speed)).round().max(1.) as usize;
    if ticks >= end {
        return;
    }
    dwell.fill(0.);
    dwell[0] = 1.;
    let mut cursor = 1;
    for tick in 1..ticks {
        let target = t0 + ms * tick as f64 / ticks as f64;
        // Leave room for each remaining tick, even on irregular samples.
        while cursor < end - (ticks - tick)
            && target - samples[cursor].native_ms > samples[cursor + 1].native_ms - target
        {
            cursor += 1;
        }
        dwell[cursor] = 1.;
        cursor += 1;
    }
}

/// Preserve every finished gesture. Native timing also displays every contact sample.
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
    let mut anchor = 0;
    let mut skipped_wait_ms = 0.;
    let mut shortened_waits = 0;
    let mut dwell = Vec::with_capacity(samples.len());
    for (index, pair) in samples.windows(2).enumerate() {
        let (before, after) = (&pair[0], &pair[1]);
        // A wait with no intermediate samples would hold one frozen image for the
        // entire drying time. Preserve sampled leveling and the state at wait-end.
        if timing == Timing::Painting
            && after.phase == "wait-end"
            && !(before.revision == after.revision && before.phase == "wait")
        {
            let idle_ms = after.native_ms - before.native_ms;
            let excess = idle_ms - 1000. * speed / fps as f64;
            if excess > 0. {
                skipped_wait_ms += excess;
                shortened_waits += 1;
            }
        }
        let clock_ms = after.native_ms - start - skipped_wait_ms;
        let frame = (clock_ms / 1000. * fps as f64 / speed).round();
        // A new contact often shares the exact instant of the preceding release.
        // Give the finished stroke the first tick and use any spare ticks for contact.
        let shared = timing == Timing::Painting
            && before.phase == "stroke-start"
            && index > 0
            && samples[index - 1].native_ms == before.native_ms;
        let ticks = (frame - previous_frame).max(1.);
        dwell.push(if shared { ticks - 1. } else { ticks });
        if timing == Timing::Painting {
            if !shared && before.phase != "stroke" {
                anchor = index;
            }
            if after.phase == "stroke-end" && before.phase == "stroke" {
                fit_pull(
                    &samples[anchor..=index + 1],
                    &mut dwell[anchor..],
                    fps,
                    speed,
                );
            }
        }
        previous_frame = frame;
    }
    dwell.push((hold * fps as f64).round().max(1.));
    let total: f64 = dwell.iter().sum();
    if !total.is_finite()
        || dwell.iter().any(|value| !value.is_finite())
        || total > f64::from(i32::MAX)
    {
        return Err("the selected replay is too long at this speed and frame rate".into());
    }
    Ok(ExposurePlan {
        frames: dwell.into_iter().map(|value| value as usize).collect(),
        skipped_wait_ms,
        shortened_waits,
    })
}

struct Timeline {
    samples: RangeInclusive<usize>,
    exposures: Vec<usize>,
    fps: usize,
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
    for (index, hold) in timeline.samples.clone().zip(&timeline.exposures) {
        if *hold == 0 {
            continue;
        }
        let scene = view.scene(replay, index)?;
        let mut last_pixels: Option<(f32, Pixels)> = None;
        for _ in 0..*hold {
            let claim = scheduler
                .claim(0)
                .ok_or("FFrames scheduler ended before the replay")?;
            let position = if view.moving() {
                progress(claim.frame)
            } else {
                0.
            };
            if last_pixels
                .as_ref()
                .is_none_or(|(previous, _)| *previous != position)
            {
                last_pixels = Some((position, view.pixels(scene.clone(), position)?));
            }
            writer
                .submit(claim, &last_pixels.as_ref().unwrap().1.rgba)
                .map_err(|e| format!("encoding frame {}: {e:?}", claim.frame))?;
            if claim.frame > 0 && claim.frame % (fps * 10) == 0 {
                eprintln!(
                    "Frame {}/{} in {:.1}s",
                    claim.frame,
                    total,
                    timer.elapsed().as_secs_f32()
                );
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
            let skipped = |phase: &str| {
                samples
                    .iter()
                    .zip(&timeline.exposures)
                    .filter(|(s, n)| s.phase == phase && **n == 0)
                    .count()
            };
            let contacts = skipped("stroke-start");
            let motion_samples = skipped("stroke");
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
                eprintln!("Minimum exposures add {extra_frames} frames at {speed}×.");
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
                    "coalesced_contacts": contacts,
                    "coalesced_motion": motion_samples,
                    "sample_revision_range": revision_range, "timing": timing,
                    "shortened_waits": plan.shortened_waits, "skipped_wait_seconds": plan.skipped_wait_ms / 1000.,
                    "native_seconds": native_seconds, "duration_seconds": duration_seconds,
                    "minimum_extra_frames": extra_frames,
                    "appearance": projection.profile, "appearance_catalog_sha256": catalog_sha256(),
                    "finish": projection.finish, "ground_f32le_sha256": replay.finish_ground_sha256(),
                    "recorded_roughness": replay.uses_recorded_roughness(),
                    "restored_ground_f32le_sha256": replay.restored_ground_sha256(),
                    "light_directions": projection.directions, "metering": projection.metering,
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
                    "recorded_roughness": replay.uses_recorded_roughness(),
                    "restored_ground_f32le_sha256": replay.restored_ground_sha256(),
                    "light_directions": projection.directions, "metering": projection.metering,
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
        println!(
            "fresh-oil-restoration-v1\nfresh-oil-ground-v2\nzstd-shuffle-v1\npainting-timing-v2\npainting-timing-v3\nstudio-meter-v1\nstudio-softbox-v1\noil-roughness-v1"
        );
        return Ok(());
    }
    if scratch == "--supported-finishes" {
        println!("profile\nfresh-oil-v1\nfresh-oil-v2");
        return Ok(());
    }
    let command = serde_json::from_reader(std::io::stdin().lock())?;
    // Staged files are hard-linked to the finished prints. Reusing even a
    // single staging name could overwrite an earlier, differently named work.
    let stage = Path::new(&scratch).join(format!("render-{}", std::process::id()));
    fs::create_dir(&stage)?;
    run(command, &stage)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn sample(revision: usize, phase: &str, ms: u64) -> Sample {
        serde_json::from_value(json!({
            "revision": revision, "phase": phase, "native_ms": ms, "tiles": [],
        }))
        .unwrap()
    }

    #[test]
    fn exposure_keeps_time_ties_and_short_deposits() {
        let samples = [0, 0, 5, 45, 1000].map(|ms| sample(1, "stroke", ms));
        assert_eq!(
            exposures(&samples, 60, 3., 0.5, Timing::Painting)
                .unwrap()
                .frames,
            [1, 1, 1, 19, 30]
        );
    }

    #[test]
    fn speed_fits_a_dense_pull_to_the_clock_without_losing_its_ends() {
        let mut samples = vec![sample(0, "start", 0), sample(2, "stroke-start", 0)];
        samples.extend((1..10).map(|i| sample(2, "stroke", i * 10)));
        samples.extend([
            sample(2, "stroke-end", 100),
            sample(4, "stroke", 109),
            sample(4, "stroke-end", 110),
        ]);
        let visible = |s: &[Sample], speed, timing| {
            exposures(s, 100, speed, 0., timing)
                .unwrap()
                .frames
                .into_iter()
                .enumerate()
                .filter_map(|(i, count)| (count > 0).then_some(s[i].native_ms as usize))
                .collect::<Vec<_>>()
        };
        assert_eq!(
            visible(&samples, 2., Timing::Painting),
            [0, 20, 40, 60, 80, 100, 110]
        );
        assert_eq!(visible(&samples, 5., Timing::Painting), [0, 50, 100, 110]);
        assert_eq!(visible(&samples, 50., Timing::Painting), [0, 100, 110]);
        assert_eq!(
            visible(&samples[4..], 50., Timing::Painting),
            [30, 100, 110]
        );
        assert_eq!(visible(&samples, 50., Timing::Native).len(), samples.len());
    }

    #[test]
    fn painting_shares_one_tick_at_contact_and_keeps_every_ending() {
        let samples = [
            sample(0, "start", 0),
            sample(2, "stroke-start", 0),
            sample(2, "stroke-end", 50),
            sample(4, "stroke-start", 50),
            sample(4, "stroke", 200),
            sample(4, "stroke-end", 250),
            sample(6, "stroke-start", 250),
            sample(6, "stroke-end", 250),
        ];
        let frames =
            |range: &[Sample], timing| exposures(range, 20, 1., 0., timing).unwrap().frames;
        assert_eq!(frames(&samples, Timing::Painting), [1, 0, 1, 2, 1, 1, 0, 1]);
        assert_eq!(frames(&samples, Timing::Native), [1, 1, 1, 3, 1, 1, 1, 1]);
        // Explicitly selected first and last samples remain visible.
        assert_eq!(frames(&samples[1..4], Timing::Painting), [1, 1, 1]);
    }

    #[test]
    fn painting_time_shortens_only_an_unsampled_wait_at_the_selected_speed() {
        let samples = [
            sample(3, "start", 0),
            sample(4, "wait-end", 840000),
            sample(5, "stroke-end", 840000),
            sample(6, "wait", 841000),
            sample(6, "wait-end", 842000),
            sample(7, "wait-end", 842200),
        ];
        let cut = exposures(&samples, 20, 2., 0., Timing::Painting).unwrap();
        assert_eq!(cut.frames, [1, 1, 10, 10, 1, 1]);
        assert_eq!(cut.shortened_waits, 2);
        assert_eq!(cut.skipped_wait_ms, 840000.);
        let native = exposures(&samples, 20, 2., 0., Timing::Native).unwrap();
        assert_eq!(native.frames, [8400, 1, 10, 10, 2, 1]);
        assert_eq!(native.skipped_wait_ms, 0.);
        let passage = exposures(&samples[3..], 20, 2., 0., Timing::Painting).unwrap();
        assert_eq!(passage.frames, [10, 1, 1]);
    }
}
