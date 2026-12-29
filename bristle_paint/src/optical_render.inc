// Native, read-only optical rendering and surface observation. Included after
// the Engine definition to share native material types without publishing
// them or creating a separate copy of the pigment and height rules.
namespace {
float observation_time(const Engine &e) {
    return std::max(float(std::max(e.time,e.ridge.time)),e.last_sample_time);
}

// The first sharp reflection broadens in minutes. Oil remains workable for
// much longer. Read both from the same exposure the paint carries with it.
struct OilSurface {
    static constexpr double skin_um=4.;
    static constexpr double primer_roughness=.55;
    double wet=0, shine=0;
    OilSurface(const Engine &e,const Cell &c,float now,double depth_um) {
        // Only the outer few micrometres contribute. A new coat on a tall
        // dry ridge should shine as much as it would on a low one.
        const double skin=std::min(skin_um,depth_um+c.glaze_um);
        if (skin<=0) return;
        double left=skin;
        auto add=[&](double mobile,double seconds) {
            const double portion=mobile/skin;
            wet+=portion;
            shine+=portion*std::exp(-seconds/60.);
        };
        if (c.glaze_um>0) {
            const double covered=std::min(left,double(c.glaze_um));
            add(covered*e.open_glaze(c,now),std::max(0.f,now-c.glaze_at));
            left-=covered;
        }
        if (left<=0 || !(c.pass.amount>0 || c.exposed.amount>0 || c.buried.amount>0)) return;
        auto clock=e.oil_at(c,now);
        e.oil_layers(c,[&](Tint color,double amount,float at,double fixed) {
            if (amount<=0 && fixed<=0) return true;
            const double um=(amount+fixed)*e.paint_unit_um;
            const double fraction=clock.advance(color,at,um);
            const double mobile=OilClock::sample(left,um,amount*fraction*e.paint_unit_um,clock.open);
            const double seconds=color.exposure*e.open_seconds/clock.daily_rate(color.parts);
            add(mobile,seconds);
            return left>0 && clock.after>0;
        });
    }
    double roughness(double thickness_um) const {
        // For a dielectric GGX lobe, the peak is proportional to 1/alpha².
        const double broad=.42-.14*wet;
        const double peak=shine/(.06*.06)+(1.-shine)/(broad*broad);
        const double primer=std::exp(-thickness_um/skin_um);
        return primer_roughness*primer+(1.-primer)/std::sqrt(peak);
    }
};

#include "window_light.hpp"

// Average the normal seen by the reflection over the pixel footprint.
// Unresolved slopes broaden a highlight instead of producing pinpricks.
template<class Height>
double reflected_light(const Height &height,int x,int y,double scale,double dx,double dy,
                       double lx,double ly,double lz,double alpha) {
    constexpr double weight[]={1,4,6,4,1};
    double sx=0,sy=0;
    for (int j=-2;j<=2;++j) {
        for (int i=-2;i<=2;++i) {
            const double z=weight[j+2]*weight[i+2]*height(x+i,y+j);
            sx+=i*z;
            sy+=j*z;
        }
    }
    sx*=scale/256.;
    sy*=scale/256.;
    const double variance=((dx-sx)*(dx-sx)+(dy-sy)*(dy-sy))/3.;
    // A studio source about five degrees wide. Meter the level reflection
    // down to leave room for glints on ridges and keep dark pigments legible.
    const double spread=std::sqrt(std::min(1.,alpha*alpha+.085*.085+variance));
    const double view=1./std::sqrt(1.+sx*sx+sy*sy);
    const double incident=(lz-lx*sx-ly*sy)*view;
    const double half_z=std::sqrt((1.+lz)/2.);
    const double halfway=std::clamp((incident+view)/(2.*half_z),0.,1.);
    const double spec=bp_ggx::ggx_spec(std::max(0.,incident),view,halfway,half_z,spread);
    const double level=bp_ggx::ggx_spec(lz,1.,half_z,half_z,spread);
    return (2.*pi/3.)*std::max(0.,spec-2.*level/3.);
}

Color Engine::surface_color(const Cell &c,size_t i) const {
    return surface_color(c,i,c.base);
}
Color Engine::surface_color(const Cell &c,size_t i,Color base) const {
    const auto &cell=curing[i];
    const auto response=coating();
    auto layers=[&](auto add) {
        if (cell && cell->buried) {
            for (const auto &layer : *cell->buried)
                add(&layer.fixed,layer.color.parts,layer.wet,layer.film);
        } else add(cell ? &cell->strata[0] : nullptr,c.buried.color.parts,c.buried.amount,c.buried_film);
        add(cell ? &cell->strata[1] : nullptr,c.exposed.color.parts,c.exposed.amount,c.exposed_film);
        add(cell ? &cell->strata[2] : nullptr,c.pass.color.parts,c.pass.amount,c.pass_film);
    };
    if (response.finite()) {
        auto light=palette->backing[i];
        layers([&](const CoatOptics *set,const Recipe &recipe,double wet,double) {
            if (set && set->amount>0) {
                const auto &last=set->recipe(recipe);
                if (last==recipe) wet+=set->amount;
                else palette->coat(light,last,set->amount*response.depth_scale);
            }
            palette->coat(light,recipe,wet*response.depth_scale);
        });
        if (c.glaze_um>0) OilSpectrum::glaze(light,c.glaze_abs);
        return palette->daylight(light);
    }
    layers([&](const CoatOptics *set,const Recipe &recipe,double wet,double film) {
        base=set ? set->render(response,base,{float(wet),recipe},float(film))
                 : optics.coat(base,recipe,float(wet),float(film),response);
    });
    return base;
}
float Engine::film_coverage(const Cell &c, double height, double bound_film) const {
    // Measured single-pigment response. Interior bins span one quarter octave
    // in effective paint thickness; the end bins cover the tails.
    static constexpr float coverage[] = {
        0.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f,
        0.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f,
        0.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f,
        0.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.04318749159574509f,
        0.04318749159574509f, 0.24228402972221375f, 0.69276362657547f, 0.7321428656578064f, 0.9250159859657288f, 0.9568125605583191f,
        0.9684744477272034f, 0.9684744477272034f, 0.9684744477272034f, 0.9684744477272034f, 0.9711185097694397f, 0.9711185097694397f,
        0.9711185097694397f, 0.9711185097694397f, 0.9711185097694397f, 0.9711185097694397f, 0.9711185097694397f, 0.9711185097694397f,
        0.9711185097694397f, 0.9711185097694397f, 0.9711185097694397f, 0.9971340894699097f, 1.0f, 1.0f,
        1.0f, 1.0f, 1.0f, 1.0f, 1.0f, 1.0f
    };
    const double thin = std::clamp((bound_film+c.pass_film+c.exposed_film+c.buried_film)/height,0.,1.);
    const double effective_um = float(film_unit_um*height) * (1.+std::expm1(-1.)*thin);
    if (!(effective_um >= 1./64.)) return coverage[0];
    if (effective_um >= 128.) return coverage[53];
    const int bin = int(std::floor(4.*(std::log2(effective_um)+6.)))+1;
    return coverage[bin];
}
void Engine::image(uint8_t *out, int x, int y, int width, int height, bool depth_shading) const {
    auto relief = [&](int ix, int iy) {
        const Cell &c = canvas[size_t(std::clamp(iy, 0, h - 1)) * w + std::clamp(ix, 0, w - 1)];
        return 1.f - optics.exp_minus(.62f * (c.bound + c.exposed.amount + c.pass.amount + c.buried.amount));
    };
    const bool finite = coating().finite();
    render_rows(y, height, width, [&](int row) {
        auto *pixel = out + 3 * size_t(row - y) * width;
        const OilSpectrum::Film *previous = nullptr;
        Color daylight;
        for (int col = x; col < x + width; ++col) {
            const size_t index = size_t(row) * w + col;
            const Cell &c = canvas[index];
            Color color = c.base;
            if (curing[index] || c.exposed.amount > 0 || c.pass.amount > 0 ||
                c.buried.amount > 0 || (finite && c.glaze_um > 0)) {
                color = surface_color(c, index, c.base);
            } else if (finite) {
                // Bare paper often spans a row. Dry glazes can change the
                // backing too, so reuse daylight only for identical spectra.
                const auto &film = palette->backing[index];
                if (!previous || std::memcmp(previous, &film, sizeof film) != 0) {
                    previous = &film;
                    daylight = palette->daylight(film);
                }
                color = daylight;
            }
            if (!film_backings.empty() && RidgeFlow::height(c)>0.) {
                const FilmBacking &backing=film_backings[index];
                const Color paper=backing.paper;
                const float opacity=film_coverage(c,RidgeFlow::height(c),backing.bound_film);
                if (opacity<=0.f) {
                    color=paper;
                } else {
                    const Color other=surface_color(c,index,backing.alternate);
                    const Color alternate=FilmBacking::opposite(paper);
                    // R(paper) = (1-T)*source + T*paper. Use the native layer order,
                    // density space mixing and wavelength-specific transmission.
                    auto reflectance=[](float actual,float shadow,float paper,float backing) {
                        const double transmission=std::clamp((double(actual)-shadow)/(double(paper)-backing),0.,1.);
                        const double coverage=1.-transmission;
                        if (coverage<1.e-6) return paper;
                        const double pigment=(double(actual)-paper*transmission)/coverage;
                        return float(std::round(255.*std::clamp(pigment,0.,1.))/255.);
                    };
                    const Color pigment{reflectance(color.r,other.r,paper.r,alternate.r),
                                        reflectance(color.g,other.g,paper.g,alternate.g),
                                        reflectance(color.b,other.b,paper.b,alternate.b)};
                    color=mix(paper,pigment,opacity);
                }
            }
            if (depth_shading && c.bound + c.exposed.amount + c.pass.amount + c.buried.amount > 0) {
                float light = .031f * (relief(col + pixels_per_unit, row + pixels_per_unit) -
                                        relief(col - pixels_per_unit, row - pixels_per_unit));
                color = {unit(color.r + light), unit(color.g + light), unit(color.b + light)};
            }
            // A glaze is a color filter above the paint. The unlit RGB field
            // includes the normal path in and out. Keep pigment and relief intact.
            const float bands[] = {color.r, color.g, color.b};
            for (int k = 0; k < 3; ++k) {
                uint8_t value = uint8_t(std::lround(255.f * unit(bands[k])));
                if (c.glaze_abs[k] > 0 && !finite)
                    value = srgb.encode(srgb.decoded[value] * std::exp(-2. * c.glaze_abs[k]));
                *pixel++ = value;
            }
        }
    }, palette ? 8192u : 16384u);
}
} // namespace

extern "C" {
// The archive and live viewer both store float32 heights as packed bytes.
int bp_height_range(const uint8_t *data, size_t count, float *bounds) {
    float low=std::numeric_limits<float>::infinity(), high=-low;
    for (size_t i=0;i<count;++i) {
        float value;
        std::memcpy(&value,data+i*sizeof(value),sizeof(value));
        if (!std::isfinite(value)) return 0;
        low=std::min(low,value);
        high=std::max(high,value);
    }
    bounds[0]=low;
    bounds[1]=high;
    return 1;
}

// Resolve an RGB8 view after all optical layers have been evaluated at material
// resolution. A partial block at the edge has only its actual source samples.
static void reduce_rgb_strip(const uint8_t *src, int width, int height, int divisor, uint8_t *dst) {
    for (int y = 0; y < height; y += divisor) {
        int bottom = std::min(y + divisor, height);
        for (int x = 0; x < width; x += divisor) {
            int right = std::min(x + divisor, width);
            double sum[3] = {};
            for (int row = y; row < bottom; ++row) {
                const uint8_t *pixel = src + 3 * (size_t(row) * width + x);
                for (int col = x; col < right; ++col) {
                    for (double &channel : sum) channel += srgb.decoded[*pixel++];
                }
            }
            double count = (bottom - y) * (right - x);
            for (double channel : sum) *dst++ = srgb.encode(channel / count);
        }
    }
}
void bp_reduce_rgb(const uint8_t *src, int width, int height, int divisor, uint8_t *dst) {
    if (width <= 0 || height <= 0 || divisor <= 0) return;
    // In-place writes may overlap unread rows. For independent buffers
    // assign each output row its full source strip, including a short tail.
    if (src == dst) return reduce_rgb_strip(src, width, height, divisor, dst);
    const int rows = (height - 1) / divisor + 1;
    const int columns = (width - 1) / divisor + 1;
    render_rows(0, rows, width, [=](int row) {
        const int y = row * divisor;
        reduce_rgb_strip(src + 3 * size_t(y) * width, width, std::min(divisor, height - y),
                         divisor, dst + 3 * size_t(row) * columns);
    }, 262144u);
}
void bp_image(const Engine *e, uint8_t *out, int x, int y, int w, int h) {
    e->image(out, x, y, w, h);
}
void bp_albedo(const Engine *e, uint8_t *out, int x, int y, int w, int h) {
    e->image(out, x, y, w, h, false);
}
// One diffuse directional source plus uniform fill, evaluated at material
// resolution. Surface heights and horizontal distances share micrometre units.
void bp_surface_light(const Engine *e, uint8_t *rgb, int x, int y, int w, int h,
                      double pitch_um, double azimuth, double elevation, double ambient) {
    if (ambient == 1) return;
    double radians = std::acos(-1.) / 180.;
    double lx = std::cos(elevation*radians)*std::cos(azimuth*radians);
    double ly = std::cos(elevation*radians)*std::sin(azimuth*radians);
    double lz = std::sin(elevation*radians);
    auto height = [&](int col, int row) {
        return e->free_surface_um(e->canvas[size_t(row)*e->w+col]);
    };
    render_rows(y, h, w, [&](int row) {
        auto *pixel = rgb + 3 * size_t(row - y) * w;
        int top=std::max(0,row-1), bottom=std::min(e->h-1,row+1);
        for (int col=x; col<x+w; ++col) {
            int left=std::max(0,col-1), right=std::min(e->w-1,col+1);
            double dx=(height(right,row)-height(left,row))/(pitch_um*std::max(1,right-left));
            double dy=(height(col,bottom)-height(col,top))/(pitch_um*std::max(1,bottom-top));
            double cosine=(lz-lx*dx-ly*dy)/std::sqrt(1+dx*dx+dy*dy);
            double gain=ambient+(1-ambient)*std::max(0.,cosine);
            for (int band=0; band<3; ++band, ++pixel)
                *pixel=srgb.encode(srgb.decoded[*pixel]*gain);
        }
    });
}
static double render_height_um(const Cell &cell, double paint_unit_um, double ground_gain) {
    return ground_gain * cell.ground_um + paint_unit_um * RidgeFlow::height(cell);
}
void bp_render_surface(const Engine *e, float *out, double paint_unit_um, double ground_gain) {
    render_rows(0, e->h, e->w, [&](int row) {
        const auto offset = size_t(row) * e->w;
        for (int col = 0; col < e->w; ++col)
            out[offset + col] = float(render_height_um(e->canvas[offset + col], paint_unit_um, ground_gain));
    }, 524288u); // Small height-only reads do not amortize worker startup.
}
int bp_window_light(const Engine *e, uint8_t *rgb, int x, int y, int w, int h,
                    double pitch_um, double azimuth, double elevation, double ambient,
                    double slope_gain, double wet_depth_um, double paint_unit_um, double ground_gain,
                    double scan_x_um, double scan_y_um, float *height) {
    std::vector<float> cotton;
    try {
        cotton.resize(size_t(e->w) * e->h);
    } catch (const std::bad_alloc &) { return 0; }
    const auto span = [&](double pitch) { return int(std::round(std::clamp(pitch / pitch_um, 1., 8.))); };
    window_ground(*e, height, cotton.data(), span(scan_x_um), span(scan_y_um));
    render_rows(0, e->h, e->w, [&](int row) {
        for (int col = 0; col < e->w; ++col) {
            const size_t i = size_t(row) * e->w + col;
            height[i] = float(paint_unit_um * RidgeFlow::height(e->canvas[i]) + ground_gain * cotton[i]);
        }
    });
    if (ambient == 1. || slope_gain == 0.) return 1;
    const float now = observation_time(*e);
    const WindowLight light(pitch_um, azimuth, elevation, ambient, slope_gain, wet_depth_um);
    render_rows(y, h, w, [&](int row) {
        auto *pixel = rgb + 3 * size_t(row - y) * w;
        const int rows[] = {std::max(0, row - 1), row, std::min(e->h - 1, row + 1)};
        for (int col = x; col < x + w; ++col, pixel += 3) {
            const Cell &cell = e->canvas[size_t(row) * e->w + col];
            const double paint = paint_unit_um * RidgeFlow::height(cell);
            const double thickness = paint + cell.glaze_um;
            const double alpha = thickness > 0. ? OilSurface(*e, cell, now, paint).roughness(thickness)
                                                : OilSurface::primer_roughness;
            // Let thick paint bridge the weave. Use one attenuation for
            // the whole stencil so a constant ground offset adds no edge.
            const double buried = ground_gain * .86 * paint / (paint + 13.);
            double z[3][3];
            for (int j = 0; j < 3; ++j) {
                const size_t offset = size_t(rows[j]) * e->w;
                for (int k = 0; k < 3; ++k) {
                    const size_t i = offset + std::clamp(col + k - 1, 0, e->w - 1);
                    z[j][k] = height[i] - buried * cotton[i];
                }
            }
            light.shade(pixel, z, thickness, alpha);
        }
    }, 8192u);
    return 1;
}

void bp_oil_relief_light(const Engine *e, uint8_t *rgb, int x, int y, int w, int h,
                         double pitch_um, double azimuth, double elevation, double ambient,
                         double slope_gain, double wet_depth_um, double paint_unit_um, double ground_gain,
                         int reflection) {
    if (ambient == 1 || slope_gain == 0) return;
    const double radians = std::acos(-1.) / 180.;
    const double elevation_radians = elevation * radians;
    const double horizontal = std::cos(elevation_radians);
    const double lx = horizontal * std::cos(azimuth * radians);
    const double ly = horizontal * std::sin(azimuth * radians);
    const double lz = std::sin(elevation_radians);
    const float now=observation_time(*e);
    const auto height = [&](int col, int row) {
        const size_t i=size_t(std::clamp(row,0,e->h-1))*e->w+std::clamp(col,0,e->w-1);
        return render_height_um(e->canvas[i],paint_unit_um,ground_gain);
    };
    render_rows(y, h, w, [&](int row) {
        auto *pixel = rgb + 3 * size_t(row - y) * w;
        int top = std::max(0, row - 1), bottom = std::min(e->h - 1, row + 1);
        // Adjacent reflections share four of their five columns. Keep the
        // clamped heights in a row-local ring, leaving the sum order intact.
        double window[5][8];
        int next = x - 2; // First column not already loaded.
        const auto sample = [&](int ix, int iy) {
            return reflection ? window[iy - row + 2][unsigned(ix) & 7] : height(ix, iy);
        };
        for (int col = x; col < x + w; ++col, pixel += 3) {
            const Cell &cell = e->canvas[size_t(row) * e->w + col];
            const double paint_um = paint_unit_um * RidgeFlow::height(cell);
            const double thickness=paint_um+(reflection ? cell.glaze_um : 0);
            if (thickness <= 0) continue;
            if (reflection) {
                for (int ix = std::max(next, col - 2); ix <= col + 2; ++ix)
                    for (int j = -2; j <= 2; ++j)
                        window[j + 2][unsigned(ix) & 7] = height(ix, row + j);
                next = col + 3;
            }
            int left = std::max(0, col - 1), right = std::min(e->w - 1, col + 1);
            double dx = slope_gain * (sample(right, row) - sample(left, row)) / (pitch_um * std::max(1, right - left));
            double dy = slope_gain * (sample(col, bottom) - sample(col, top)) / (pitch_um * std::max(1, bottom - top));
            const double length = std::sqrt(1 + dx * dx + dy * dy);
            const double incidence = (lz - lx * dx - ly * dy) / length;
            // Compare to the same paint under a level normal. Thin deposits
            // approach their unlit color and unpainted cells keep their base.
            const double oil = -std::expm1(-thickness / wet_depth_um);
            if (reflection) {
                const double alpha=OilSurface(*e,cell,now,paint_um).roughness(thickness);
                const double spec=reflected_light(sample,col,row,slope_gain/pitch_um,dx,dy,lx,ly,lz,alpha);
                const double key=oil*(1.-ambient);
                const double diffuse=(std::max(0.,incidence)-lz)/std::max(.1,ambient+(1.-ambient)*lz);
                // Illuminate in linear light. Roll highlights off as they
                // approach white so pigment detail survives bright reflections.
                for (int k=0;k<3;++k) {
                    const double base=srgb.decoded[pixel[k]];
                    const double delta=key*(diffuse*base+spec);
                    const double room=1.-base;
                    const double change=delta>0 ? room*delta/(room+delta) : delta;
                    pixel[k]=srgb.encode(base+change);
                }
                continue;
            }
            const double offset = 255. * (1 - ambient) * oil * (std::max(0., incidence) - lz);
            for (int band = 0; band < 3; ++band)
                pixel[band] = uint8_t(std::lround(std::clamp(pixel[band] + offset, 0., 255.)));
        }
    }, reflection ? 8192u : 16384u);
}
int bp_cast_shadow(const float *height, int width, int height_px, uint8_t *rgb,
                   int x, int y, int w, int h, double pitch, double azimuth,
                   double halfwidth, double low, double high, double direct, double bias) {
    try {
        cast_oil_shadow(height, width, height_px, rgb, x, y, w, h, pitch, azimuth,
                        halfwidth, low, high, direct, bias);
        return 1;
    } catch (const std::bad_alloc &) { return 0; }
}
// Same cells, layers and material units used by the solver. Observation is read-only.
// Match the exact exposure time used below, including mid-stroke reads.
float bp_observation_time(const Engine *e) { return observation_time(*e); }

// FFrames uses perceptual roughness (sqrt of the GGX alpha). Quantize
// before crossing the native boundary, including on frames with no brush.
void bp_oil_roughness(const Engine *e, uint8_t *out, int x, int y, int w, int h) {
    const float t=observation_time(*e);
    render_rows(y,h,w,[&](int row) {
        auto *pixel=out+size_t(row-y)*w;
        for (int col=x;col<x+w;++col) {
            const Cell &c=e->canvas[size_t(row)*e->w+col];
            const double depth=RidgeFlow::height(c)*e->paint_unit_um;
            const double thickness=depth+c.glaze_um;
            const float alpha=float(thickness==0. ? OilSurface::primer_roughness
                : OilSurface(*e,c,t,depth).roughness(thickness));
            *pixel++=uint8_t(std::lround(255*std::sqrt(double(alpha))));
        }
    }, 16384u);
}

void bp_surface(const Engine *e, float *out, int plane, int x, int y, int w, int h) {
    const float t=observation_time(*e);
    render_rows(y, h, w, [&](int row) {
        auto *pixel = out + size_t(row - y) * w;
        for (int col = x; col < x + w; ++col) {
            const Cell &c = e->canvas[size_t(row) * e->w + col];
            if (plane == 0)
                *pixel++ = (e->ridge.enabled() || e->full_rework_depth>0 || c.buried.amount>0)
                         ? float(RidgeFlow::height(c)) :
                         c.bound + c.exposed.amount + c.pass.amount;
            else if (plane == 1)
                *pixel++ = e->mobile_depth(c, t);
            else if (plane == 2)
                *pixel++ = c.tooth;
            else if (plane == 3)
                *pixel++ = float(c.bound_tracer + RidgeFlow::upper(c) * c.pass.color.tracer +
                               RidgeFlow::lower(c) * c.exposed.color.tracer + RidgeFlow::undercoat(c)*c.buried.color.tracer);
            else if (plane == 4)
                *pixel++ = c.bound;
            else if (plane == 5)
                *pixel++ = c.bound_tracer;
            else if (plane == 6)
                *pixel++ = c.ground_um;
            else if (plane == 7)
                *pixel++ = float(e->free_surface_um(c));
            else if (plane == 8)
                *pixel++ = float(e->firm_surface_um(c, t));
            else if (plane==10)
                *pixel++ = float(RidgeFlow::undercoat(c));
            else if (plane==11)
                *pixel++ = float(RidgeFlow::undercoat(c)*c.buried.color.tracer);
            else if (plane==12 && e->oil_clock) *pixel++=float(e->oil_available(c,t,true));
            else if (plane==12)
                *pixel++ = float(RidgeFlow::available(c.buried,RidgeFlow::undercoat(c),c.buried_at,t,e->open_seconds)*c.buried.color.tracer+
                               RidgeFlow::available(c.exposed,RidgeFlow::lower(c),c.exposed_at,t,e->open_seconds)*c.exposed.color.tracer+
                               RidgeFlow::available(c.pass,RidgeFlow::upper(c),c.pass_at,t,e->open_seconds)*c.pass.color.tracer);
            else if (plane == 13) {
                double amt = (e->ridge.enabled() || e->full_rework_depth > 0 || c.buried.amount > 0)
                             ? RidgeFlow::height(c) : double(c.bound + c.exposed.amount + c.pass.amount);
                double film = double(c.pass_film) + double(c.exposed_film) + double(c.buried_film);
                *pixel++ = (amt > 1e-6) ? float(std::clamp(film / amt, 0.0, 1.0)) : 0.f;
            } else if (plane == 14) {
                double amt = (e->ridge.enabled() || e->full_rework_depth > 0 || c.buried.amount > 0)
                             ? RidgeFlow::height(c) : double(c.bound + c.exposed.amount + c.pass.amount);
                double alpha = 0.55;
                if (amt > 1e-6) {
                    double mobile = double(e->mobile_depth(c, t));
                    double wet_frac = std::clamp(mobile / amt, 0.0, 1.0);
                    double film = double(c.pass_film) + double(c.exposed_film) + double(c.buried_film);
                    double film_frac = std::clamp(film / amt, 0.0, 1.0);
                    double coverage = std::clamp(amt / 1.5, 0.0, 1.0);
                    double paint_alpha = std::clamp(0.50 - 0.28 * wet_frac - 0.10 * film_frac, 0.12, 0.50);
                    alpha = 0.55 * (1.0 - coverage) + paint_alpha * coverage;
                }
                if (c.glaze_um > 0.f) {
                    double glaze_blend = (1.0 - std::exp(-double(c.glaze_um) / 18.0)) * e->open_glaze(c,t);
                    alpha = alpha * (1.0 - glaze_blend) + 0.05 * glaze_blend;
                }
                *pixel++ = float(std::clamp(alpha, 0.05, 0.55));
            } else if (plane == 15)
                *pixel++ = c.glaze_um;
            else if (plane == 16)
                *pixel++ = c.glaze_abs[0];
            else if (plane == 17)
                *pixel++ = c.glaze_abs[1];
            else if (plane == 18)
                *pixel++ = c.glaze_abs[2];
            else if (plane == 19 || plane == 20) {
                const double depth=RidgeFlow::height(c)*e->paint_unit_um;
                const OilSurface skin(*e,c,t,depth);
                *pixel++=float(plane==19 ? skin.wet : skin.roughness(depth+c.glaze_um));
            } else
                *pixel++ = float(e->ridge.pressure_at(e->canvas, col, row));
        }
    });
}
} // extern "C"
