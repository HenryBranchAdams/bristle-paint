#include <algorithm>
#include <cmath>
#include "../agent/src/footprint.hpp"

extern "C" void stencil(double l, double w, double angle, double x, double y, double pitch,
                        int side, int power, int method, double *out) {
    const double ux = std::cos(angle), uy = std::sin(angle);
    auto e = EllipticFootprint::oriented(l,w,ux,uy);
    for (int j=0; j<side; ++j)
        for (int i=0; i<side; ++i) {
            double rx = (i+.5)*pitch-x, ry = (j+.5)*pitch-y;
            double along = (rx*ux+ry*uy)/l, across = (ry*ux-rx*uy)/w;
            double centered = std::max(0., 1-along*along-across*across);
            *out++ = method ? (power == 2 ? e.mean<true>(rx,ry,pitch) : e.mean<false>(rx,ry,pitch))
                            : (power == 2 ? centered*centered : centered);
        }
}

extern "C" double tent(double x,double p) {
    return tent_mean(x,p);
}
