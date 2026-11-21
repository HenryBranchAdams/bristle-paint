// Expose the native decision at a single location to an independent numerical reference.
#include "../agent/src/bristle.cpp"

extern "C" int sample_contact(const float *z, int nx, int ny, int w, int h, double datum, double x, double y,
                              int col, int row, double along, double across, double theta, double zero,
                              double span, int power, double *out) {
    Engine engine(w,h,2,0xffffff,60,false,1);
    engine.set_ground(z,nx,ny,datum,500.,40.,0xffffff,2);
    if (engine.contact_ground.limits.empty()) return 0;
    auto footprint=EllipticFootprint::oriented(along,across,cos(theta),sin(theta));
    out[0] = power == 1 ? engine.contact_ground.elliptical<false>(col,row,x,y,zero,span,footprint)
                        : engine.contact_ground.elliptical<true>(col,row,x,y,zero,span,footprint);
    out[1] = engine.contact_ground.acceptance(col,row,x,y,zero,span,[](double a,double b,double sx,double sy) {
        return tent_mean(a,sx)*tent_mean(b,sy);
    });
    for (auto &cell : engine.canvas) {
        cell.bound = .25f;
        cell.pass.amount = .5f;
        cell.pass_at = 0;
    }
    auto levels=engine.interfaces_at(float(x),float(y),0);
    out[2] = levels.first;
    out[3] = levels.second;
    out[4] = engine.canvas[size_t(row)*w+col].ground_um;
    return 1;
}
