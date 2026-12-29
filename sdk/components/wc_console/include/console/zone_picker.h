// Settings -> TIME ZONE: pick the watch's zone by IANA name, offline. The list is the whole
// bundled table (tz/timezone.h), narrowed by the AREA button to one region; a tap saves
// the zone (NVS, as the owner's choice) and returns to the screen that opened this one.
#pragma once

#include "console/console.h"
#include "console/scroll_list.h"
#include "engine/gestures.h"

namespace console {

// Every zone of the bundled table fits here once.
#define TZ_ZONE_MAX_ROWS 512

class ZonePicker : public wc::Game {
public:
    // `back` is shown again when the picker is done; without one, BOOT goes to the home screen.
    explicit ZonePicker(wc::Game *back = nullptr) : back_(back) {}
    void enter(wc::Engine &e) override;
    void update(wc::Engine &e, float dt) override;
    void draw(wc::Engine &e, wc::Gfx &g) override;

private:
    // The zones on the list right now: all of them, or one region's.
    void rebuild();
    void leave(wc::Engine &e) override;
    void drawRow(wc::Gfx &g, int row, int y);

    wc::Game *back_;
    wc::Gestures ges_;
    ui::ScrollList list_;
    bool full_ = true;
    int area_ = 0;                 // 0 = every zone, then the regions in AREA order
    int rows_[TZ_ZONE_MAX_ROWS] = {};
    int row_count_ = 0;
};

}  // namespace console
