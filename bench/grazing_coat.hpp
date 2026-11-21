// Segment of a circular exterior film that intersects the plane tangent to the
// bare cylinder. Lengths are in native lateral units. The stable small-angle
// series avoids subtracting two nearly equal terms for a vanishing skin.
struct GrazingCoat {
    double depth=0, half_width=0, section=0;
    GrazingCoat(double radius,double volume,double length,double depth_scale) {
        if (!(volume>0 && length>0 && depth_scale>0)) return;
        double added=volume*depth_scale/(pi*length);
        half_width=std::sqrt(added);
        double outer=std::hypot(radius,half_width);
        depth=added/(outer+radius);
        double theta=std::atan2(half_width,radius);
        section=theta<.02 ? outer*outer*theta*theta*theta*(2./3.-2./15.*theta*theta)
                          : outer*outer*theta-radius*half_width;
    }
};
