use bristle_relief::appearance::{PANEL_MODEL, Profile, catalog, catalog_sha256, direction};
use bristle_relief::{Finish, Rect, Replay, Result, Sample, contains};
use fframes::{
    EncoderOptions, FFramesContext, FFramesLoggerVariant, FFramesMode, FrameScheduler,
    RenderOptions, SegmentWriter, TimeBase, VideoSize, YuvMatrix, concatenator,
    fframes_logger::make_logger,
    three_d::{
        Aabb, Camera, Environment, Light, Node, Pixels, Renderer, Rgb, Scene, Shading, Shadow,
        SoftBox, ToneMapping, Vec3, vec3,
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

mod artist;
mod cut;

#[derive(Default, Deserialize)]
struct ViewOptions {
    #[serde(skip)]
    output_size: Option<[u32; 2]>,
    crop: Option<Rect>,
    long_edge: Option<u32>,
    light: Option<[f32; 2]>,
    profile: Option<String>,
    finish: Option<Finish>,
    tilt: Option<f32>,
    camera_azimuth: Option<f32>,
    cpu: bool,
    flat: bool,
    studio_light: Option<[f32; 2]>,
    #[serde(default)]
    softbox: bool,
    #[serde(default)]
    groove_shadows: bool,
    #[serde(default)]
    artist_view: bool,
    #[serde(default)]
    left_handed: bool,
    #[serde(default)]
    motion_blur: bool,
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
    Board(cut::Board),
    Edit(cut::Edit),
    Render {
        source: PathBuf,
        output: PathBuf,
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
        #[serde(default)]
        cues: bool,
        fps: usize,
        speed: f64,
        hold: f64,
    },
    Still {
        source: PathBuf,
        output: PathBuf,
        #[serde(flatten)]
        view: ViewOptions,
        sample: Option<usize>,
        at: Option<usize>,
    },
}

#[derive(Default, Deserialize)]
struct Motion {
    crop_to: Option<Rect>,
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
    targets: [Vec3; 2],
    heights: [f32; 2],
    distances: [f32; 2],
    far: f32,
    tilts: [f32; 2],
    fov: f32,
    direction: Vec3,
}

impl Framing {
    fn travels(&self) -> bool {
        self.targets[0] != self.targets[1] || self.heights[0] != self.heights[1]
    }

    fn camera(&self, progress: f32) -> Camera {
        // Pan along the segment. Zoom by a constant ratio per unit of
        // progress, so the close-up and the wide shot get equal time.
        let zoom = |[a, b]: [f32; 2]| a * (b / a).powf(progress);
        let target = self.targets[0] + (self.targets[1] - self.targets[0]) * progress;
        let distance = zoom(self.distances);
        let mut camera = if self.tilts == [0., 0.] {
            Camera::orthographic(zoom(self.heights)).position(target + Vec3::Y * distance)
        } else {
            let tilt = self.tilts[0] + (self.tilts[1] - self.tilts[0]) * progress;
            let arm = Vec3::Y * tilt.cos() + self.direction * tilt.sin();
            Camera::perspective(self.fov).position(target + arm * distance)
        }
        .look_at(target);
        camera.up = vec3(0., 0., -1.);
        camera.near = distance * 0.005;
        camera.far = self.far;
        camera
    }

    /// Back the eye away just enough for even the near corners of a tilted
    /// canvas to clear the frame. Explicit details retain their own framing.
    fn fit_easel(&mut self, aspect: f32, edge: Aabb, whole: [bool; 2]) {
        let slope = (self.fov * 0.5).to_radians().tan();
        for (i, fit) in whole.into_iter().enumerate() {
            if !fit {
                continue;
            }
            let camera = self.camera(i as f32);
            let arm = (camera.position - camera.target).normalize();
            let right = camera.up.cross(arm).normalize();
            let up = arm.cross(right);
            for x in [edge.min.x, edge.max.x] {
                for z in [edge.min.z, edge.max.z] {
                    let q = vec3(x, edge.max.y, z) - camera.target;
                    let radius = (q.dot(right).abs() / aspect).max(q.dot(up).abs());
                    let distance = q.dot(arm) + 1.075 * radius / slope;
                    if distance > self.distances[i] {
                        self.far += distance - self.distances[i];
                        self.distances[i] = distance;
                    }
                }
            }
        }
    }

    fn fit_motion(&mut self, aspect: f32, bounds: Aabb) -> Result<()> {
        // A tilted detail at the edge may need a tighter crop. Fit each end
        // independently so it can still pull back to the whole painting.
        if self.travels() {
            for i in 0..2 {
                let fits = |f: &Framing| covers(&f.camera(i as f32), aspect, bounds);
                if fits(self) {
                    continue;
                }
                let (mut safe, mut limit) = (0., self.distances[i]);
                for _ in 0..14 {
                    self.distances[i] = (limit + safe) * 0.5;
                    if fits(self) {
                        safe = self.distances[i]
                    } else {
                        limit = self.distances[i]
                    }
                }
                if safe == 0. {
                    return Err("the camera is too close to the paint for this tilt".into());
                }
                // Leave a sliver for intermediate angles and f32 projection error.
                self.distances[i] = safe * 0.9998;
            }
        }
        // Fit the path before rendering so there is no jump mid-shot.
        let steps = if self.travels() { 128 } else { 64 };
        for _ in 0..32 {
            if (0..=steps)
                .all(|step| covers(&self.camera(step as f32 / steps as f32), aspect, bounds))
            {
                return Ok(());
            }
            self.distances = self.distances.map(|d| d * 0.97);
        }
        Err(
            "the tilt does not fit inside the capture; try a wider capture or a shallower tilt"
                .into(),
        )
    }
}

fn covers(camera: &Camera, aspect: f32, bounds: Aabb) -> bool {
    // Only tilted shots use perspective. Direct corner rays avoid inverting
    // a projection whose near plane can sit micrometres above a detail.
    let slope = (0.5 * camera.fov.to_radians()).tan();
    let right = camera.right() * (slope * aspect);
    let up = camera.up_vector() * slope;
    let origin = camera.position;
    let forward = camera.forward();
    [-1., 1.].into_iter().all(|x| {
        [-1., 1.].into_iter().all(|y| {
            let ray = forward + right * x + up * y;
            ray.y < 0.
                && [bounds.min.y, bounds.max.y].into_iter().all(|height| {
                    let t = (height - origin.y) / ray.y;
                    let p = origin + ray * t;
                    (camera.near..=camera.far).contains(&t)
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
    #[serde(rename = "artist-view-v1")]
    Artist,
}

impl Studio {
    // Exposure scales reflections too. Restore the diffuse pigment separately,
    // leaving a little highlight headroom for the brighter lamp.
    fn exposure(self) -> f32 {
        match self {
            Self::Gallery => 1. / 8.,
            Self::Softbox => 0.75,
            Self::Artist => 1.,
        }
    }

    fn tint(self) -> f32 {
        let diffuse = match self {
            Self::Gallery | Self::Artist => 1.,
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
        } else if self == Self::Artist {
            0.765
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
    groove_shadows: bool,
    footprint: f32,
    artist: Option<artist::Artist>,
    close_up: Option<bristle_relief::CloseUp>,
    motion_blur: bool,
    follow: bool,
}

impl View {
    fn new(
        replay: &mut Replay,
        options: &ViewOptions,
        motion: &Motion,
        video: bool,
        workshop: artist::Workshop,
    ) -> Result<Self> {
        let [x, y, w, h] = replay.view();
        let crop = options.crop.unwrap_or([0, 0, w, h]);
        let crops = [crop, motion.crop_to.unwrap_or(crop)];
        if let Some(crop) = crops.into_iter().find(|&r| !contains([w, h], r)) {
            return Err(
                format!("crop {crop:?} must fit within the {w} × {h} px capture view").into(),
            );
        }
        let [_, _, cw, ch] = crop;
        let native = cw.max(ch) as u32;
        let longer = options.long_edge.unwrap_or(native);
        if !(2..=8192).contains(&longer) {
            return Err("output long edge must be between 2 and 8192 pixels".into());
        }
        let step = if video { 2 } else { 1 };
        let scaled = |n| {
            ((n as f64 * f64::from(longer) / f64::from(native * step)).round() as u32).max(1) * step
        };
        let size = options.output_size.unwrap_or([scaled(cw), scaled(ch)]);
        let mut footprint = crops
            .into_iter()
            .map(|[_, _, w, h]| (w as f32 / size[0] as f32).max(h as f32 / size[1] as f32))
            .fold(0., f32::max);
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
        if options.groove_shadows && (profile.unlit || options.flat) {
            return Err("--groove-shadows needs lit relief".into());
        }
        let mut bounds = replay.bounds(false);
        bounds.min.y = bounds.min.y.min(0.);
        bounds.max.y = bounds.max.y.max(0.);
        let aspect = size[0] as f32 / size[1] as f32;
        if options.artist_view && (options.flat || profile.unlit) {
            return Err("artist view needs a lit, raised painting".into());
        }
        if options.left_handed && !options.artist_view {
            return Err("left_handed needs artist_view".into());
        }
        if options.motion_blur && !(video && options.artist_view) {
            return Err("motion_blur needs an artist view film".into());
        }
        let panel = options.artist_view && replay.source_wh() == replay.canvas_wh();
        let heights = crops.map(|[_, _, cw, ch]| {
            if panel && [cw, ch] == [w, h] {
                (ch as f32).max(cw as f32 / aspect) * pitch * 1.18
            } else {
                (ch as f32).min(cw as f32 / aspect) * pitch
            }
        });
        let a = options
            .tilt
            .unwrap_or(if options.artist_view { 14. } else { 0. });
        let b = motion.tilt_to.unwrap_or(a);
        let azimuth = options.camera_azimuth.unwrap_or(if !options.artist_view {
            55.
        } else if options.left_handed {
            245.
        } else {
            295.
        });
        if ![a, b]
            .into_iter()
            .all(|angle| (-45.0..=45.0).contains(&angle))
            || !azimuth.is_finite()
        {
            return Err(
                "camera tilt must be between -45 and 45 degrees with a finite azimuth".into(),
            );
        }
        let angle = azimuth.rem_euclid(360.).to_radians();
        let direction = vec3(angle.cos(), 0., angle.sin());
        let artist = options
            .artist_view
            .then(|| artist::Artist::new(replay, options.left_handed, direction, size[1], workshop))
            .transpose()?;
        let targets = crops.map(|[cx, cy, cw, ch]| {
            vec3(
                center(x + cx, cw, raster_w),
                (bounds.max.y + bounds.min.y) * 0.5,
                center(y + cy, ch, raster_h),
            )
        });
        let margin = (raster_w.max(raster_h) as f32 * pitch).max(1e-5);
        let depth = bounds.max.y - bounds.min.y;
        let fov = if options.artist_view {
            // A comfortable working distance, even on a wide panel.
            36_f32.min(2. * (0.62 / aspect).atan().to_degrees())
        } else {
            catalog().camera.perspective_fov_degrees
        };
        let distances = heights.map(|height| {
            if a == 0. && b == 0. {
                margin + depth
            } else {
                height / (2. * (fov * 0.5).to_radians().tan())
            }
        });
        let mut framing = Framing {
            targets,
            heights,
            distances,
            far: distances[0].max(distances[1]) + 2. * margin + depth,
            tilts: [a.to_radians(), b.to_radians()],
            fov,
            direction,
        };
        if a != 0. || b != 0. {
            // Allow for perspective and foreshortening along the tilt.
            footprint *= 2.;
            let mut edge = bounds;
            edge.min.x += (x as f32 + 0.25) * pitch;
            edge.min.z += (y as f32 + 0.25) * pitch;
            edge.max.x = edge.min.x + (w as f32 - 0.5) * pitch;
            edge.max.z = edge.min.z + (h as f32 - 0.5) * pitch;
            if panel {
                framing.fit_easel(aspect, edge, crops.map(|crop| crop == [0, 0, w, h]));
            } else {
                framing.fit_motion(aspect, edge)?;
            }
        }

        let (metering, lamp, exposure) = if let Some(default) = options.studio_light {
            if options.profile.is_some() || finish == Finish::Profile {
                return Err("metering requires the fresh oil studio".into());
            }
            let studio = if options.softbox {
                Studio::Softbox
            } else if options.artist_view {
                Studio::Artist
            } else {
                Studio::Gallery
            };
            (
                Some(studio),
                if options.artist_view {
                    [275., 46.]
                } else {
                    replay.light_direction().unwrap_or(default)
                },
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
            _ if options.artist_view => artist::daylight(),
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
        if options.artist_view {
            // Keep the shadow camera registered to the whole easel, even if
            // the archive stores only the region under a single stroke.
            let [sw, sh] = replay.source_wh();
            let [ox, oy] = replay.source_origin();
            let span = sw.min(sh) as f32 * pitch;
            light_bounds.min.x -= ox as f32 * pitch;
            light_bounds.max.x += (sw - raster_w - ox) as f32 * pitch;
            light_bounds.min.z -= oy as f32 * pitch;
            light_bounds.max.z += (sh - raster_h - oy) as f32 * pitch;
            light_bounds.min.y -= 0.12 * span;
            light_bounds.max.y += 0.60 * span;
            light_bounds.min.z -= 0.1 * span;
            light_bounds.max.z += 0.1 * span;
        }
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
        // Subdivide only if a native interval spans at least four screen
        // pixels throughout the shot. Include a collar around the frustum
        // for the small, damped movement of the eye.
        let close_up = if artist.is_some()
            && framing
                .heights
                .into_iter()
                .all(|h| 4. * h <= pitch * size[1] as f32)
        {
            let views =
                [0., 0.25, 0.5, 0.75, 1.].map(|t| framing.camera(t).view_projection(aspect));
            replay.close_up(|tile| views.iter().any(|&vp| artist::in_view(vp, tile, 1.12)))
        } else {
            None
        };
        Ok(Self {
            renderer,
            size,
            framing,
            close_up,
            gpu,
            footprint,
            artist,
            motion_blur: options.motion_blur,
            follow: panel
                && a != 0.
                && options.crop.is_none()
                && motion.crop_to.is_none()
                && motion.tilt_to.is_none(),
            light,
            directions,
            metering,
            profile,
            finish,
            environment,
            light_bounds,
            flat: options.flat,
            groove_shadows: options.groove_shadows,
        })
    }

    fn backend(&self) -> &'static str {
        if self.gpu { "wgpu" } else { "cpu" }
    }

    /// The selected range can mix measured filaments with poses recorded
    /// as colour bundles only. Report the source data before timing skips.
    fn artist_receipt(&self, output: &mut serde_json::Value, samples: &[Sample]) {
        if self.artist.is_none() {
            return;
        }
        let (mut poses, mut guided, mut coloured, mut peak) = (0, 0, 0, 0);
        for pose in samples.iter().filter_map(|s| s.brush.as_deref()) {
            poses += 1;
            guided += usize::from(!pose.hairs.is_empty());
            coloured += usize::from(!pose.hair_paint.is_empty());
            peak = peak.max(pose.hairs.len());
        }
        output["environment_model"] = json!("artist-studio-v2");
        output["motion_blur"] = json!(self.motion_blur);
        output["brush_recording"] = json!({
            "poses": poses, "guided_poses": guided, "individual_paint_poses": coloured,
            "max_guides": peak
        });
        output["max_surface_subdivision"] = json!(if self.close_up.is_some() { 2 } else { 1 });
    }

    fn receipt(
        &self,
        replay: &Replay,
        options: &ViewOptions,
        samples: &[Sample],
        mut output: serde_json::Value,
    ) -> serde_json::Value {
        let environment = self.profile.environment.as_ref().map(|_| PANEL_MODEL);
        output["appearance"] = json!(self.profile);
        output["appearance_catalog_sha256"] = json!(catalog_sha256());
        output["finish"] = json!(self.finish);
        output["ground_f32le_sha256"] = json!(replay.finish_ground_sha256());
        output["restored_ground_f32le_sha256"] = json!(replay.restored_ground_sha256());
        output["recorded_roughness"] = json!(replay.uses_recorded_roughness());
        output["light_directions"] = json!(self.directions);
        output["metering"] = json!(self.metering);
        output["environment_model"] = json!(environment);
        output["groove_shadows"] = json!(options.groove_shadows);
        output["registration"] = json!(replay.registration(options.crop));
        if options.artist_view {
            output["artist_view"] = json!(true);
            output["left_handed"] = json!(options.left_handed);
            self.artist_receipt(&mut output, samples);
        }
        output
    }

    fn scene(&self, replay: &mut Replay, sample: usize) -> Result<Scene> {
        replay.set_groove_shadows(self.groove_shadows);
        replay.set_artist_surface(self.artist.is_some(), self.close_up);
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
        if let Some(artist) = &self.artist {
            artist.decorate(&mut scene, replay);
        }
        Ok(scene)
    }

    fn moving(&self) -> bool {
        let frame = &self.framing;
        frame.travels() || frame.tilts[0] != frame.tilts[1] || self.light[0] != self.light[1]
    }

    fn light_at(&self, progress: f32) -> Vec3 {
        self.light[0].lerp(self.light[1], progress).normalize()
    }

    fn camera_at(&self, progress: f32, gaze: Vec3) -> Camera {
        let mut camera = self.framing.camera(progress);
        camera.position += 1.45 * gaze;
        camera.target += gaze;
        if self.artist.is_some() && camera.ortho_height.is_none() {
            // Use the panel distance directly: even a whole miniature can be
            // inside the five-centimetre minimum of Camera::focus_on.
            camera = camera.focus(camera.position.distance(camera.target), 8.5);
        }
        camera
    }

    fn illuminate(&self, scene: &mut Scene, camera: Camera, light: Vec3) {
        let settings = &self.profile.fframes;
        if !self.profile.unlit {
            scene.environment = self.environment.clone();
            if let Some(artist) = &self.artist {
                artist.frame(
                    scene,
                    &camera,
                    self.size[0] as f32 / self.size[1] as f32,
                    light,
                    self.light_bounds,
                );
            }
            let (key, fill) = if let Some(studio) = self.metering {
                studio.meter(&camera, light, &mut scene.environment)
            } else {
                (settings.key, settings.fill)
            };
            scene.add(Node::light(Light::ambient(Rgb::WHITE, fill)));
            let key = Light::sun(Rgb::WHITE, key, light);
            let key = if settings.shadow > 0. || self.artist.is_some() {
                key.with_shadow(Shadow {
                    map_size: 1024,
                    softness: if self.artist.is_some() { 4.2 } else { 2. },
                    strength: if self.artist.is_some() {
                        0.70 - 0.39 * artist::window_fraction(light)
                    } else {
                        settings.shadow
                    },
                    bias: if self.artist.is_some() { 1.70 } else { 2.1 },
                    bounds: Some(self.light_bounds),
                })
            } else {
                key
            };
            scene.add(Node::light(key));
        }
    }

    fn rasterize(
        &self,
        mut scene: Scene,
        camera: Camera,
        light: Vec3,
        mut air: Vec<(Scene, Camera)>,
        first: bool,
    ) -> Result<Rendered> {
        self.illuminate(&mut scene, camera, light);
        let pigment = self
            .artist
            .as_ref()
            .filter(|_| self.gpu)
            .map(|a| a.pigment(&scene));
        // The first Metal resolve on a fresh target can differ from the
        // following draws of a stationary canvas. Prime each worker once
        // with its actual lit scene, without advancing the painting clock.
        if first && self.gpu && self.artist.is_some() {
            self.renderer.render_pixels(&scene, &camera);
        }
        let mut pixels = if air.is_empty() {
            self.renderer.render_pixels(&scene, &camera)
        } else {
            for (s, c) in &mut air {
                self.illuminate(s, *c, light);
            }
            // All moments share one recorded painting. FFrames integrates
            // the moving geometry in HDR before tone mapping or encoding.
            air.insert(air.len() / 2, (scene, camera));
            let mut moments = air.into_iter();
            self.renderer
                .render_motion_blur_pixels(moments.len(), |_| moments.next().unwrap())
        };
        // With an opaque studio wall the hardware resolve always covers
        // the whole target. Keep the edge checks for bare relief exports.
        if self.artist.is_some() && self.gpu {
            return Ok(Rendered {
                pixels,
                camera,
                pigment,
            });
        }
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
        Ok(Rendered {
            pixels,
            camera,
            pigment,
        })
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

/// Choose a real paint state for each available frame, leaving the release
/// for the next span. The opening always gets the first tick.
fn thin_pull(samples: &[Sample], ticks: usize, mut show: impl FnMut(usize)) {
    let end = samples.len() - 1;
    let t0 = samples[0].native_ms;
    let ms = samples[end].native_ms - t0;
    show(0);
    let mut cursor = 1;
    for tick in 1..ticks {
        let target = t0 + ms * tick as f64 / ticks as f64;
        // Leave room for each remaining tick, even on irregular samples.
        while cursor < end - (ticks - tick)
            && target - samples[cursor].native_ms > samples[cursor + 1].native_ms - target
        {
            cursor += 1;
        }
        show(cursor);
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
                let ms = after.native_ms - samples[anchor].native_ms;
                let budget = (ms * fps as f64 / (1000. * speed)).round().max(1.) as usize;
                let pull = &mut dwell[anchor..];
                if budget < pull.len() {
                    pull.fill(0.);
                    thin_pull(&samples[anchor..=index + 1], budget, |i| pull[i] = 1.);
                }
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

impl Timeline {
    /// Report actual display frames, including the final hold. A skipped
    /// contact has no cue. Both video frames and archive samples start at zero.
    fn cues(&self, replay: &Replay, mut frame: usize) -> Vec<serde_json::Value> {
        let mut cues = Vec::new();
        for (sample, &frames) in self.samples.clone().zip(&self.exposures) {
            if frames == 0 {
                continue;
            }
            let state = &replay.samples()[sample];
            cues.push(
                json!({"sample":sample, "revision":state.revision, "phase":state.phase,
                             "frame":frame,"frames":frames}),
            );
            frame += frames;
        }
        cues
    }
}

struct Clip {
    view: View,
    timeline: Timeline,
    motion: Motion,
}

/// Prepared on one native canvas state. Meshes and maps are held by Arc,
/// so advancing the replay cannot change a frame already being rendered.
struct Exposure<'a> {
    view: &'a View,
    scene: Scene,
    camera: Camera,
    light: Vec3,
    air: Vec<(Scene, Camera)>,
}

impl Exposure<'_> {
    fn render(self, first: bool) -> Result<Rendered> {
        self.view
            .rasterize(self.scene, self.camera, self.light, self.air, first)
    }
}

// Release the scene before handing the pixels to the encoder. Only the
// pigment maps need to outlive the GPU draw for the last visibility test.
struct Rendered {
    pixels: Pixels,
    camera: Camera,
    pigment: Option<artist::Pigment>,
}

impl Rendered {
    fn finish(mut self) -> Pixels {
        if let Some(pigment) = self.pigment {
            pigment.resolve(&self.camera, &mut self.pixels);
        }
        self.pixels
    }
}

/// None holds the previous exposure. Each clip starts with a real image.
fn prepare<'a>(
    replay: &mut Replay,
    clips: &'a [Clip],
    mut emit: impl FnMut(Option<Exposure<'a>>) -> Result<()>,
) -> Result<()> {
    for Clip {
        view,
        timeline,
        motion,
    } in clips
    {
        let fps = timeline.fps;
        let progress = motion.progress(timeline.exposures.iter().sum(), fps)?;
        let mut gaze = artist::Gaze::default();
        let mut elapsed = 0;
        for (index, &hold) in timeline.samples.clone().zip(&timeline.exposures) {
            if hold == 0 {
                continue;
            }

            let mut scene = Some(view.scene(replay, index)?);
            let flight = view.artist.as_ref().map(|_| {
                artist::Flight::at(
                    &replay.samples()[timeline.samples.clone()],
                    index - timeline.samples.start(),
                )
            });
            let ticks = flight.as_ref().map_or(0, |f| f.duration(hold, fps));
            let mut previous = None;
            for frame in 0..hold {
                let position = if view.moving() { progress(elapsed) } else { 0. };
                elapsed += 1;
                let at = flight
                    .as_ref()
                    .and_then(|f| f.position(replay, frame, ticks, hold));
                let eye = if view.follow {
                    gaze.follow(replay, at.as_ref(), fps)
                } else {
                    Vec3::ZERO
                };
                if frame > ticks
                    && previous == Some((position, eye))
                    && !flight.as_ref().is_some_and(artist::Flight::flexes)
                {
                    emit(None)?;
                    continue;
                }
                let mut current = if frame + 1 == hold {
                    scene.take().unwrap()
                } else {
                    scene.as_ref().unwrap().clone()
                };
                let mut camera = view.camera_at(position, eye);
                let light = view.light_at(position);
                let mut air = Vec::new();
                if let (Some(artist), Some(at)) = (&view.artist, at) {
                    if view.motion_blur
                        && frame > 0
                        && frame < ticks
                        && let Some(f) = &flight
                    {
                        for p in f.shutter(replay, artist, &camera, frame, ticks, view.gpu) {
                            let mut moment = current.clone();
                            let mut eye = camera;
                            artist.draw(&mut moment, replay, p, &mut eye, light);
                            air.push((moment, eye));
                        }
                    }
                    artist.draw(&mut current, replay, at, &mut camera, light);
                }
                emit(Some(Exposure {
                    view,
                    scene: current,
                    camera,
                    light,
                    air,
                }))?;
                previous = Some((position, eye));
            }
        }
    }
    Ok(())
}

fn project(
    replay: &mut Replay,
    clips: &[Clip],
    mut submit: impl FnMut(Option<Pixels>) -> Result<()>,
) -> Result<()> {
    if !clips[0].view.gpu {
        return prepare(replay, clips, |frame| {
            submit(
                frame
                    .map(|e| e.render(false))
                    .transpose()?
                    .map(Rendered::finish),
            )
        });
    }
    // Feed bounded GPU contexts in turn and retire them in exactly the
    // same order. An exposure can be on its way back from the GPU while
    // the next one uploads. A held frame still advances the queue.
    use std::sync::mpsc::sync_channel;
    let [width, height] = clips[0].view.size;
    // Each GPU context keeps full-size HDR, depth, and defocus buffers.
    // Two fit a 1920 × 1200 artist film comfortably. Keep one for larger
    // frames and for gallery exports, which have no animated brush.
    let artist = clips.iter().any(|clip| clip.view.artist.is_some());
    let lanes = if artist && u64::from(width) * u64::from(height) <= 2_400_000 {
        2
    } else {
        1
    };
    std::thread::scope(|scope| {
        let mut inputs = Vec::new();
        let mut outputs = Vec::new();
        for _ in 0..lanes {
            let (send, scenes) = sync_channel::<Option<Exposure<'_>>>(0);
            let (finish, images) = sync_channel(0);
            inputs.push(send);
            outputs.push(images);
            scope.spawn(move || {
                let mut cold = true;
                for frame in scenes {
                    let result = frame
                        .map(|e| e.render(std::mem::take(&mut cold)))
                        .transpose();
                    if finish.send(result).is_err() {
                        break;
                    }
                }
            });
        }
        let producer = scope.spawn(move || {
            let mut lane = inputs.iter().cycle();
            prepare(replay, clips, |frame| {
                lane.next()
                    .unwrap()
                    .send(frame)
                    .map_err(|_| "renderer stopped".into())
            })
        });
        for channel in outputs.iter().cycle() {
            let Ok(image) = channel.recv() else {
                break;
            };
            submit(image?.map(Rendered::finish))?;
        }
        drop(outputs);
        producer.join().map_err(|_| "scene preparation panicked")?
    })
}

fn film(replay: &mut Replay, clips: &[Clip], scratch: &Path, output: &Path) -> Result<()> {
    replay.plan_playback(clips.iter().flat_map(|clip| {
        let timeline = &clip.timeline;
        timeline
            .samples
            .clone()
            .zip(&timeline.exposures)
            .filter_map(|(sample, &ticks)| (ticks != 0).then_some(sample))
    }))?;
    let [width, height] = clips[0].view.size;
    let fps = clips[0].timeline.fps;
    let total = clips.iter().flat_map(|clip| &clip.timeline.exposures).sum();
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
    let mut last = None;
    project(replay, clips, |image| {
        if image.is_some() {
            last = image;
        }
        let pixels = last.as_ref().ok_or("no first exposure")?;
        let claim = scheduler
            .claim(0)
            .ok_or("FFrames scheduler ended before the replay")?;
        writer
            .submit(claim, &pixels.rgba)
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
    })?;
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
        Command::Board(board) => board.run(scratch)?,
        Command::Edit(edit) => edit.run(scratch)?,
        Command::Render {
            source,
            output,
            view,
            motion,
            from_sample,
            to_sample,
            after,
            at,
            timing,
            cues,
            fps,
            speed,
            hold,
        } => {
            destination(&output, "mp4")?;
            let mut replay = Replay::open_with_finish(&source, Finish::Profile)?;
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
            let mut plan = exposures(samples, fps, speed, hold, timing)?;
            let mut air_frames = 0usize;
            if view.artist_view && timing == Timing::Painting {
                artist::reveal_accents(samples, &mut plan.frames, fps, speed);
                let moves = artist::air_times(samples, fps, speed, i32::MAX as usize);
                air_frames = moves.iter().sum();
                if air_frames + plan.frames.iter().sum::<usize>() > i32::MAX as usize {
                    return Err("the selected replay is too long with brush travel".into());
                }
                for (f, add) in plan.frames.iter_mut().zip(moves) {
                    *f += add;
                }
            }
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
            let extra_frames = (frame_count - air_frames).saturating_sub(rounded as usize);
            let projection = View::new(&mut replay, &view, &motion, true, Default::default())?;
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
            let clips = [Clip {
                view: projection,
                timeline,
                motion,
            }];
            film(&mut replay, &clips, scratch, &output)?;
            let [
                Clip {
                    view: projection,
                    timeline,
                    motion,
                },
            ] = clips;
            println!(
                "{}",
                projection.receipt(&replay, &view, &replay.samples()[timeline.samples.clone()], json!({
                    "renderer": backend, "video": output, "size": projection.size, "fps": fps,
                    "frames": frame_count, "from_sample": from_sample, "to_sample": end,
                    "samples": timeline.exposures.len(), "stroke_endings": strokes,
                    "coalesced_contacts": contacts,
                    "coalesced_motion": motion_samples,
                    "sample_revision_range": revision_range, "timing": timing,
                    "shortened_waits": plan.shortened_waits, "skipped_wait_seconds": plan.skipped_wait_ms / 1000.,
                    "native_seconds": native_seconds, "duration_seconds": duration_seconds,
                    "minimum_extra_frames": extra_frames,"brush_travel_frames":air_frames,
                    "end_registration": motion.crop_to.map(|r|replay.registration(Some(r))),
                    "cues": cues.then(|| timeline.cues(&replay, 0)),
                    "output_encoding": {"id": "h264-srgb-bt709-v2", "matrix": "bt709",
                                        "primaries": "bt709", "transfer": "iec61966-2-1",
                                        "pixel_format": "yuv420p", "range": "limited"},
                }))
            );
        }
        Command::Still {
            source,
            output,
            view,
            sample,
            at,
        } => {
            destination(&output, "png")?;
            let mut replay = Replay::open_with_finish(&source, Finish::Profile)?;
            let index = select_sample(&replay, sample, at, replay.samples().len() - 1)?;
            let projection = View::new(
                &mut replay,
                &view,
                &Motion::default(),
                false,
                Default::default(),
            )?;
            let (pixels, backend) = if view.output_profile == StillOutput::NativeGridV1 {
                (replay.native_rgb(index, view.crop)?, "native-tiles")
            } else {
                let mut scene = projection.scene(&mut replay, index)?;
                let mut camera = projection.camera_at(0., Vec3::ZERO);
                let light = projection.light_at(0.);
                if let Some(artist) = &projection.artist {
                    artist.paint(
                        &mut scene,
                        &replay,
                        &replay.samples()[index],
                        &mut camera,
                        light,
                    );
                }
                let frame = Exposure {
                    view: &projection,
                    scene,
                    camera,
                    light,
                    air: Vec::new(),
                };
                let pixels = frame.render(true)?.finish();
                (pixels.to_straight_rgba(), projection.backend())
            };
            let staged = scratch.join("still.png");
            view.output_profile
                .write(&staged, &pixels, projection.size)?;
            fs::hard_link(staged, &output)?;
            println!(
                "{}",
                projection.receipt(
                    &replay,
                    &view,
                    &replay.samples()[index..=index],
                    json!({
                        "renderer": backend, "image": output, "size": projection.size,
                        "sample": index, "revision": replay.samples()[index].revision,
                        "requested_revision": at, "flat": view.flat,
                        "output_profile": view.output_profile.receipt(),
                    })
                )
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
            "fresh-oil-restoration-v1\nfresh-oil-ground-v2\nzstd-shuffle-v1\npainting-timing-v2\npainting-timing-v3\nstudio-meter-v1\nstudio-softbox-v1\noil-roughness-v1\ncamera-travel-v1\nframe-cues-v1\ngroove-shadows-v1\ndirected-cuts-v1\nartist-view-v1\nartist-studio-v2\nbrush-motion-blur-v1"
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

    #[test]
    fn a_tilted_corner_can_pull_back_to_the_whole_panel() {
        let bounds = Aabb {
            min: vec3(-0.036, -0.0004, -0.064),
            max: vec3(0.036, 0.0004, 0.064),
        };
        let heights = [0.048, 0.128];
        let distances = heights.map(|h| {
            h / (2.
                * (0.5 * catalog().camera.perspective_fov_degrees)
                    .to_radians()
                    .tan())
        });
        let mut frame = Framing {
            targets: [vec3(-0.0225, 0., -0.04), Vec3::ZERO],
            heights,
            distances,
            far: 0.54,
            tilts: [42f32.to_radians(), 0.],
            fov: catalog().camera.perspective_fov_degrees,
            direction: Vec3::Z,
        };
        let aspect = 9. / 16.;
        frame.fit_motion(aspect, bounds).unwrap();
        assert!(frame.distances[0] < distances[0]);
        assert!(frame.distances[1] >= 0.99 * distances[1]);
        assert!((0..=317).all(|step| covers(&frame.camera(step as f32 / 317.), aspect, bounds)));
    }

    fn sample(revision: usize, phase: &str, ms: u64) -> Sample {
        serde_json::from_value(json!({
            "revision": revision, "phase": phase, "native_ms": ms, "tiles": [],
        }))
        .unwrap()
    }

    #[test]
    fn detail_never_changes_a_directed_release_or_the_length_of_a_cut() {
        let coarse = [
            sample(0, "start", 0),
            sample(2, "stroke-end", 100),
            sample(3, "wait-end", 999_000),
            sample(5, "stroke-end", 999_100),
        ];
        let mut dense = vec![sample(0, "start", 0), sample(2, "stroke-start", 0)];
        dense.extend((1..100).map(|t| sample(2, "stroke", t)));
        dense.extend([
            sample(2, "stroke-end", 100),
            sample(3, "wait", 499_400),
            sample(3, "wait-end", 999_000),
            sample(5, "stroke", 999_024),
            sample(5, "stroke-end", 999_100),
        ]);
        for frames in 5..=300 {
            for hold in 0..=frames - 4 {
                let mut expected = vec![];
                for samples in [&coarse[..], &dense] {
                    let exposure = cut::fit(samples, frames, hold).unwrap();
                    assert_eq!(exposure.iter().sum::<usize>(), frames);
                    assert_eq!(exposure.last(), Some(&hold.max(1)));
                    let mut frame = 0;
                    let mut ends = vec![];
                    for (s, n) in samples.iter().zip(exposure) {
                        if s.phase.ends_with("-end") {
                            assert!(n > 0);
                            ends.push(frame);
                        }
                        frame += n;
                    }
                    if expected.is_empty() {
                        expected = ends;
                    } else {
                        assert_eq!(ends, expected);
                    }
                }
            }
        }
        assert_eq!(
            cut::fit(&dense, 2, 0)
                .unwrap()
                .into_iter()
                .filter(|&n| n > 0)
                .count(),
            2
        );
        assert_eq!(cut::fit(&coarse, 2, 0).unwrap(), [1, 0, 0, 1]);
        assert!(cut::fit(&coarse, 2, 2).is_err());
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
