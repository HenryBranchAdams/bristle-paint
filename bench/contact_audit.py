"""Measure mechanical support and actual paint transfer at each resolved pose."""
import ctypes as ct

import numpy as np

from live_squeeze import EVENT

FIELDS = (
    "ms", "distance", "pressure", "lean", "hair", "supported", "bearing",
    "film", "x", "y", "radius", "core", "exterior", "tagged_core", "tagged_exterior",
    "core_capacity", "exterior_capacity", "linked_left",
)
CORE_ID, EXTERIOR_ID = 6, 7
HOP_ANCHOR = "            int n = std::max(1, int(std::ceil(sweep / .72)));"
BOUNDS_ANCHOR = "            float transfer_force = force;\n            a.immersed_only = false;"
FIRM_ANCHOR = "                auto surfaces = interfaces_at(px, py, t);"
AIR_ANCHOR = "                a.down = false;\n                a.x = target_x;\n                a.y = target_y;\n                continue;"
SUPPORTED_ANCHOR = "            Sweep sweep{&a,old_x,old_y,travel,fed_travel,std::sqrt(transfer_force),contact_peel,dir_x,dir_y,hops};"
TIP_ANCHOR = "                if (trace && qt + qs > 0)"
ABI = r"""
extern "C" void bp_audit_contact_begin(Engine *e, double step) {
    e->audit_active=true;
    e->audit_step=step;
    e->audit.clear();
}
extern "C" void bp_audit_contact_step(Engine *e,double step) {
    e->audit_step=step;
}
extern "C" size_t bp_audit_contact_end(Engine *e, const double **out) {
    e->audit_active=false;
    *out=e->audit.empty() ? nullptr : e->audit[0].data();
    return e->audit.size();
}
"""
ENGINE = """
struct Engine {
    bool audit_active=false;
    double audit_step=1.;
    std::vector<std::array<double,18>> audit;
    void audit_contact(const Hair &a, const Pose &p, float distance, double bearing,
                       double film) {
        if (!audit_active) return;
        audit.push_back({
            current_pose_ms,distance,p.pressure,p.lean,double(a.ordinal),
            a.supported() ? 1. : 0.,bearing,film,
            a.x*pixels_per_unit,a.y*pixels_per_unit,a.radius*pixels_per_unit,
            a.tip.amount,a.skin.amount,double(a.tip.amount)*a.tip.color.tracer,
            double(a.skin.amount)*a.skin.color.tracer,a.tip_capacity,a.skin_capacity,
            a.bridged_left ? 1. : 0.
        });
    }
"""
HOOKS = [
    ("struct Engine {", ENGINE),
    (HOP_ANCHOR, "            int n = std::max(1, int(std::ceil(sweep / (.72 * audit_step))));"),
    (BOUNDS_ANCHOR, BOUNDS_ANCHOR + "\n            double audit_bearing=0., audit_film=0.;"),
    (FIRM_ANCHOR, FIRM_ANCHOR+"""
                if (audit_active) {
                    audit_bearing=-gap*full_indent_um+surfaces.first;
                    audit_film=surfaces.second-surfaces.first;
                }"""),
    (AIR_ANCHOR, AIR_ANCHOR.replace("                continue;",
               "                audit_contact(a,p,distance,audit_bearing,audit_film);\n                continue;")),
    (SUPPORTED_ANCHOR, "            audit_contact(a,p,distance,audit_bearing,audit_film);\n"+SUPPORTED_ANCHOR),
    (TIP_ANCHOR, """
                if (trace && audit_active) {
                    trace->record(TransferKind(6),ix,iy,a.ordinal,a.ordinal,a.contact_kind(),
                                  qt,double(qt)*a.tip.color.tracer);
                    trace->record(TransferKind(7),ix,iy,a.ordinal,a.ordinal,a.contact_kind(),
                                  qs,double(qs)*a.skin.color.tracer);
                }
"""+TIP_ANCHOR),
]


def bind(lib):
    lib.bp_audit_contact_begin.argtypes = [ct.c_void_p, ct.c_double]
    lib.bp_audit_contact_begin.restype = None
    lib.bp_audit_contact_step.argtypes = [ct.c_void_p, ct.c_double]
    lib.bp_audit_contact_step.restype = None
    lib.bp_audit_contact_end.argtypes = [ct.c_void_p, ct.POINTER(ct.POINTER(ct.c_double))]
    lib.bp_audit_contact_end.restype = ct.c_size_t


def collect(brush, action, crop, step=1.):
    lib = brush.lib
    lib.bp_audit_contact_begin(brush.handle, step)
    chunks = []
    try:
        brush.apply(action, transfer_sink=lambda block: chunks.append(bytes(block)), transfer_crop=crop)
    finally:
        address = ct.POINTER(ct.c_double)()
        rows = lib.bp_audit_contact_end(brush.handle, ct.byref(address))
    tape = np.frombuffer(b"".join(chunks), dtype=EVENT)
    contact = np.ctypeslib.as_array(address,shape=(rows,len(FIELDS))).copy().view(
        dtype=np.dtype([(field, np.float64) for field in FIELDS])
    ).ravel()
    assert len(contact) and np.all(np.diff(contact["ms"]) >= 0)
    return contact, tape[tape["kind"] < CORE_ID], tape[tape["kind"] >= CORE_ID]
