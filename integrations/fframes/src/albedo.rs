use crate::{Rect, Region};
use fframes::rayon::prelude::*;
use fframes::three_d::{Rgb, Texture, vec2};
use std::sync::Arc;

// Tile origins and texture dimensions share the canvas's mip grid through level 4.
// The real neighboring sites cover trilinear and anisotropic taps in ordinary views.
const ALIGNMENT: usize = 16;
const MAX_TILED_FOOTPRINT: f32 = 8.;

pub(crate) fn shared_stride(footprint: f32) -> Option<usize> {
    (footprint > MAX_TILED_FOOTPRINT)
        .then(|| 2usize.pow((footprint / 4.).log2().floor().min(12.) as u32))
}

pub(crate) struct Patch {
    origin: [i32; 2],
    support: [usize; 2],
    size: [usize; 2],
    pub texture: Option<Arc<Texture>>,
}

impl Patch {
    pub fn tile(region: &Region) -> Self {
        let [x, y, w, h] = region.vertices;
        let origin = [x as i32 - ALIGNMENT as i32, y as i32 - ALIGNMENT as i32];
        // Tiles share their last vertex with the next tile. The span is w - 1 or h - 1.
        let padded = |sites: usize| sites - 1 + 2 * ALIGNMENT;
        let support = [padded(w), padded(h)];
        Self {
            origin,
            support,
            size: support.map(|sites| sites.next_multiple_of(ALIGNMENT)),
            texture: None,
        }
    }

    pub fn covers_change(&self, [x, y, w, h]: Rect) -> bool {
        let [left, top] = self.origin;
        let [width, height] = self.support;
        (x as i32) < left + width as i32
            && (y as i32) < top + height as i32
            && ((x + w) as i32) > left
            && ((y + h) as i32) > top
    }
}

pub(crate) struct Raster {
    width: usize,
    height: usize,
    pixels: Vec<[u8; 4]>,
    srgb: bool,
}

impl Raster {
    pub fn new([width, height]: [usize; 2], srgb: bool) -> Self {
        Self {
            width,
            height,
            pixels: vec![[0, 0, 0, 255]; width * height],
            srgb,
        }
    }

    /// Copy the tile's owned color sites into the registered raster. The overlapping last
    /// row and column belong to the next tile, except at the edge of the stored surface.
    pub fn update(&mut self, region: &Region, rgb: &[u8]) -> Option<Rect> {
        let [x, y, w, h] = region.vertices;
        let [sx, sy, stride, _] = region.samples;
        let end_x = x + w - usize::from(x + w < self.width);
        let end_y = y + h - usize::from(y + h < self.height);
        let rgb = rgb.as_chunks::<3>().0;
        let (mut left, mut top, mut right, mut bottom) = (end_x, end_y, x, y);
        for row in y..end_y {
            let start = (row - sy) * stride + x - sx;
            let colors = &rgb[start..start + end_x - x];
            let destination = &mut self.pixels[row * self.width + x..row * self.width + end_x];
            for (column, (pixel, &[r, g, b])) in destination.iter_mut().zip(colors).enumerate() {
                let next = [r, g, b, 255];
                if *pixel != next {
                    *pixel = next;
                    let col = x + column;
                    left = left.min(col);
                    top = top.min(row);
                    right = right.max(col + 1);
                    bottom = bottom.max(row + 1);
                }
            }
        }
        (left < right).then(|| [left, top, right - left, bottom - top])
    }

    pub fn shared_texture(&self, stride: usize) -> Arc<Texture> {
        // Wide footprints use one shared mip chain. Start at a globally registered
        // box-filtered level so a thumbnail does not need a full-size padded texture.
        let reduced;
        let raster = if stride == 1 {
            self
        } else {
            reduced = self.reduce(stride);
            &reduced
        };
        let extended = [raster.width + 2 * ALIGNMENT, raster.height + 2 * ALIGNMENT];
        raster.texture(
            [-(ALIGNMENT as i32); 2],
            extended,
            extended.map(usize::next_power_of_two),
            stride,
        )
    }

    fn reduce(&self, stride: usize) -> Self {
        let width = self.width.div_ceil(stride);
        let height = self.height.div_ceil(stride);
        let linear: [f32; 256] = std::array::from_fn(|i| {
            if self.srgb {
                Rgb::srgb8(i as u8, 0, 0).r()
            } else {
                i as f32 / 255.
            }
        });
        let mut pixels = Vec::with_capacity(width * height);
        for y in (0..self.height).step_by(stride) {
            let bottom = self.height.min(y + stride);
            for x in (0..self.width).step_by(stride) {
                let right = self.width.min(x + stride);
                let mut sum = [0.; 3];
                for row in y..bottom {
                    for rgb in &self.pixels[row * self.width + x..row * self.width + right] {
                        for channel in 0..3 {
                            sum[channel] += linear[rgb[channel] as usize];
                        }
                    }
                }
                let n = ((bottom - y) * (right - x)) as f32;
                let [r, g, b] = if self.srgb {
                    Rgb::linear(sum[0] / n, sum[1] / n, sum[2] / n).to_srgb8()
                } else {
                    sum.map(|x| (255. * x / n).round() as u8)
                };
                pixels.push([r, g, b, 255]);
            }
        }
        Self {
            width,
            height,
            pixels,
            srgb: self.srgb,
        }
    }

    pub fn patch_texture(&self, patch: &Patch) -> Arc<Texture> {
        self.texture(patch.origin, patch.support, patch.size, 1)
    }

    fn texture(
        &self,
        [left, top]: [i32; 2],
        [span_x, span_y]: [usize; 2],
        [width, height]: [usize; 2],
        stride: usize,
    ) -> Arc<Texture> {
        let mut pixels = Vec::with_capacity(width * height);
        let lo = left.max(0) as usize;
        let hi = (left + span_x as i32).min(self.width as i32) as usize;
        let last_row = (top + span_y as i32 - 1).min(self.height as i32 - 1);
        let before = (-left).max(0) as usize;
        let after = width - before - (hi - lo);
        for y in top..top + height as i32 {
            let row_start = y.clamp(0, last_row) as usize * self.width;
            let row = &self.pixels[row_start..row_start + self.width];
            pixels.extend(std::iter::repeat_n(row[0], before));
            pixels.extend_from_slice(&row[lo..hi]);
            pixels.extend(std::iter::repeat_n(row[hi - 1], after));
        }
        // Geometry UVs are native pixel centers. FFrames applies this transform before
        // sampling and uses the same scale when computing the texture footprint.
        let scale = vec2(1. / width as f32, 1. / height as f32);
        let mut texture = Texture::from_rgba8(
            width as u32,
            height as u32,
            pixels.as_flattened(),
            self.srgb,
        );
        texture.repeat = scale / stride as f32;
        texture.offset = -vec2(left as f32, top as f32) * scale;
        Arc::new(texture)
    }
}

/// Both pigment and roughness use the canvas's tile boundaries and mip footprints.
pub(crate) struct RegisteredMap {
    raster: Raster,
    patches: Vec<Patch>,
    shared: Option<(usize, Arc<Texture>)>,
}

impl RegisteredMap {
    pub fn new(size: [usize; 2], regions: &[Region], srgb: bool) -> Self {
        let raster = Raster::new(size, srgb);
        Self {
            raster,
            patches: regions.iter().map(Patch::tile).collect(),
            shared: None,
        }
    }

    pub fn update(&mut self, region: &Region, rgb: &[u8]) {
        if let Some(rect) = self.raster.update(region, rgb) {
            self.shared = None;
            for patch in &mut self.patches {
                if patch.covers_change(rect) {
                    patch.texture = None;
                }
            }
        }
    }

    pub fn pixels(&self) -> &[[u8; 4]] {
        &self.raster.pixels
    }

    pub fn textures(&mut self, footprint: f32) -> Vec<Arc<Texture>> {
        if let Some(stride) = shared_stride(footprint) {
            if self
                .shared
                .as_ref()
                .is_none_or(|(cached, _)| *cached != stride)
            {
                self.shared = Some((stride, self.raster.shared_texture(stride)));
            }
            return vec![Arc::clone(&self.shared.as_ref().unwrap().1); self.patches.len()];
        }
        self.patches
            .par_iter_mut()
            .map(|patch| {
                if patch.texture.is_none() {
                    patch.texture = Some(self.raster.patch_texture(patch));
                }
                Arc::clone(patch.texture.as_ref().unwrap())
            })
            .collect()
    }
}
