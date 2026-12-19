#include "console/zone_picker.h"

#include <algorithm>
#include <cctype>
#include <cstdio>
#include <cstring>
#include <ctime>

#include "audio/audio.h"
#include "console/theme.h"
#include "console/ui.h"
#include "tz/timezone.h"

namespace console {

namespace {

// The first part of a zone's name. "Etc" holds UTC and the fixed clocks.
constexpr const char *AREAS[] = {"ALL", "Africa", "America", "Antarctica", "Arctic", "Asia", "Atlantic", "Australia",
                                 "Europe", "Indian", "Pacific", "Etc"};
constexpr int AREA_COUNT = int(sizeof(AREAS) / sizeof(AREAS[0]));

// "America/Argentina/Buenos_Aires" -> "ARGENTINA / BUENOS AIRES": the first part of the name is
// the AREA button's, the rest is the row's, in capitals like every value on a Settings screen.
void zone_label(char *out, size_t capacity, const char *name)
{
    const char *rest = strchr(name, '/');
    rest = rest ? rest + 1 : name;
    size_t length = 0;
    for (; *rest && length + 1 < capacity; rest++)
        out[length++] = *rest == '_' || *rest == '/' ? ' ' : char(std::toupper(static_cast<unsigned char>(*rest)));
    out[length] = 0;
}

}  // namespace

void ZonePicker::rebuild()
{
    row_count_ = 0;
    char prefix[24];
    snprintf(prefix, sizeof(prefix), "%s/", AREAS[area_]);
    for (int i = 0; i < tz_zone_count() && row_count_ < TZ_ZONE_MAX_ROWS; i++) {
        const char *name = tz_zone_name(i);
        if (area_ != 0 && strncmp(name, prefix, strlen(prefix)) != 0) continue;
        rows_[row_count_++] = i;
    }
    list_.setCount(row_count_);
    list_.reset();
}

void ZonePicker::enter(wc::Engine &e)
{
    rebuild();
    full_ = true;
}

void ZonePicker::leave(wc::Engine &e)
{
    if (back_) e.switchTo(*back_);
    else e.goHome();
}

void ZonePicker::update(wc::Engine &e, float dt)
{
    Theme::get().poll();
    const auto &touch = e.input().touch;
    ges_.update(touch);
    const int picked = list_.update(touch, ges_, dt);
    if (picked >= 0) {
        // Said out loud when it fails: a zone that does not stay picked looks like a list
        // that does not listen.
        if (tz_save(tz_zone_name(rows_[picked]))) {
            wc::audio::play({.f0 = 660, .f1 = 990, .ms = 90});
            leave(e);
        } else {
            wc::audio::play({.f0 = 300, .f1 = 200, .ms = 160});
            list_.invalidate();
        }
        return;
    }
    if (ges_.tap && ui::buttonRect(0, 2).hit(ges_.x, ges_.y) && !list_.dragging()) {
        area_ = (area_ + 1) % AREA_COUNT;
        rebuild();
        full_ = true;   // the area's name is on the button
        return;
    }
    // BOOT, PWR, a swipe back and the BACK button all leave, as on the other Settings screens.
    if ((e.input().clicked & (wc::BTN_A | wc::BTN_B)) || (ges_.swipe_right && !list_.dragging()) ||
        (ges_.tap && ui::buttonRect(1, 2).hit(ges_.x, ges_.y)))
        leave(e);
}

void ZonePicker::drawRow(wc::Gfx &g, int row, int y)
{
    const char *name = tz_zone_name(rows_[row]);
    char label[48];
    zone_label(label, sizeof(label), name);
    // The zone's offset right now, daylight saving included, as the clock face shows it.
    const int minutes = tz_offset_min(time(nullptr));
    char offset[16];
    snprintf(offset, sizeof(offset), "GMT%+d:%02d", minutes / 60, std::abs(minutes % 60));
    ui::rowAt(g, y, label, offset, strcmp(name, tz_current()) == 0 ? ui::GO : ui::VALUE);
}

void ZonePicker::draw(wc::Engine &e, wc::Gfx &g)
{
    if (full_) {
        ui::menuBackground(g);
        ui::title(g, "TIME ZONE");
        char area[24];
        snprintf(area, sizeof(area), "AREA %s", AREAS[area_]);
        for (char *p = area; *p; p++) *p = char(std::toupper(static_cast<unsigned char>(*p)));
        ui::outlineButton(g, ui::buttonRect(0, 2), area);
        ui::button(g, ui::buttonRect(1, 2), "BACK");
        list_.invalidate();
        full_ = false;
    }
    list_.draw(g, [this](wc::Gfx &gg, int row, int y) { drawRow(gg, row, y); });
}

}  // namespace console
