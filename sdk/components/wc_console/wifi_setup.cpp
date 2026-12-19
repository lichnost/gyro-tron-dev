#include "console/wifi_setup.h"

#include <algorithm>
#include <cmath>
#include <cstring>

#include "console/ui.h"

namespace console {

using wc::Gfx;
using wc::Touch;

static constexpr int C = Gfx::CX;

// ---- on-screen keyboard geometry
static constexpr int KEY_W = 40, KEY_H = 44, KEY_GAP = 2, KB_Y = 132, KB_ROW = KEY_H + 6;
static constexpr int POP = 60;        // the enlarged preview of the key under the finger
static constexpr int KEY_SLOP = 8;    // a touch this close to a key, outside it, is that key's
static const char *const ROWS_LOWER[] = {"1234567890", "qwertyuiop", "asdfghjkl", "zxcvbnm"};
static const char *const ROWS_UPPER[] = {"1234567890", "QWERTYUIOP", "ASDFGHJKL", "ZXCVBNM"};
static const char *const ROWS_SYM[] = {"!@#$%^&*()", "-_=+[]{}\\|", ";:'\",.<>/", "?~`"};

// ---- network list geometry
static constexpr int NL_Y = 106, NL_H = 50, NL_ROWS = 5, NL_BTN_Y = 366;

static ui::Rect keyRect(int row, int col, int n)
{
    int x0 = C - (n * (KEY_W + KEY_GAP)) / 2;
    if (row == 3) x0 = C - ((n + 2) * (KEY_W + KEY_GAP)) / 2 + (KEY_W + KEY_GAP);
    return {x0 + col * (KEY_W + KEY_GAP), KB_Y + row * KB_ROW, KEY_W, KEY_H};
}

static void key(Gfx &g, const ui::Rect &r, const char *label, bool active = false)
{
    g.fillRect(r.x, r.y, r.w, r.h, active ? ui::GO : wc::rgb(38, 42, 52));
    g.textCentered(r.x + r.w / 2, r.y + r.h / 2, label, active ? wc::colors::black : ui::TEXT, 2, true);
}

// The scan and the downloads share one radio: a scan in the middle of a download
// stalls both. The list says so and leaves the looking to a later try.
static bool radio_busy()
{
    return ota_pull_active() || store_fetch_active() || net_transfer_active();
}

void WifiSetup::start()
{
    note_.clear();
    go(St::Scanning);
}

void WifiSetup::go(St s)
{
    st_ = s;
    dirty_ = true;
    shown_ = false;
    armed_ = false;
    kb_armed_ = false;
    hover_ = -1;
}

WifiSetup::Result WifiSetup::update(wc::Engine &e, const wc::Gestures &ges, float dt)
{
    const Touch &t = e.input().touch;
    if (t.pressed) armed_ = true;
    switch (st_) {
    case St::Scanning:
        if (!shown_) break;
        first_ = 0;
        if (radio_busy()) {
            note_ = "BUSY WITH A DOWNLOAD - TRY LATER";
            ap_count_ = 0;
            go(St::List);
            break;
        }
        ap_count_ = net_scan(aps_, 24);
        go(St::List);
        break;
    case St::List: updateList(t, ges); break;
    case St::Keyboard: updateKeyboard(t, ges); break;
    case St::Failed: updateFailed(t, ges); break;
    case St::Joining:
        if (!shown_) break;
        if (net_join(ssid_.c_str(), pass_.c_str(), 15000)) {
            joined_t_ = 0;
            go(St::Joined);
        } else {
            fail_ = net_join_failed_how();
            go(St::Failed);
        }
        break;
    case St::Joined:
        joined_t_ += dt;
        if (joined_t_ > 1.2f) return Result::Connected;
        break;
    }
    const Result r = done_;
    done_ = Result::Running;
    return r;
}

void WifiSetup::updateList(const Touch &t, const wc::Gestures &ges)
{
    if (!armed_) return;
    if (ges.swipe_right) {
        done_ = Result::Cancelled;
        return;
    }
    if (!ges.tap) return;
    const int x = ges.x, y = ges.y;
    if (y >= NL_BTN_Y - 4 && y < NL_BTN_Y + KEY_H + 4) {
        if (x < C - 76) {
            if (first_ > 0) first_ = std::max(0, first_ - NL_ROWS);
        } else if (x < C + 76) {
            note_.clear();
            go(St::Scanning);
            return;
        } else if (first_ + NL_ROWS < ap_count_) {
            first_ += NL_ROWS;
        }
        dirty_ = true;
        return;
    }
    const int i = (y - NL_Y) / NL_H;
    if (y >= NL_Y && i >= 0 && i < NL_ROWS && first_ + i < ap_count_ && x > 50 && x < Gfx::W - 50) {
        const net_ap_t &ap = aps_[first_ + i];
        // The typing is kept for the network it was typed for, so coming back from a
        // failed join and picking the same one again starts where the password stopped.
        if (ssid_ != ap.ssid) pass_.clear();
        ssid_ = ap.ssid;
        upper_ = sym_ = false;
        go(ap.secure ? St::Keyboard : St::Joining);
    }
}

int WifiSetup::layout(Key *out, int max) const
{
    const char *const *rows = sym_ ? ROWS_SYM : upper_ ? ROWS_UPPER : ROWS_LOWER;
    int n = 0;
    for (int r = 0; r < 4 && n + 2 < max; r++) {
        const int count = int(std::strlen(rows[r]));
        const ui::Rect first = keyRect(r, 0, count);
        if (r == 3) {
            Key &shift = out[n++];
            shift.r = {first.x - (KEY_W + KEY_GAP), first.y, KEY_W, KEY_H};
            std::strcpy(shift.label, sym_ ? "ab" : "^");
            shift.act = Key::Act::Shift;
        }
        for (int c = 0; c < count && n < max; c++) {
            Key &k = out[n++];
            k.r = keyRect(r, c, count);
            k.ch = rows[r][c];
            k.label[0] = k.ch;
            k.label[1] = 0;
        }
        if (r == 3 && n < max) {
            Key &back = out[n++];
            back.r = {first.x + count * (KEY_W + KEY_GAP), first.y, KEY_W, KEY_H};
            std::strcpy(back.label, "<");
            back.act = Key::Act::Back;
        }
    }
    const int y = KB_Y + 4 * KB_ROW;
    if (n + 3 > max) return n;
    Key &sym = out[n++];
    sym.r = {C - 150, y, 70, KEY_H};
    std::strcpy(sym.label, sym_ ? "abc" : "#+=");
    sym.act = Key::Act::Symbols;
    Key &space = out[n++];
    space.r = {C - 74, y, 148, KEY_H};
    space.ch = ' ';
    std::strcpy(space.label, "SPACE");
    Key &ok = out[n++];
    ok.r = {C + 80, y, 70, KEY_H};
    std::strcpy(ok.label, "OK");
    ok.act = Key::Act::Ok;
    return n;
}

// The key a point means: the nearest one, gaps and all. The 2 px between keys belong
// to nobody, and a finger that lands there means one of the two; further than
// KEY_SLOP from every key is not on the keyboard at all.
int WifiSetup::nearestKey(const Key *keys, int n, int x, int y)
{
    int best = -1;
    long best_d = long(KEY_SLOP) * KEY_SLOP;
    for (int i = 0; i < n; i++) {
        const ui::Rect &r = keys[i].r;
        const long dx = std::max({r.x - x, 0, x - (r.x + r.w - 1)});
        const long dy = std::max({r.y - y, 0, y - (r.y + r.h - 1)});
        const long d = dx * dx + dy * dy;
        if (d < best_d) {
            best_d = d;
            best = i;
        }
    }
    return best;
}

void WifiSetup::setHover(int key)
{
    if (key == hover_) return;
    hover_ = key;
    dirty_ = true;
}

void WifiSetup::press(const Key &k)
{
    switch (k.act) {
    case Key::Act::Type:
        pass_ += k.ch;
        if (upper_ && !sym_) upper_ = false;
        break;
    case Key::Act::Shift:
        if (sym_) sym_ = false;
        else upper_ = !upper_;
        break;
    case Key::Act::Symbols:
        sym_ = !sym_;
        upper_ = false;
        break;
    case Key::Act::Back:
        if (!pass_.empty()) pass_.pop_back();
        break;
    case Key::Act::Ok: go(St::Joining); return;
    }
    dirty_ = true;
}

void WifiSetup::updateKeyboard(const Touch &t, const wc::Gestures &ges)
{
    if (kb_armed_ && ges.swipe_right) {
        go(St::List);
        return;
    }
    if (t.pressed) kb_armed_ = true;
    // A swipe is a gesture, not a key: where it lifted says nothing about typing.
    if (!kb_armed_ || ges.swipe_left) return;
    Key keys[kMaxKeys];
    const int n = layout(keys, kMaxKeys);
    // A character is typed on the release, at the key the finger is on then, however
    // long the hold: on keys this size a finger often rolls onto the next one on the
    // way up, and what the enlarged preview shows is the key that will type.
    if (t.down || t.pressed) {
        setHover(nearestKey(keys, n, t.x, t.y));
        if (!t.released) return;
    }
    if (!t.released) return;
    kb_armed_ = false;
    const int k = hover_;
    setHover(-1);
    if (k >= 0) press(keys[k]);
}

void WifiSetup::updateFailed(const Touch &t, const wc::Gestures &ges)
{
    if (!armed_) return;
    if (ges.swipe_right || (ges.tap && ui::buttonRect(0, 2).hit(ges.x, ges.y))) {
        note_.clear();
        go(ges.swipe_right ? St::List : St::Keyboard);
        return;
    }
    if (ges.tap && ui::buttonRect(1, 2).hit(ges.x, ges.y)) {
        if (net_save_network(ssid_.c_str(), pass_.c_str())) done_ = Result::Saved;
        else {
            note_ = "COULD NOT SAVE - TRY AGAIN";
            dirty_ = true;
        }
    }
}

// ------------------------------------------------------------------ drawing

void WifiSetup::drawList(Gfx &g)
{
    g.textCentered(C, 62, "CHOOSE WI-FI", ui::TEXT, 3, true);
    if (!note_.empty()) g.textCentered(C, 88, note_.c_str(), ui::DANGER, 2, true);
    if (ap_count_ == 0) g.textCentered(C, NL_Y + 80, "NO NETWORKS", ui::DIM, 2, true);
    for (int i = 0; i < NL_ROWS && first_ + i < ap_count_; i++) {
        const net_ap_t &ap = aps_[first_ + i];
        const int y = NL_Y + i * NL_H;
        g.fillRect(60, y, Gfx::W - 120, NL_H - 6, wc::rgb(30, 34, 44));
        std::string name = ap.ssid;
        if (name.size() > 18) name = name.substr(0, 17) + "~";
        g.text(76, y + (NL_H - 6) / 2 - 7, name.c_str(), ui::TEXT, 2, true);
        const int bars = std::clamp((ap.rssi + 100) / 12, 1, 4);
        for (int b = 0; b < 4; b++)
            g.fillRect(Gfx::W - 104 + b * 8, y + 32 - b * 6, 6, 6 + b * 6, b < bars ? ui::VALUE : ui::BOX);
    }
    key(g, {C - 150, NL_BTN_Y, 70, KEY_H}, "<");
    key(g, {C - 74, NL_BTN_Y, 148, KEY_H}, "RESCAN");
    key(g, {C + 80, NL_BTN_Y, 70, KEY_H}, ">");
    g.textCentered(C, 432, "SWIPE > BACK", ui::DIM, 2, true);
}

void WifiSetup::drawKeyboard(Gfx &g)
{
    std::string title = ssid_.size() > 20 ? ssid_.substr(0, 19) + "~" : ssid_;
    g.textCentered(C, 52, title.c_str(), ui::DIM, 2, true);
    g.fillRect(60, 76, Gfx::W - 120, 42, wc::rgb(30, 34, 44));
    std::string shown = pass_.size() > 22 ? pass_.substr(pass_.size() - 22) : pass_;
    shown += "_";
    g.text(74, 90, shown.c_str(), ui::TEXT, 2, true);

    Key keys[kMaxKeys];
    const int n = layout(keys, kMaxKeys);
    for (int i = 0; i < n; i++) {
        const Key &k = keys[i];
        const bool latched = k.act == Key::Act::Ok || (k.act == Key::Act::Shift && upper_ && !sym_) ||
                             (k.act == Key::Act::Symbols && sym_);
        if (i == hover_) {
            g.fillRect(k.r.x, k.r.y, k.r.w, k.r.h, ui::LABEL);
            g.textCentered(k.r.x + k.r.w / 2, k.r.y + k.r.h / 2, k.label, wc::colors::black, 2, true);
        } else {
            key(g, k.r, k.label, latched);
        }
    }
    if (hover_ >= 0 && hover_ < n) {
        // The enlarged key above the finger, which covers the real one; pulled inward
        // at the sides so the preview stays inside the round glass.
        const ui::Rect &r = keys[hover_].r;
        const int y = r.y - POP - 4;
        const int dy = std::max(std::abs(y - Gfx::CY), std::abs(y + POP - Gfx::CY));
        const int half = int(std::sqrt(float(Gfx::R * Gfx::R - dy * dy))) - 3;
        const int cx = std::clamp(r.x + r.w / 2, C - half + POP / 2, C + half - POP / 2);
        g.fillRect(cx - POP / 2, y, POP, POP, wc::rgb(60, 66, 80));
        g.rect(cx - POP / 2, y, POP, POP, ui::BOX);
        g.rect(cx - POP / 2 + 1, y + 1, POP - 2, POP - 2, ui::BOX);
        const char *label = keys[hover_].label;
        g.textCentered(cx, y + POP / 2, label, ui::TEXT, std::strlen(label) == 1 ? 5 : 3, true);
    }
    g.textCentered(C, 408, "SWIPE > BACK", ui::DIM, 2, true);
}

void WifiSetup::drawFailed(Gfx &g)
{
    g.textCentered(C, 62, "COULDN'T JOIN", ui::DANGER, 3, true);
    g.textCentered(C, 100, ssid_.substr(0, 20).c_str(), ui::TEXT, 2, true);
    const char *reason = fail_ == NET_JOIN_WRONG_PASSWORD ? "WRONG PASSWORD"
                       : fail_ == NET_JOIN_NOT_FOUND  ? "NETWORK NOT FOUND"
                                                       : "NO ANSWER";
    g.textCentered(C, 152, reason, ui::ACCENT, 3, true);
    if (!note_.empty()) g.textCentered(C, 200, note_.c_str(), ui::DANGER, 2, true);
    else g.textCentered(C, 200, "WHAT YOU TYPED IS KEPT", ui::DIM, 2, true);
    ui::button(g, ui::buttonRect(0, 2), "TRY AGAIN");
    ui::outlineButton(g, ui::buttonRect(1, 2), "SAVE ANYWAY");
    g.textCentered(C, 432, "SWIPE > BACK", ui::DIM, 2, true);
}

void WifiSetup::draw(Gfx &g)
{
    if (!dirty_) {
        shown_ = true;
        return;
    }
    dirty_ = false;
    ui::menuBackground(g);
    switch (st_) {
    case St::Scanning:
        g.textCentered(C, C, "SCANNING", ui::TEXT, 4, true);
        break;
    case St::List: drawList(g); break;
    case St::Keyboard: drawKeyboard(g); break;
    case St::Failed: drawFailed(g); break;
    case St::Joining:
        g.textCentered(C, C - 10, "JOINING", ui::TEXT, 4, true);
        g.textCentered(C, C + 34, ssid_.substr(0, 20).c_str(), ui::DIM, 2, true);
        break;
    case St::Joined:
        g.textCentered(C, C - 10, "CONNECTED", ui::GO, 4, true);
        g.textCentered(C, C + 34, net_ip(), ui::DIM, 2, true);
        break;
    }
}

}  // namespace console
