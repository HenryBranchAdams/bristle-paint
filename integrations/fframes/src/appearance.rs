use fframes::three_d::{Environment, Rgb, SoftBox, Studio, Vec3, vec3};
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use std::{collections::BTreeMap, f32::consts::TAU, sync::OnceLock};

const CATALOG: &str = include_str!("../../../bristle_paint/materials/render-profiles.json");
pub const PANEL_MODEL: &str = "analytic-softboxes-v1";

#[derive(Deserialize)]
pub struct FreshOil {
    pub studio: String,
    pub primer_roughness: f32,
    pub loaded_alpha: f32,
    pub loaded_depth_um: f32,
    pub ground_relief_fraction: f64,
    pub unregistered_roughness: f32,
    pub legacy_scan: String,
    pub studio_scan: String,
}

pub fn fresh_oil() -> &'static FreshOil {
    static FINISH: OnceLock<FreshOil> = OnceLock::new();
    FINISH.get_or_init(|| {
        serde_json::from_str(include_str!(
            "../../../bristle_paint/materials/fresh-oil.json"
        ))
        .expect("bundled fresh-oil finish")
    })
}

impl FreshOil {
    pub fn roughness_byte(&self, thickness_um: f32) -> u8 {
        // Smooth coverage from rough primer to the measured smooth-board oil endpoint.
        let t = (thickness_um / self.loaded_depth_um).clamp(0., 1.);
        let coverage = t * t * (3. - 2. * t);
        let primer = self.primer_roughness.powi(2);
        (255. * (primer + (self.loaded_alpha - primer) * coverage).sqrt()).round() as u8
    }
}

#[derive(Deserialize)]
pub struct Catalog {
    pub material: PaintMaterial,
    pub camera: Camera,
    pub environments: BTreeMap<String, EnvironmentRecipe>,
    pub profiles: Vec<Profile>,
}

#[derive(Deserialize)]
pub struct Camera {
    pub perspective_fov_degrees: f32,
}

#[derive(Deserialize)]
pub struct PaintMaterial {
    pub metalness: f32,
    pub roughness: f32,
    pub clearcoat: f32,
}

#[derive(Deserialize, Serialize)]
pub struct Profile {
    pub id: String,
    pub unlit: bool,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub clearcoat_roughness: Option<f32>,
    pub environment: Option<String>,
    pub environment_strength: f32,
    pub fframes: Lighting,
}

#[derive(Deserialize, Serialize)]
pub struct Lighting {
    pub direction: [f32; 2],
    pub key: f32,
    pub fill: f32,
    pub exposure: f32,
    pub tone_mapping: String,
    pub shadow: f32,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub environment_strength: Option<f32>,
}

#[derive(Deserialize)]
pub struct EnvironmentRecipe {
    room: f32,
    panels: Vec<Panel>,
}

#[derive(Deserialize)]
struct Panel {
    direction: [f32; 2],
    radiance: f32,
    exponent: f32,
}

pub fn catalog() -> &'static Catalog {
    static DESCRIPTOR: OnceLock<Catalog> = OnceLock::new();
    DESCRIPTOR.get_or_init(|| serde_json::from_str(CATALOG).expect("bundled appearance catalog"))
}

pub fn catalog_sha256() -> String {
    format!("{:x}", Sha256::digest(CATALOG.as_bytes()))
}

pub fn direction([azimuth, elevation]: [f32; 2]) -> Vec3 {
    let (sin_a, cos_a) = azimuth.to_radians().sin_cos();
    let (sin_e, cos_e) = elevation.to_radians().sin_cos();
    vec3(cos_a * cos_e, sin_e, sin_a * cos_e)
}

impl EnvironmentRecipe {
    pub fn environment(&self, intensity: f32) -> Environment {
        let room = Rgb::linear(self.room, self.room, self.room);
        let softboxes = self
            .panels
            .iter()
            .map(|panel| {
                // Match the integrated radiance of the catalog's cosine-power lobe.
                // FFrames weights a square panel by 4 sin²(half angle) for diffuse light.
                let solid_angle = TAU / (panel.exponent + 1.);
                let width = 2. * (solid_angle / 4.).sqrt().asin().to_degrees();
                let value = panel.radiance;
                SoftBox::new(
                    direction(panel.direction),
                    width,
                    width,
                    Rgb::linear(value, value, value),
                )
            })
            .collect();
        // Analytic diffuse lighting stays continuous as a normal crosses the panorama's pole.
        Environment::Studio(Studio {
            sky: room,
            horizon: room,
            ground: room,
            softboxes,
            intensity,
            rotation: 0.,
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn studio_irradiance_is_continuous_across_an_almost_flat_paint_surface() {
        let panels = &catalog().environments["panels-v1"];
        let room = panels.environment(0.18);
        let flat = room.irradiance(Vec3::Y);
        // A 0.001 µm rise in one 50 µm cell. Only the slope's azimuth changes.
        for azimuth in 0..8 {
            let slope = direction([azimuth as f32 * 45., 0.]) * (0.001 / 50.);
            let shaded = room.irradiance((Vec3::Y + slope).normalize());
            assert!((shaded - flat).abs().max_element() < 0.00001);
        }
        let key = direction(panels.panels[0].direction);
        assert!(room.irradiance(key).x > room.irradiance(-key).x + 0.02);
    }
}
