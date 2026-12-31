// Variational approximation to lateral scattering for a stack of
// nonuniform films. F is the sum of the down and up fluxes and J
// their difference. A homogeneous layer obeys
//       F' = -(K + 2S) J      J' = -K F
// so F'' = K(K + 2S) F. Retain the vertical solution as one basis
// function per column and wavelength. Normalize F at the top to 1.
// Integrating F^2 measures the participating depth. Below the layer
// the old mode is attenuated by F(bottom), including on the return.
// This reduction preserves the independent slab solution when the
// illumination and reflectance are spatially uniform.
struct Paths {
    Spectrum depth{}, conductivity{}, transmission;
    Paths() { transmission.fill(1); }
    void cross(int i, float h, float k, float s, float d, float t, float back) {
        // A vanishing film cannot influence a 16-bit backing. Squaring
        // subnormal optical depths would make the path length undefined.
        if (h < 1e-7f)
            return;
        float inv, diagonal, off;
        if (d < .09f) {
            inv = 1 - .5f * sq(d);
            diagonal = (1.f / 3) - (2.f / 45) * sq(d);
            off = (1.f / 3) - (7.f / 90) * sq(d);
        } else if (d > 9) {
            inv = off = 0;
            diagonal = .5f / d;
        } else {
            float e = std::exp(-d);
            inv = 2 * e / (1 + e * e);
            float csch = 2 * e / (1 - e * e), coth = (1 + e * e) / (1 - e * e);
            diagonal = .5f * (coth / d - csch * csch);
            off = csch * (coth - 1 / d);
        }
        float admittance = (1 - back) / (1 + back);
        float q = inv / (1 + (k + 2 * s) * admittance * t);
        float participating = h * ((1 + q * q) * diagonal + q * off);
        // Scatter-weighted transport length. In optically clear regions
        // limit the diffusion approximation to paths under 110 um.
        float length = 2 * s * h / sq(std::max(k + 2 * s, h / 110));
        transmission[i] *= q * q;
        depth[i] = participating + q * q * depth[i];
        conductivity[i] = length * participating + q * q * conductivity[i];
    }
};
struct Column {
    Spectrum reflectance;
    Paths paths;
    float height;
    V3 moment;
};
