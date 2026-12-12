use fframes::{
    AudioMap, Clip, Duration, FFramesContext, MediaDirectory, RenderOptions, Svgr, Video,
    cpu::CpuRenderingBackend, svgr,
};
use serde::Deserialize;
use std::path::PathBuf;

const OUT_W: f32 = 1440.0;
const OUT_H: f32 = 2560.0;

#[derive(Debug, Deserialize)]
struct ShotSpec {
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

struct TimelineShot<'a> {
    clip: Clip<'a>,
    spec: &'a ShotSpec,
    fade_in: f32,
}

struct BristleDirectorVideo<'a> {
    bg_hex: &'a str,
    total_secs: f32,
    shots: Vec<TimelineShot<'a>>,
}

impl Video for BristleDirectorVideo<'_> {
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
            let Some(img) = shot.clip.image(&frame, ctx) else {
                continue;
            };
            let spec = shot.spec;
            let local_t = (t - shot.clip.at).max(0.0);
            let u = (local_t / spec.secs).clamp(0.0, 1.0);
            let eased = if spec.ease_out {
                1.0 - (1.0 - u) * (1.0 - u)
            } else {
                0.5 - 0.5 * (std::f32::consts::PI * u).cos()
            };
            let scale = spec.scale_start + (spec.scale_end - spec.scale_start) * eased;
            let transform = camera_transform(scale, spec.focus_x, spec.focus_y);

            // The incoming image covers the outgoing one. Fading both
            // would reveal the background halfway through every dissolve.
            let opacity = if local_t < shot.fade_in {
                0.5 - 0.5 * (std::f32::consts::PI * local_t / shot.fade_in).cos()
            } else {
                1.0
            };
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

    let xfade = manifest.crossfade_sec.clamp(0.0, 1.0);
    let mut cursor = 0.0_f32;
    let mut previous = 0.0_f32;
    let mut shots = Vec::with_capacity(manifest.shots.len());
    for spec in &manifest.shots {
        if !media.videos.contains_key(&spec.clip) {
            return Err(format!("missing video clip: {}", spec.clip).into());
        }
        if spec.secs <= 0.0 || spec.clip_end_sec <= 0.0 {
            return Err(format!("invalid timing for {}", spec.clip).into());
        }
        let fade_in = xfade.min(previous.min(spec.secs) * 0.35);
        let start = cursor - fade_in;
        let clip = Clip::new(&spec.clip, 0.0..spec.clip_end_sec)
            .at(start)
            .speed((spec.clip_end_sec / f64::from(spec.secs)) as f32);
        shots.push(TimelineShot {
            clip,
            spec,
            fade_in,
        });
        cursor = start + spec.secs;
        previous = spec.secs;
    }

    let video = BristleDirectorVideo {
        bg_hex: &manifest.bg_hex,
        total_secs: cursor,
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
