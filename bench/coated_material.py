"""Instrument direct grain while retaining the existing pickup and fluid bridge rules."""
from contextlib import contextmanager

from painted_surfaces import ABI, bind
from relief_displacement import kernel


MECHANISMS = ("current", "local relief", "thin film response", "moderate film response")

SOURCE = """
    int direct_grain_trial=0;
    float trial_tip_tooth(const Cell &c) const {
        if (!direct_grain_trial || full_indent_um <= 0)
            return surface_tooth(c);
        size_t i=size_t(&c-canvas.data());
        int x=int(i%w), y=int(i/w);
        int span=std::max(1,pixels_per_unit/2);
        int xstep=std::min({span,x,w-1-x}), ystep=std::min({span,y,h-1-y});
        double neighbors=free_surface_um(canvas[i-xstep])+free_surface_um(canvas[i+xstep])+
                         free_surface_um(canvas[i-size_t(ystep)*w])+free_surface_um(canvas[i+size_t(ystep)*w]);
        double relief=(free_surface_um(c)-neighbors*.25)/180.;
        double existing=paint_unit_um*(double(c.bound)+RidgeFlow::lower(c)+RidgeFlow::undercoat(c));
        double film_fraction=existing/(20.+existing);
        double coat_grip=direct_grain_trial==3 ? .16 : direct_grain_trial==2 ? .08 : 0.;
        return unit(float(.5+relief+coat_grip*film_fraction));
    }
"""
HOOKS = [
    ("    float surface_tooth(const Cell &c) const {",
     SOURCE + "    float surface_tooth(const Cell &c) const {"),
    ("tip_relief_span > 0 ? local_tip_tooth(c) : exposed_tooth;",
     "direct_grain_trial ? trial_tip_tooth(c) : (tip_relief_span > 0 ? local_tip_tooth(c) : exposed_tooth);"),
]
TRIAL_ABI = """
extern "C" void test_relative_tooth(Engine *e,double mode) {
    e->direct_grain_trial=int(mode);
}
"""
TRIAL_ABI += 'extern "C" void test_head_shift' + ABI.split('extern "C" void test_head_shift', 1)[1]


@contextmanager
def instrument(substitutions=(), extra=""):
    with kernel(TRIAL_ABI + extra, [*HOOKS, *substitutions]) as lib:
        bind(lib)
        yield lib
