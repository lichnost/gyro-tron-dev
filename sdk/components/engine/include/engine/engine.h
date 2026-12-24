#pragma once

#include <cstddef>
#include <cstdint>
#include <functional>

#include "engine/gfx.h"
#include "engine/input.h"
#include "engine/presenter.h"

namespace wc {

class Engine;

// An app on the console: a game, the home screen, settings. The engine calls
// update() then draw() once per frame on core 1. Draw only what changed;
// everything you touch is shipped.
class Game {
public:
    virtual ~Game() = default;
    virtual void begin(Engine &) {}   // once, the first time the app is shown
    virtual void enter(Engine &) {}   // every time the app becomes active (screen is black)
    virtual void leave(Engine &) {}   // another app is taking over, or the watch is going to sleep
    virtual void update(Engine &, float dt) = 0;
    virtual void draw(Engine &, Gfx &) = 0;
    // Apps that only draw when something changes: draw the next frame regardless.
    virtual void redraw() {}
    // Return true while something is going on that shouldn't be auto-powered-off
    // (a ball in play, a firmware download).
    virtual bool keepAwake() const { return false; }
    // Deep sleep keeps nothing, so the console asks the app to write its logical state
    // (a level, a score - not framebuffers, those are rebuilt) into `buf` and say how many
    // bytes it used; 0 means "nothing worth keeping", and the app starts fresh instead.
    // load() puts it back after the app's begin(); false = the state was not understood.
    virtual size_t saveState(void *buf, size_t max) const { (void)buf; (void)max; return 0; }
    virtual bool loadState(const void *buf, size_t len) { (void)buf; (void)len; return false; }

    // The long hold of PWR that brings the power menu up: the peek at which the menu
    // screen appears and the hold at which its choices light. Console apps answer after
    // the default 3 s. A game keeps PWR to itself for play (an automatic weapon's
    // trigger is a hold) and answers after its own, longer times - but the power chip
    // cuts the power after its own 10 s hold whatever the firmware does (pmu.c), so no
    // app may ask for 10 s or more. The defaults are the engine's POWER_PEEK_S/POWER_HOLD_S.
    virtual float powerPeekS() const { return 3.0f; }
    virtual float powerHoldS() const { return 6.0f; }

private:
    friend class Engine;
    friend struct EngineEmulator;   // the emulator's frame step switches apps without Engine::activate
    bool begun_ = false;
};

// Something the console draws over the running app while the app stays active - a line, a
// short notice - as opposed to the power menu, which takes over as an app of its own. The
// app's frame is drawn first and the overlay goes on top of it.
class Overlay {
public:
    virtual ~Overlay() = default;
    // Draw over the app's frame. `in` is the frame's input, touch included: while the
    // app's clock is held the app itself sees no touch, so the touch is the overlay's.
    // dt is the frame's real length. Returns false when the overlay is done.
    virtual bool draw(Gfx &, const InputState &, float dt) = 0;
};

// The low-battery line, over whatever is on screen. Not modal: the game plays on under it.
struct LowBatteryLine : Overlay {
    bool draw(Gfx &g, const InputState &, float) override
    {
        // Top of the glass, where the circle is still wide enough for the line at scale 2.
        // Drawn every frame over whatever the app drew: the presenter sends only the rows
        // whose pixels differ from the panel's, so a standing warning costs nothing.
        constexpr int y = 44;
        const int w = Gfx::textWidth("LOW BATTERY", 2, true) + 24;
        g.fillRect(Gfx::CX - w / 2, y - 6, w, 24, colors::red);
        g.textCentered(Gfx::CX, y + 6, "LOW BATTERY", colors::black, 2, true);
        return true;
    }
};

struct FrameStats {
    float fps = 0;
    uint32_t update_us = 0;
    uint32_t draw_us = 0;
    uint32_t frame_us = 0;
};

struct EngineConfig {
    uint32_t spi_hz = 40 * 1000 * 1000;
    bool vsync = true;
    uint8_t brightness = 200;
    int present_buffers = 2;   // DMA band buffers (31 KB internal RAM each)
};

class Engine {
public:
    bool init(const EngineConfig &cfg = {});
    void run(Game &first);   // spawns the app loop on core 1 and returns; call it last

    // Console navigation. BOOT anywhere returns to the home app.
    void setHome(Game &home) { home_ = &home; }
    void switchTo(Game &app) { pending_ = &app; }
    // Ask the running app for a fresh frame (GET /screen uses it). Safe from any task.
    void requestRedraw() { redraw_req_ = true; }
    void goHome()
    {
        if (home_) pending_ = home_;
    }
    bool isHome() const { return game_ == home_; }

    // The power menu. Holding PWR anywhere on the console brings `menu` up, and it is the
    // only way to it, so that a watch can always be told to sleep, shut down or restart
    // whatever is running. The menu is shown after the active app's powerPeekS(), while
    // PWR is still down, so that the rest of the hold is not spent wondering whether
    // anything is happening; it offers its choices powerHoldS() into the hold, and letting
    // go before that goes back (resume()).
    static constexpr float POWER_PEEK_S = 3.0f, POWER_HOLD_S = 6.0f;
    void setPowerMenu(Game &menu) { power_menu_ = &menu; }
    // The pause menu's POWER row opens the same menu without a hold.
    void openPowerMenu()
    {
        if (!power_menu_ || game_ == power_menu_) return;
        pwr_peek_s_ = game_->powerPeekS();
        pwr_hold_s_ = game_->powerHoldS();
        before_power_ = game_;
        pending_ = power_menu_;
    }
    void resume() { pending_ = before_power_ ? before_power_ : home_; }   // back to what the power menu interrupted
    // The hold times the current power-menu visit runs on, as the menu screen sees them.
    float powerPeekS() const { return pwr_peek_s_; }
    float powerHoldS() const { return pwr_hold_s_; }
    // Off at the power chip, so nothing is drawn from the battery; PWR turns it on again, from
    // cold. And a restart. Both take effect after the current update(), like sleep().
    void shutDown() { shutdown_requested_ = true; }
    void restart() { restart_requested_ = true; }
    // True while turning off would break something (a file is on its way to the drive).
    bool powerBusy() const { return busy_ && busy_(); }

    // Light sleep until PWR is pressed. Takes effect after the current update();
    // on wake the active app gets enter() again. If still asleep after the auto-off
    // time, the console snapshots what was running and goes on to deep sleep; if
    // nobody comes back from that either, the sleep-off time (below) ends at the
    // power chip. Hooks let the console pause and resume things the engine doesn't
    // own (Wi-Fi).
    //
    // On USB power it naps instead: screen and motion sensor off, everything else left
    // running, until PWR - or wake() - or the cable is pulled, when it goes on to sleep
    // properly. See doSleep() for why.
    void sleep() { sleep_requested_ = true; }
    void wake() { wake_requested_ = true; }   // ends a nap; safe from any task
    // Auto off: light sleep keeping the frame (PWR resumes the very picture) after this
    // long with no input and no app keeping it awake (the screen dims for the last 10 s
    // as a warning). 0 = never.
    void setAutoOffSeconds(int seconds) { auto_off_s_ = seconds; }
    // Deep sleep (after the snapshot; PWR comes back into what was running) when the
    // light sleep above has lasted this long, and all the way off (the power chip lets
    // go; only PWR brings it back, from cold) after this long in deep sleep. Deep sleep
    // draws a few µA but not zero, and a watch left asleep overnight should not run the
    // battery down for an instant resume nobody uses. 0 = never.
    void setSleepOffSeconds(int seconds) { sleep_off_s_ = seconds; }
    // Holds off the idle auto-off (e.g. while plugged in), but the user can still
    // ask for sleep with a double-click.
    void setKeepAwakeHook(std::function<bool()> hook) { keep_awake_ = std::move(hook); }
    // Blocks sleep outright: something would break if the console dozed off now
    // (a computer is copying files onto the drive).
    void setBusyHook(std::function<bool()> hook) { busy_ = std::move(hook); }
    // Asked with true when the game task's stack cannot fit in internal RAM: the hook
    // (the network - its buffers are the largest tenant) releases what it can, and is
    // asked with false once the stack is held, to take it all back.
    void setMemoryLenderHook(std::function<void(bool)> hook) { memory_lender_ = std::move(hook); }
    void setSleepHooks(std::function<void()> before, std::function<void()> after)
    {
        before_sleep_ = std::move(before);
        after_wake_ = std::move(after);
    }
    // Called once on the way into the clock vault, after the peripherals are asleep: the
    // console's chance to save what only a running chip can save (the system clock, to
    // NVS) while there is still power to write with.
    void setClockSaveHook(std::function<void()> hook) { save_clock_ = std::move(hook); }
    // Called just before deep sleep (auto-off, or the light-sleep stage timing out), on the
    // game task, after the app's leave(): the console's chance to snapshot what was running
    // so a PWR press later can come back to it. Nothing is kept if it returns false.
    void setHibernateHook(std::function<bool()> hook) { hibernate_ = std::move(hook); }
    // Raise-to-wake, asked once per sleep: when it answers true, the motion sensor
    // stays on in its wake-on-motion mode and a raise re-lights the watch (a Settings
    // row, default off - it spends the accelerometer's idle current all through the
    // sleep, and that cost is measured before it ships on by default).
    void setRaiseWakeHook(std::function<bool()> hook) { raise_wake_ = std::move(hook); }
    // The battery the engine acts on, 0..100 or -1 when the gauge cannot say.
    int batteryPercent() const { return battery_pct_; }
    // Warn (dim, and a line over whatever is on screen) at or below this, on battery only.
    static constexpr int kBatteryLowPct = 15;
    // At or below this, on battery, enter the clock vault (enterClockVault).
    static constexpr int kBatteryOffPct = 5;
    // The clock vault's cable check: how often it wakes to ask the power chip whether a
    // cable has arrived, and how long a PWR wake waits for one before going back under.
    static constexpr int kVaultPollS = 1800, kVaultGraceS = 15;
    // What is on screen right now. Null only before run().
    Game *active() const { return game_; }

    // Debug remote control (driven by the /input endpoint): fake a touch that moves
    // from (x0, y0) to (x1, y1) over `ms`, hold buttons, or override the tilt
    // (pass NAN to go back to the real sensor). Applied on top of the real input.
    //
    // A faked touch or button lasts the milliseconds it was given. A faked tilt expires
    // on its own and is held by sending it again: a tilt that lasts until something
    // turns it off means a dead or forgetful test script leaves the watch reading a
    // frozen gravity, and every game silently stops responding to being turned.
    void injectTouch(int x0, int y0, int x1, int y1, int ms);
    void injectButton(uint32_t mask, int ms);
    void injectTilt(float ax, float ay, float az);

    Gfx &gfx() { return gfx_; }
    Presenter &presenter() { return presenter_; }
    const InputState &input() const { return input_state_; }
    const FrameStats &stats() const { return stats_; }
    uint32_t frame() const { return frame_; }
    // Block until a frame newer than `since` is drawn - the counter ticks after draw
    // and present, whichever path the game took - or the timeout runs out. Debug
    // captures wait on this rather than a guessed sleep; false means the game task
    // drew nothing in the window, and the caller reads a possibly stale framebuffer.
    bool waitFrameAfter(uint32_t since, int timeout_ms) const;
    int64_t nowUs() const;

    // FreshGate: a screen that just appeared swallows touch for a moment. The finger
    // that changed the screen is still down on top of what is now under it, and the
    // second press of a double-tap lands on a control its owner never looked at - both
    // would act on the new screen if the first frame took them. Touch is dropped until
    // the window is over, and until that finger is up; buttons are not touched, since
    // BOOT and PWR are not under the finger. In the header for the emulator's frame step,
    // which runs the same rule. activate() opens the gate; a screen that replaces its
    // whole layout in place may open it by hand.
    static constexpr int64_t kFreshGateUs = 450000;
    void gateInput(int64_t now) { gate_until_us_ = now + kFreshGateUs; }
    bool inputGated(InputState &in, int64_t now)
    {
        if (now < gate_until_us_) {
            if (in.touch.down) gate_hold_ = true;
        } else if (!gate_hold_) {
            return false;
        }
        gate_hold_ = in.touch.down;
        in.touch = Touch{};
        return true;
    }

    // Console overlay over the running app, in the order an overlay's life runs.
    // showOverlay() draws it over every frame from now on. holdGameClock(true) while the
    // game must not be played under it: update() still runs, but with dt 0 and no touch,
    // so nothing moves and no tap lands on the game beneath the notice. A game that keeps
    // its own time through dt sees the hold as a frame that took none - which is why the
    // hold is on dt and not a pause: a game with nothing to do for a frame has nothing
    // to get wrong. The overlay ends when its draw() returns false or closeOverlay() is
    // called, and ending it does two things: asks the game for a whole frame (its own
    // pixels are under the overlay's on the panel), and opens the input gate, so the
    // finger that dismissed the overlay cannot act on the game. An overlay belongs to the
    // app it was shown over; switching apps drops it.
    void showOverlay(Overlay &o) { overlay_ = &o; }
    void closeOverlay()
    {
        overlay_ = nullptr;
        clock_held_ = false;
        requestRedraw();
        regate_ = true;   // opened on the frame's own clock, right after this update()
    }
    void holdGameClock(bool held) { clock_held_ = held; }
    // The low-battery line over whatever is on screen (battery only; see kBatteryLowPct).
    void setLowBattery(bool on)
    {
        // Its pixels are on the panel: when it goes, the app is asked to paint over them.
        if (low_battery_ && !on) requestRedraw();
        low_battery_ = on;
    }

private:
    // The engine's frame, in the order both loops run it (the watch's loop() and the
    // emulator's frame step): enterUpdate/update/leaveUpdate/afterUpdate, then the app's
    // draw() and drawOverlays().
    void enterUpdate(float &dt)
    {
        if (!clock_held_) return;
        held_touch_ = input_state_.touch;
        input_state_.touch = Touch{};
        dt = 0;
    }
    void leaveUpdate()
    {
        if (clock_held_) input_state_.touch = held_touch_;
    }
    void afterUpdate(int64_t now)
    {
        if (!regate_) return;
        regate_ = false;
        gateInput(now);
    }
    void drawOverlays(Gfx &g, float dt)
    {
        if (low_battery_) {
            static LowBatteryLine line;
            line.draw(g, input_state_, dt);
        }
        if (overlay_ && !overlay_->draw(g, input_state_, dt)) closeOverlay();
    }
    void dropOverlay()
    {
        overlay_ = nullptr;
        clock_held_ = false;
        low_battery_ = false;
    }

    Overlay *overlay_ = nullptr;
    bool clock_held_ = false;   // the overlay over the game holds its clock
    bool low_battery_ = false;
    Touch held_touch_;          // the frame's touch, kept while the game is told there is none
    bool regate_ = false;       // an overlay closed: gate the input once update() is done
    // tools/emu runs games on a PC against this same class, and has to be able to hand it
    // the input a frame would have had and see where a game asked to go. Nothing on the
    // watch defines this.
    friend struct EngineEmulator;

    static void loopEntry(void *arg);
    void loop();
    // The long hold of PWR that brings the power menu up, after the active app's hold
    // time (a game keeps the button for longer than a console app). In the header, no
    // hardware in it: the emulator's frame step runs the same code (engine.cpp is not
    // linked into the emulator).
    void stepPowerHold(int64_t now)
    {
        if (!(input_state_.held & BTN_B)) {
            pwr_held_since_us_ = 0;
        } else if (!pwr_held_since_us_) {
            pwr_held_since_us_ = now;
        } else if (power_menu_ && game_ != power_menu_ && !pending_ &&
                   now - pwr_held_since_us_ >= int64_t(game_->powerPeekS() * 1e6f)) {
            pwr_peek_s_ = game_->powerPeekS();
            pwr_hold_s_ = game_->powerHoldS();
            before_power_ = game_;
            pending_ = power_menu_;
        }
    }
    void switchPending();
    void activate(Game &app);
    void doSleep(bool keep_frame = false);
    void irisOut();
    void quiesce();
    [[noreturn]] void powerOff();
    [[noreturn]] void doShutDown();
    [[noreturn]] void enterClockVault();
    bool sawActivity() const;

    void applyInjected(int64_t now);
    void stepBattery(int64_t now);
    void drawLowBattery();

    static constexpr int64_t kBatteryPollUs = 5 * 1000000;
    int64_t battery_t_us_ = 0;
    int battery_pct_ = -1;           // the smoothed reading
    int battery_low_pending_ = -1;   // a lower reading seen once, waiting for a second
    bool battery_fed_ = true;        // on a cable: no warning, no switch-off

    Gfx gfx_;
    Presenter presenter_;
    Input input_;
    struct {
        int64_t touch_t0 = 0, touch_t1 = 0;
        int x0 = 0, y0 = 0, x1 = 0, y1 = 0;
        bool touch_was = false;
        int64_t btn_until = 0;
        uint32_t btn_mask = 0;
        bool btn_was = false;
        int64_t tilt_until = 0;
        float ax = 0, ay = 0, az = 1;
    } inj_;
    InputState input_state_;
    FrameStats stats_;
    Game *game_ = nullptr;
    Game *home_ = nullptr;
    Game *pending_ = nullptr;
    Game *power_menu_ = nullptr;
    Game *before_power_ = nullptr;
    int64_t pwr_held_since_us_ = 0;
    float pwr_peek_s_ = POWER_PEEK_S, pwr_hold_s_ = POWER_HOLD_S;   // captured from the interrupted app
    bool shutdown_requested_ = false, restart_requested_ = false;
    volatile bool redraw_req_ = false;
    bool sleep_requested_ = false;
    // The idle auto-off set sleep_requested_: doSleep keeps the frame on screen.
    bool idle_sleep_ = false;
    volatile bool wake_requested_ = false;
    int auto_off_s_ = 120;
    int sleep_off_s_ = 1800;
    int64_t last_activity_us_ = 0;
    bool dimmed_ = false;
    int64_t gate_until_us_ = 0;     // touch before this belongs to the previous screen
    bool gate_hold_ = false;        // the gate swallowed a press: its release goes too
    int64_t last_frame_us_ = 0;
    std::function<void()> before_sleep_, after_wake_;
    std::function<bool()> hibernate_;
    std::function<void()> save_clock_;
    std::function<bool()> keep_awake_, busy_;
    std::function<void(bool)> memory_lender_;
    std::function<bool()> raise_wake_;
    uint32_t frame_ = 0;
};

// The clock vault's marker, in RTC memory: the engine arms it on the way down
// (enterClockVault), and app_main reads - and clears - it at every boot, to tell a
// vault wake from any other. RTC memory is the one thing deep sleep keeps.
void clock_vault_arm();
bool clock_vault_take();

}  // namespace wc
