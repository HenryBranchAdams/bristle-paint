// Area mean of a compact radial contact law, in the brush's material coordinates.
// The ellipse is q = a*x*x + 2*b*x*y + c*y*y <= 1.
struct EllipticFootprint {
    double a = 1, b = 0, c = 1, determinant = 1, extent_x = 1;

    double half_dx = 0, half_dy = 0;
    double reach_x = 1, reach_y = 1;
    static constexpr double outer_node = .8611363115940526;

    static EllipticFootprint oriented(double along, double across, double ux, double uy,
                                      double half_dx = 0, double half_dy = 0) {
        double al = 1 / (along * along), ac = 1 / (across * across);
        EllipticFootprint e;
        e.a = ux * ux * al + uy * uy * ac;
        e.b = ux * uy * (al - ac);
        e.c = uy * uy * al + ux * ux * ac;
        e.determinant = e.a * e.c - e.b * e.b;
        e.half_dx = half_dx;
        e.half_dy = half_dy;
        e.extent_x = std::sqrt(e.c / e.determinant);
        // Union of the four translated ellipses. Expand very slightly so
        // that roundoff at a tangent still reaches the original integrator.
        e.reach_x = (e.extent_x + outer_node * std::abs(half_dx)) * 1.0000001;
        e.reach_y = (std::sqrt(e.a / e.determinant) + outer_node * std::abs(half_dy)) * 1.0000001;
        return e;
    }

    // Integrate each symmetric pair of x nodes together so the two clipped
    // columns can use vector arithmetic without changing their sum.
    template<bool squared>
    double columns(double center_x, double offset, double y0, double y1) const {
        const double xs[] = {center_x-offset, center_x+offset};
        double values[2];
        for (int i=0; i<2; ++i) {
            double x = xs[i];
            double peak = 1 - x*x*determinant/c;
            // At a tangent the node can round outside. Use a safe divisor
            // for that lane and discard its value below.
            double apex = -b*x/c, radius = std::sqrt(peak > 0 ? peak/c : 1.);
            double lo = std::max(y0, apex-radius), hi = std::min(y1, apex+radius);
            double mid = (.5*(lo+hi)-apex)/radius, half = .5*(hi-lo)/radius;
            double m2 = mid*mid, h2 = half*half, center = 1-m2;
            double value;
            if constexpr (squared)
                value = (hi-lo) * peak*peak * (center*center + (6*m2-2)*h2/3 + h2*h2/5);
            else
                value = (hi-lo) * peak * (center-h2/3);
            values[i] = (lo < hi && peak > 0) ? value : 0.;
        }
        return values[0]+values[1];
    }

    template<bool squared>
    float stationary_mean(double x, double y, double pitch) const {
        double gx = a*x+b*y, gy = b*x+c*y;
        double q = gx*x+gy*y;
        double variation = pitch*(std::abs(gx)+std::abs(gy));
        if (q-variation >= 1)
            return 0;
        double p2 = pitch*pitch;
        if (q+variation+.25*p2*(a+2*std::abs(b)+c) <= 1) {
            // Polynomial moments of a uniform square are exact throughout the interior.
            double center = 1-q;
            if constexpr (squared) {
                double fourth = ((a*a+c*c)/80 + (2*a*c+4*b*b)/144)*p2*p2;
                return float(center*center + (4*(gx*gx+gy*gy)-2*center*(a+c))*p2/12 + fourth);
            }
            return float(center-(a+c)*p2/12);
        }
        double half = .5*pitch;
        double left = std::max(x-half, -extent_x), right = std::min(x+half, extent_x);
        if (left >= right)
            return 0;
        double y0 = y-half, y1 = y+half;
        // Split where a horizontal pixel edge intersects the ellipse. This also
        // retains arbitrarily thin corner overlaps that center sampling can miss.
        double cuts[7];
        cuts[0] = left;
        int count = 1;
        if (left < 0 && right > 0)
            cuts[count++] = 0;
        for (double edge : {y0, y1}) {
            double peak = 1-edge*edge*determinant/a;
            if (peak <= 0)
                continue;
            double apex = -b*edge/a, radius = std::sqrt(peak/a);
            for (double cross : {apex-radius, apex+radius})
                if (left < cross && cross < right) {
                    int k = count++;
                    while (cross < cuts[k-1]) {
                        cuts[k] = cuts[k-1];
                        --k;
                    }
                    cuts[k] = cross;
                }
        }
        cuts[count++] = right;
        constexpr double outer = outer_node, inner = .3399810435848563;
        constexpr double w_outer = .3478548451374539, w_inner = .6521451548625461;
        double integral = 0;
        for (int i=1; i<count; ++i) {
            double mid = .5*(cuts[i]+cuts[i-1]), width = .5*(cuts[i]-cuts[i-1]);
            double out = columns<squared>(mid,width*outer,y0,y1);
            double in = columns<squared>(mid,width*inner,y0,y1);
            integral += width*(w_outer*out+w_inner*in);
        }
        return float(std::clamp(integral/p2, 0., 1.));
    }
    // Integrate geometry before the cell spends paint or debits the donor.
    // x and y are relative to the midpoint of one actual sliding segment.
    template<bool squared>
    float mean(double x, double y, double pitch) const {
        if (std::abs(x) > reach_x + .5*pitch || std::abs(y) > reach_y + .5*pitch)
            return 0;
        if (half_dx == 0 && half_dy == 0)
            return stationary_mean<squared>(x, y, pitch);
        auto pair = [&](double node) {
            return stationary_mean<squared>(x+node*half_dx, y+node*half_dy, pitch)
                 + stationary_mean<squared>(x-node*half_dx, y-node*half_dy, pitch);
        };
        return float(.1739274225687269 * pair(outer_node)
                   + .3260725774312731 * pair(.3399810435848563));
    }

    // Map an anisotropic source patch to a square. The Jacobian cancels in the mean.
    template<bool squared>
    float rectangle(double x, double y, double width, double height) const {
        if (width == height)
            return mean<squared>(x,y,width);
        double ratio = height/width;
        EllipticFootprint scaled = *this;
        scaled.b *= ratio;
        scaled.c *= ratio*ratio;
        scaled.half_dy /= ratio;
        scaled.reach_y /= ratio;
        scaled.determinant *= ratio*ratio;
        return scaled.mean<squared>(x,y/ratio,width);
    }
};

// Exact average of max(0,1-|u|) on an interval of length pitch.
inline float tent_mean(double x, double pitch) {
    double lo = std::max(-1., x-.5*pitch), hi = std::min(1., x+.5*pitch);
    if (lo >= hi)
        return 0;
    double middle = std::clamp(0., lo, hi);
    return float(((middle-lo)*(1+.5*(lo+middle))+(hi-middle)*(1-.5*(hi+middle)))/pitch);
}
