import { BufferAttribute, BufferGeometry, DataTexture, FloatType, RedFormat,
  type MeshPhysicalMaterial } from 'three'
import { displayOilThickness, freshOil, type Finish } from './appearance'
import type { Rect, Surface } from './surface'

/** Overview geometry deliberately has no displaced silhouette or cast shadows. */
export function reliefQuad(surface: Surface) {
  const [x, y, w, h] = surface.layout.view
  const [cx, cy, cw, ch] = surface.layout.capture
  const halfPitch = surface.layout.pitchUm * 0.5e-6
  const geometry = new BufferGeometry()
  geometry.setAttribute('position', new BufferAttribute(new Float32Array([
    -w * halfPitch, 0, -h * halfPitch, w * halfPitch, 0, -h * halfPitch,
    -w * halfPitch, 0, h * halfPitch, w * halfPitch, 0, h * halfPitch,
  ]), 3))
  geometry.setAttribute('normal', new BufferAttribute(new Float32Array([0, 1, 0, 0, 1, 0, 0, 1, 0, 0, 1, 0]), 3))
  geometry.setAttribute('uv', new BufferAttribute(new Float32Array([
    (x-cx)/cw, (y-cy)/ch, (x-cx+w)/cw, (y-cy)/ch,
    (x-cx)/cw, (y-cy+h)/ch, (x-cx+w)/cw, (y-cy+h)/ch,
  ]), 2))
  geometry.setIndex([0, 2, 1, 1, 2, 3])
  return geometry
}

export function heightTexture(w: number, h: number) {
  return new DataTexture(new Float32Array(w * h), w, h, RedFormat, FloatType)
}

export function writeReliefTexture(texture: DataTexture, surface: Surface, rect: Rect,
  finish: Finish, reliefFraction?: number, upload = true) {
  const [x, y, w, h] = rect
  const [, , stride] = surface.layout.capture
  const target = texture.image.data as Float32Array
  const { heights, ground, restoredGround } = surface
  const displayGround = restoredGround ?? ground
  const reduce = finish === 'fresh-oil-v2' || finish === 'soft-oil-v1'
  const adjust = reduce || (finish === 'fresh-oil-v1' && restoredGround)
  for (let j = y; j < y + h; j++) {
    const lo = j * stride + x
    if (adjust && ground && displayGround) {
      const fraction = reduce ? freshOil.ground_relief_fraction : 1
      for (let i = lo; i < lo + w; i++)
        target[i] = displayOilThickness(heights[i], ground[i], finish, reliefFraction) + fraction * displayGround[i]
    } else {
      target.set(heights.subarray(lo, lo + w), lo)
    }
  }
  if (upload) texture.needsUpdate = true
}

export function installTextureRelief(material: MeshPhysicalMaterial) {
  const texture = { value: null as DataTexture | null }
  const pitch = { value: 1 }
  const relief = { value: true }
  material.customProgramCacheKey = () => 'bristle-relief-texture-v1'
  material.onBeforeCompile = shader => {
    Object.assign(shader.uniforms, { bristleHeight: texture, bristlePitch: pitch, bristleRelief: relief })
    shader.fragmentShader = shader.fragmentShader.replace('#include <common>', `
      #include <common>
      uniform highp sampler2D bristleHeight;
      uniform float bristlePitch;
      uniform bool bristleRelief;
    `).replace('#include <normal_fragment_begin>', `
      #include <normal_fragment_begin>
      #ifdef USE_MAP
        if (bristleRelief) {
          ivec2 area = textureSize(bristleHeight, 0);
          ivec2 at = clamp(ivec2(vMapUv * vec2(area)), ivec2(0), area - 1);
          ivec2 lo = max(at - 1, ivec2(0));
          ivec2 hi = min(at + 1, area - 1);
          float dx = texelFetch(bristleHeight, ivec2(hi.x, at.y), 0).r -
                     texelFetch(bristleHeight, ivec2(lo.x, at.y), 0).r;
          float dz = texelFetch(bristleHeight, ivec2(at.x, hi.y), 0).r -
                     texelFetch(bristleHeight, ivec2(at.x, lo.y), 0).r;
          vec2 slope = vec2(dx, dz) / (vec2(max(hi - lo, ivec2(1))) * bristlePitch);
          normal = normalize(mat3(viewMatrix) * vec3(-slope.x, 1.0, -slope.y));
          nonPerturbedNormal = normal;
        }
      #endif
    `)
  }
  return { texture, pitch, relief }
}
