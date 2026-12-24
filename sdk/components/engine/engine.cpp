#include "engine/engine.h"

#include <cmath>

#include "board/board.h"
#include "driver/gpio.h"
#include "driver/rtc_io.h"
#include "esp_heap_caps.h"
#include "esp_log.h"
#include "esp_sleep.h"
#include "esp_system.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

namespace wc {

static const char *TAG = "engine";

int64_t Engine::nowUs() const { return esp_timer_get_time(); }

// The game task's stack buffer and TCB, kept at file scope: the frame loop checks the
// canary at the buffer's bottom every frame, so it needs the address the heap handed out.
static StackType_t *s_stack = nullptr;
static StaticTask_t s_game_tcb;

bool Engine::waitFrameAfter(uint32_t since, int timeout_ms) const
{
    for (int i = 0; i < timeout_ms / 5 && frame_ <= since; i++) vTaskDelay(pdMS_TO_TICKS(5));
    return frame_ > since;
}

bool Engine::init(const EngineConfig &cfg)
{
    if (board_init() != ESP_OK) return false;
    if (display_init(cfg.spi_hz) != ESP_OK) return false;
    if (!gfx_.init()) return false;
    if (!presenter_.init(cfg.present_buffers)) return false;
    presenter_.setVsync(cfg.vsync);

    // Push the black frame before lighting the panel so there's no garbage flash.
    gfx_.markAllDirty();
    presenter_.present(gfx_);
    presenter_.flush();
    display_set_brightness(cfg.brightness);

    if (!input_.init()) return false;

    // The game task's 16 KB stack is reserved here, at the end of init, not where the
    // task is created in run(): everything that carves internal RAM into pieces - Wi-Fi's
    // buffers, a TLS handshake, the audio stream - starts after this point, and once they
    // have run, the largest block can sit just under this stack's size for good. A stack
    // that waits for run() then never fits, and the watch answers every link and network
    // request but sits on a black screen, restarting, because the task that draws never
    // existed.
    constexpr size_t kStackWords = 16384 / sizeof(StackType_t);
    s_stack = static_cast<StackType_t *>(
        heap_caps_malloc(kStackWords * sizeof(StackType_t), MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT));
    if (!s_stack) {
        ESP_LOGE(TAG, "game task stack: no room (largest internal block %u)",
                 (unsigned)heap_caps_get_largest_free_block(MALLOC_CAP_INTERNAL));
        return false;
    }

    ESP_LOGI(TAG, "ready");
    return true;
}

void Engine::run(Game &game)
{
    game_ = &game;
    // init() reserved the stack before the network started carving internal RAM; run()
    // is called after it, where no 16 KB block is left to find. Should it ever be
    // missing anyway, try for a while, then restart loudly - a counted bad boot that
    // three in a row land the console in safe mode, not a silent brick.
    constexpr size_t kStackWords = 16384 / sizeof(StackType_t);
    if (!s_stack) {
        bool lent = false;
        for (int attempt = 1;; attempt++) {
            s_stack = static_cast<StackType_t *>(
                heap_caps_malloc(kStackWords * sizeof(StackType_t), MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT));
            if (s_stack) break;
            ESP_LOGE(TAG, "game task: no room, attempt %d (largest internal block %u)", attempt,
                     (unsigned)heap_caps_get_largest_free_block(MALLOC_CAP_INTERNAL));
            if (attempt >= 5) {
                esp_restart();
            }
            // Wi-Fi's buffers are the biggest single tenant of internal RAM; ask the
            // network to step aside, it comes back once the stack is held - and only
            // ever fragments memory the stack no longer needs.
            if (attempt >= 2 && memory_lender_) {
                memory_lender_(true);
                lent = true;
            }
            vTaskDelay(pdMS_TO_TICKS(500));
        }
        if (lent && memory_lender_) memory_lender_(false);
    }
    xTaskCreateStaticPinnedToCore(loopEntry, "game", kStackWords, this, configMAX_PRIORITIES - 4, s_stack,
                                  &s_game_tcb, 1);
}

// The two 0xa5 fill words at the very bottom of the stack: the last bytes a downward-
// growing stack consumes. Reading them costs two word loads per frame and catches an
// overflow one frame after it happens, context switch or not. A miss is not survivable
// quietly - the bytes below the buffer are someone else's heap headers - so it aborts,
// and the panic path writes the core dump that names the offender.
static void checkStackCanary()
{
    // StackType_t is a byte-wide type on Xtensa; the fill word is compared as 32 bits.
    const uint32_t *bottom = reinterpret_cast<const uint32_t *>(s_stack);
    if (bottom[0] != 0xa5a5a5a5U || bottom[1] != 0xa5a5a5a5U) {
        ESP_LOGE(TAG, "game task stack canary is gone - aborting for a core dump "
                      "(high water %u bytes left)",
                 unsigned(uxTaskGetStackHighWaterMark(nullptr) * sizeof(StackType_t)));
        abort();   // panic path: core dump to the partition, crash banner on the next boot
    }
}

void Engine::loopEntry(void *arg) { static_cast<Engine *>(arg)->loop(); }

// PWR held across a sleep or wake transition would be re-consumed as input (or wake the
// console straight back up), so each transition waits out the press. Bounded, because a
// stuck line must fall through to its caller's fallback rather than wedge the console.
static void waitPwrReleased(int timeout_ms)
{
    for (int i = 0; i < timeout_ms / 10 && (buttons_read() & ::BTN_PWR); i++) vTaskDelay(pdMS_TO_TICKS(10));
}

void Engine::activate(Game &app)
{
    if (game_ && game_ != &app) {
        // How close the outgoing app came to its stack floor: a chronic near-miss shows
        // up here, in the log, instead of waiting for the crash that proves it.
        ESP_LOGI(TAG, "app out: stack high water %u bytes",
                 unsigned(uxTaskGetStackHighWaterMark(nullptr) * sizeof(StackType_t)));
        game_->leave(*this);
    }
    game_ = &app;
    dropOverlay();   // an overlay belongs to the app it was shown over
    gateInput(esp_timer_get_time());
    gfx_.clear(colors::black);
    if (!app.begun_) {
        app.begun_ = true;
        app.begin(*this);
    }
    app.enter(*this);
}

void Engine::irisOut()
{
    // Black closes in from the rim to a point, like a watch lid shutting.
    constexpr int kSteps = 9;
    int prev_r = Gfx::R + 1;
    for (int k = 1; k <= kSteps; k++) {
        const float t = float(k) / kSteps;
        const int r = int(Gfx::R * (1.0f - t * t));
        for (int y = 0; y < Gfx::H; y++) {
            const int dy = y - Gfx::CY;
            if (dy * dy >= prev_r * prev_r) {
                gfx_.fillRect(0, y, Gfx::W, 1, colors::black);
                continue;
            }
            const int outer = int(std::sqrt(float(prev_r * prev_r - dy * dy)));
            const int inner = dy * dy < r * r ? int(std::sqrt(float(r * r - dy * dy))) : 0;
            gfx_.fillRect(Gfx::CX - outer - 1, y, outer - inner + 1, 1, colors::black);
            gfx_.fillRect(Gfx::CX + inner, y, outer - inner + 1, 1, colors::black);
        }
        prev_r = r;
        presenter_.present(gfx_);
    }
    presenter_.flush();
}

// Everything off except the chip: Wi-Fi paused, input task idle, panel, touch and IMU asleep.
void Engine::quiesce()
{
    if (game_) game_->leave(*this);   // enter() runs again on wake
    input_.pause(true);
    display_sleep(true);
    // The panel's memory is not assumed to survive its sleep: whatever the presenter
    // last sent is not what the screen shows any more.
    presenter_.invalidate();
    touch_sleep(true);
    imu_sleep(true);
    // Don't wake instantly on the click that asked for sleep.
    waitPwrReleased(1000);
}

void Engine::powerOff()
{
    // Deep sleep draws next to nothing. PWR cold-boots the console, which reads the
    // snapshot written just before this (hibernate_) and comes back into what was
    // running - so the battery cost is µA and the come-back costs a second or two.
    // If PWR still reads pressed we'd wake instantly and boot in a loop, so wait for
    // it to settle and fall back to staying asleep (light sleep) if it never does.
    waitPwrReleased(3000);
    if (buttons_read() & ::BTN_PWR) {
        ESP_LOGW(TAG, "PWR line still high; staying in light sleep instead of powering off");
        gpio_wakeup_enable(PIN_KEY_PWR, GPIO_INTR_LOW_LEVEL);
        esp_sleep_enable_gpio_wakeup();
        esp_light_sleep_start();
        gpio_wakeup_disable(PIN_KEY_PWR);
        esp_restart();
    }
    rtc_gpio_pulldown_en(PIN_KEY_PWR);   // don't let a floating pin wake us
    rtc_gpio_pullup_dis(PIN_KEY_PWR);
    esp_sleep_enable_ext1_wakeup_io(1ULL << PIN_KEY_PWR, ESP_EXT1_WAKEUP_ANY_HIGH);
    // The sleep-off timer: deep sleep is µA, not zero, so a watch left asleep overnight
    // still runs the battery down for an instant resume nobody is using. Past this long
    // the RTC wakes the chip for the seconds it takes to tell the power chip to let go
    // of everything (app_main), and that is the end of it.
    if (sleep_off_s_ > 0) esp_sleep_enable_timer_wakeup(uint64_t(sleep_off_s_) * 1000000ULL);
    esp_deep_sleep_start();
}

void Engine::doShutDown()
{
    ESP_LOGI(TAG, "shut down");
    quiesce();
    if (before_sleep_) before_sleep_();
    // The power chip lets go of everything, and that is the end of this function. If it does
    // not - it could not be reached, or it declines with a cable in - deep sleep is the next
    // best thing, and looks the same from outside: dark, and PWR starts it from cold.
    pmu_power_off();
    vTaskDelay(pdMS_TO_TICKS(1500));
    ESP_LOGW(TAG, "still powered; deep sleep instead");
    powerOff();
}

// The clock vault's marker lives in RTC memory, the one thing deep sleep keeps.
RTC_DATA_ATTR static bool s_clock_vault;
void clock_vault_arm() { s_clock_vault = true; }
bool clock_vault_take()
{
    const bool armed = s_clock_vault;
    s_clock_vault = false;
    return armed;
}

// The battery floor: deep sleep with the power chip left on. The chip keeps its RTC
// counter through deep sleep, and the board has no battery-backed clock of its own - so
// this is the one way to spend the last percent of the battery on the time itself. A
// power-off here (doShutDown) would throw the clock away. Nothing draws: the panel, touch
// and the sensor are asleep (quiesce), and what is left running is the chip's own
// few tens of µA. PWR boots the console into a plug-in notice (app_main), and every
// kVaultPollS a seconds-long wake asks the power chip whether a cable has arrived. The
// clock save (save_clock_) is the fallback for a battery that dies even in here; on any
// wake the RTC counter already holds the right time.
[[noreturn]] void Engine::enterClockVault()
{
    quiesce();
    if (save_clock_) save_clock_();
    clock_vault_arm();
    rtc_gpio_pulldown_en(PIN_KEY_PWR);   // don't let a floating pin wake us
    rtc_gpio_pullup_dis(PIN_KEY_PWR);
    esp_sleep_enable_ext1_wakeup_io(1ULL << PIN_KEY_PWR, ESP_EXT1_WAKEUP_ANY_HIGH);
    esp_sleep_enable_timer_wakeup(uint64_t(kVaultPollS) * 1000000ULL);
    ESP_LOGI(TAG, "clock vault: sleeping with the clock running; power check every %d s", kVaultPollS);
    esp_deep_sleep_start();
}

void Engine::doSleep(bool keep_frame)
{
    ESP_LOGI(TAG, "sleep");
    // Idle auto-off keeps the frame: the iris paints black over the framebuffer, and the
    // point of this path is that PWR brings the very picture back. The screen goes dark
    // through display_sleep(true) in quiesce() instead.
    if (!keep_frame) irisOut();
    quiesce();

    // Raise-to-wake: asked once per sleep, before the stage split below. The motion
    // sensor goes back on in its wake-on-motion mode (quiesce put it to sleep), and
    // stage 1 arms its INT1 beside PWR as a wakeup source - being picked up counts as
    // coming back, so the watch re-lights in the hand. It still sleeps harder (stage 2,
    // then off) exactly as without: deep sleep powers the sensor down whatever this
    // says, and the USB nap below is a cabled state where motion is meaningless.
    const bool raise_wake = raise_wake_ && raise_wake_();
    if (raise_wake) imu_wake_on_motion(true);

    // On USB power, nap rather than sleep. Light sleep does not hold with a cable in: the
    // chip comes straight back out (measured: "sleep", then "wake" 354 ms later), so the
    // screen of a watch left on its charger overnight never went dark - on an AMOLED, the
    // one place that matters. It would also drop the USB port under the manager app, and
    // there is no battery to save. So: the panel and the motion sensor go off, which is
    // everything the eye and the panel care about, and the loop below waits for PWR.
    // Pull the cable and it carries on into the real thing.
    wake_requested_ = false;
    bool napped = false;
    while (pmu_usb_power() && !wake_requested_ && !(buttons_read() & ::BTN_PWR)) {
        if (!napped) ESP_LOGI(TAG, "on USB power: screen off, everything else left running");
        napped = true;
        vTaskDelay(pdMS_TO_TICKS(50));
    }
    const bool woken_from_nap = napped && (wake_requested_ || (buttons_read() & ::BTN_PWR));
    wake_requested_ = false;

    bool suspended = false;
    if (!woken_from_nap) {
        if (before_sleep_) before_sleep_();
        suspended = true;
        // Stage 1: light sleep. RAM is kept, so a PWR press resumes instantly.
        gpio_wakeup_enable(PIN_KEY_PWR, GPIO_INTR_HIGH_LEVEL);
        if (raise_wake) gpio_wakeup_enable(PIN_IMU_INT1, GPIO_INTR_LOW_LEVEL);   // INT1 idles high
        esp_sleep_enable_gpio_wakeup();
        if (auto_off_s_ > 0) esp_sleep_enable_timer_wakeup(uint64_t(auto_off_s_) * 1000000ULL);
        const int64_t t0 = esp_timer_get_time();
        const esp_err_t slept = esp_light_sleep_start();
        const esp_sleep_wakeup_cause_t cause = esp_sleep_get_wakeup_cause();
        gpio_wakeup_disable(PIN_KEY_PWR);
        if (raise_wake) gpio_wakeup_disable(PIN_IMU_INT1);
        esp_sleep_disable_wakeup_source(ESP_SLEEP_WAKEUP_GPIO);
        esp_sleep_disable_wakeup_source(ESP_SLEEP_WAKEUP_TIMER);
        // Said every time, because "it woke up by itself" cannot be looked into afterwards
        // without knowing whether the chip refused to sleep or something woke it.
        ESP_LOGI(TAG, "light sleep: %s, woken by cause %d after %lld ms", esp_err_to_name(slept), int(cause),
                 (long long)((esp_timer_get_time() - t0) / 1000));

        if (cause == ESP_SLEEP_WAKEUP_TIMER) {
            // Stage 2: nobody came back, so on to deep sleep - after asking the console to
            // remember what was running, so the PWR press that follows can return to it.
            // powerOff() arms the sleep-off timer: if nobody comes back from deep sleep
            // either, a short wake shuts the power chip all the way off (see powerOff()).
            ESP_LOGI(TAG, "auto off after %d s asleep", auto_off_s_);
            if (hibernate_ && !hibernate_()) ESP_LOGW(TAG, "nothing snapshotted for wake");
            powerOff();
        }
    }
    ESP_LOGI(TAG, "wake");

    touch_sleep(false);
    if (raise_wake) imu_wake_on_motion(false);   // back to the run-time sensor configuration
    imu_sleep(false);
    // The framebuffer lives in PSRAM and kept its picture through the light sleep; the
    // panel's own memory is not assumed to. When the frame should come back, wake the
    // display and push the picture straight away - the app's first frame would be no
    // faster, and writing GRAM while the panel still sleeps would be lost.
    display_sleep(false);
    if (keep_frame) {
        gfx_.markAllDirty();
        presenter_.present(gfx_);
        presenter_.flush();
    }
    // The press that woke us shouldn't also act in the app.
    waitPwrReleased(2000);
    input_.pause(false);
    vTaskDelay(pdMS_TO_TICKS(20));
    input_.snapshot(input_state_);
    input_state_ = InputState{};
    if (suspended && after_wake_) after_wake_();

    if (!keep_frame) {
        gfx_.clear(colors::black);
        gfx_.markAllDirty();
    }
    // Sent to sleep from the power menu: wake into what it interrupted, not back into it.
    if (pending_) {
        Game *next = pending_;
        pending_ = nullptr;
        activate(*next);
    } else {
        game_->enter(*this);
    }
    dimmed_ = false;
    pwr_held_since_us_ = 0;
    last_frame_us_ = last_activity_us_ = esp_timer_get_time();
}

void Engine::injectTouch(int x0, int y0, int x1, int y1, int ms)
{
    inj_.x0 = x0, inj_.y0 = y0, inj_.x1 = x1, inj_.y1 = y1;
    inj_.touch_t0 = esp_timer_get_time();
    inj_.touch_t1 = inj_.touch_t0 + int64_t(std::max(ms, 40)) * 1000;
}

void Engine::injectButton(uint32_t mask, int ms)
{
    inj_.btn_mask = mask;
    inj_.btn_until = esp_timer_get_time() + int64_t(std::max(ms, 40)) * 1000;
}

// Long enough for a slow step of a test script - a full-screen screenshot over a weak
// link can take the better part of a minute - and short enough that a watch left with a
// frozen gravity heals itself long before anyone picks it up and wonders why tilt died.
static constexpr int64_t kInjectedTiltUs = 60 * 1000000LL;

// The battery, as the engine acts on it. Read every few seconds because nothing else
// polls it while a game runs; a drop is believed only when two reads in a row agree, so a
// sag under load shows as a warning a few seconds late rather than a cliff, while a rise
// (the cable going in, above all) counts at once. Nothing fires on external power.
void Engine::stepBattery(int64_t now)
{
    if (now - battery_t_us_ < kBatteryPollUs) return;
    battery_t_us_ = now;
    const int raw = pmu_battery_percent();
    if (pmu_charging() || pmu_usb_power() || raw < 0) {
        battery_pct_ = raw;
        battery_low_pending_ = -1;
        battery_fed_ = true;
        return;
    }
    battery_fed_ = false;
    if (raw >= battery_pct_ || raw == battery_low_pending_) {
        battery_pct_ = raw;
        battery_low_pending_ = -1;
    } else {
        battery_low_pending_ = raw;
    }
}

void Engine::injectTilt(float ax, float ay, float az)
{
    inj_.tilt_until = std::isnan(ax) ? 0 : esp_timer_get_time() + kInjectedTiltUs;
    inj_.ax = ax, inj_.ay = ay, inj_.az = az;
}

void Engine::applyInjected(int64_t now)
{
    InputState &in = input_state_;
    const bool touching = now < inj_.touch_t1;
    if (touching || inj_.touch_was) {
        const float t = std::min(1.0f, float(now - inj_.touch_t0) / float(std::max<int64_t>(1, inj_.touch_t1 - inj_.touch_t0)));
        in.touch.x = int(inj_.x0 + (inj_.x1 - inj_.x0) * t);
        in.touch.y = int(inj_.y0 + (inj_.y1 - inj_.y0) * t);
        in.touch.t_us = now;
        in.touch.pressed = touching && !inj_.touch_was;
        in.touch.released = !touching && inj_.touch_was;
        in.touch.down = touching;
        inj_.touch_was = touching;
    }
    const bool holding = now < inj_.btn_until;
    if (holding || inj_.btn_was) {
        if (holding) in.held |= inj_.btn_mask;
        if (holding && !inj_.btn_was) in.pressed |= inj_.btn_mask;
        if (!holding && inj_.btn_was) in.released |= inj_.btn_mask, in.clicked |= inj_.btn_mask;
        inj_.btn_was = holding;
    }
    if (now < inj_.tilt_until) {
        in.tilt.ax = inj_.ax, in.tilt.ay = inj_.ay, in.tilt.az = inj_.az;
    }
}

void Engine::switchPending()
{
    if (!pending_) return;
    Game *next = pending_;
    pending_ = nullptr;
    activate(*next);
    input_state_ = InputState{};   // don't leak this frame's taps into the new app
}

bool Engine::sawActivity() const
{
    const InputState &in = input_state_;
    if (in.pressed || in.released || in.held || in.touch.down || in.touch.released) return true;
    // Deliberate movement (turning the watch to steer) counts; resting in a hand doesn't.
    const Tilt &t = in.tilt;
    return t.gx * t.gx + t.gy * t.gy + t.gz * t.gz > 30.0f * 30.0f;
}

void Engine::loop()
{
    Game *first = game_;
    game_ = nullptr;
    activate(*first);
    last_frame_us_ = last_activity_us_ = esp_timer_get_time();
    int64_t fps_t0 = last_frame_us_;
    uint32_t fps_frames0 = presenter_.stats().frames;

    for (;;) {
        checkStackCanary();
        const int64_t t0 = esp_timer_get_time();
        float dt = float(t0 - last_frame_us_) / 1e6f;
        if (dt > 0.1f) dt = 0.1f;   // don't explode physics after a stall
        last_frame_us_ = t0;

        input_.snapshot(input_state_);
        applyInjected(t0);
        inputGated(input_state_, t0);

        // Auto off when nobody's using it: dim for the last 10 s, then power down.
        const bool busy = game_->keepAwake() || (keep_awake_ && keep_awake_());
        if (sawActivity() || busy) last_activity_us_ = t0;
        stepBattery(t0);
        setLowBattery(!battery_fed_ && battery_pct_ <= kBatteryLowPct);
        // At the floor the cell is about to go under the voltage the chip needs to write
        // a snapshot, let alone boot. Go into the clock vault - deep sleep that keeps the
        // time running and wakes on PWR or a cable - before the brownout does it.
        if (!battery_fed_ && battery_pct_ >= 0 && battery_pct_ <= kBatteryOffPct) {
            ESP_LOGW(TAG, "battery at %d%%, entering the clock vault", battery_pct_);
            enterClockVault();
        }
        if (auto_off_s_ > 0) {
            const int64_t idle = t0 - last_activity_us_;
            const bool warn = idle > int64_t(auto_off_s_ - 10) * 1000000;
            const bool dim = warn || low_battery_;
            if (dim != dimmed_) {
                display_dim(dim);
                dimmed_ = dim;
            }
            if (idle > int64_t(auto_off_s_) * 1000000) {
                // Sleep, not straight to deep sleep: the screen has just dimmed, so the
                // PWR press that follows should return to the very frame on it. doSleep()
                // goes on to the snapshot and deep sleep (and then the power chip) after
                // another auto-off with nobody back.
                ESP_LOGI(TAG, "auto off after %d s idle", auto_off_s_);
                idle_sleep_ = true;
                sleep_requested_ = true;
            }
        } else if (dimmed_ != low_battery_) {
            display_dim(low_battery_);
            dimmed_ = low_battery_;
        }
        // Rows the panel missed are back on it the next time the app draws them; ask.
        if (presenter_.lostFrame()) requestRedraw();

        // The console's between-frame logic: the power menu on a long hold of PWR, and
        // BOOT (the small key by the USB port) back to the home menu.
        stepPowerHold(t0);
        if ((input_state_.pressed & BTN_A) && home_ && game_ != home_) pending_ = home_;
        switchPending();

        if (redraw_req_) {
            redraw_req_ = false;
            game_->redraw();
        }
        enterUpdate(dt);
        game_->update(*this, dt);
        leaveUpdate();
        afterUpdate(t0);
        if (restart_requested_) {
            ESP_LOGI(TAG, "restart");
            quiesce();
            if (before_sleep_) before_sleep_();
            esp_restart();
        }
        if (shutdown_requested_) doShutDown();
        if (sleep_requested_) {
            sleep_requested_ = false;
            // Never drop the USB connection out from under a file copy.
            if (busy_ && busy_()) {
                ESP_LOGW(TAG, "sleep refused: a transfer is in progress");
                idle_sleep_ = false;
                // The idle timer still points at the old frame, so without this the next
                // frame asks to sleep again and the warning repeats every frame until
                // the transfer ends.
                last_activity_us_ = esp_timer_get_time();
            } else doSleep(idle_sleep_);
            idle_sleep_ = false;
            continue;
        }
        if (pending_) continue;   // app asked to switch; skip drawing a stale frame
        const int64_t t1 = esp_timer_get_time();
        game_->draw(*this, gfx_);
        // A game that streamed its frame owns the screen: what is dirty in the framebuffer
        // is stale there (the black clear of app entry), not the game's picture. So an
        // overlay over the stream is drawn after that is dropped, and its own marks - an
        // opaque box, since nothing of the game is beneath them in the framebuffer - go
        // out on top of the stream.
        const bool streamed = presenter_.streamedThisFrame();
        if (streamed) gfx_.clearDirty();
        drawOverlays(gfx_, dt);
        const int64_t t2 = esp_timer_get_time();
        presenter_.present(gfx_, streamed);
        const int64_t t3 = esp_timer_get_time();

        stats_.update_us = uint32_t(t1 - t0);
        stats_.draw_us = uint32_t(t2 - t1);
        stats_.frame_us = uint32_t(t3 - t0);
        frame_++;
        if (t3 - fps_t0 >= 500000) {
            // Frames that actually reached the panel, not loop iterations.
            const uint32_t shown = presenter_.stats().frames;
            stats_.fps = (shown - fps_frames0) * 1e6f / float(t3 - fps_t0);
            fps_frames0 = shown;
            fps_t0 = t3;
        }

        // Nothing changed on screen: sleep until just after the next vblank so
        // update() keeps a steady ~60 Hz cadence instead of spinning the core.
        if (presenter_.stats().last_bytes == 0) {
            const int64_t next = display_last_vsync_us() + 16667;
            const int64_t ms = (next - esp_timer_get_time()) / 1000;
            vTaskDelay(pdMS_TO_TICKS(ms > 0 && ms < 17 ? ms + 1 : 1));
        }
    }
}

}  // namespace wc
