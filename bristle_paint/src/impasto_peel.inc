// The terminal footprint opens into small sheets and liquid bridges.
// As the tool rises, each attached parcel covers less area, the air
// front moves, and high suction draws material towards the remaining
// connections. Keep the pigments Lagrangian during this rapid release.
// Split between the brush and the film only at rupture. Width, contact
// fraction and breakup strain are closures, not calibrated tack data.
float tack = 0;
V2 slip_velocity{};
struct Bridge {
    V2 pos;
    float area, extension, charge;
    int source, tine;
};
void separate(Brush &b) {
    if (tack <= 0 || active.empty())
        return;
    float width = b.width * pitch;
    bool knife = b.head == Head::blade;
    float length = std::min(knife ? 1980.f : 2190.f, 266 + width * (knife ? .39f : .31f));
    float porosity = knife ? 1.f : b.head == Head::scumble ? .27f : .65f;
    float contact = 1 + (tack - 1) * .26f;
    float speed = slip_velocity.norm();
    V2 shear = slip_velocity * (1 / (speed + 33));
    std::vector<Bridge> bridges;
    int x0 = w, y0 = h, x1 = -1, y1 = -1;
    double depth = 0, area = 0;
    for (const Node &n : active) {
        if (n.tine < 0)
            continue;
        float age = std::max(0.f, (travel_clock - n.passage) * pitch);
        if (age > length)
            continue;
        auto &c = bed[n.index];
        float fresh = c.top.h();
        if (c.mark != stroke || fresh < 2)
            continue;
        const auto &tip = b.tips[n.tine];
        float load = clamp(.61f * n.pressure_load + .55f * n.area);
        float retention = ramp((fresh - 3) / (70 + .09f * pitch));
        float support = ramp(1 - age / length);
        float adhesion = clamp(.68f + .53f * load + .11f * tip.grip);
        float neck = clamp(support * adhesion * (.59f + .67f * retention) * contact);
        float opening = neck * clamp(.27f + load + retention);
        if (opening <= .01f)
            continue;
        float cohesion = clamp(c.top.strength() / 490);
        float mobile =
            std::min(fresh, 480.f) * neck * (.57f + .23f * cohesion) * porosity * std::min(1.f, tack);
        float strain = (.58f + .68f * cohesion + .15f * tip.grip + .39f * load) * tack;
        int x = n.index % w, y = n.index / w;
        bridges.push_back({{float(x), float(y)}, opening, strain, mobile, n.index, n.tine});
        x0 = std::min(x, x0);
        x1 = std::max(x, x1);
        y0 = std::min(y, y0);
        y1 = std::max(y, y1);
        depth += fresh * opening;
        area += opening;
    }
    if (bridges.empty())
        return;
    // Resolve pressure on a gap-sized subgrid. The finite spacing
    // regularizes fingering of the meniscus as the contact shrinks.
    float gap = std::clamp(float(depth / area), 23.f, 440.f);
    float grid = std::max(1.f, std::round(std::clamp(gap * .21f, 26.f, 66.f) / pitch));
    float radius = std::min(930.f, (128 + gap * 2.27f) * porosity);
    V2 origin{float(x0), float(y0)}, padding{3, 3};
    LiftField pressure(int((x1 - x0) / grid) + 7, int((y1 - y0) / grid) + 7);
    for (auto &a : bridges)
        a.pos = (a.pos - origin) * (1 / grid) + padding;
    constexpr int steps = 8;
    float delta = 1.59f * tack / steps;
    // The last tangential motion stretches each connection as well
    // as pulling it up. After loss of contact there is no more shear.
    V2 drift = shear * ((knife ? .74f : .83f) * gap / (pitch * grid));
    for (int k = 0; k < steps; k++) {
        float strain = delta * (k + .5f);
        for (auto &c : pressure.c)
            c.amount = 0;
        float concentration = std::exp(-delta * k) / sq(grid);
        for (auto &a : bridges)
            if (strain < a.extension)
                pressure.seed(a.pos, a.area * concentration * ramp((a.extension - strain) / (.25f * tack)));
        pressure.solve(radius / (pitch * grid), k ? 1 : 3);
        for (auto &a : bridges)
            if (strain < a.extension) {
                V2 push = (pressure.flow(a.pos) + drift * (.14f + .86f * a.area)) *
                          (delta * ramp((a.extension - strain) / (.25f * tack)));
                float r = push.norm();
                a.pos = a.pos + push * (r < 2.5f ? 1 : 2.5f / r);
            }
    }
    // Transfer from the captured film before any arriving paint is
    // added. An advancing edge can cross several cells in one pull.
    for (auto &a : bridges) {
        V2 p = (a.pos - padding) * grid + origin;
        p.x = std::clamp(p.x, 0.f, w - 1.f);
        p.y = std::clamp(p.y, 0.f, h - 1.f);
        int x = int(p.x), y = int(p.y);
        auto &from = active[map[a.source]];
        from.shaped = std::max(from.shaped, a.area);
        Oil parcel = bed[a.source].top.take(a.charge);
        auto &tip = b.tips[a.tine];
        float share = clamp(.29f + .112f * tip.tilt + .26f * (1 - a.area));
        Oil heel = parcel.take(parcel.h() * share);
        tip.foot.add(heel);
        picked += heel.h();
        for (int j = 0; j < 2; j++)
            for (int i = 0; i < 2; i++) {
                float f = (i ? p.x - x : 1 - (p.x - x)) * (j ? p.y - y : 1 - (p.y - y));
                if (f <= 0)
                    continue;
                int z = (y + j) * w + x + i;
                if (z != a.source)
                    moved += f * parcel.h();
                touch(z);
                auto &to = active[map[z]];
                to.shaped = std::max(to.shaped, a.area);
                to.incoming.add(parcel, f);
            }
    }
    for (auto &n : active)
        if (n.incoming.h() > 0) {
            Site &c = bed[n.index];
            c.open(store, stroke);
            c.top.add(n.incoming);
            n.incoming = {};
        }
}
