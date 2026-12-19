// The console's side of the game contract: wraps a tat_game_t so the launcher can treat
// it like any other app. Built-in games are registered at startup; installed ones will
// arrive the same way once the loader lands, which is the point of doing it like this.
#pragma once

#include "engine/engine.h"
#include "tat/tat_api.h"

namespace tat {

// How long a game holds PWR before the console's power menu comes up: the peek at which
// the menu screen appears, and the hold at which its choices light. Games keep the button
// for play - an automatic weapon's trigger is a hold - so these are well past the console
// apps' 3 s, and well before the power chip, which cuts the power after its own 10 s hold
// whatever the firmware does (pmu.c).
constexpr float POWER_PEEK_S = 7.0f, POWER_HOLD_S = 8.5f;


// Fills in the api table a game is handed. Safe to call more than once.
const tat_api_t *api();

// Called once when a game's allocation fails and once more before the retry, so the
// console can let go of its own non-essential caches - the remote debugger's frame
// copies, which rebuild on demand. Without it a big game cannot use the memory the
// debugger happened to be holding.
void api_set_evict_hook(void (*fn)(void));

// Runs the hook without a failed allocation behind it. A package's bundle and image both
// want large contiguous PSRAM blocks and load exactly once, so the moment to ask for
// them is with every discretionary cache already out of the way - not after a first ask
// discovered the memory was holding a screenshot and sixteen carousel icons.
void api_release_for_game(void);

// Removes every blob save a game id has under storage (`/data/Saves/<id>`): what an
// uninstall that takes the saves with it calls, next to removing the package. False when
// something is still there.
bool erase_blob_saves(const char *id);

// Where blob saves live, under the storage root. The emulator points this at its own
// folder; the default is the watch's.
void set_blob_saves_root(const char *root);

class HostedGame : public wc::Game {
public:
    explicit HostedGame(const tat_game_t &game);
    ~HostedGame() override { unload(); }

    // Tell the game it is going, then give back whatever it took and did not return:
    // memory, canvases, sprite sheets. Safe to call twice, and on a game that never began.
    void unload();

    void begin(wc::Engine &e) override;
    void enter(wc::Engine &e) override;
    void leave(wc::Engine &e) override;
    void update(wc::Engine &e, float dt) override;
    void draw(wc::Engine &e, wc::Gfx &g) override;
    void redraw() override;
    bool keepAwake() const override;
    float powerPeekS() const override { return POWER_PEEK_S; }
    float powerHoldS() const override { return POWER_HOLD_S; }
    size_t saveState(void *buf, size_t max) const override;
    bool loadState(const void *buf, size_t len) override;

    const tat_game_t &desc() const { return g_; }

    // The package's version, for the blob saves' rule that a newer build's file is never
    // touched. 0 (the default) means it is not known and the rule is not applied.
    void setPackageVersion(uint16_t version) { package_version_ = version; }

private:
    HostedGame(const HostedGame &) = delete;
    HostedGame &operator=(const HostedGame &) = delete;

    // A copy, not a reference. The descriptor lives in the game's own memory, where the
    // game can rewrite it: a reference let a game retarget its save namespace by editing
    // its id, and its entry points by editing the function pointers. What the host sees
    // is fixed at load time. The id gets its own buffer as well, because the struct copy
    // only copies the pointer to the string, and the string is still the game's.
    tat_game_t g_;
    char id_[16];
    uint16_t package_version_ = 0;
};

}  // namespace tat
