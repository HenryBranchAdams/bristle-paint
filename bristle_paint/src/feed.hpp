#pragma once

// The swept flux of Taylor's filled semicircular channel is 2*r*r/pi per
// unit travel, or 4/pi^2 of its liquid cross section. On a tuft the
// effective working length and the internal relaxation time require a fit.
struct BrushFeed {
    double wet_length_widths = 0;
    double recharge_seconds = 1;
    double tip_affinity = 1;
    bool local_light_contact = false;
    bool active() const { return wet_length_widths > 0; }

    static double swept_volume(double tip_volume, double contact_travel, double wet_length) {
        constexpr double groove_share = .40528473456935108578; // 4 / pi^2
        return tip_volume * -std::expm1(-groove_share * contact_travel / wet_length);
    }

    double relaxation(double seconds) const {
        return -std::expm1(-seconds / recharge_seconds);
    }

    // The signed flux equilibrates fractional fill. Per-color volume moves
    // with its source stock. The coupled two-reservoir solution is bounded
    // for all time intervals, including a long rest off the canvas.
    static void exchange(Paint &belly, Paint &tip, double cb, double ct, double fraction) {
        double to_tip = fraction * (ct * belly.amount - cb * tip.amount) / (cb + ct);
        transfer(belly, tip, cb, ct, to_tip);
    }

    void exchange_at_partial_fill(double fraction, Paint &belly, Paint &tip, double cb, double ct) const {
        double total = double(belly.amount) + tip.amount;
        double fill = std::clamp(total / (cb + ct), 0., 1.);
        // The retention preference weakens as both stores approach saturation.
        // Total stock is fixed during relaxation, so the target is also fixed.
        double preference = 1. + (tip_affinity - 1.) * (1. - fill);
        double target = total * (preference * ct) / (preference * ct + cb);
        target = std::min(std::min(ct, total), std::max(std::max(0., total - cb), target));
        transfer(belly, tip, cb, ct, fraction * (target - tip.amount));
    }

  private:
    static void transfer(Paint &belly, Paint &tip, double cb, double ct, double to_tip) {
        Paint &from = to_tip >= 0 ? belly : tip;
        Paint &to = to_tip >= 0 ? tip : belly;
        double room = std::max(0., (to_tip >= 0 ? ct : cb) - to.amount);
        float q = float(std::min({std::abs(to_tip), room, double(from.amount)}));
        to.add(from.remove(q), from.color);
    }
};
