use fframes::three_d::{Environment, EnvironmentMap, Vec3, vec3};
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use std::{
    collections::BTreeMap,
    sync::{Arc, OnceLock},
};

const CATALOG: &str = include_str!("../../web-viewer/src/render-profiles.json");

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
    size: [usize; 2],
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
    pub fn bake(&self, intensity: f32) -> Environment {
        let [width, height] = self.size;
        let panels: Vec<_> = self
            .panels
            .iter()
            .map(|panel| (direction(panel.direction), panel))
            .collect();
        let pixels = (0..height)
            .flat_map(|row| {
                let elevation = (0.5 - (row as f32 + 0.5) / height as f32) * 180.;
                let panels = &panels;
                (0..width).map(move |col| {
                    let azimuth = ((col as f32 + 0.5) / width as f32 - 0.5) * 360.;
                    let ray = direction([azimuth, elevation]);
                    let mut value = self.room;
                    for (axis, panel) in panels {
                        value += panel.radiance * axis.dot(ray).max(0.).powf(panel.exponent);
                    }
                    Vec3::splat(value)
                })
            })
            .collect();
        Environment::map(
            Arc::new(EnvironmentMap::from_linear(width, height, pixels)),
            intensity,
        )
    }
}
