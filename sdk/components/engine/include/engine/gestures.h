// Shared touch gestures so every game and console screen reads taps and swipes
// the same way (console UX: swipe left = settings, swipe right = back).
#pragma once

#include <cstdint>
#include <cstdlib>

#include "engine/input.h"

namespace wc {

struct Gestures {
    // Set for exactly one frame when the finger lifts.
    bool tap = false;
    bool swipe_left = false;
    bool swipe_right = false;
    // A tap is a press released close to where it began, however long it was held and
    // however far it wandered in between: a slow finger is not a broken button. Only a
    // press this tracker saw go down can be one - a release arriving alone belongs to a
    // screen that just changed under the finger.
    int x = 0, y = 0;   // where the gesture started

    void update(const Touch &t)
    {
        tap = swipe_left = swipe_right = false;
        if (t.pressed) {
            armed_ = true;
            x0_ = t.x;
            y0_ = t.y;
            t0_ = t.t_us;
        }
        if (t.released && armed_) {
            armed_ = false;
            const int dx = t.x - x0_, dy = t.y - y0_;
            x = x0_;
            y = y0_;
            if (t.t_us - t0_ < 700000 && std::abs(dx) > 90 && std::abs(dy) < std::abs(dx) * 0.6f) {
                swipe_left = dx < 0;
                swipe_right = dx > 0;
            }
            tap = std::abs(dx) < 25 && std::abs(dy) < 25;
        }
    }

private:
    int x0_ = 0, y0_ = 0;
    bool armed_ = false;
    int64_t t0_ = 0;
};

}  // namespace wc
