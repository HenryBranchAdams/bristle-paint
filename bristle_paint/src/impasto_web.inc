// A meniscus belongs to a pair of hairs. The left one holds the single
// inventory, including colour stripped from the neighbouring hair. The gap
// can grow further before a pinned meniscus fails than before a fresh one
// forms. A ruptured bridge coats the *outside* of the separating fibres.
//
// This is a reduced elastocapillary model. Gap, volume, speed and traction
// are local, the contact angles and compliance are estimates. Compare
// the withdrawal experiments in doi:10.1063/5.0233298. The viscous train
// length here describes paste, not the water used in that experiment.
void split(Tine &l, Tine &r, bool comb) {
    if (l.web.h() <= 0)
        return;
    float left = clamp(.5f + .24f * (l.grip - r.grip) + .12f * (r.tilt - l.tilt));
    (comb ? l.foot : l.wick).add(l.web.take(l.web.h() * left));
    (comb ? r.foot : r.wick).add(l.web);
    l.web = {};
    l.breaks++;
}
void comb() {
    for (int lane = 0; lane < lanes; ++lane)
        for (int i = lane * columns; i < (lane + 1) * columns; ++i) {
            auto &l = tips[i];
            if (i % columns != columns - 1)
                split(l, tips[i + 1], true);
            l.adhesion = l.clump = l.crown = 0;
        }
}

void bind(float ds, V2 side, float load, float skew, float lean, float speed, float mu, float gamma) {
    if (head == Head::blade)
        return;
    // Convert volume (cell areas * um) into the area of a cross-section
    // of the liquid thread, over the immersed length of the hair.
    float d = diameter_um();
    float length = std::min(420.f, 96.f + .102f * width * pitch);
    float area = length / sq(pitch);
    float cap = area * .40f * sq(d);
    float ca = std::sqrt(std::max(0.f, speed * mu / gamma));
    float wetting = -std::expm1(-ds / (86.f + 295.f * ca));
    float leakage = -std::expm1(-ds / (4000 + 5800 * ca));
    float spring = -std::expm1(-ds / (142 + 114 * ca));
    float relaxation = -std::expm1(-ds / (347 + 189 * ca));

    for (auto row : sheets) {
        float before = 0;
        for (int j = row.start; j < row.end; ++j) {
            Tine &a = tips[j];
            float p = clamp(load + .61f * a.u * lean);
            float tension = 0;
            if (j + 1 < row.end) {
                Tine &b = tips[j + 1];
                V2 line = (b.pos - a.pos) * pitch;
                float gap = std::abs(line.x * side.x + line.y * side.y);
                // Partial axial overlap of offset hairs, and shear of the
                // pinned bridge as the tuft slides transverse to the pull.
                float axial = (line.y * side.x - line.x * side.y);
                float slide = d * skew * (1.05f + .46f * p);
                float span = std::sqrt(sq(gap) + sq(.16f * axial) + sq(slide));
                float surface = a.bead.h() + a.foot.h() + b.bead.h() + b.foot.h();
                float close = (.67f - .15f * a.parting) * d +
                              std::min(.70f * d, .61f * std::sqrt(surface / area));
                float neck = std::sqrt(a.web.h() / area);
                float fracture = (1.09f - .18f * a.parting) * d + (1.06f + .43f * ca) * neck;
                if (a.web.h() > 0 && span > fracture)
                    split(a, b, false);
                else if (a.web.h() > 0 || span < close) {
                    // Slow leakage from a full bridge while running.
                    float leak = a.web.h() * leakage * (.27f + .85f * p);
                    a.foot.add(a.web.take(.5f * leak));
                    b.foot.add(a.web.take(.5f * leak));
                    float space = std::max(0.f, cap - a.web.h());
                    float available = a.foot.h() + b.foot.h();
                    float capture = std::min(space, available * .36f) * wetting;
                    if (capture > 0) {
                        float q = capture / available;
                        a.web.add(a.foot.take(a.foot.h() * q));
                        a.web.add(b.foot.take(b.foot.h() * q));
                    }
                    float free = a.bead.h() + b.bead.h();
                    if (free > 0) {
                        float q = wetting * .31f * std::min(.18f, (space - capture) / free);
                        a.web.add(a.bead.take(a.bead.h() * q));
                        a.web.add(b.bead.take(b.bead.h() * q));
                    }
                    float bond = std::sqrt(a.web.h() / cap);
                    tension = clamp(bond * 1.38f) * clamp(gap / d) * (1 - .64f * p);
                    if (line.x * side.x + line.y * side.y < 0)
                        tension = -tension;
                }
            }
            // Equal opposing pair forces, with a root spring and a slower
            // out-of-plane response. These offsets persist across pulls.
            float pull = (tension - before) * d * (head == Head::scumble ? .93f : .56f);
            a.adhesion += spring * (pull - a.adhesion);
            float motion = std::min(width * .033f, 181 / pitch) * (skew * (a.flow - .8f) + .37f * a.grit * lean);
            a.clump += spring * (a.adhesion / pitch + motion - a.clump);
            a.crown += relaxation * (clamp(.45f * p + .23f * std::abs(skew)) * a.grit - a.crown);
            before = tension;
        }
    }
}
