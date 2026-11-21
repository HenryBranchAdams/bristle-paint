// Exercise the same transport functions used by a live stroke.
#include "../agent/src/bristle.cpp"
#include <cassert>
#include <iomanip>
#include <iostream>

int main() {
    const double pi64 = std::acos(-1.);
    const double radius_cm = .1, length_cm = 6.1, increment_cm = .0001;
    const double initial = .5 * pi64 * radius_cm * radius_cm * length_cm;
    const double per_groove = BrushFeed::swept_volume(initial, increment_cm, length_cm) / increment_cm;
    const double theoretical = 2 * radius_cm * radius_cm / pi64;
    assert(std::abs(per_groove / theoretical - 1.) < .000004);
    assert(BrushFeed::swept_volume(0., 4., length_cm) == 0.);
    assert(BrushFeed::swept_volume(initial, 0., length_cm) == 0.);
    assert(BrushFeed::swept_volume(initial, 1e8, length_cm) == initial);
    const double whole_loss = BrushFeed::swept_volume(initial, 12., length_cm);
    double remaining = initial;
    for (int i = 0; i < 100; ++i)
        remaining -= BrushFeed::swept_volume(remaining, .12, length_cm);
    assert(std::abs(initial - remaining - whole_loss) < 1e-12);

    BrushFeed feed{1., .16};
    Paint belly{80.f,{.45f,.2f,.1f,.75f}}, tip{};
    Paint split_belly = belly, split_tip = tip;
    const double half_time = feed.recharge_seconds * std::log(2.);
    BrushFeed::exchange(belly, tip, 100., 20., feed.relaxation(half_time));
    for (int i = 0; i < 32; ++i)
        BrushFeed::exchange(split_belly, split_tip, 100., 20., feed.relaxation(half_time / 32));
    assert(std::abs(tip.amount - 80. / 12.) < 1e-6);
    assert(std::abs(tip.amount - split_tip.amount) < 1e-5);
    assert(std::abs(belly.amount - split_belly.amount) < 4e-5);
    assert(std::abs(tip.amount * tip.color.tracer + belly.amount * belly.color.tracer - 60.) < 1e-5);

    Paint reverse_belly{20.f,{.25f,.2f,.1f,0.f}}, reverse_tip{20.f,{.5f,.4f,.3f,1.f}};
    BrushFeed::exchange(reverse_belly, reverse_tip, 100., 20., feed.relaxation(1000.));
    assert(std::abs(reverse_belly.amount / 100. - reverse_tip.amount / 20.) < 1e-7);
    assert(std::abs(reverse_belly.amount * reverse_belly.color.tracer + reverse_tip.amount - 20.) < 3e-6);
    assert(std::abs(reverse_belly.amount * reverse_belly.color.r + reverse_tip.amount * reverse_tip.color.r - 15.) < 3e-6);
    Paint balanced_belly{50.f,{}}, balanced_tip{10.f,{}};
    BrushFeed::exchange(balanced_belly, balanced_tip, 100., 20., 1.);
    assert(balanced_belly.amount == 50.f && balanced_tip.amount == 10.f);
    std::cout << std::setprecision(12)
              << "{\"replenished_five_grooves_cc_per_cm\":" << 5. * per_groove
              << ",\"theory_cc_per_groove_cm\":" << theoretical
              << ",\"measured_five_grooves_cc_per_cm\":0.0347"
              << ",\"half_time_tip_volume\":" << tip.amount
              << ",\"reverse_equilibrium_tip_volume\":" << reverse_tip.amount << "}\n";
}
