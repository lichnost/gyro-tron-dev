// Home screen: a carousel of apps. Swipe (or click PWR) to browse, tap to launch,
// double-click PWR to sleep. BOOT in any app returns here.
#pragma once

#include <map>
#include <set>
#include <string>
#include <vector>

#include "console/console.h"
#include "console/theme.h"
#include "engine/gestures.h"

namespace console {

// The carousel's icon cache: the icons that can be on screen at once (the selected app
// and its two neighbours) plus one spare a side, so a swipe back finds its icon already
// decoded. Most recently used first. Bookkeeping only - the caller decodes through
// insert() - so the order and the cap are unit-testable on the host without a display.
//
// At 210x210 RGB565 + alpha an icon is ~132 KB of PSRAM; the cap keeps the carousel's
// share bounded no matter how many packages are installed, where decoding every icon
// up front ran out of PSRAM past the loader's cap of games.
struct CachedIcon {
    std::string id;
    Image img;
};

class IconCache {
public:
    static constexpr size_t kCap = 5;

    ~IconCache() { clear(); }
    IconCache() = default;
    IconCache(const IconCache &) = delete;
    IconCache &operator=(const IconCache &) = delete;

    void clear()
    {
        for (CachedIcon &c : items_) c.img.release();
        items_.clear();
    }
    bool empty() const { return items_.empty(); }
    size_t size() const { return items_.size(); }

    // Resident icon for `id`, or nullptr. Drawing is not a use: the order does not move.
    const Image *find(const char *id) const
    {
        for (const CachedIcon &c : items_)
            if (c.id == id) return &c.img;
        return nullptr;
    }

    // A resident icon becomes the most recently used again.
    void touch(const char *id)
    {
        for (auto it = items_.begin(); it != items_.end(); ++it)
            if (it->id == id) {
                CachedIcon c = std::move(*it);
                items_.erase(it);
                items_.insert(items_.begin(), std::move(c));
                return;
            }
    }

    // Takes ownership of `img`, holds it most recently used first, evicts from the back
    // past the cap.
    void insert(const char *id, Image &&img)
    {
        for (auto it = items_.begin(); it != items_.end(); ++it)
            if (it->id == id) {
                items_.erase(it);
                break;
            }
        CachedIcon c;
        c.id = id;
        c.img = std::move(img);
        items_.insert(items_.begin(), std::move(c));
        while (items_.size() > kCap) {
            items_.back().img.release();
            items_.pop_back();
        }
    }

private:
    std::vector<CachedIcon> items_;   // most recently used first
};

class Launcher : public wc::Game {
public:
    Launcher(const App *apps, int count) : apps_(apps), n_(count) {}
    void begin(wc::Engine &e) override;
    void enter(wc::Engine &e) override;
    void update(wc::Engine &e, float dt) override;
    void draw(wc::Engine &e, wc::Gfx &g) override;

    // Games are installed and removed while the watch is running. When storage changes,
    // the launcher asks whoever owns the app table to look again; the answer is the new
    // number of apps, or -1 for "nothing is different". The table itself stays where it is.
    using RescanFn = int (*)();
    void setRescan(RescanFn fn) { rescan_ = fn; }

    // The one loaded package, if home needs the room back. A package stays loaded after
    // the player goes home so that returning finds the game as it was left - but a big
    // one holds memory home cannot repaint without (see enter()).
    using EvictGameFn = void (*)();
    void setEvictGame(EvictGameFn fn) { evict_game_ = fn; }

    // Discretionary memory to give back on arriving home - the remote debugger's frame
    // caches (about 870 KB, needed only while someone is watching over USB or Wi-Fi).
    // Home is the one screen that must always be able to repaint, so nothing optional
    // outlives the return to it. The caches re-allocate lazily on the next capture, so
    // screenshotting the home screen itself still works.
    using ReleaseCachesFn = void (*)();
    void setReleaseCaches(ReleaseCachesFn fn) { release_caches_ = fn; }

    // Give the decoded carousel icons (at most IconCache::kCap of them, ~130 KB each)
    // to a launching game. They are only visible here, and ensureAround() decodes them
    // again on the way back.
    void releaseIcons();

    // True while the icons are out to lunch (releaseIcons without a refill since).
    bool iconsReleased() const { return icons_.empty(); }

private:
    static constexpr int ICON_R = 105;
    static constexpr int SPACING = 290;   // neighbors peek in from the edges
    static constexpr int ICON_CY = wc::Gfx::CY - 28;

    void move(int dir);
    void drawIcons(wc::Gfx &g, int shift);
    bool ensureIcon(int i);
    void ensureAround(int budget);
    void refreshVisible();
    void rescan(wc::Engine &e);
    int count() const { return int(vis_.size()); }
    const App &app(int slot) const { return apps_[vis_[slot]]; }

    const App *apps_;
    int n_;
    int sel_ = 0;                        // a slot in vis_
    int last_app_ = 0;
    std::vector<int> vis_;               // indexes of the apps not hidden in Settings > GAMES
    IconCache icons_;                    // keyed by app id: stable across a rescan, where indexes move
    // A decode that did not fit is retried at most every 2 s - the same pace the theme's
    // loader keeps - so a short-of-memory home never pays for a failed allocation every
    // frame. retry_id_ lifts the gate for one try: the app the player just swiped to.
    std::map<std::string, int64_t> last_try_us_;
    std::set<std::string> no_fit_logged_;   // the WARN line is logged once per id, not per retry
    std::string retry_id_;
    int decode_budget_ = 0;              // decode attempts ensureAround may still spend
    bool cache_logged_ = false;
    uint32_t theme_gen_ = 0;
    RescanFn rescan_ = nullptr;
    EvictGameFn evict_game_ = nullptr;
    ReleaseCachesFn release_caches_ = nullptr;
    uint32_t storage_gen_ = 0;
    wc::Gestures ges_;

    float anim_ = 0;   // horizontal offset of the carousel, eases to 0
    bool full_ = true;
    float hint_t_ = 0;
    float battery_t_ = 9;           // seconds since the battery was read
    int battery_pct_ = -1;
    bool battery_charging_ = false;
    int hint_ = 0;
    bool hint_dirty_ = true;
    int drawn_shift_ = 1 << 30;
};

}  // namespace console
