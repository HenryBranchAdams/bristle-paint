// Exercise the release's own optical-density stores and opaque coating on the weighed mixtures.
#include "../../flat-oil-color-texture/agent/src/bristle.cpp"

extern "C" void opaque_reservoir(const uint32_t* colors, const double* volumes, int count, double* out) {
    Paint mixture;
    for (int i = 0; i < count; ++i)
        mixture.add(static_cast<float>(volumes[i]), pigment(rgb(colors[i])));
    Color result = optics.coat(rgb(0xffffff), mixture.color, 100.f);
    out[0] = result.r;
    out[1] = result.g;
    out[2] = result.b;
}
