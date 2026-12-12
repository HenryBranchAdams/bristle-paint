use fframes::{
    AudioMap, Clip, Duration, FFramesContext, MediaDirectory, RenderOptions, Svgr,
    Video, cpu::CpuRenderingBackend, svgr,
};
use serde::Deserialize;
use std::path::PathBuf;

const OUT_W: f32 = 1440.0;
const OUT_H: f32 = 2560.0;

#[derive(Debug, Deserialize)]
struct ShotSpec {
    #[allow(dead_code)]
    name: String,
    clip: String,
    clip_end_sec: f64,
    secs: f32,
    scale_start: f32,
    scale_end: f32,
    focus_x: f32,
    focus_y: f32,
    #[serde(default)]
    ease_out: bool,
}

#[derive(Debug, Deserialize)]
struct DirectorManifest {
    #[serde(default = "default_bg")]
    bg_hex: String,
    #[serde(default = "default_crossfade")]
    crossfade_sec: f32,
    shots: Vec<ShotSpec>,
}

fn default_bg() -> String {
    "#10141a".to_string()
}

fn default_crossfade() -> f32 {
    0.35
}

fn camera_transform(scale: f32, focus_x: f32, focus_y: f32) -> String {
    let s = scale.max(1.0);
    let min_tx = OUT_W * (1.0 - s);
    let min_ty = OUT_H * (1.0 - s);
    let tx = (OUT_W * 0.5 - focus_x * s).clamp(min_tx, 0.0);
    let ty = (OUT_H * 0.5 - focus_y * s).clamp(min_ty, 0.0);
    format!("translate({tx:.2}, {ty:.2}) scale({s:.4})")
}

struct TimelineShot {
    clip: Clip<'static>,
    start_sec: f32,
    secs: f32,
    scale_start: f32,
    scale_end: f32,
    focus_x: f32,
    focus_y: f32,
    ease_out: bool,
    fade_in: f32,
    fade_out: f32,
}

struct BristleDirectorVideo {
    bg_hex: &'static str,
    total_secs: f32,
    shots: Vec<TimelineShot>,
}

impl Video for BristleDirectorVideo {
    const FPS: usize = 60;
    const WIDTH: usize = 1440;
    const HEIGHT: usize = 2560;

    fn duration(&self) -> Duration<'_> {
        Duration::Seconds(self.total_secs)
    }

    fn audio(&self) -> AudioMap<'_> {
        AudioMap::none()
    }

    fn render_frame<'a>(&'a self, frame: fframes::Frame, ctx: &FFramesContext<'a, '_>) -> Svgr<'a> {
        let t = frame.seconds();
        let mut layers: Vec<Svgr<'a>> = Vec::with_capacity(2);

        for shot in &self.shots {
            let local_t = t - shot.start_sec;
            if local_t < 0.0 || local_t > shot.secs {
                continue;
            }
            let start_idx = (shot.start_sec * (Self::FPS as f32)).round() as usize;
            let local_frame = fframes::Frame::clone_with_scene_offset(&frame, start_idx);
            let Some(img) = shot.clip.image(&local_frame, ctx) else {
                continue;
            };
            let u = (local_t / shot.secs).clamp(0.0, 1.0);
            let eased = if shot.ease_out {
                1.0 - (1.0 - u) * (1.0 - u)
            } else {
                0.5 - 0.5 * (std::f32::consts::PI * u).cos()
            };
            let scale = shot.scale_start + (shot.scale_end - shot.scale_start) * eased;
            let transform = camera_transform(scale, shot.focus_x, shot.focus_y);

            // Smooth cosine cross-dissolve opacity on overlapping shot boundaries
            let mut opacity = 1.0_f32;
            if shot.fade_in > 0.001 && local_t < shot.fade_in {
                let f = (local_t / shot.fade_in).clamp(0.0, 1.0);
                opacity *= 0.5 - 0.5 * (std::f32::consts::PI * f).cos();
            }
            if shot.fade_out > 0.001 && local_t > shot.secs - shot.fade_out {
                let f = ((shot.secs - local_t) / shot.fade_out).clamp(0.0, 1.0);
                opacity *= 0.5 - 0.5 * (std::f32::consts::PI * f).cos();
            }
            let op_str = format!("{opacity:.4}");
            layers.push(svgr!(
                <g opacity={op_str} transform={transform}>
                    <image href={img.href()} x="0" y="0" width="1440" height="2560" />
                </g>
            ));
        }

        svgr!(
            <svg xmlns="http://www.w3.org/2000/svg" width={Self::WIDTH} height={Self::HEIGHT} viewBox="0 0 1440 2560">
                <rect width="1440" height="2560" fill={self.bg_hex} />
                {Svgr::from_iter(layers)}
            </svg>
        )
    }
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let args: Vec<String> = std::env::args().collect();
    if args.len() < 4 {
        eprintln!("usage: bristle_director <media_dir> <manifest.json> <out.mp4>");
        std::process::exit(2);
    }
    let media_dir = PathBuf::from(&args[1]);
    let manifest_path = PathBuf::from(&args[2]);
    let out_path = PathBuf::from(&args[3]);

    let manifest_text = std::fs::read_to_string(&manifest_path)?;
    let manifest: DirectorManifest = serde_json::from_str(&manifest_text)?;
    if manifest.shots.is_empty() {
        return Err("director manifest has zero shots".into());
    }

    let dir = MediaDirectory::read_folder(&media_dir)?;
    let media = dir.process_media_source()?;

    let bg_hex: &'static str = Box::leak(manifest.bg_hex.into_boxed_str());
    let xfade = manifest.crossfade_sec.clamp(0.0, 1.0);
    let n_shots = manifest.shots.len();
    let mut cursor = 0.0_f32;
    let mut shots: Vec<TimelineShot> = Vec::with_capacity(n_shots);

    for (idx, spec) in manifest.shots.into_iter().enumerate() {
        let clip_name: &'static str = Box::leak(spec.clip.into_boxed_str());
        let clip_end = spec.clip_end_sec.max(0.1);
        let secs = spec.secs.max(0.2);
        let speed = clip_end / (secs as f64);
        let overlap = if idx == 0 { 0.0 } else { xfade.min(secs * 0.35) };
        let start_sec = (cursor - overlap).max(0.0);
        let fade_in = overlap;
        let fade_out = if idx + 1 < n_shots { xfade.min(secs * 0.35) } else { 0.0 };
        shots.push(TimelineShot {
            clip: Clip::new(clip_name, 0.0..clip_end).speed(speed as f32),
            start_sec,
            secs,
            scale_start: spec.scale_start,
            scale_end: spec.scale_end,
            focus_x: spec.focus_x,
            focus_y: spec.focus_y,
            ease_out: spec.ease_out,
            fade_in,
            fade_out,
        });
        cursor = start_sec + secs;
    }

    let video = BristleDirectorVideo {
        bg_hex,
        total_secs: cursor.max(0.5),
        shots,
    };
    let options = RenderOptions {
        media: Some(&media),
        ..Default::default()
    };
    fframes::render(&out_path, &video, CpuRenderingBackend::default(), &options)?;
    println!("bristle_director render complete: {}", out_path.display());
    Ok(())
}
