//! Load evolving Bristle Paint relief as FFrames scenes, one native state at a time.
mod albedo;
pub mod appearance;
mod surface;

pub use surface::CloseUp;
use surface::{Primer, geometry};

use albedo::RegisteredMap;
use fframes::{
    rayon::prelude::*,
    three_d::{Aabb, Background, Geometry, Material, Node, Rgb, Scene, Texture, vec3},
};
use flate2::read::ZlibDecoder;
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use std::{
    collections::{BTreeMap, HashMap},
    error::Error,
    fs::File,
    io::{self, BufReader, Read},
    path::Path,
    sync::{Arc, Mutex},
};

pub type Result<T> = std::result::Result<T, Box<dyn Error + Send + Sync>>;
pub type Rect = [usize; 4];
const TILE: usize = 160;
// Decoded fields, not slot-specific geometry or finish maps. Ground fields are
// intentionally excluded. This bound is independent of replay frame count.
const TILE_CACHE_BYTES: usize = 64 * 1024 * 1024;

#[derive(Clone, Copy, Default, Deserialize, Serialize, PartialEq)]
#[serde(rename_all = "kebab-case")]
pub enum Finish {
    Profile,
    FreshOilV1,
    #[default]
    FreshOilV2,
}

#[derive(Deserialize)]
pub struct Sample {
    pub revision: usize,
    pub phase: String,
    pub native_ms: f64,
    pub brush: Option<Box<BrushPose>>,
    tiles: Vec<usize>,
    #[serde(default)]
    roughness_tiles: Vec<usize>,
}

/// Recorded in native pixels from the top left of the stored raster, halo included.
#[derive(Deserialize)]
pub struct BrushPose {
    pub name: String,
    pub head: String,
    pub width: f32,
    pub center: [f32; 2],
    pub axis: [f32; 2],
    pub pressure: f32,
    pub lean: f32,
    pub tips: Vec<Bundle>,
    #[serde(default)]
    pub hairs: Vec<Hair>,
    #[serde(default)]
    pub hair_paint: Vec<Coat>,
}

/// Measured at the same ordinal as the hair. A separate, optional track
/// lets readers of earlier recordings keep using the bundle colours.
#[derive(Deserialize)]
pub struct Coat {
    pub load: f32,
    pub red: u8,
    pub green: u8,
    pub blue: u8,
}

/// One group of neighboring hairs, with the color of the oil they carry.
#[derive(Deserialize, Clone, Copy)]
pub struct Bundle {
    pub across: f32,
    pub x: f32,
    pub y: f32,
    pub contact: f32,
    pub load: f32,
    pub red: u8,
    pub green: u8,
    pub blue: u8,
}

/// A sampled native filament in ferrule order. Root coordinates are
/// dimensionless. The position and radius of the tip are in raster sites.
#[derive(Deserialize)]
pub struct Hair {
    pub across: f32,
    pub front: f32,
    pub x: f32,
    pub y: f32,
    /// 0 free, 1 pressing, 2 bridging a gap, 3 immersed in paint.
    pub contact: u8,
    pub radius: f32,
}

impl BrushPose {
    fn valid(&self) -> bool {
        let unit = 0.0..=1.;
        let [x, y] = self.axis;
        let coordinate = |v: f32| v.abs() <= 65536.;
        !self.name.is_empty()
            && self.name.len() <= 64
            && !self.head.is_empty()
            && self.head.len() <= 64
            && (0.25..=2048.).contains(&self.width)
            && self.center.into_iter().all(coordinate)
            && (x.hypot(y) - 1.).abs() < 0.001
            && unit.contains(&self.pressure)
            && self.lean.abs() <= 1.
            && self.hairs.len() <= 96
            && (self.hair_paint.is_empty() || self.hair_paint.len() == self.hairs.len())
            && self.hair_paint.iter().all(|coat| unit.contains(&coat.load))
            && self.hairs.iter().all(|h| {
                h.across.abs() <= 1.
                    && h.front.abs() <= 4.
                    && coordinate(h.x)
                    && coordinate(h.y)
                    && h.contact <= 3
                    && (0.0..=2048.).contains(&h.radius)
            })
            && (1..=24).contains(&self.tips.len())
            && self.tips.iter().all(|t| {
                coordinate(t.x)
                    && coordinate(t.y)
                    && t.across.abs() <= 1.
                    && unit.contains(&t.contact)
                    && unit.contains(&t.load)
            })
    }
}

#[derive(Deserialize, PartialEq)]
struct Region {
    vertices: Rect,
    samples: Rect,
}

#[derive(Deserialize)]
struct Field {
    offset: u64,
    size: usize,
    sha256: String,
}

#[derive(Deserialize)]
struct Manifest {
    format: String,
    codec: Option<String>,
    revision: Option<usize>,
    light_direction: Option<[f32; 2]>,
    canvas_wh: [usize; 2],
    source_canvas_wh: Option<[usize; 2]>,
    view_xywh: Option<Rect>,
    capture_xywh: Option<Rect>,
    pitch_um: f32,
    datum_um: f32,
    min_um: f32,
    max_um: f32,
    strokes: usize,
    #[serde(default)]
    brush_track: bool,
    frames: Vec<Sample>,
    regions: Vec<Region>,
    fields: Vec<Field>,
    ground_f32le: Option<Field>,
    restored_ground_f32le: Option<Field>,
}

fn registered_regions([w, h]: [usize; 2]) -> Vec<Region> {
    let mut regions = Vec::new();
    for y in (0..h - 1).step_by(TILE) {
        for x in (0..w - 1).step_by(TILE) {
            let right = (x + TILE).min(w - 1);
            let bottom = (y + TILE).min(h - 1);
            let left = x.saturating_sub(2);
            let top = y.saturating_sub(2);
            regions.push(Region {
                vertices: [x, y, right - x + 1, bottom - y + 1],
                samples: [left, top, w.min(right + 3) - left, h.min(bottom + 3) - top],
            });
        }
    }
    regions
}

pub fn contains([w, h]: [usize; 2], [x, y, cw, ch]: Rect) -> bool {
    cw >= 2 && ch >= 2 && cw <= w && ch <= h && x <= w - cw && y <= h - ch
}

fn read_at(file: &File, output: &mut [u8], offset: u64) -> io::Result<()> {
    #[cfg(unix)]
    use std::os::unix::fs::FileExt;
    #[cfg(windows)]
    use std::os::windows::fs::FileExt;
    let mut rest = output;
    let mut at = offset;
    while !rest.is_empty() {
        #[cfg(unix)]
        let result = file.read_at(rest, at);
        #[cfg(windows)]
        let result = file.seek_read(rest, at);
        match result {
            Ok(0) => return Err(io::ErrorKind::UnexpectedEof.into()),
            Ok(n) => {
                at += n as u64;
                rest = &mut rest[n..];
            }
            Err(err) if err.kind() == io::ErrorKind::Interrupted => continue,
            Err(err) => return Err(err),
        }
    }
    Ok(())
}

type DecodedTile = Arc<[u8]>;

#[derive(Default)]
struct TileCache {
    entries: HashMap<usize, (u64, DecodedTile)>,
    order: BTreeMap<u64, usize>,
    clock: u64,
    bytes: usize,
}

impl TileCache {
    fn get(&mut self, field: usize, len: usize) -> Result<Option<DecodedTile>> {
        let Some((tick, bytes)) = self.entries.get_mut(&field) else {
            return Ok(None);
        };
        // A repeated field in a different-shaped slot must not bypass the
        // original decoded-size validation.
        if bytes.len() != len {
            return Err("native field failed its size or hash check".into());
        }
        self.order.remove(tick);
        self.clock += 1;
        *tick = self.clock;
        self.order.insert(*tick, field);
        Ok(Some(Arc::clone(bytes)))
    }

    fn insert(&mut self, field: usize, bytes: DecodedTile, limit: usize) -> Result<DecodedTile> {
        // A second Rayon worker may have populated this field during decode.
        if let Some(existing) = self.get(field, bytes.len())? {
            return Ok(existing);
        }
        if bytes.len() <= limit {
            while self.bytes > limit - bytes.len() {
                let (_, stale) = self.order.pop_first().expect("cache order matches entries");
                let (_, stale_bytes) = self.entries.remove(&stale).expect("known cache entry");
                self.bytes -= stale_bytes.len();
            }
            self.bytes += bytes.len();
            self.clock += 1;
            self.order.insert(self.clock, field);
            self.entries.insert(field, (self.clock, Arc::clone(&bytes)));
        }
        Ok(bytes)
    }
}

struct Archive {
    manifest: Manifest,
    zstd: bool,
    fields: File,
    tiles: Mutex<TileCache>,
    planned_reads: Vec<u8>,
}

impl Archive {
    fn open(folder: &Path) -> Result<Self> {
        let mut manifest: Manifest =
            serde_json::from_reader(BufReader::new(File::open(folder.join("manifest.json"))?))?;
        let fields = File::open(folder.join("fields.bin"))?;
        let length = fields.metadata()?.len();
        let [w, h] = manifest.canvas_wh;
        let view = manifest.view_xywh.unwrap_or([0, 0, w, h]);
        let (zstd, roughness) = match (manifest.format.as_str(), manifest.codec.as_deref()) {
            ("bristle-native-tile-replay/1", None) => (false, false),
            ("bristle-native-tile-replay/2", None) => (true, false),
            ("bristle-native-tile-replay/3", Some("zlib")) => (false, true),
            ("bristle-native-tile-replay/3", Some("zstd-shuffle")) => (true, true),
            _ => return Err("invalid native tile archive format or codec".into()),
        };
        if !(2..=4096).contains(&w)
            || !(2..=4096).contains(&h)
            || !contains([w, h], view)
            || manifest.capture_xywh.is_some_and(|[x, y, cw, ch]| {
                [cw, ch] != [w, h] || x.checked_add(w).is_none() || y.checked_add(h).is_none()
            })
            || !(0.0..=1e9).contains(&manifest.pitch_um)
            || manifest.pitch_um < 1e-9
            || !manifest.datum_um.is_finite()
            || !manifest.min_um.is_finite()
            || !manifest.max_um.is_finite()
            || manifest.min_um > manifest.max_um
            || manifest.regions != registered_regions([w, h])
            || manifest.frames.is_empty()
            || manifest.fields.iter().any(|entry| {
                entry.size == 0
                    || entry.size > 2_000_000
                    || entry.offset.saturating_add(entry.size as u64) > length
            })
            || ((roughness || manifest.restored_ground_f32le.is_some())
                && manifest.ground_f32le.is_none())
            || manifest
                .ground_f32le
                .iter()
                .chain(&manifest.restored_ground_f32le)
                .any(|field| {
                    field.size == 0
                        || field.size > w * h * 8 + 1024
                        || field.offset.saturating_add(field.size as u64) > length
                })
        {
            return Err("invalid native tile archive".into());
        }
        let mut brushes = HashMap::new();
        for f in &mut manifest.frames {
            let Some(b) = f.brush.as_mut() else { continue };
            if !matches!(f.phase.as_str(), "stroke-start" | "stroke" | "stroke-end") || !b.valid() {
                return Err("invalid recorded brush pose".into());
            }
            b.tips.sort_by(|a, b| a.across.total_cmp(&b.across));
            let spec = (&b.head, b.width);
            if brushes.insert(&b.name, spec).is_some_and(|old| old != spec) || brushes.len() > 64 {
                return Err("inconsistent brushes in recording".into());
            }
        }
        manifest.brush_track |= !brushes.is_empty();
        if manifest.brush_track
            && manifest.source_canvas_wh.is_some_and(|size| {
                size.into_iter().any(|n| n > 4096)
                    || !contains(size, manifest.capture_xywh.unwrap_or([0, 0, w, h]))
            })
        {
            return Err("brush recording does not fit its source canvas".into());
        }
        let frames = &manifest.frames;
        if !matches!(frames[0].phase.as_str(), "blank" | "start")
            || manifest
                .revision
                .is_some_and(|r| r < frames.last().unwrap().revision)
            || frames.iter().filter(|f| f.phase == "stroke-end").count() != manifest.strokes
            || frames.iter().any(|f| {
                !f.native_ms.is_finite()
                    || f.native_ms < 0.
                    || f.tiles.len() != manifest.regions.len()
                    || f.roughness_tiles.len() != if roughness { manifest.regions.len() } else { 0 }
                    || f.tiles
                        .iter()
                        .chain(&f.roughness_tiles)
                        .any(|&i| i >= manifest.fields.len())
            })
            || frames
                .windows(2)
                .any(|p| p[0].native_ms > p[1].native_ms || p[0].revision > p[1].revision)
        {
            return Err("invalid native replay sample order or tile references".into());
        }
        if zstd || roughness {
            let mut field_shapes = vec![None; manifest.fields.len()];
            for frame in frames {
                for (ids, channels) in [(&frame.tiles, 7), (&frame.roughness_tiles, 1)] {
                    for (&field, region) in ids.iter().zip(&manifest.regions) {
                        let [_, _, sw, sh] = region.samples;
                        let shape = [sw, sh, channels];
                        if field_shapes[field]
                            .replace(shape)
                            .is_some_and(|old| old != shape)
                        {
                            return Err("inconsistent native tile shape or channels".into());
                        }
                    }
                }
            }
        }
        Ok(Self {
            manifest,
            zstd,
            fields,
            tiles: Mutex::default(),
            planned_reads: Vec::new(),
        })
    }

    fn read_field(&self, entry: &Field, len: usize, rgb_bytes: usize) -> Result<Vec<u8>> {
        let scratch = if self.zstd { len - rgb_bytes } else { 0 };
        let mut compressed = Vec::with_capacity(entry.size.max(scratch));
        compressed.resize(entry.size, 0);
        read_at(&self.fields, &mut compressed, entry.offset)?;
        // Leave one extra byte so oversized output fails the size check.
        let mut data = Vec::with_capacity(len + 1);
        if self.zstd {
            if zstd::zstd_safe::find_frame_compressed_size(&compressed)
                .map_err(|_| "invalid Zstandard frame")?
                != compressed.len()
            {
                return Err("expected one Zstandard frame per native field".into());
            }
            // The positional read is already buffered and contains one frame.
            let mut decoder =
                zstd::stream::read::Decoder::with_buffer(compressed.as_slice())?.single_frame();
            decoder.window_log_max(26)?;
            data.resize(len + 1, 0);
            let mut filled = 0;
            while filled < data.len() {
                let n = decoder.read(&mut data[filled..])?;
                if n == 0 {
                    break;
                }
                filled += n;
            }
            data.truncate(filled);
            if data.len() == len && rgb_bytes != len {
                // Reuse the compressed input as scratch. Leave RGB in place
                // and interleave the four byte planes of each height in place.
                let heights = &mut data[rgb_bytes..];
                compressed.clear();
                compressed.extend_from_slice(heights);
                let (sites, tail) = heights.as_chunks_mut::<4>();
                debug_assert!(tail.is_empty());
                let n = sites.len();
                let (a, rest) = compressed.split_at(n);
                let (b, rest) = rest.split_at(n);
                let (c, d) = rest.split_at(n);
                for i in 0..n {
                    sites[i] = [a[i], b[i], c[i], d[i]];
                }
            }
        } else {
            ZlibDecoder::new(compressed.as_slice())
                .take(len as u64 + 1)
                .read_to_end(&mut data)?;
        }
        if data.len() != len || format!("{:x}", Sha256::digest(&data)) != entry.sha256 {
            return Err("native field failed its size or hash check".into());
        }
        Ok(data)
    }

    fn read_tile(&self, slot: usize, field: usize) -> Result<DecodedTile> {
        let [_, _, sw, sh] = self.manifest.regions[slot].samples;
        self.cached(field, sw * sh * 7, sw * sh * 3)
    }

    fn cached(&self, field: usize, len: usize, prefix: usize) -> Result<DecodedTile> {
        if self.planned_reads.get(field) == Some(&1) {
            return Ok(self
                .read_field(&self.manifest.fields[field], len, prefix)?
                .into());
        }
        if let Some(bytes) = self
            .tiles
            .lock()
            .map_err(|_| "tile cache unavailable")?
            .get(field, len)?
        {
            return Ok(bytes);
        }
        // Do not hold a lock during reading, decompressing, or hashing.
        let bytes = self
            .read_field(&self.manifest.fields[field], len, prefix)?
            .into();
        self.tiles
            .lock()
            .map_err(|_| "tile cache unavailable")?
            .insert(field, bytes, TILE_CACHE_BYTES)
    }

    fn tile(
        &self,
        slot: usize,
        field: usize,
        flat: bool,
        oil: Option<&PreparedOil>,
        groove_shadows: bool,
    ) -> Result<PaintTile> {
        let region = &self.manifest.regions[slot];
        let [_, _, sw, sh] = region.samples;
        let pixels = sw * sh;
        let data = self.read_tile(slot, field)?;
        // free_surface_um is already relative to the archived datum.
        let mut heights: Vec<_> = data[pixels * 3..]
            .as_chunks::<4>()
            .0
            .iter()
            .map(|&b| f32::from_le_bytes(b))
            .collect();
        if heights
            .iter()
            .any(|&z| !z.is_finite() || z < self.manifest.min_um || z > self.manifest.max_um)
        {
            return Err(format!("height outside the recorded range in tile {field}").into());
        }
        let roughness = oil.and_then(|prepared| {
            let finish = appearance::fresh_oil();
            let [left, top, _, _] = region.samples;
            let stride = self.manifest.canvas_wh[0];
            let mut rgb = prepared
                .roughness_tiles
                .is_empty()
                .then(|| Vec::with_capacity(pixels * 3));
            for (row, surface) in heights.chunks_exact_mut(sw).enumerate() {
                let start = (top + row) * stride + left;
                for (column, height) in surface.iter_mut().enumerate() {
                    let site = start + column;
                    if let Some(rgb) = &mut rgb {
                        let depth = *height - prepared.original[site];
                        rgb.extend_from_slice(&[0, finish.roughness_byte(depth), 0]);
                    }
                    *height = prepared.display_height(*height, site);
                }
            }
            rgb
        });
        let mesh = geometry(
            region,
            self.manifest.canvas_wh,
            self.manifest.pitch_um,
            &heights,
            flat,
            oil.filter(|_| !flat).and_then(|p| p.primer.as_ref()),
        );
        Ok(PaintTile {
            geometry: Arc::new(mesh),
            color: data[..pixels * 3].to_vec(),
            roughness,
            visibility: groove_shadows
                .then(|| groove_visibility(&heights, sw, self.manifest.pitch_um)),
        })
    }
}

struct PaintTile {
    geometry: Arc<Geometry>,
    color: Vec<u8>,
    roughness: Option<Vec<u8>>,
    visibility: Option<Vec<u8>>,
}

/// Approximate the fraction of diffuse light reaching a site from above
/// the tangent plane. Each tile already includes two sites of real neighbors.
/// Leave the outer two sites of the capture unshaded where the horizon is unknown.
fn groove_visibility(z: &[f32], stride: usize, pitch: f32) -> Vec<u8> {
    let mut rgb = vec![255; 3 * z.len()];
    let pitch2 = pitch * pitch;
    for y in 2..(z.len() / stride).saturating_sub(2) {
        for x in 2..stride.saturating_sub(2) {
            let i = y * stride + x;
            let dx = (z[i + 1] - z[i - 1]) * 0.5;
            let dy = (z[i + stride] - z[i - stride]) * 0.5;
            let up2 = pitch2 / (pitch2 + dx * dx + dy * dy);
            let mut blocked = 0.;
            for (step, tangent, distance2) in [
                (1, dx, pitch2),
                (stride, dy, pitch2),
                (stride + 1, dy + dx, 2. * pitch2),
                (stride - 1, dy - dx, 2. * pitch2),
            ] {
                // Higher of the near and far slopes on either side.
                // Squared sine of the horizon angle weights a diffuse hemisphere.
                let sector = |rise: f32, plane: f32| {
                    (rise - plane).max(0.).powi(2) / (distance2 + rise * rise)
                };
                let a = (z[i + step] - z[i]).max((z[i + 2 * step] - z[i]) * 0.5);
                let b = (z[i - step] - z[i]).max((z[i - 2 * step] - z[i]) * 0.5);
                blocked += sector(a, tangent) + sector(b, -tangent);
            }
            // FFrames samples the red channel of a linear occlusion map.
            rgb[3 * i] = (255. * (1. - up2 * blocked / 8.)).round() as u8;
        }
    }
    rgb
}

fn restored_height(surface: f32, original: f32, replacement: f64) -> f32 {
    // Keep the measured thickness until the single rounding to the output grid.
    (f64::from(surface) - f64::from(original) + replacement) as f32
}

/// Reusable adapter for FFrames projects. Its cache keeps the tiles of the current sample.
pub struct Replay {
    archive: Archive,
    meshes: Vec<Option<(usize, Arc<Geometry>)>>,
    albedo: RegisteredMap,
    visibility: Option<RegisteredMap>,
    oil: Option<PreparedOil>,
    finish: Finish,
    flat: bool,
}

struct PreparedOil {
    original: Vec<f32>,
    restored: Option<Vec<f32>>,
    finish: Finish,
    map: RegisteredMap,
    roughness_tiles: Vec<usize>,
    delta_range: [f32; 2],
    primer: Option<Primer>,
}

impl PreparedOil {
    fn display_ground(&self, site: usize) -> f64 {
        let ground = self.restored.as_deref().unwrap_or(&self.original)[site];
        if self.finish == Finish::FreshOilV2 {
            appearance::fresh_oil().ground_relief_fraction * f64::from(ground)
        } else {
            f64::from(ground)
        }
    }

    fn display_height(&self, surface: f32, site: usize) -> f32 {
        if self.finish == Finish::FreshOilV1 && self.restored.is_none() {
            return surface;
        }
        restored_height(surface, self.original[site], self.display_ground(site))
    }
}

fn archived_studio_ground(manifest: &Manifest, field: &Field) -> Result<Option<Vec<f32>>> {
    let oil = appearance::fresh_oil();
    if field.sha256 != oil.legacy_scan
        || manifest.canvas_wh != [600, 300]
        || manifest.source_canvas_wh != Some([600, 300])
        || manifest.capture_xywh != Some([0, 0, 600, 300])
        || manifest.pitch_um != 50.
        || manifest.datum_um != 0.
    {
        return Ok(None);
    }
    // An older full capture may carry the original bare plane without a display replacement.
    // A cropped plane alone cannot distinguish other canvases that shared that patch.
    let bytes = include_bytes!("../../../bristle_paint/materials/studio-ground.f32le");
    if bytes.len() != 600 * 300 * 4 || format!("{:x}", Sha256::digest(bytes)) != oil.studio_scan {
        return Err("studio ground differs from the registered replay restoration".into());
    }
    Ok(Some(
        bytes
            .as_chunks::<4>()
            .0
            .iter()
            .map(|&b| f32::from_le_bytes(b))
            .collect(),
    ))
}

impl Replay {
    pub fn open(folder: impl AsRef<Path>) -> Result<Self> {
        Self::open_with_finish(folder, Finish::default())
    }

    pub fn open_with_finish(folder: impl AsRef<Path>, finish: Finish) -> Result<Self> {
        let archive = Archive::open(folder.as_ref())?;
        let meshes = vec![None; archive.manifest.regions.len()];
        let albedo =
            RegisteredMap::new(archive.manifest.canvas_wh, &archive.manifest.regions, true);
        let mut replay = Self {
            archive,
            meshes,
            albedo,
            visibility: None,
            oil: None,
            finish: Finish::Profile,
            flat: false,
        };
        replay.set_finish(finish)?;
        Ok(replay)
    }

    pub fn samples(&self) -> &[Sample] {
        &self.archive.manifest.frames
    }

    /// For a known cut, reserve the decoded cache for fields that will
    /// be loaded again. An unchanged tile can span hundreds of samples
    /// while its prepared mesh and maps need only a single decode.
    /// The plan is a hint. Seeking elsewhere still reads and checks the
    /// requested fields, and an unplanned replay retains the ordinary LRU.
    pub fn plan_playback(&mut self, order: impl IntoIterator<Item = usize>) -> Result<()> {
        let m = &self.archive.manifest;
        let mut reads = vec![0u8; m.fields.len()];
        let mut loaded = vec![usize::MAX; 2 * m.regions.len()];
        for index in order {
            let frame = m.frames.get(index).ok_or("sample is outside the capture")?;
            for (slot, &id) in loaded
                .iter_mut()
                .zip(frame.tiles.iter().chain(&frame.roughness_tiles))
            {
                if *slot != id {
                    *slot = id;
                    reads[id] = reads[id].saturating_add(1);
                }
            }
        }
        self.archive.planned_reads = reads;
        Ok(())
    }

    /// Shade narrow grooves using the rendered paint heights. Flat views stay flat.
    pub fn set_groove_shadows(&mut self, enabled: bool) {
        if enabled == self.visibility.is_some() {
            return;
        }
        let manifest = &self.archive.manifest;
        self.visibility =
            enabled.then(|| RegisteredMap::new(manifest.canvas_wh, &manifest.regions, false));
        if enabled {
            self.meshes.fill(None);
        }
    }

    /// Custom compositions open with fresh oil. Select Profile to reproduce older materials.
    pub fn set_finish(&mut self, finish: Finish) -> Result<()> {
        if finish == self.finish {
            return Ok(());
        }
        let manifest = &self.archive.manifest;
        let oil = if finish != Finish::Profile
            && let Some(field) = &manifest.ground_f32le
        {
            let [w, h] = manifest.canvas_wh;
            let read_ground = |entry: &Field| -> Result<Vec<f32>> {
                let data = self.archive.read_field(entry, w * h * 4, 0)?;
                let plane: Vec<_> = data
                    .as_chunks::<4>()
                    .0
                    .iter()
                    .map(|&b| f32::from_le_bytes(b))
                    .collect();
                if plane.iter().any(|h| !h.is_finite()) {
                    return Err("nonfinite prepared ground".into());
                }
                Ok(plane)
            };
            let original = read_ground(field)?;
            let restored = match &manifest.restored_ground_f32le {
                Some(field) => Some(read_ground(field)?),
                None => archived_studio_ground(manifest, field)?,
            };
            let mut prepared = PreparedOil {
                original,
                restored,
                finish,
                primer: None,
                roughness_tiles: if finish == Finish::FreshOilV2 {
                    vec![usize::MAX; manifest.frames[0].roughness_tiles.len()]
                } else {
                    Vec::new()
                },
                delta_range: [0.; 2],
                map: RegisteredMap::new([w, h], &manifest.regions, false),
            };
            for (site, old) in prepared.original.iter().enumerate() {
                let delta = (prepared.display_ground(site) - f64::from(*old)) as f32;
                prepared.delta_range[0] = prepared.delta_range[0].min(delta);
                prepared.delta_range[1] = prepared.delta_range[1].max(delta);
            }
            Some(prepared)
        } else {
            None
        };
        self.oil = oil;
        self.finish = finish;
        self.meshes.fill(None);
        Ok(())
    }

    /// The verified plane used to evaluate the material in this render.
    pub fn finish_ground_sha256(&self) -> Option<&str> {
        self.oil.as_ref()?;
        self.archive
            .manifest
            .ground_f32le
            .as_ref()
            .map(|f| f.sha256.as_str())
    }

    pub fn restored_ground_sha256(&self) -> Option<&str> {
        self.oil.as_ref()?.restored.as_ref()?;
        Some(
            self.archive
                .manifest
                .restored_ground_f32le
                .as_ref()
                .map_or(appearance::fresh_oil().studio_scan.as_str(), |f| {
                    f.sha256.as_str()
                }),
        )
    }

    /// The last recorded material state at or before a committed journal revision.
    /// Loads and wipes can advance the journal without adding a visible sample.
    pub fn sample_at_revision(&self, revision: usize) -> Result<usize> {
        let samples = self.samples();
        let first = samples[0].revision;
        let last = self
            .archive
            .manifest
            .revision
            .unwrap_or_else(|| samples.last().unwrap().revision);
        if !(first..=last).contains(&revision) {
            return Err(format!(
                "revision {revision} is outside the captured range {first}–{last}"
            )
            .into());
        }
        Ok(samples.partition_point(|s| s.revision <= revision) - 1)
    }

    pub fn canvas_wh(&self) -> [usize; 2] {
        self.archive.manifest.canvas_wh
    }

    pub fn source_wh(&self) -> [usize; 2] {
        self.archive
            .manifest
            .source_canvas_wh
            .unwrap_or(self.canvas_wh())
    }

    /// Top left of the stored raster in the original panel, including its halo.
    pub fn source_origin(&self) -> [usize; 2] {
        let m = &self.archive.manifest;
        match (m.source_canvas_wh, m.capture_xywh) {
            (Some(_), Some([x, y, _, _])) => [x, y],
            _ => [0, 0],
        }
    }

    /// A recorded passage can have no brush contacts, e.g. a hold or a wait.
    pub fn has_brush_track(&self) -> bool {
        self.archive.manifest.brush_track
    }

    /// Number of root paint meshes in a scene before adding any other objects.
    pub fn tile_count(&self) -> usize {
        self.meshes.len()
    }

    /// Full-resolution sRGB pigment for local reflections, after loading a
    /// scene. Like surface_at, this refers to the last prepared sample only.
    pub fn pigment(&self) -> &[[u8; 4]] {
        self.albedo.pixels()
    }

    /// Ambient visibility at each site of that sample, when enabled. A
    /// material several tiles wide can use the same underlying measurements.
    pub fn groove_map(&self) -> Option<&[[u8; 4]]> {
        self.visibility
            .as_ref()
            .filter(|_| !self.flat)
            .map(RegisteredMap::pixels)
    }

    /// Direction of the painter's lamp in degrees, when the capture records it.
    pub fn light_direction(&self) -> Option<[f32; 2]> {
        self.archive.manifest.light_direction
    }

    pub fn uses_recorded_roughness(&self) -> bool {
        self.oil
            .as_ref()
            .is_some_and(|oil| !oil.roughness_tiles.is_empty())
    }

    pub fn pitch_m(&self) -> f32 {
        self.archive.manifest.pitch_um * 1e-6
    }

    /// The visible rectangle in the stored raster, excluding any captured halo.
    pub fn view(&self) -> Rect {
        let [w, h] = self.canvas_wh();
        self.archive.manifest.view_xywh.unwrap_or([0, 0, w, h])
    }

    /// Physical registration of a render crop. Source coordinates require an archived origin.
    pub fn registration(&self, crop: Option<Rect>) -> serde_json::Value {
        let manifest = &self.archive.manifest;
        let [x, y, w, h] = self.view();
        let rect = crop.unwrap_or([0, 0, w, h]);
        let source = manifest
            .capture_xywh
            .map(|[cx, cy, _, _]| [cx + x + rect[0], cy + y + rect[1], rect[2], rect[3]]);
        serde_json::json!({
            "pitch_um": manifest.pitch_um, "datum_um": manifest.datum_um,
            "stored_raster_wh": manifest.canvas_wh, "view_xywh": self.view(),
            "crop_in_view_xywh": rect, "crop_in_source_xywh": source,
        })
    }

    /// Read the stored unlit RGB planes on the native grid, relative to the visible view.
    pub fn native_rgb(&self, sample: usize, crop: Option<Rect>) -> Result<Vec<u8>> {
        let [vx, vy, vw, vh] = self.view();
        let rect = crop.unwrap_or([0, 0, vw, vh]);
        if !contains([vw, vh], rect) {
            return Err("the detail crop must be inside the captured view".into());
        }
        let [cx, cy, w, h] = rect;
        let (x, y) = (vx + cx, vy + cy);
        let ids = &self
            .samples()
            .get(sample)
            .ok_or("sample is outside the capture")?
            .tiles;
        let [cw, ch] = self.canvas_wh();
        let mut rgb = vec![0; w * h * 3];
        for (slot, (&id, region)) in ids.iter().zip(&self.archive.manifest.regions).enumerate() {
            let [tx, ty, tw, th] = region.vertices;
            // Assign a shared row or column to the tile beginning there.
            let x0 = x.max(tx);
            let y0 = y.max(ty);
            let x1 = (x + w).min(tx + tw - usize::from(tx + tw < cw));
            let y1 = (y + h).min(ty + th - usize::from(ty + th < ch));
            if x0 >= x1 || y0 >= y1 {
                continue;
            }
            let data = self.archive.read_tile(slot, id)?;
            let [sx, sy, stride, _] = region.samples;
            let bytes = (x1 - x0) * 3;
            for row in y0..y1 {
                let src = ((row - sy) * stride + x0 - sx) * 3;
                let dst = ((row - y) * w + x0 - x) * 3;
                rgb[dst..dst + bytes].copy_from_slice(&data[src..src + bytes]);
            }
        }
        Ok(rgb)
    }

    /// Bounds for the entire sequence in metres, for stable camera and shadow placement.
    pub fn bounds(&self, flat: bool) -> Aabb {
        let [w, h] = self.canvas_wh();
        let x = w as f32 * self.pitch_m() * 0.5;
        let z = h as f32 * self.pitch_m() * 0.5;
        let delta = self.oil.as_ref().map_or([0.; 2], |oil| oil.delta_range);
        let [lo, hi] = if flat {
            [0., 0.]
        } else {
            [
                (self.archive.manifest.min_um + delta[0]) * 1e-6,
                (self.archive.manifest.max_um + delta[1]) * 1e-6,
            ]
        };
        Aabb {
            min: vec3(-x, lo, -z),
            max: vec3(x, hi, z),
        }
    }

    /// Build the requested unlit scene before handing it to the caller's camera and lamps.
    pub fn scene(&mut self, sample: usize, flat: bool) -> Result<Scene> {
        self.scene_for_footprint(sample, flat, 1.)
    }

    /// Prepare color filtering for the estimated maximum native sites per output pixel.
    /// Wide footprints share a full-surface mipmap. Both paths reuse the geometry tiles.
    pub fn scene_for_footprint(
        &mut self,
        sample: usize,
        flat: bool,
        footprint: f32,
    ) -> Result<Scene> {
        let archive = &self.archive;
        let frame = archive
            .manifest
            .frames
            .get(sample)
            .ok_or("sample is outside the capture")?;
        let ids = &frame.tiles;
        if self.flat != flat {
            self.meshes.fill(None);
            self.flat = flat;
        }
        let oil = self.oil.as_ref();
        let groove_shadows = !flat && self.visibility.is_some();
        let changed: Vec<_> = self
            .meshes
            .par_iter()
            .zip(ids.par_iter())
            .enumerate()
            .filter(|(_, (mesh, id))| mesh.as_ref().is_none_or(|(cached, _)| *cached != **id))
            .map(|(slot, (_, &id))| {
                Ok((slot, id, archive.tile(slot, id, flat, oil, groove_shadows)?))
            })
            .collect::<Result<_>>()?;
        for (slot, id, tile) in changed {
            self.meshes[slot] = Some((id, tile.geometry));
            let region = &archive.manifest.regions[slot];
            self.albedo.update(region, &tile.color);
            if let (Some(map), Some(rgb)) = (&mut self.visibility, tile.visibility) {
                map.update(region, &rgb);
            }
            if let (Some(oil), Some(roughness)) = (&mut self.oil, tile.roughness) {
                oil.map.update(region, &roughness);
            }
        }
        // A waiting film can dull with no changes to the mesh or pigment.
        if let Some(oil) = &mut self.oil {
            for (slot, (loaded, &id)) in oil
                .roughness_tiles
                .iter_mut()
                .zip(&frame.roughness_tiles)
                .enumerate()
            {
                if *loaded == id {
                    continue;
                }
                let region = &archive.manifest.regions[slot];
                let [_, _, w, h] = region.samples;
                let data = archive.cached(id, w * h, w * h)?;
                let rgb: Vec<u8> = data.iter().flat_map(|&r| [0, r, 0]).collect();
                oil.map.update(region, &rgb);
                *loaded = id;
            }
        }
        let colors = self.albedo.textures(footprint);
        let visibility = self
            .visibility
            .as_mut()
            .filter(|_| !flat)
            .map(|map| map.textures(footprint));
        let finishes = self.oil.as_mut().map(|oil| oil.map.textures(footprint));
        let mut scene = Scene::new().background(Background::Transparent);
        for (slot, (mesh, color)) in self.meshes.iter().zip(colors).enumerate() {
            let geometry = Arc::clone(&mesh.as_ref().expect("loaded replay mesh").1);
            let mut node = paint_mesh(geometry, color);
            let material = node.material_mut().expect("paint mesh");
            if let Some(maps) = &visibility {
                material.ao_map = Some(Arc::clone(&maps[slot]));
            }
            if self.finish != Finish::Profile {
                material.clearcoat = 0.;
                material.roughness = appearance::fresh_oil().unregistered_roughness;
                if let Some(maps) = &finishes {
                    material.metal_rough_map = Some(Arc::clone(&maps[slot]));
                    material.roughness = 1.;
                }
            }
            scene.add(node);
        }
        Ok(scene)
    }
}

fn paint_mesh(geometry: Arc<Geometry>, texture: Arc<Texture>) -> Node {
    let paint = &appearance::catalog().material;
    let material = Material::standard(Rgb::WHITE)
        .map(texture)
        .metalness(paint.metalness)
        .roughness(paint.roughness)
        .clearcoat(paint.clearcoat);
    Node::mesh(geometry, material).shadows(true, true)
}

#[cfg(test)]
mod tests {
    use super::albedo::{Patch, Raster};
    use super::*;

    #[test]
    fn grooves_use_real_neighbors_across_a_tile_boundary() {
        let (width, height) = (180, 9);
        let mut z: Vec<_> = (0..width * height)
            .map(|i| (i % width) as f32 * 7. + (i / width) as f32 * 5.)
            .collect();
        assert!(groove_visibility(&z, width, 50.).iter().all(|v| *v == 255));
        // Each wall is two cells from the join. Both tiles must see both walls.
        for row in z.chunks_exact_mut(width) {
            row[158] += 90.;
            row[162] += 90.;
        }
        let whole = groove_visibility(&z, width, 50.);
        let middle = whole[3 * (4 * width + 160)];
        assert!(middle < 220);
        for region in registered_regions([width, height]) {
            let [x, _, stride, _] = region.samples;
            let tile: Vec<_> = z
                .chunks_exact(width)
                .flat_map(|row| row[x..x + stride].iter().copied())
                .collect();
            let shaded = groove_visibility(&tile, stride, 50.);
            assert_eq!(shaded[3 * (4 * stride + 160 - x)], middle);
        }
    }

    #[test]
    fn decoded_cache_is_byte_bounded_and_evicts_least_recently_used() {
        let mut cache = TileCache::default();
        let tile = |byte| Arc::<[u8]>::from([byte; 7]);
        let first = cache.insert(1, tile(1), 14).unwrap();
        cache.insert(2, tile(2), 14).unwrap();
        assert!(Arc::ptr_eq(&first, &cache.get(1, 7).unwrap().unwrap()));
        assert!(cache.get(1, 14).is_err());
        cache.insert(3, tile(3), 14).unwrap();
        assert!(cache.get(2, 7).unwrap().is_none());
        assert!(cache.get(1, 7).unwrap().is_some());
        assert_eq!(cache.bytes, 14);
        let held = cache.insert(4, Arc::from([0; 21]), 14).unwrap();
        assert_eq!(held.len(), 21);
        assert!(cache.get(4, 21).unwrap().is_none());
        assert_eq!(cache.bytes, 14);
    }

    #[test]
    fn positional_reads_share_a_file_without_moving_unix_cursor() {
        let mut file = File::open(concat!(env!("CARGO_MANIFEST_DIR"), "/Cargo.toml")).unwrap();
        let expected = std::fs::read(concat!(env!("CARGO_MANIFEST_DIR"), "/Cargo.toml")).unwrap();
        #[cfg(unix)]
        {
            use std::io::Seek;
            file.seek(io::SeekFrom::Start(23)).unwrap();
        }
        std::thread::scope(|scope| {
            for offset in 0..16 {
                let expected = &expected[offset..offset + 17];
                let file = &file;
                scope.spawn(move || {
                    let mut bytes = [0; 17];
                    read_at(file, &mut bytes, offset as u64).unwrap();
                    assert_eq!(&bytes, expected);
                });
            }
        });
        #[cfg(unix)]
        {
            use std::io::Seek;
            assert_eq!(file.stream_position().unwrap(), 23);
        }
        let mut past_end = [0; 2];
        assert_eq!(
            read_at(&file, &mut past_end, (expected.len() - 1) as u64)
                .unwrap_err()
                .kind(),
            io::ErrorKind::UnexpectedEof
        );
    }

    /// Run manually with BRISTLE_BENCH_ARCHIVE=/path/to/capture and
    /// cargo test --release repeated_tile_decode -- --ignored --nocapture
    #[test]
    #[ignore = "requires a local relief tile archive directory"]
    fn repeated_tile_decode() {
        let folder = std::env::var_os("BRISTLE_BENCH_ARCHIVE").expect("archive directory");
        let archive = Archive::open(Path::new(&folder)).unwrap();
        let sample = &archive.manifest.frames[0];
        let count = sample.tiles.len().min(100);
        let decode = |slot: usize| {
            let [_, _, w, h] = archive.manifest.regions[slot].samples;
            archive.read_field(
                &archive.manifest.fields[sample.tiles[slot]],
                w * h * 7,
                w * h * 3,
            )
        };
        for slot in 0..count {
            let bytes = archive.read_tile(slot, sample.tiles[slot]).unwrap();
            assert_eq!(bytes.as_ref(), &decode(slot).unwrap());
        }
        let start = std::time::Instant::now();
        for _ in 0..30 {
            for slot in 0..count {
                std::hint::black_box(decode(slot).unwrap());
            }
        }
        let uncached = start.elapsed();
        let start = std::time::Instant::now();
        for _ in 0..30 {
            for slot in 0..count {
                std::hint::black_box(archive.read_tile(slot, sample.tiles[slot]).unwrap());
            }
        }
        eprintln!(
            "{count} tiles × 30, uncached positional decode {uncached:?}, warm cache {:?}",
            start.elapsed()
        );
    }

    #[test]
    fn round_restored_height_once_on_the_native_grid() {
        // Cutbank revision 51, pixel (1, 0); rounding the intermediate depth shifts the result one ULP.
        let height = restored_height(
            f32::from_bits(0x4240_0d55),
            f32::from_bits(0xc19b_212c),
            f64::from(f32::from_bits(0xc160_543d)),
        );
        assert_eq!(height.to_bits(), 0x4255_88dc);
    }

    #[test]
    fn subdued_ground_preserves_each_recorded_paint_depth() {
        let mut oil = PreparedOil {
            original: vec![-100., -10., 10., 300.],
            primer: None,
            roughness_tiles: Vec::new(),
            restored: None,
            finish: Finish::FreshOilV2,
            map: RegisteredMap::new([2, 2], &registered_regions([2, 2]), false),
            delta_range: [0.; 2],
        };
        for (site, quiet) in [-4., -0.4, 0.4, 12.].into_iter().enumerate() {
            let bare = oil.original[site];
            assert_eq!(oil.display_height(bare, site), quiet);
            assert_eq!(
                oil.display_height(bare + 90., site),
                (90. + f64::from(quiet)) as f32
            );
        }
        oil.restored = Some(vec![20.; 4]);
        assert_eq!(oil.display_height(-10., 0), 90.8);
        oil.finish = Finish::FreshOilV1;
        assert_eq!(oil.display_height(-10., 0), 110.);
        oil.restored = None;
        assert_eq!(oil.display_height(-10., 0), -10.);
    }
    use fframes::three_d::{Camera, Light, Renderer, ToneMapping};

    #[test]
    fn minified_edge_matches_shared_texture_across_tile_placements() {
        let canvas = [512, 352];
        let regions = registered_regions(canvas);
        let pitch_um = 50.;
        let pitch = pitch_um * 1e-6;
        for shift in [0, 16] {
            let mut albedo = Raster::new(canvas, true);
            let mut geometry_tiles = Vec::new();
            for region in &regions {
                let [left, _, w, h] = region.samples;
                let row: Vec<_> = (left..left + w)
                    .flat_map(|x| [if x >= shift + 160 { 255 } else { 0 }; 3])
                    .collect();
                albedo.update(region, &row.repeat(h));
                geometry_tiles.push(Arc::new(geometry(
                    region,
                    canvas,
                    pitch_um,
                    &vec![0.; w * h],
                    true,
                    None,
                )));
            }
            let mut tiled = Scene::new();
            let mut shared = Scene::new();
            let atlas = albedo.shared_texture(1);
            for (region, mesh) in regions.iter().zip(geometry_tiles) {
                let patch = albedo.patch_texture(&Patch::tile(region));
                tiled.add(paint_mesh(Arc::clone(&mesh), patch));
                shared.add(paint_mesh(mesh, Arc::clone(&atlas)));
            }
            for scene in [&mut tiled, &mut shared] {
                scene.add(Node::light(Light::ambient(Rgb::WHITE, 2.35)));
            }
            let aim = vec3(
                (shift as f32 - 16.) * pitch,
                0.,
                (shift as f32 - 16.) * pitch,
            );
            let mut camera = Camera::orthographic(320. * pitch)
                .position(aim + vec3(0., 0.03, 0.))
                .look_at(aim);
            camera.up = vec3(0., 0., -1.);
            camera.near = 0.0001;
            camera.far = 0.12;
            for width in [480, 360, 240] {
                let height = width * 2 / 3;
                let renderer = Renderer::new(width, height)
                    .tone_mapping(ToneMapping::Linear)
                    .cpu();
                let actual = renderer.render_pixels(&tiled, &camera);
                let reference = renderer.render_pixels(&shared, &camera);
                let dark = reference.get(width / 6, height / 2)[0];
                let light = reference.get(width / 2, height / 2)[0];
                assert!(
                    light.saturating_sub(dark) > 150,
                    "edge contrast {dark} to {light}"
                );
                let mut peak = 0;
                for y in 2..height - 2 {
                    for x in 2..width - 2 {
                        let start = ((y * width + x) * 4) as usize;
                        for i in start..start + 3 {
                            peak = peak.max(actual.rgba[i].abs_diff(reference.rgba[i]));
                        }
                    }
                }
                // Use the same projection and rasterizer on each side of the comparison.
                assert!(
                    peak <= 2,
                    "tile filtering diverged by {peak} at width {width}, shift {shift}"
                );
            }
        }
    }
}
