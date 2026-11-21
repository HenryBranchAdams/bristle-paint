// P = max(1-q,0) on an ellipse. A coating proportional to P^2 has
// mean one third of its central thickness over the geometric footprint.
static double clipped_coat_weight(EllipticFootprint foot, double x, double y, double pitch,
                                  double k, bool area_mean) {
    if (k >= 1) return 0;
    if (!area_mean) {
        double p = std::max(0., 1 - foot.a*x*x - 2*foot.b*x*y - foot.c*y*y);
        return std::max(0., p*p-k*k);
    }
    // Inside P>k, P = k+(1-k)*Psmall, where Psmall is the parabolic
    // weight of the smaller ellipse. Keep the same swept center segment.
    double t = 1-k;
    foot.a /= t;
    foot.b /= t;
    foot.c /= t;
    foot.determinant /= t*t;
    foot.extent_x *= std::sqrt(t);
    return 2*k*t*foot.mean<false>(x,y,pitch) + t*t*foot.mean<true>(x,y,pitch);
}

static double trial_mobile_share(int mode, double gap, float head, const EllipticFootprint &foot,
                                 float x, float y, float pitch, bool integrate,
                                 float flux, float norm, float area, float original_weight) {
    if (mode == 2 || mode == 3) return 1.;
    if (mode == 4) return std::exp(-float(gap)/head);
    if (mode < 5) return std::clamp(1.f-float(gap)/head,0.f,1.f);
    double k = std::sqrt(gap/(3.*head));
    if (mode == 5) return k>=1 ? 0 : (1-k)*(1-k)*(1+2*k);
    return std::clamp(float(clipped_coat_weight(foot,x,y,pitch,k,integrate)
                            * flux * norm * area / original_weight), 0.f, 1.f);
}
