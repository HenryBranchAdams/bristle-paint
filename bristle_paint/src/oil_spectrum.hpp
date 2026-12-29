// The five tube paints and clear medium travel by volume. White is the balance.
// Keep the light returning from set paint until the next coat covers it.
struct OilSpectrum {
    static constexpr int bands = 31;
    using Curve = std::array<double, bands>;
    using Film = std::array<float, bands>;
    Curve absorption[5], scattering[5], red, green, blue;
    std::vector<Film> backing; // Empty on journals that mix opaque colors only.

    template<class T> Color daylight(const std::array<T, bands> &reflected) const {
        double r = 0, g = 0, b = 0;
        for (int i = 0; i < bands; ++i) {
            r += reflected[i] * red[i];
            g += reflected[i] * green[i];
            b += reflected[i] * blue[i];
        }
        return {srgb.encode(r) / 255.f, srgb.encode(g) / 255.f, srgb.encode(b) / 255.f};
    }

    // Smooth nonnegative weights for 400..700 nm, every 10 nm. Minimize
    // squared second differences subject to the palette's daylight matrix
    // returning each linear sRGB primary. Neutral paper stays flat at every
    // wavelength. This estimates a spectrum for hex paper and glaze colors.
    static double interpolate(int i, double r, double g, double b) {
        static constexpr Curve rw = {
            .17811340, .13577683, .09384117, .05373227, .01964931, 0, 0, 0, 0, 0,
            0, 0, 0, 0, 0, 0, 0, .03774278, .20314459, .46454969,
            .73309650, .92357591, 1, 1, 1, 1, 1, 1, 1, 1, 1
        };
        static constexpr Curve bw = {
            .82188660, .86422317, .90615883, .94626773, .98035069, 1, .98820048, .89512693,
            .71843927, .49404070, .27341514, .10457864, .01592897, 0, 0, 0, .00496917,
            .03572121, .04906055, .03865937, .01777867, .00265462
        };
        return g + rw[i]*(r-g) + bw[i]*(b-g);
    }
    static Film paper(Color ground) {
        const double r=srgb.linear(ground.r), g=srgb.linear(ground.g), b=srgb.linear(ground.b);
        Film result;
        for (int i=0; i<bands; ++i) result[i]=unit(float(interpolate(i,r,g,b)));
        return result;
    }
    static void glaze(Film &light, const float *depth) {
        for (int i=0; i<bands; ++i)
            light[i] *= float(std::exp(-2.*interpolate(i,depth[0],depth[1],depth[2])));
    }

    template<class Fn> void mixture(const Recipe &p, Fn band) const {
        // Clear medium adds thickness, with zero absorption and scattering.
        const double white = std::max(0., 1. - p[0] - p[1] - p[2] - p[3] - p[4]);
        for (int i = 0; i < bands; ++i) {
            auto sum = [&](const Curve *curve) {
                return curve[0][i]*p[0] + curve[1][i]*p[1] + curve[2][i]*p[2] +
                       curve[3][i]*p[3] + curve[4][i]*white;
            };
            band(i, sum(absorption), sum(scattering));
        }
    }
    Color reflectance(const Recipe &p) const {
        Curve reflected;
        mixture(p,[&](int i, double k, double s) {
            const double ratio = k / s;
            reflected[i] = 1. / (1. + ratio + std::sqrt(ratio * (ratio + 2.)));
        });
        return daylight(reflected);
    }
    // Finite Kubelka-Munk with the backing as the lower boundary.
    // Dividing by cosh avoids overflow in opaque paint. The zero-absorption
    // limit is pure scattering. Depth is relative to the white calibration.
    void coat(Film &light, const Recipe &p, double depth) const {
        if (depth<=0 || p[4]>=1) return;
        // Isolate the scalar tanh calls so the compiler can vectorize the
        // mixture and backing calculations without reordering a band's math.
        Curve k, s, b, path;
        mixture(p,[&](int i, double ki, double si) {
            k[i]=ki;
            s[i]=si;
            b[i]=std::sqrt(ki*(ki+2*si));
        });
        for (int i=0; i<bands; ++i)
            path[i]=b[i]>0 ? std::tanh(b[i]*depth)/b[i] : depth;
        for (int i=0; i<bands; ++i) {
            const double g=light[i], scatter=(1.-g)*s[i]*path[i], loss=k[i]*path[i];
            light[i]=unit(float((g*(1.-loss)+scatter)/(1.+loss+scatter)));
        }
    }
};
