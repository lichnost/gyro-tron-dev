// Pick a Wi-Fi network and type its password on screen (layout from PeakPal's
// setup, sized for the round 466 px panel). Used by Settings -> NETWORK, the
// update screen and the store. Not an app itself: its owner forwards update/draw.
#pragma once

#include <string>

#include "console/ui.h"
#include "engine/engine.h"
#include "engine/gestures.h"
#include "net/net.h"

namespace console {

class WifiSetup {
public:
    // Connected: joined and saved. Saved: the join failed and the network was kept
    // anyway (it is the one the radio tries from now on). Cancelled: left without a join.
    enum class Result { Running, Connected, Saved, Cancelled };

    void start();   // scan, then show the list
    Result update(wc::Engine &e, const wc::Gestures &ges, float dt);
    void draw(wc::Gfx &g);
    const std::string &ssid() const { return ssid_; }

private:
    // One key of the on-screen keyboard: the same list draws the keyboard and says
    // which key a touch means.
    struct Key {
        ui::Rect r;
        char ch = 0;            // what it types; 0 for a key that does something else
        char label[4] = "";     // what is drawn on it
        enum class Act : uint8_t { Type, Shift, Symbols, Back, Ok } act = Act::Type;
    };
    static constexpr int kMaxKeys = 10 + 10 + 9 + 9 + 3;

    enum class St { Scanning, List, Keyboard, Joining, Joined, Failed };
    void go(St s);
    int layout(Key *out, int max) const;
    static int nearestKey(const Key *keys, int n, int x, int y);
    void updateList(const wc::Touch &t, const wc::Gestures &ges);
    void updateKeyboard(const wc::Touch &t, const wc::Gestures &ges);
    void updateFailed(const wc::Touch &t, const wc::Gestures &ges);
    void setHover(int key);
    void press(const Key &k);
    void drawList(wc::Gfx &g);
    void drawKeyboard(wc::Gfx &g);
    void drawFailed(wc::Gfx &g);

    St st_ = St::Scanning;
    bool dirty_ = true;
    bool shown_ = false;   // current state has reached the screen (safe to block)
    Result done_ = Result::Running;
    float joined_t_ = 0;

    net_ap_t aps_[24];
    int ap_count_ = 0, first_ = 0;
    std::string note_, ssid_, pass_;
    bool upper_ = false, sym_ = false;
    // A press counts on a screen only if that screen saw it go down: the finger that
    // tapped a network row is still down when the keyboard appears under it. The
    // keyboard keeps its own, since it types on the release.
    bool armed_ = false, kb_armed_ = false;
    int hover_ = -1;        // key under the finger, into the current layout
    net_join_fail_t fail_ = NET_JOIN_NO_ANSWER;
};

}  // namespace console
