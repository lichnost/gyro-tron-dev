// The Gyro-Tron emulator's core: a game, and the console's own code around it, built as
// one library for a PC.
//
// It is not a lookalike. The canvas, the font, the banners, the pause menu, the save store
// and the whole game API (components/tat_api/tat_host.cpp) are the firmware's sources,
// compiled unchanged. What is replaced is the hardware under them, and there is not much:
// the presenter that would stream pixels to the panel collects them into a picture here,
// the engine's input comes from whoever is driving this, sound is a line in the log, and
// NVS is a table written to a file. So what a game draws here is what it draws on a watch,
// to the pixel, and a game that misbehaves here misbehaves there.
//
// What this cannot tell you is how a game feels in the hand, how fast the real chip runs
// it, or anything about the loader - a game is linked in here, not loaded from a .tat.
//
// tools/emu/emu.py builds this and drives it; see tools/emu/README.md.
#include <algorithm>
#include <cmath>
#include <cstdarg>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>

#include "audio/audio.h"
#include "engine/autocal.h"
#include "engine/calib_fit.h"
#include "engine/engine.h"
#include "engine/gfx.h"
#include "engine/presenter.h"
#include "esp_heap_caps.h"
#include "esp_log.h"
#include "esp_random.h"
#include "esp_timer.h"
#include "loader/loader.h"
#include "nvs.h"
#include "tat/tat_api.h"
#include "tat/tat_host.h"

#ifdef _WIN32
#define EMU_API extern "C" __declspec(dllexport)
#else
#define EMU_API extern "C" __attribute__((visibility("default")))
#endif

// Built around a game - or, with EMU_SCREEN_*, around one of the console's own screens, which
// are not games and draw through the engine rather than the game API. A screen is compiled
// alongside only the console sources it stands on (emu.py's SCREEN_SOURCES), so each pulls
// in just its own headers. EMU_SCREEN_WEB is the whole console in one build - the boot
// animation, the launcher, Settings, the clock - and its apps, stand-ins and wiring live
// outside this file, reached through the hooks below (emu_web_begin, emu_home,
// emu_on_activate).
#if defined(EMU_SCREEN_BOOT) || defined(EMU_SCREEN_POWER) || defined(EMU_SCREEN_HOLD) || defined(EMU_SCREEN_HOME) || \
    defined(EMU_SCREEN_UPDATE) || defined(EMU_SCREEN_CAL) || defined(EMU_SCREEN_STORE) || defined(EMU_SCREEN_WEB)
#define EMU_SCREEN 1
#endif
#ifdef EMU_SCREEN_BOOT
#include "console/boot_anim.h"
#endif
#if defined(EMU_SCREEN_POWER) || defined(EMU_SCREEN_HOLD)
#include "console/power_menu.h"
#endif
#ifdef EMU_SCREEN_HOME
#include "console/icons.h"
#include "console/launcher.h"
#include "console/theme.h"
#include "console/ui.h"
#endif
#ifdef EMU_SCREEN_UPDATE
#include "console/update_app.h"
#else
#include "console/power_menu.h"   // games get the same hold-to-power-menu as on the watch
#endif
#ifdef EMU_SCREEN_CAL
#include "console/calibrate_app.h"
#include "console/console.h"
#endif
#ifdef EMU_SCREEN_STORE
#include "console/store_app.h"
#endif
#ifdef EMU_SCREEN_STORE
#include "console/store_app.h"
#endif
#ifndef EMU_SCREEN
extern "C" const tat_game_t tat_game;   // the game this library was built around
#endif
#ifdef EMU_SCREEN_WEB
// The console's first app - the boot animation, which goes on to the launcher - made by
// the build that owns the apps and their stand-ins, after it has made the launcher the
// engine's home. It is owned from here on, and deleted by emu_end like any game.
extern "C" wc::Game *emu_web_begin(wc::Engine &e);
#endif

// A game names its files through `tat_assets`, which on a watch the loader fills in from the
// package. Here it is filled in from the game's assets folder. The game sees it as const;
// it is defined in emu_assets.c, which does not, so that it can be written.
extern "C" void emu_set_asset(int slot, const char *name, const unsigned char *data, const unsigned char *end);

// ------------------------------------------------------------------ time, chance, the log

static int64_t s_now_us = 1000000;   // not zero: games seed things from it
static uint32_t s_rng = 0x2F6E2B1u;
static bool s_quiet = false;
static std::string s_log_pending;   // drained by the Python driver (emu_log_take / wait_log)

int64_t esp_timer_get_time(void) { return s_now_us; }

uint32_t esp_random(void)
{
    s_rng ^= s_rng << 13;
    s_rng ^= s_rng >> 17;
    s_rng ^= s_rng << 5;
    return s_rng;
}

void emu_log_line(char level, const char *tag, const char *fmt, ...)
{
    static bool s_tail_atexit = false;
    if (!s_tail_atexit) {
        s_tail_atexit = true;
        // The game calling exit() - or faulting out of it - ends the process without the
        // driver ever draining the pile, and that undrained tail is the crash's own
        // trail. Print it at exit even under --quiet, or a hard failure dies silent.
        std::atexit([] {
            if (!s_log_pending.empty()) {
                std::fwrite(s_log_pending.data(), 1, s_log_pending.size(), stdout);
                std::fflush(stdout);
                s_log_pending.clear();
            }
        });
    }
    char line[512];
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(line, sizeof(line), fmt, ap);
    va_end(ap);
    // The pending pile is kept even when quiet: --quiet silences the console, not the
    // data - a scripted run matching log lines (wait_log) must see them regardless.
    s_log_pending += level;
    s_log_pending += " (" + std::to_string(s_now_us / 1000) + ") " + tag + ": " + line + "\n";
    if (s_quiet) return;
    std::printf("%c (%lld) %s: %s\n", level, (long long)(s_now_us / 1000), tag, line);
    std::fflush(stdout);
}

// Hands over at most `cap` bytes of log the game produced since the last take and
// consumes them; returns how many. The same shape as emu_audio_take - the driver
// drains, the library never blocks.
EMU_API int emu_log_take(char *dst, int cap)
{
    const int n = std::min(cap, int(s_log_pending.size()));
    std::copy(s_log_pending.begin(), s_log_pending.begin() + n, dst);
    s_log_pending.erase(s_log_pending.begin(), s_log_pending.begin() + n);
    return n;
}

// ------------------------------------------------------------------ sound
//
// Tones are a line in the log and, rendered, samples in the same pile a PCM stream fills
// (emu_audio_take) - so a WAV and any --record film carry the tones too. The render is the
// watch mixer's own recipe: same waves, attack/decay envelope, f0->f1 sweep and master
// gain, at the mixer's rate, so what a recording sounds like is what the watch would.
// Nothing here drains in real time, so the emulator keeps every sample the game generated
// instead of mirroring the hardware ring's backpressure: a scripted run runs faster than
// the mixer would drain, and keeping only what fitted would leave a WAV holding the last
// tenth of a second.

namespace wc::audio {
// The level a module starts at: 2, what the console sets on a watch when nothing was
// saved - or EMU_VOLUME, where a build has no console to read the setting off (a game
// module of the browser demo is told the console's level).
static int s_volume = [] {
    const char *v = std::getenv("EMU_VOLUME");
    return v ? std::atoi(v) : 2;
}();
static int s_tones = 0;
static std::vector<int16_t> s_stream;
static int s_stream_rate = 0;
constexpr int kMixerRate = 22050;
constexpr float kLevelGain[LEVELS] = {0.0f, 0.25f, 0.55f, 1.0f};
float waveSample(Wave w, float phase, uint32_t &noise)
{
    switch (w) {
    case Wave::Square: return phase < 0.5f ? 1.0f : -1.0f;
    case Wave::Triangle: return 4.0f * std::fabs(phase - 0.5f) - 1.0f;
    case Wave::Noise:
    default:
        noise = noise * 1664525u + 1013904223u;
        return float(int32_t(noise >> 16) & 0xFFFF) / 32768.0f - 1.0f;
    }
}
// Sample n of the pile is game time n / kMixerRate: everything appended is first padded
// with silence up to the emulated clock, so a WAV - and the sound track of a --record
// film - lines up with the video's frames and the moments a script tapped. The video's
// frame 0 is also the clock's start (1 s), so the two timelines share an origin.
static void stream_pad_to_now()
{
    const int64_t want = s_now_us * kMixerRate / 1000000;
    if ((int64_t)s_stream.size() < want) s_stream.insert(s_stream.end(), size_t(want - s_stream.size()), 0);
}
bool init() { return true; }
void play(const Tone &t)
{
    s_tones++;
    if (s_volume == 0) return;
    static const char *const W[] = {"square", "triangle", "noise"};
    emu_log_line('I', "audio", "%s %.0f->%.0f Hz, %u ms, vol %.2f, after %u ms", W[int(t.wave) % 3], t.f0, t.f1, t.ms,
                 t.volume, t.delay_ms);
    // Deterministic noise seed: a scripted run must give the same WAV every time.
    static uint32_t noise = 0x12345678u;
    const float master = kLevelGain[s_volume] * 0.8f;
    const float f0 = t.f0, f1 = t.f1 > 0 ? t.f1 : t.f0;
    stream_pad_to_now();
    for (int i = 0, n = t.delay_ms * kMixerRate / 1000; i < n; i++) s_stream.push_back(0);
    float phase = 0;
    const int total = std::max(1, int(t.ms) * kMixerRate / 1000);
    for (int i = 0; i < total; i++) {
        const float t01 = float(i) / float(total);
        const float env = t01 < 0.02f ? t01 / 0.02f : (1.0f - t01) * (1.0f - t01);
        float s = waveSample(t.wave, phase, noise) * env * t.volume;
        phase += (f0 + (f1 - f0) * t01) / kMixerRate;
        if (phase >= 1.0f) phase -= 1.0f;
        s *= master;
        if (s > 1.0f) s = 1.0f;
        if (s < -1.0f) s = -1.0f;
        s_stream.push_back(int16_t(s * 26000));
    }
}
void play(const Tone *tones, int count)
{
    for (int i = 0; i < count; i++) play(tones[i]);
}
void stopAll() {}
int volume() { return s_volume; }
void setVolume(int level) { s_volume = level; }
int streamStart(int rate)
{
    s_stream_rate = rate > 0 ? rate : 22050;
    return 22050;
}
int streamWrite(const int16_t *samples, int count)
{
    if (s_stream_rate == 0 || count <= 0) return 0;
    stream_pad_to_now();   // the stream is placed where the game pushed it in game time
    s_stream.insert(s_stream.end(), samples, samples + count);
    return count;
}
int streamSpace() { return s_stream_rate == 0 ? 0 : 1 << 20; }   // a PC buffer is effectively unbounded
void streamStop() { s_stream_rate = 0; }
}  // namespace wc::audio

EMU_API int emu_audio_rate(void) { return 22050; }

// Hands over at most `max` samples and consumes them; returns how many.
EMU_API int emu_audio_take(int16_t *dst, int max)
{
    const int n = std::min(max, int(wc::audio::s_stream.size()));
    std::copy(wc::audio::s_stream.begin(), wc::audio::s_stream.begin() + n, dst);
    wc::audio::s_stream.erase(wc::audio::s_stream.begin(), wc::audio::s_stream.begin() + n);
    return n;
}

// ------------------------------------------------------------------ the home screen's footing

#if defined(EMU_SCREEN_HOME) && !defined(EMU_SCREEN_WEB)
// The launcher stands on theme.cpp, console.cpp and the board's PMU, none of which belong
// in an emulator build: the theme is files on the watch's drive (and pulls in cJSON and
// dirent), and the PMU is a chip. What the launcher needs of them is small, and stands in
// here: no theme means the built-in look, no app is hidden, the drive never changes, and the
// battery is told through the environment - EMU_BATTERY, EMU_CHARGING, EMU_USB - so a
// scripted run can show the home screen in any state of charge. (The console build compiles
// the real theme and console, so none of this is in its link.)

// A few apps to hang the carousel on: the firmware's own code-drawn icons, no games behind
// them. The home screen is what's under test, not anything it launches.
static console::App k_apps[] = {
    {"breakout", "BREAKOUT", wc::colors::yellow, console::icons::breakout, nullptr},
    {"maze", "MARBLE MAZE", wc::colors::cyan, console::icons::maze, nullptr},
    {"clock", "CLOCK", wc::colors::white, console::icons::clock, nullptr},
    {"settings", "SETTINGS", wc::colors::gray, console::icons::settings, nullptr},
};

namespace console {

void Image::release()
{
    heap_caps_free(px);
    heap_caps_free(alpha);
    px = nullptr;
    alpha = nullptr;
    w = h = 0;
}

void drawImage(wc::Gfx &g, const Image &img, int x, int y)
{
    if (!img.valid()) return;
    if (img.alpha) g.blitAlpha(img.px, img.alpha, img.w, img.h, x, y);
    else g.blit(img.px, img.w, img.h, x, y);
}

static Theme s_theme;
Theme &Theme::get() { return s_theme; }
void Theme::reloadWithProgress(wc::Engine &) {}
const Image *Theme::icon(const std::string &, const std::string &) const { return nullptr; }
bool Theme::builtinIcon(const std::string &, Image &) { return false; }
bool Theme::iconFromPng(const uint8_t *, size_t, const char *, Image &) { return false; }
bool appHidden(const char *) { return false; }

}  // namespace console

namespace console::ui {
void clearScreen(wc::Gfx &g, int, int) { g.clear(BG); }
void restoreBg(wc::Gfx &g, int x, int y, int w, int h, int, int) { g.fillRect(x, y, w, h, BG); }
}  // namespace console::ui

extern "C" {
uint32_t storage_generation(void) { return 0; }

// The launcher's UPDATE hint asks whether the site is offering something. EMU_OTA turns
// it on the same way it drives the update screen.
bool ota_pull_pending(char *version, size_t len)
{
    const char *mode = std::getenv("EMU_OTA");
    const bool on = mode && mode[0] && std::strcmp(mode, "uptodate") != 0 && std::strcmp(mode, "failed") != 0;
    if (on && version) snprintf(version, len, "0.9.10");
    return on;
}
}
#endif  // EMU_SCREEN_HOME && !EMU_SCREEN_WEB

// EMU_PSRAM_MB: a plain byte budget under heap_caps_*, off by default. No fragmentation
// model - a budget is enough to reach the paths that only run when an alloc is refused.
// Block sizes come from the C runtime, so a pointer needs no header of ours.
#ifdef _WIN32
#include <malloc.h>
#define EMU_BLOCK_SIZE(p) _msize(p)
#elif defined(__APPLE__)
#include <malloc/malloc.h>
#define EMU_BLOCK_SIZE(p) malloc_size(p)
#else
#include <malloc.h>
#define EMU_BLOCK_SIZE(p) malloc_usable_size(p)
#endif
static size_t s_psram_budget, s_psram_used, s_psram_peak, s_psram_refused;

static size_t psram_budget()
{
    static const bool once = [] {
        const char *v = std::getenv("EMU_PSRAM_MB");
        s_psram_budget = v ? size_t(std::atof(v) * 1024 * 1024) : 0;
        if (s_psram_budget) {
            std::atexit([] {
                std::printf("psram: budget %zu used %zu peak %zu refused %zu\n", s_psram_budget, s_psram_used,
                            s_psram_peak, s_psram_refused);
                std::fflush(stdout);
            });
        }
        return true;
    }();
    (void)once;
    return s_psram_budget;
}

static void *psram_account(void *p)
{
    if (p) {
        s_psram_used += EMU_BLOCK_SIZE(p);
        if (s_psram_used > s_psram_peak) s_psram_peak = s_psram_used;
    }
    return p;
}

extern "C" {
void *heap_caps_malloc(size_t n, int)
{
    if (psram_budget() && s_psram_used + n > s_psram_budget) {
        s_psram_refused++;
        return nullptr;
    }
    return psram_account(std::malloc(n));
}
void *heap_caps_calloc(size_t n, size_t s, int)
{
    if (psram_budget() && s_psram_used + n * s > s_psram_budget) {
        s_psram_refused++;
        return nullptr;
    }
    return psram_account(std::calloc(n, s));
}
void heap_caps_free(void *p)
{
    if (!p) return;
    const size_t n = EMU_BLOCK_SIZE(p);
    s_psram_used -= n < s_psram_used ? n : s_psram_used;
    std::free(p);
}
size_t heap_caps_get_free_size(int)
{
    return psram_budget() ? s_psram_budget - s_psram_used : 8u << 20;
}
size_t heap_caps_get_largest_free_block(int)
{
    return psram_budget() ? s_psram_budget - s_psram_used : 4u << 20;
}
}

// The emulator links a game straight in, so no package is ever resident: api_asset takes
// its descriptor-table path and these are never reached past loader_resident().
extern "C" {
loader_game_t *loader_resident(void) { return nullptr; }
int loader_asset_count(loader_game_t *) { return 0; }
const char *loader_asset_name(loader_game_t *, int) { return nullptr; }
size_t loader_asset_size(loader_game_t *, int) { return 0; }
int loader_asset_read(loader_game_t *, int, size_t, void *, size_t) { return -1; }
const void *loader_asset_data(loader_game_t *, int, size_t *) { return nullptr; }
}

// The PMU is a chip. The screens that show the battery or ask whether the cable is in
// are told about it through the environment - EMU_BATTERY, EMU_CHARGING, EMU_USB - so a
// scripted run can show any state of charge or of plug.
#if defined(EMU_SCREEN_HOME) || defined(EMU_SCREEN_UPDATE) || defined(EMU_SCREEN_STORE) || defined(EMU_SCREEN_WEB)
extern "C" {
static bool emu_env_flag(const char *name)
{
    const char *v = std::getenv(name);
    return v != nullptr && std::atoi(v) != 0;
}

int pmu_battery_percent(void)
{
    static const int pct = [] {
        const char *v = std::getenv("EMU_BATTERY");
        return v ? std::atoi(v) : 62;
    }();
    return pct;
}
bool pmu_charging(void)
{
    static const bool on = emu_env_flag("EMU_CHARGING");
    return on;
}
bool pmu_usb_power(void)
{
    static const bool on = emu_env_flag("EMU_USB");
    return on;
}
}
#endif

#ifdef EMU_SCREEN_WEB
// The console build links console.cpp, which owns tiltSensGain() (the SENSITIVITY setting).
#else
// tat_host hands games api->tilt_sensitivity() from the console's SENSITIVITY setting,
// which lives in console.cpp - not compiled here. EMU_TILT_SENS stands in for it, so a
// scripted run can exercise a game's response at any level (default: the real X1).
namespace console {
float tiltSensGain()
{
    static const float gain = [] {
        const char *v = std::getenv("EMU_TILT_SENS");
        return v && std::atof(v) > 0.0f ? float(std::atof(v)) : 1.0f;
    }();
    return gain;
}
}  // namespace console
#endif

// ------------------------------------------------------------------ the update screen

#ifdef EMU_SCREEN_UPDATE
// The update screen stands on the net component, which is a radio, an OTA flash writer
// and a TLS stack, none of which belong in an emulator. What it needs of them is small,
// and stands in here: the watch is always on Wi-Fi, and the pull client is a little
// state machine driven by EMU_OTA - unset or "uptodate": the site has nothing new;
// "available": it offers 0.9.10 (and the download can be started, running 4 s to done);
// "ready": a download is already waiting to install; "failed": the check fails.
// EMU_USB, through the PMU above, says whether the cable is in - which is what the
// install gate looks at.
namespace console {
bool safeMode() { return false; }
const char *firmwareVersion() { return "0.9.9"; }
}  // namespace console

extern "C" {

void esp_restart(void) { emu_log_line('W', "emu", "esp_restart called - the emulator carries on"); }

net_state_t net_state(void) { return NET_CONNECTED; }
bool net_saved_ssid(char *out, size_t len) { snprintf(out, len, "EMU-NET"); return true; }
const char *net_ip(void) { return "192.168.1.42"; }
const char *net_device_key(void) { return "0123456789abcdef"; }
esp_err_t ota_server_start(void) { return ESP_OK; }
void ota_get_status(ota_status_t *out) { out->state = OTA_IDLE; }
bool net_join_saved(uint32_t) { return true; }
// The Wi-Fi setup can be walked through from here: the scan shows two networks, and
// joining the second one always fails on the password, so the keyboard, its preview
// and the "couldn't join" screen can be scripted.
bool net_join(const char *ssid, const char *, uint32_t) { return strcmp(ssid, "NEIGHBOUR") != 0; }
net_join_fail_t net_join_failed_how(void) { return NET_JOIN_WRONG_PASSWORD; }
bool net_save_network(const char *ssid, const char *)
{
    emu_log_line('I', "net", "EMU: '%s' saved without joining it", ssid);
    return true;
}
bool store_fetch_active(void) { return false; }
bool net_transfer_active(void) { return false; }
int net_scan(net_ap_t *out, int max)
{
    if (max > 0) { snprintf(out[0].ssid, sizeof(out[0].ssid), "EMU-NET"); out[0].rssi = -40; out[0].secure = true; }
    if (max > 1) { snprintf(out[1].ssid, sizeof(out[1].ssid), "NEIGHBOUR"); out[1].rssi = -65; out[1].secure = true; }
    return max > 1 ? 2 : 1;
}
bool net_enabled(void) { return true; }
void net_set_enabled(bool) {}

static ota_pull_status_t s_pull;
static int64_t s_pull_state_us;
static char s_pull_mode[16];

static void pull_state(ota_pull_state_t st)
{
    s_pull.state = st;
    s_pull_state_us = esp_timer_get_time();
    if (st == OTA_PULL_DOWNLOADING) {
        s_pull.received = 0;
        s_pull.total = s_pull.manifest.size;
    }
}

static void pull_manifest(ota_manifest_t *m)
{
    memset(m, 0, sizeof(*m));
    snprintf(m->version, sizeof(m->version), "0.9.10");
    snprintf(m->build, sizeof(m->build), "fedcba9876543210");
    memset(m->sha256, 'a', 64);
    m->sha256[64] = 0;
    snprintf(m->url, sizeof(m->url), "http://127.0.0.1:8080/firmware/gyrotron.bin");
    snprintf(m->changelog, sizeof(m->changelog), "Demo update for the emulator.");
    m->size = 1310720;   // 1.25 MB, so the ring has something to crawl around
}

void ota_pull_init(void)
{
    const char *mode = std::getenv("EMU_OTA");
    snprintf(s_pull_mode, sizeof(s_pull_mode), "%s", mode ? mode : "");
    if (std::strcmp(s_pull_mode, "ready") == 0) {
        pull_manifest(&s_pull.manifest);
        pull_state(OTA_PULL_READY);
    }
}

void ota_pull_on_ip(void) {}
void ota_pull_on_time(void) {}

bool ota_pull_pending(char *version, size_t len)
{
    const bool on = s_pull.state == OTA_PULL_AVAILABLE || s_pull.state == OTA_PULL_DOWNLOADING ||
                    s_pull.state == OTA_PULL_READY;
    if (on && version) snprintf(version, len, "%s", s_pull.manifest.version);
    return on;
}

bool ota_pull_active(void)
{
    return s_pull.state == OTA_PULL_CHECKING || s_pull.state == OTA_PULL_DOWNLOADING ||
           s_pull.state == OTA_PULL_APPLYING;
}

void ota_pull_get_status(ota_pull_status_t *out)
{
    const int64_t held_us = 800000;   // how long "..." lasts, so the state is seeable
    if (s_pull.state == OTA_PULL_CHECKING && esp_timer_get_time() - s_pull_state_us > held_us) {
        if (std::strcmp(s_pull_mode, "failed") == 0) {
            snprintf(s_pull.error, sizeof(s_pull.error), "no manifest on the site (404)");
            pull_state(OTA_PULL_FAILED);
        } else if (s_pull_mode[0] == 0 || std::strcmp(s_pull_mode, "uptodate") == 0) {
            pull_state(OTA_PULL_UPTODATE);
        } else {
            pull_manifest(&s_pull.manifest);
            pull_state(OTA_PULL_AVAILABLE);
        }
    }
    if (s_pull.state == OTA_PULL_DOWNLOADING) {
        const int64_t dt = esp_timer_get_time() - s_pull_state_us;
        s_pull.received = (uint32_t)((uint64_t)s_pull.total * dt / 4000000);
        if (s_pull.received > s_pull.total) s_pull.received = s_pull.total;
        if (dt >= 4000000) pull_state(OTA_PULL_READY);
    }
    *out = s_pull;
}

bool ota_pull_start_check(void)
{
    if (ota_pull_active()) return false;
    s_pull.error[0] = 0;
    pull_state(OTA_PULL_CHECKING);
    return true;
}

bool ota_pull_start_download(void)
{
    if (ota_pull_active() || s_pull.state != OTA_PULL_AVAILABLE) return false;
    s_pull.error[0] = 0;
    pull_state(OTA_PULL_DOWNLOADING);
    return true;
}

void ota_pull_cancel(void)
{
    if (s_pull.state == OTA_PULL_DOWNLOADING) {
        snprintf(s_pull.error, sizeof(s_pull.error), "cancelled");
        pull_state(OTA_PULL_AVAILABLE);
    }
}

bool ota_power_ok(void) { return pmu_usb_power() || pmu_charging(); }

esp_err_t ota_pull_apply(void)
{
    if (s_pull.state != OTA_PULL_READY || !ota_power_ok()) return ESP_ERR_INVALID_STATE;
    pull_state(OTA_PULL_APPLYING);
    emu_log_line('I', "ota", "EMU: boot slot switched; a real watch restarts here");
    return ESP_OK;
}

}  // extern "C"
#endif  // EMU_SCREEN_UPDATE

// ------------------------------------------------------------------ the store screen

#ifdef EMU_SCREEN_STORE
// The store stands on the net component's catalog fetcher and on the loader/storage
// pair, none of which belong in an emulator. The fakes: the watch is always on Wi-Fi,
// and the catalog fetcher is a small state machine driven by EMU_STORE - a local copy
// of the catalog deploy tree (the index at games/index-watch.json, the packages at the
// catalog-relative urls the index names). An index fetch reads the file in after a
// short delay (so the FETCHING screen is seeable); a package "download" copies it
// into Games/ over about a second, progress on the ring. Installs are remembered for
// the session, so a scripted run can walk list -> detail -> install -> INSTALLED.
#include <cctype>

extern "C" {

net_state_t net_state(void) { return NET_CONNECTED; }
bool net_saved_ssid(char *out, size_t len) { snprintf(out, len, "EMU-NET"); return true; }
const char *net_ip(void) { return "192.168.1.42"; }
bool net_join_saved(uint32_t) { return true; }
bool net_join(const char *, const char *, uint32_t) { return true; }
// wifi_setup.cpp's radio-busy gate and its failed-join path reach these from the
// store screen too (a scan there refuses while a download runs).
net_join_fail_t net_join_failed_how(void) { return NET_JOIN_WRONG_PASSWORD; }
bool net_save_network(const char *ssid, const char *)
{
    emu_log_line('I', "net", "EMU: '%s' saved without joining it", ssid);
    return true;
}
bool net_transfer_active(void) { return false; }
bool ota_pull_active(void) { return false; }
int net_scan(net_ap_t *out, int max)
{
    // Two networks, so the setup screen has something to show if a script opens it.
    if (max > 0) { snprintf(out[0].ssid, sizeof(out[0].ssid), "EMU-NET"); out[0].rssi = -40; out[0].secure = true; }
    if (max > 1) { snprintf(out[1].ssid, sizeof(out[1].ssid), "NEIGHBOUR"); out[1].rssi = -65; out[1].secure = true; }
    return max > 1 ? 2 : 1;
}
bool net_enabled(void) { return true; }
void net_set_enabled(bool) {}
void storage_changed(void) {}

bool storage_free_bytes(uint32_t *total, uint32_t *free_bytes)
{
    *total = 16u * 1024 * 1024;
    *free_bytes = 8u * 1024 * 1024;
    return true;
}

static char s_store_dir[256];
static const char *store_dir()
{
    const char *v = std::getenv("EMU_STORE");
    if (!v || !v[0]) v = ".";
    snprintf(s_store_dir, sizeof(s_store_dir), "%s", v);
    return s_store_dir;
}

// ---------------- the fake catalog fetcher

static store_status_t s_index_st, s_pkg_st;
static char *s_body = nullptr;   // holds the last fetched index until the next fetch
static int64_t s_started_us;
static char s_pkg_from[512], s_pkg_to[160];
static uint32_t s_pkg_len;

bool store_index_fetch(void)
{
    if (s_index_st.state == STORE_FETCHING) return false;
    free(s_body);
    s_body = nullptr;
    // The same relative layout the real host serves at its root: the index at
    // games/index-watch.json, packages at the catalog-relative urls the index names.
    FILE *f = fopen((std::string(store_dir()) + "/games/index-watch.json").c_str(), "rb");
    if (!f) {
        snprintf(s_index_st.error, sizeof(s_index_st.error), "no catalog on the site (404)");
        s_index_st.state = STORE_FAILED;
        return true;
    }
    fseek(f, 0, SEEK_END);
    const long len = ftell(f);
    fseek(f, 0, SEEK_SET);
    s_body = static_cast<char *>(malloc(len + 1));
    const size_t got = s_body ? fread(s_body, 1, len, f) : 0;
    fclose(f);
    if (!s_body || got != (size_t)len) {
        free(s_body);
        s_body = nullptr;
        snprintf(s_index_st.error, sizeof(s_index_st.error), "empty reply from the site");
        s_index_st.state = STORE_FAILED;
        return true;
    }
    s_body[len] = 0;
    s_index_st.state = STORE_FETCHING;
    s_index_st.error[0] = 0;
    s_started_us = esp_timer_get_time();
    return true;
}

const char *store_index_body(void) { return s_body; }

static void poll_index()
{
    if (s_index_st.state != STORE_FETCHING) return;
    if (esp_timer_get_time() - s_started_us < 600000) return;   // seeable, then done
    s_index_st.state = STORE_OK;
    s_index_st.received = s_index_st.total = (uint32_t)strlen(s_body);
    // The real fetcher logs the same two lines (game_store.c); scripted runs wait on them.
    emu_log_line('I', "store", "index fetched (%u bytes)", s_index_st.total);
}

void store_index_status(store_status_t *out)
{
    poll_index();
    *out = s_index_st;
}

bool store_package_fetch(const char *url, const char *dest_path, const char *sha256_hex, uint32_t size)
{
    (void)sha256_hex;
    if (s_pkg_st.state == STORE_FETCHING) return false;
    snprintf(s_pkg_from, sizeof(s_pkg_from), "%s/%s", store_dir(), url);
    snprintf(s_pkg_to, sizeof(s_pkg_to), "%s.part", dest_path);
    FILE *f = fopen(s_pkg_from, "rb");
    if (!f) {
        snprintf(s_pkg_st.error, sizeof(s_pkg_st.error), "the package is not on the site (404)");
        s_pkg_st.state = STORE_FAILED;
        return true;
    }
    fseek(f, 0, SEEK_END);
    s_pkg_len = (uint32_t)ftell(f);
    fclose(f);
    (void)size;
    s_pkg_st.state = STORE_FETCHING;
    s_pkg_st.error[0] = 0;
    s_pkg_st.total = s_pkg_len;
    s_pkg_st.received = 0;
    s_started_us = esp_timer_get_time();
    return true;
}

void store_package_status(store_status_t *out)
{
    if (s_pkg_st.state == STORE_FETCHING) {
        const int64_t dt = esp_timer_get_time() - s_started_us;
        s_pkg_st.received = (uint32_t)((uint64_t)s_pkg_len * dt / 1500000);
        if (s_pkg_st.received >= s_pkg_len) {
            // "Finished": copy the bytes into Games/, then the rename the loader sees.
            FILE *in = fopen(s_pkg_from, "rb");
            FILE *dst = fopen(s_pkg_to, "wb");
            if (in && dst) {
                char buf[4096];
                size_t n;
                while ((n = fread(buf, 1, sizeof(buf), in)) > 0) fwrite(buf, 1, n, dst);
            }
            if (in) fclose(in);
            if (dst) fclose(dst);
            char final_path[160];
            snprintf(final_path, sizeof(final_path), "%s", s_pkg_to);
            final_path[strlen(final_path) - 5] = 0;   // drop ".part"
            remove(final_path);
            rename(s_pkg_to, final_path);
            s_pkg_st.received = s_pkg_len;
            s_pkg_st.state = STORE_OK;
            emu_log_line('I', "store", "%s installed (%u KB)", final_path, s_pkg_len / 1024);
        }
    }
    *out = s_pkg_st;
}

void store_fetch_cancel(void)
{
    if (s_pkg_st.state == STORE_FETCHING) {
        snprintf(s_pkg_st.error, sizeof(s_pkg_st.error), "cancelled");
        s_pkg_st.state = STORE_FAILED;
    }
    if (s_index_st.state == STORE_FETCHING) s_index_st.state = STORE_FAILED;
}

bool store_fetch_active(void) { return s_index_st.state == STORE_FETCHING || s_pkg_st.state == STORE_FETCHING; }

// ---------------- a stand-in for the loader's games-folder view

// The store's view of what is installed: the packages the fake store has put in
// Games/ this session (the fake fetcher writes real files there), so a scripted run
// sees INSTALLED after an install. MSVC has no dirent, so no directory scan - the
// list grows from the fetcher's own record.
static loader_entry_t s_installed[LOADER_MAX_GAMES];
static int s_installed_n;

static void add_installed(const char *id)
{
    if (s_installed_n >= LOADER_MAX_GAMES) return;
    for (int i = 0; i < s_installed_n; i++)
        if (strcmp(s_installed[i].id, id) == 0) return;
    loader_entry_t &e = s_installed[s_installed_n];
    memset(&e, 0, sizeof(e));
    snprintf(e.path, sizeof(e.path), "Games/%s.tat", id);
    snprintf(e.id, sizeof(e.id), "%s", id);   // the real loader reports the package's own id, lowercase
    snprintf(e.name, sizeof(e.name), "%s", id);
    for (char *c = e.name; *c; c++) *c = (char)toupper((unsigned char)*c);
    e.version = 1;
    e.api_major = TAT_API_MAJOR;
    e.api_minor = TAT_API_MINOR;
    e.size = s_pkg_len;
    s_installed_n++;
}

int loader_scan(loader_entry_t *out, int max)
{
    if (s_pkg_st.state == STORE_OK) {
        const char *base = strrchr(s_pkg_to, '/');
        base = base ? base + 1 : s_pkg_to;
        const char *dot = strstr(base, ".tat.part");   // strrchr would find ".part"'s dot first
        if (dot) add_installed(std::string(base, dot - base).c_str());
        s_pkg_st.state = STORE_OK;   // stay; add_installed only acts on a fresh install's path
    }
    const int n = std::min(s_installed_n, max);
    for (int i = 0; i < n; i++) out[i] = s_installed[i];
    return n;
}

const char *loader_games_dir(void) { return "Games"; }

}  // extern "C"
#endif  // EMU_SCREEN_STORE

// ------------------------------------------------------------------ NVS, in a file

struct NvsEntry {
    std::string ns, key;
    int kind;   // 0 i32, 1 u8, 2 u16, 3 blob, 4 str
    int32_t value;
    std::vector<unsigned char> blob;   // a blob's bytes, or a string's without its terminator
};
static std::vector<NvsEntry> s_nvs;
static std::vector<std::string> s_open;   // handle - 1 indexes the namespace it was opened on
static std::string s_nvs_path;

static NvsEntry *nvs_find(nvs_handle_t h, const char *key)
{
    if (h == 0 || h > s_open.size()) return nullptr;
    for (auto &e : s_nvs)
        if (e.ns == s_open[h - 1] && e.key == key) return &e;
    return nullptr;
}

static void nvs_write_file()
{
    if (s_nvs_path.empty()) return;
    FILE *f = std::fopen(s_nvs_path.c_str(), "w");
    if (!f) return;
    for (const auto &e : s_nvs) {
        if (e.kind == 3 || e.kind == 4) {
            std::fprintf(f, "%s %s %s", e.ns.c_str(), e.key.c_str(), e.kind == 3 ? "blob" : "str");
            for (unsigned char b : e.blob) std::fprintf(f, " %02x", b);
            std::fprintf(f, "\n");
        } else {
            std::fprintf(f, "%s %s %s %d\n", e.ns.c_str(), e.key.c_str(), e.kind == 0 ? "i32" : e.kind == 1 ? "u8" : "u16",
                         (int)e.value);
        }
    }
    std::fclose(f);
}

static void nvs_read_file()
{
    s_nvs.clear();
    FILE *f = s_nvs_path.empty() ? nullptr : std::fopen(s_nvs_path.c_str(), "r");
    if (!f) return;
    char line[4096];
    while (std::fgets(line, sizeof(line), f)) {
        char ns[64], key[64], kind[16];
        int used = 0;
        if (std::sscanf(line, "%63s %63s %15s%n", ns, key, kind, &used) != 3) continue;
        NvsEntry e{ns, key, 0, 0, {}};
        if (!std::strcmp(kind, "blob") || !std::strcmp(kind, "str")) {
            e.kind = std::strcmp(kind, "blob") ? 4 : 3;
            const char *p = line + used;
            unsigned b;
            int n;
            while (std::sscanf(p, " %2x%n", &b, &n) == 1) {
                e.blob.push_back((unsigned char)b);
                p += n;
            }
        } else {
            e.kind = !std::strcmp(kind, "u8") ? 1 : !std::strcmp(kind, "u16") ? 2 : 0;
            e.value = std::atoi(line + used);
        }
        s_nvs.push_back(e);
    }
    std::fclose(f);
}

esp_err_t nvs_open(const char *ns, nvs_open_mode_t, nvs_handle_t *out)
{
    s_open.push_back(ns ? ns : "");
    *out = (nvs_handle_t)s_open.size();
    return ESP_OK;
}
void nvs_close(nvs_handle_t) {}
esp_err_t nvs_commit(nvs_handle_t)
{
    nvs_write_file();
    return ESP_OK;
}
esp_err_t nvs_erase_key(nvs_handle_t h, const char *key)
{
    for (size_t i = 0; i < s_nvs.size(); i++)
        if (h && h <= s_open.size() && s_nvs[i].ns == s_open[h - 1] && s_nvs[i].key == key) {
            s_nvs.erase(s_nvs.begin() + (long)i);
            return ESP_OK;
        }
    return ESP_ERR_NVS_NOT_FOUND;
}
static esp_err_t nvs_get(nvs_handle_t h, const char *key, int kind, int32_t *v)
{
    NvsEntry *e = nvs_find(h, key);
    if (!e) return ESP_ERR_NVS_NOT_FOUND;
    if (e->kind != kind) return ESP_ERR_NVS_TYPE_MISMATCH;
    *v = e->value;
    return ESP_OK;
}
esp_err_t nvs_get_i32(nvs_handle_t h, const char *key, int32_t *v) { return nvs_get(h, key, 0, v); }
esp_err_t nvs_get_u8(nvs_handle_t h, const char *key, uint8_t *v)
{
    int32_t x;
    const esp_err_t r = nvs_get(h, key, 1, &x);
    if (r == ESP_OK) *v = (uint8_t)x;
    return r;
}
esp_err_t nvs_get_u16(nvs_handle_t h, const char *key, uint16_t *v)
{
    int32_t x;
    const esp_err_t r = nvs_get(h, key, 2, &x);
    if (r == ESP_OK) *v = (uint16_t)x;
    return r;
}
esp_err_t nvs_set_i32(nvs_handle_t h, const char *key, int32_t v)
{
    NvsEntry *e = nvs_find(h, key);
    if (e && e->kind != 0) return ESP_ERR_NVS_TYPE_MISMATCH;   // the real one refuses a change of width
    if (!e) {
        if (h == 0 || h > s_open.size()) return ESP_FAIL;
        s_nvs.push_back({s_open[h - 1], key, 0, v, {}});
    } else {
        e->value = v;
    }
    return ESP_OK;
}
esp_err_t nvs_set_u8(nvs_handle_t h, const char *key, uint8_t v)
{
    NvsEntry *e = nvs_find(h, key);
    if (e && e->kind != 1) return ESP_ERR_NVS_TYPE_MISMATCH;
    if (!e) {
        if (h == 0 || h > s_open.size()) return ESP_FAIL;
        s_nvs.push_back({s_open[h - 1], key, 1, v, {}});
    } else {
        e->value = v;
    }
    return ESP_OK;
}
esp_err_t nvs_get_blob(nvs_handle_t h, const char *key, void *out, size_t *len)
{
    NvsEntry *e = nvs_find(h, key);
    // The real NVS's own code for a missing key, not the generic ESP_ERR_NOT_FOUND this
    // used to return: tiltcal_store tells "never calibrated" from "unreadable" apart by
    // it, and a stub that answers with different codes than the part it stands in for
    // sends the diagnostic down the wrong branch.
    if (!e || e->kind != 3) return ESP_ERR_NVS_NOT_FOUND;
    if (out) {
        if (*len < e->blob.size()) return ESP_FAIL;
        std::memcpy(out, e->blob.data(), e->blob.size());
    }
    *len = e->blob.size();
    return ESP_OK;
}
esp_err_t nvs_set_blob(nvs_handle_t h, const char *key, const void *data, size_t len)
{
    NvsEntry *e = nvs_find(h, key);
    if (!e) {
        if (h == 0 || h > s_open.size()) return ESP_FAIL;
        s_nvs.push_back({s_open[h - 1], key, 3, 0, {}});
        e = &s_nvs.back();
    }
    e->kind = 3;
    e->blob.assign((const unsigned char *)data, (const unsigned char *)data + len);
    return ESP_OK;
}
// A string is kept as its bytes; the console saves its theme and its time zone this way.
esp_err_t nvs_set_str(nvs_handle_t h, const char *key, const char *value)
{
    if (!value) return ESP_FAIL;
    NvsEntry *e = nvs_find(h, key);
    if (e && e->kind != 4) return ESP_ERR_NVS_TYPE_MISMATCH;
    if (!e) {
        if (h == 0 || h > s_open.size()) return ESP_FAIL;
        s_nvs.push_back({s_open[h - 1], key, 4, 0, {}});
        e = &s_nvs.back();
    }
    e->kind = 4;
    e->blob.assign(value, value + std::strlen(value));
    return ESP_OK;
}
// With no buffer, *len takes the room the string needs, terminator included. With one, the
// string is copied whole or not at all: a short buffer is refused and told what it needed.
esp_err_t nvs_get_str(nvs_handle_t h, const char *key, char *out, size_t *len)
{
    NvsEntry *e = nvs_find(h, key);
    if (!e || e->kind != 4) return ESP_ERR_NVS_NOT_FOUND;
    if (!len) return ESP_FAIL;
    const size_t need = e->blob.size() + 1;
    if (!out) {
        *len = need;
        return ESP_OK;
    }
    if (*len < need) {
        *len = need;
        return ESP_ERR_NVS_INVALID_LENGTH;
    }
    std::memcpy(out, e->blob.data(), e->blob.size());
    out[e->blob.size()] = 0;
    *len = e->blob.size();
    return ESP_OK;
}

// ------------------------------------------------------------------ the panel

// What would have gone down the wire. A canvas game streams its picture in bands, just as
// it does to the real panel; a menu draws into the framebuffer and that is copied instead.
static wc::Color s_frame[wc::Gfx::W * wc::Gfx::H];
static wc::Engine s_engine;
#ifdef EMU_SCREEN
static wc::Game *s_game;
#else
static tat::HostedGame *s_game;
#endif

namespace wc {

// The one door into the engine that engine.h leaves open for this.
// Set by the frame step: an overlay (or the low-battery line) was drawn over the app this frame.
static bool s_overlays_shown;
// Home is a real app of this build (the console's launcher) rather than the marker the
// front end reads as "go home"; and the hook that takes the launch of an app another module
// runs. Both are the console build's to set (emu_home(), emu_on_activate()).
static bool s_home_is_app = false;
static bool (*s_activate_hook)(Game &) = nullptr;

struct EngineEmulator {
    static InputState &input(Engine &e) { return e.input_state_; }
    static void snapshot_input(Engine &e, InputState &out) { e.input_.snapshot(out); }
    static bool wants_home(Engine &e) { return e.pending_ != nullptr; }
    static bool input_gated(Engine &e, InputState &in, int64_t now) { return e.inputGated(in, now); }
    static void set_home(Engine &e, Game &home)
    {
        e.home_ = &home;
        e.pending_ = nullptr;
    }
    // The watch's engine knows the running app through activate(); the emulator drives
    // its games directly, and the hold logic reads the app for its hold time - so game_
    // has to show it anyway. begun_: the caller's own begin/enter already ran.
    static void set_running(Engine &e, Game &g)
    {
        e.game_ = &g;
        g.begun_ = true;
    }
    static Game *active(Engine &e) { return e.game_; }
    static bool take_redraw(Engine &e)
    {
        if (!e.redraw_req_) return false;
        e.redraw_req_ = false;
        return true;
    }
    static bool clock_held(Engine &e) { return e.clock_held_; }
    // What the power menu (or an app) asked the engine for since the last look: 1 sleep,
    // 2 restart, 3 shut down. The watch's loop acts on these itself; a front end that owns
    // the screen and the power - the browser build - reads them here.
    static int take_power(Engine &e)
    {
        int ask = 0;
        if (e.restart_requested_) ask = 2;
        else if (e.shutdown_requested_) ask = 3;
        else if (e.sleep_requested_) ask = 1;
        e.restart_requested_ = e.shutdown_requested_ = e.sleep_requested_ = false;
        return ask;
    }
    // Out of sleep, as the watch's wake does it: the active app is entered again.
    static void reenter(Engine &e)
    {
        if (e.game_) e.game_->enter(e);
        e.gateInput(esp_timer_get_time());
    }
    // An app another module runs: the hook (if any) says whether the launch is its own.
    using ActivateHook = bool (*)(Game &);
    static bool launch_is_hooked(Engine &e, Game &app)
    {
        if (!s_activate_hook || !s_activate_hook(app)) return false;
        e.pending_ = nullptr;
        return true;
    }
    // The app's update() with the frame an overlay leaves it, then what follows it.
    // Said once per press while an overlay holds the clock, for scripts that check the
    // contract (wait_log overlay): what the game is handed for that frame.
    static void update(Engine &e, Game &app, float dt, bool pressed_now)
    {
        float game_dt = dt;
        e.enterUpdate(game_dt);
        if (pressed_now && clock_held(e))
            emu_log_line('I', "emu", "overlay up: the finger is down, the game gets dt %.3f and touch %d", game_dt,
                         int(e.input_state_.touch.down));
        app.update(e, game_dt);
        e.leaveUpdate();
        e.afterUpdate(s_now_us);
    }
    static bool stream_dropped_stale(Engine &e)
    {
        const bool streamed = e.presenter_.streamedThisFrame();
        if (streamed) e.gfx_.clearDirty();   // as the watch's loop does before an overlay
        return streamed;
    }
    static void overlays(Engine &e, float dt) { e.drawOverlays(e.gfx_, dt); }
    static bool overlays_shown(Engine &e) { return e.overlay_ != nullptr || e.low_battery_; }
    static void present(Engine &e, bool streamed, bool overlays)
    {
        s_overlays_shown = overlays;
        e.presenter_.present(e.gfx_, streamed);
    }
    // The console logic the watch's loop runs between input and update: the long hold of
    // PWR, BOOT back home, and the app switch they ask for. The switch here is
    // Engine::activate minus the hardware it logs, which the emulator does not link
    // (engine.cpp is not in the build). The power menu is switched to (the script carries
    // on over it, as on the watch); a screen's other destinations are too, now that a
    // build can hold several apps. The home marker is the exception: that one stays
    // pending, and the front end reads it as "asked to go home" - unless home is a real
    // app of this build (the console's launcher, through emu_home()), which is switched to
    // like any other.
    static bool console_step(Engine &e, int64_t now)
    {
        e.stepPowerHold(now);
        // BOOT (the small key by the USB port) back to the home menu, read as the watch's
        // loop reads it: on the press, and only from somewhere else.
        if ((e.input_state_.pressed & BTN_A) && e.home_ && e.game_ != e.home_) e.pending_ = e.home_;
        if (!e.pending_) return false;
        Game *next = e.pending_;
        if (next == e.home_ && !s_home_is_app) return true;
        if (launch_is_hooked(e, *next)) return false;
        e.pending_ = nullptr;
        if (e.game_ && e.game_ != next) e.game_->leave(e);
        e.game_ = next;
        e.dropOverlay();   // as the watch's activate() does
        e.gfx_.clear(colors::black);
        if (!next->begun_) {
            next->begun_ = true;
            next->begin(e);
        }
        next->enter(e);
        e.input_state_ = InputState{};
        e.gateInput(now);   // the watch's activate() does the same
        return false;
    }
};

bool Presenter::init(int, int) { return true; }

void Presenter::presentBands(const BandFill &fill)
{
    static Color band[Gfx::W * 34];
    const int rows_max = 34;
    for (int y = 0; y < Gfx::H; y += rows_max) {
        const int rows = std::min(rows_max, Gfx::H - y);
        int x0 = Gfx::W, x1 = 0;
        for (int b = y / Gfx::BAND_H; b <= (y + rows - 1) / Gfx::BAND_H; b++) {
            int vx0, vx1;
            Gfx::visibleSpan(b, vx0, vx1);
            x0 = std::min(x0, vx0);
            x1 = std::max(x1, vx1);
        }
        if (x1 <= x0) continue;
        fill(y, rows, x0, x1 - x0, band);
        for (int r = 0; r < rows; r++)
            std::memcpy(s_frame + (y + r) * Gfx::W + x0, band + r * (x1 - x0), size_t(x1 - x0) * sizeof(Color));
    }
    streamed_ = true;
}

// A game that has nothing new to show simply does not present, and the panel goes on showing
// what it had - so the framebuffer is only copied when it is the thing being looked at,
// which for a game is when its pause menu is open.
// The console's own screens (pause, power) draw straight into the framebuffer, while a
// game draws through its canvas - so the framebuffer may only be copied whole when the
// active app is not the game (or its pause menu is open over it); otherwise the copy
// would just undo what the game put on the panel.
static bool looked_at()
{
#ifdef EMU_SCREEN
    return true;   // a console screen draws nowhere else
#else
    return tat::api()->menu_is_open() || (wc::Game *)s_game != EngineEmulator::active(s_engine);
#endif
}

// ---- the incremental-equals-full audit --------------------------------------------
// The watch's presenter pushes only the dirty bands' rows and skips rows whose bytes
// are already on the panel. A game (or a console screen) that changed pixels it did
// not mark dirty leaves them stale on the panel - the visible glitch - and that is
// what a scripted run fails on. A frame whose dirty pixels are all already on the
// panel pushes nothing on the watch either (the row hashes match), so it is counted
// and reported, not failed: screens legitimately repaint their rows twice on entry.
// The panel state here is exactly what the real presenter would have sent, so the
// check runs from the outside, no game changes needed. Enabled by --diff-audit /
// EMU_DIFF_AUDIT.
static bool s_audit;
static unsigned s_audit_violations;   // missed bands: the run fails on the first
static unsigned s_audit_wasted;       // frames queued with nothing new to push
static unsigned s_audit_frames;
static char s_audit_msg[192];

static void audit_fail(int y, int x, int dx0, int dx1)
{
    s_audit_violations++;
    if (s_audit_violations == 1)
        snprintf(s_audit_msg, sizeof(s_audit_msg),
                 "changed outside the dirty bands: frame %u, row %d pixel x=%d, dirty span %d..%d",
                 s_audit_frames, y, x, dx0, dx1);
}

static void audit_present(Gfx &gfx)
{
    s_audit_frames++;
    bool anything_dirty = false, dirty_changed = false;
    for (int y = 0; y < Gfx::H; y++) {
        const Gfx::Band &d = gfx.band(y / Gfx::BAND_H);
        int vx0, vx1;
        Gfx::visibleSpan(y / Gfx::BAND_H, vx0, vx1);
        const Color *fb = gfx.pixels() + y * Gfx::W, *panel = s_frame + y * Gfx::W;
        const int dx0 = std::max<int>(d.x0, vx0), dx1 = std::min<int>(d.x1, vx1);
        if (d.x0 < d.x1) anything_dirty = true;
        for (int x = vx0; x < vx1; x++) {
            if (fb[x] == panel[x]) continue;
            if (x >= dx0 && x < dx1) dirty_changed = true;
            else audit_fail(y, x, dx0, dx1);
        }
    }
    if (anything_dirty && !dirty_changed) s_audit_wasted++;   // the diff presenter pushes zero bytes
}

void Presenter::present(Gfx &gfx, bool overlay)
{
    // An overlay over a game: the game's picture is on the panel (or nowhere, when it has
    // not presented since the overlay came up), not under the overlay in the framebuffer -
    // so only the overlay's own marks are copied over it, which is what the watch sends.
    // A streamed frame has had its stale marks dropped by the caller, as on the watch.
    if (s_overlays_shown && (overlay || !looked_at())) {
        for (int b = 0; b < Gfx::BANDS; b++) {
            int vx0, vx1;
            Gfx::visibleSpan(b, vx0, vx1);
            const int x0 = std::max<int>(gfx.band(b).x0, vx0), x1 = std::min<int>(gfx.band(b).x1, vx1);
            const int by0 = b * Gfx::BAND_H, by1 = std::min(Gfx::H, by0 + Gfx::BAND_H);
            if (x0 >= x1) continue;
            for (int y = by0; y < by1; y++)
                std::memcpy(s_frame + y * Gfx::W + x0, gfx.pixels() + y * Gfx::W + x0, size_t(x1 - x0) * sizeof(Color));
        }
        gfx.clearDirty();
        streamed_ = false;
        return;
    }
    if (!streamed_ && looked_at()) {
        if (s_audit) audit_present(gfx);
        std::memcpy(s_frame, gfx.pixels(), sizeof(s_frame));
    }
    streamed_ = false;
}

void Presenter::flush() {}

// The engine's own input is a task reading I2C. Here it is whatever the front end says:
// emu_input stores the raw sample - in BOARD axes, the front end mounts its synthetic
// chip the way the real board's is mounted - and snapshot runs the same pipeline the
// task runs on the watch - map first, correction after - so EMU_ACC_* fault injection
// and the whole calibration flow exercise the real math, not a lookalike. The default
// record is the uncalibrated watch's: the guess map runs until a calibration is saved.
// The state sits at file scope: emu_input is a plain extern "C" and cannot see into wc.
static Tilt s_raw;
static TiltCal s_cal;   // has_map = 0 -> applyPipeline falls back to guessAxMap()

bool Input::init() { return true; }
void Input::pause(bool) {}
void Input::setCalibration(const TiltCal &cal) { s_cal = cal; }
TiltCal Input::calibration() { return s_cal; }
Tilt Input::rawTilt() { return s_raw; }
void Input::snapshot(InputState &out) { cal::applyPipeline(s_cal, s_raw, out.tilt); }

}  // namespace wc

using wc::EngineEmulator;

// ------------------------------------------------------------------ what the front end calls

struct HomeMarker : wc::Game {
    void update(wc::Engine &, float) override {}
    void draw(wc::Engine &, wc::Gfx &) override {}
};

#ifdef EMU_SCREEN_BOOT
// The boot animation, as BootSplash plays it: two spins, a stretch of "setting up" as a new
// watch would show, and round again.
struct BootScreen : wc::Game {
    console::BootAnim anim;
    float t = 0;
    void begin(wc::Engine &) override { anim.init(); }
    void update(wc::Engine &, float dt) override { t += dt; }
    void draw(wc::Engine &e, wc::Gfx &) override
    {
        const float lap = console::BootAnim::SPIN_S * 2 + 2.0f, at = std::fmod(t, lap);
        if (at < console::BootAnim::SPIN_S * 2) anim.spin(e.presenter(), at);
        else anim.waiting(e.presenter(), "SETTING UP", "SKATER GIRLZ", int((at - console::BootAnim::SPIN_S * 2) * 5), 10);
    }
};
#endif

static HomeMarker s_home;
static std::vector<std::vector<unsigned char>> s_asset_bytes;
static std::vector<std::string> s_asset_names;

static struct {
    bool down;
    int x, y;
    uint32_t held;
    float ax, ay, az, gx, gy, gz;   // board axes, like s_raw
    float rx, ry, rz;               // board-frame turn over the frame, degrees
    float rdt;                      // seconds the turn spans
} s_in = {false, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0}, s_prev = s_in;   // overwritten by the first step
static int64_t s_btn_down_us[8];
static int64_t s_btn_click_us[8];   // the last click of each, for the double
#ifdef EMU_SCREEN
EMU_API const char *emu_game_id(void) { return "screen"; }
EMU_API const char *emu_game_name(void) { return "GYRO-TRON"; }
#else
EMU_API const char *emu_game_id(void) { return tat_game.id; }
EMU_API const char *emu_game_name(void) { return tat_game.name; }
#endif

// Before emu_begin: each file in the game's assets folder, by the name the game asks for.
EMU_API void emu_add_asset(const char *name, const unsigned char *data, int len)
{
    s_asset_names.emplace_back(name);
    s_asset_bytes.emplace_back(data, data + len);
}

EMU_API void emu_options(const char *save_path, unsigned seed, int quiet)
{
    s_nvs_path = save_path ? save_path : "";
    // Blob saves land under the emulator's own tree rather than the watch's /data.
    if (save_path && save_path[0]) {
        std::string root = save_path;
        const size_t slash = root.find_last_of("/\\");
        root = slash == std::string::npos ? "." : root.substr(0, slash);
        tat::set_blob_saves_root((root + "/Saves").c_str());
    }
    if (seed) s_rng = seed;
    s_quiet = quiet != 0;
}

EMU_API int emu_begin(void)
{
    nvs_read_file();
    // A click just before this start must not pair with the first click after it into
    // a false double (one process can begin again, as the browser's restart does).
    for (int b = 0; b < 8; b++) s_btn_down_us[b] = s_btn_click_us[b] = 0;
#ifdef EMU_SCREEN
    if (!s_engine.gfx().init()) return 0;
    EngineEmulator::set_home(s_engine, s_home);
#ifdef EMU_SCREEN_WEB
    s_game = emu_web_begin(s_engine);   // the apps and their wiring are the build's own
#else
#ifdef EMU_SCREEN_BOOT
    s_game = new BootScreen;
#elif defined(EMU_SCREEN_HOME)
    s_game = new console::Launcher(k_apps, int(sizeof(k_apps) / sizeof(k_apps[0])));
#elif defined(EMU_SCREEN_UPDATE)
    ota_pull_init();
    s_game = new console::UpdateApp(&s_home);
#elif defined(EMU_SCREEN_STORE)
    s_game = new console::StoreApp(&s_home);
#elif defined(EMU_SCREEN_STORE)
    s_game = new console::StoreApp(&s_home);
#elif defined(EMU_SCREEN_CAL)
    console::loadTiltCalibration();   // also hands the refresher its save hook
    s_game = new console::CalibrateApp(&s_home);
#else
    s_game = new console::PowerMenu;
#endif
#endif  // !EMU_SCREEN_WEB
#ifdef EMU_SCREEN_HOLD
    EngineEmulator::input(s_engine).held = wc::BTN_B;   // as the engine shows it: PWR still down
#endif
    EngineEmulator::set_running(s_engine, *s_game);
    s_game->begin(s_engine);
    s_game->enter(s_engine);
    return 1;
#else
    for (size_t i = 0; i < s_asset_names.size() && i < 31; i++) {
        emu_set_asset((int)i, s_asset_names[i].c_str(), s_asset_bytes[i].data(),
                      s_asset_bytes[i].data() + s_asset_bytes[i].size());
    }
    if (tat_game.asset_count > (int)s_asset_names.size())
        emu_log_line('W', "emu", "%s declares %d assets and its folder has %d", tat_game.id, tat_game.asset_count,
                     (int)s_asset_names.size());
    if (!s_engine.gfx().init()) return 0;
    EngineEmulator::set_home(s_engine, s_home);
    static console::PowerMenu s_power;   // the same hold of PWR reaches it here as on the watch
    s_engine.setPowerMenu(s_power);
    s_game = new tat::HostedGame(tat_game);
    EngineEmulator::set_running(s_engine, *s_game);
    s_game->begin(s_engine);
    s_game->enter(s_engine);
    return 1;
#endif
}

// Held buttons are a mask of TAT_BTN_*; touch is in screen pixels; tilt is gravity in g
// and `g*` the turn rate in degrees per second, both in BOARD axes - what the chip on
// the real board would report, before the firmware's axis map. `r*`/rdt carry the same
// frame's integrated rotation in board axes: the front end derives it from the pose
// change itself, so it is exact even for a scripted pose jump. The front end mounts its
// synthetic chip the way the real one is mounted (see Console.MOUNT in emu.py), so the
// map pipeline, and the calibration flow that measures it, run against a real mount.
EMU_API void emu_input(int touch_down, int x, int y, unsigned held, float ax, float ay, float az,
                       float gx, float gy, float gz, float rx, float ry, float rz, float rdt)
{
    s_in.down = touch_down != 0;
    if (touch_down) s_in.x = x, s_in.y = y;
    s_in.held = held;
    s_in.ax = ax, s_in.ay = ay, s_in.az = az;
    s_in.gx = gx, s_in.gy = gy, s_in.gz = gz;
    s_in.rx = rx, s_in.ry = ry, s_in.rz = rz;
    s_in.rdt = rdt;
    wc::s_raw = {ax, ay, az, gx, gy, gz, rx, ry, rz, rdt};   // what the input task would have stored
}

// A stand-in for a console overlay, for scripts (`overlay 1`): a strip over the game with
// the game's clock held, down on the finger's release the way a notice is dismissed. It is
// what checks the overlay contract without a console screen that has one of its own.
static struct : wc::Overlay {
    bool draw(wc::Gfx &g, const wc::InputState &in, float) override
    {
        g.fillRect(0, 200, wc::Gfx::W, 60, wc::colors::red);
        g.textCentered(wc::Gfx::CX, 230, "OVERLAY", wc::colors::white, 3, true);
        return !in.touch.released;
    }
} s_test_overlay;

EMU_API void emu_overlay(int on)
{
    if (on) {
        s_engine.showOverlay(s_test_overlay);
        s_engine.holdGameClock(true);
        emu_log_line('I', "emu", "overlay up");
    } else {
        s_engine.closeOverlay();
    }
}

// One frame: what the engine's loop does, without the engine's loop. Returns 1 if the game
// asked to go home.
EMU_API int emu_step(float dt)
{
    s_now_us += (int64_t)(dt * 1e6f);
    wc::InputState &in = EngineEmulator::input(s_engine);
    in = wc::InputState{};
    in.touch.down = s_in.down;
    in.touch.pressed = s_in.down && !s_prev.down;
    in.touch.released = !s_in.down && s_prev.down;
    in.touch.x = s_in.x;
    in.touch.y = s_in.y;
    in.touch.t_us = s_now_us;
    in.held = s_in.held;
    in.pressed = s_in.held & ~s_prev.held;
    in.released = ~s_in.held & s_prev.held;
    for (int b = 0; b < 8; b++) {
        const uint32_t bit = 1u << b;
        if (in.pressed & bit) s_btn_down_us[b] = s_now_us;
        if ((in.released & bit) && s_now_us - s_btn_down_us[b] < 600000) {
            in.clicked |= bit;
            // The second click inside 400 ms, as the input task reports it (input.cpp): the
            // home screen puts the watch to sleep on a double-click of PWR, and a game may
            // read the same edge.
            if (s_btn_click_us[b] && s_now_us - s_btn_click_us[b] < 400000) {
                in.double_clicked |= bit;
                s_btn_click_us[b] = 0;
            } else {
                s_btn_click_us[b] = s_now_us;
            }
        }
        if ((in.held & bit) && s_now_us - s_btn_down_us[b] >= 600000 && s_now_us - s_btn_down_us[b] - (int64_t)(dt * 1e6f) < 600000)
            in.long_press |= bit;
    }
    const bool pressed_now = s_in.down && !s_prev.down;
    in.tilt.ax = s_in.ax;
    in.tilt.ay = s_in.ay;
    in.tilt.az = s_in.az;
    in.tilt.gx = s_in.gx;
    in.tilt.gy = s_in.gy;
    in.tilt.gz = s_in.gz;
    EngineEmulator::snapshot_input(s_engine, in);   // the same map + correction the watch's task applies
    if (EngineEmulator::console_step(s_engine, s_now_us)) return 1;
    EngineEmulator::input_gated(s_engine, in, s_now_us);
#ifdef EMU_SCREEN_CAL
    wc::cal::autocal().feed(wc::s_raw);   // the stand-in for the input task's refresher feed
#endif
    s_prev = s_in;

    // Rows the panel missed would be asked for on the watch; here only an overlay's exit asks.
    wc::Game &e_update = *EngineEmulator::active(s_engine);
    if (EngineEmulator::take_redraw(s_engine)) e_update.redraw();
    // The engine's active app, not s_game: console_step may have switched to the power
    // menu, and the watch would be drawing that from here on.
    EngineEmulator::update(s_engine, e_update, dt, pressed_now);
    e_update.draw(s_engine, s_engine.gfx());
    const bool streamed = EngineEmulator::stream_dropped_stale(s_engine);
    EngineEmulator::overlays(s_engine, dt);
    EngineEmulator::present(s_engine, streamed, EngineEmulator::overlays_shown(s_engine));
    return EngineEmulator::wants_home(s_engine) ? 1 : 0;
}

// The screen as 466 x 466 RGB, three bytes a pixel, with the corners the round panel does
// not have painted `corner` so a picture of it looks like the watch.
EMU_API void emu_frame(unsigned char *rgb, int corner_r, int corner_g, int corner_b)
{
    const int W = wc::Gfx::W, H = wc::Gfx::H;
    const float c = (W - 1) * 0.5f, r2 = (W * 0.5f) * (W * 0.5f);
    for (int y = 0; y < H; y++)
        for (int x = 0; x < W; x++) {
            unsigned char *o = rgb + (y * W + x) * 3;
            const float dx = x - c, dy = y - c;
            if (dx * dx + dy * dy > r2) {
                o[0] = (unsigned char)corner_r, o[1] = (unsigned char)corner_g, o[2] = (unsigned char)corner_b;
                continue;
            }
            wc::Color v = s_frame[y * W + x];
            v = wc::Color((v >> 8) | (v << 8));   // the framebuffer is kept in the panel's byte order
            o[0] = (unsigned char)(((v >> 11) & 31) * 255 / 31);
            o[1] = (unsigned char)(((v >> 5) & 63) * 255 / 63);
            o[2] = (unsigned char)((v & 31) * 255 / 31);
        }
}

EMU_API int emu_tones(void) { return wc::audio::s_tones; }
EMU_API int emu_keep_awake(void) { return s_game && s_game->keepAwake() ? 1 : 0; }

// What the console asks for on the way to deep sleep, and what it hands back on the wake -
// exposed so a host test can walk a game through a save/load round trip.
EMU_API int emu_state_save(unsigned char *buf, unsigned max)
{
    return s_game ? (int)s_game->saveState(buf, max) : 0;
}
EMU_API bool emu_state_load(const unsigned char *buf, unsigned len)
{
    return s_game && s_game->loadState(buf, len);
}

EMU_API void emu_diff_audit(int on) { wc::s_audit = on != 0; }

// The wiring a build of several apps needs, and what a front end that owns the screen and
// the power reads. Home as a real app (the console's launcher) rather than the marker the
// frame step reports as "go home"; the launch hook takes an app another module runs - the
// browser starts each game in a module of its own - and says so by returning true.
EMU_API void emu_home(wc::Game &home)
{
    EngineEmulator::set_home(s_engine, home);
    wc::s_home_is_app = true;
}
EMU_API void emu_set_power_menu(wc::Game &menu) { s_engine.setPowerMenu(menu); }
EMU_API void emu_on_activate(bool (*hook)(wc::Game &)) { wc::s_activate_hook = hook; }

// What the power menu (or an app) asked for since the last call: 0 nothing, 1 sleep,
// 2 restart, 3 shut down. The watch's loop acts on these itself; the front end that owns
// the screen dims it, reboots or blanks it.
EMU_API int emu_power_take(void) { return EngineEmulator::take_power(s_engine); }

// Out of sleep, as the watch's wake does it: the active app is entered again.
EMU_API void emu_wake(void) { EngineEmulator::reenter(s_engine); }

// The content-fit lint: one string against its box, measured and drawn by the real
// console font path - the same textWidth the game API's text_width hands over, bold
// at scale >= 2 by the house rule. Returns the width overflow in px (0 fits); *over_h
// takes the height overflow. When draw != 0 the string goes into the current frame,
// clipped to its box, so the next shot shows every checked string where it lives.
EMU_API int emu_textfit(const char *text, int x, int y, int w, int h, int scale, int bold,
                        int draw, int *over_h)
{
    const int need_w = wc::Gfx::textWidth(text, scale, bold != 0), need_h = wc::Gfx::textHeight(scale);
    if (over_h) *over_h = need_h > h ? need_h - h : 0;
    if (draw) {
        s_engine.gfx().setClip(x, y, w, h);
        s_engine.gfx().text(x, y, text, wc::colors::white, scale, bold != 0);
        s_engine.gfx().clearClip();
    }
    return need_w > w ? need_w - w : 0;
}

// Violations since the last call, with the first one's description. The panel picture
// and the framebuffer as they were at that moment are the two pictures to look at.
EMU_API int emu_audit_take(char *msg, int cap)
{
    if (msg && cap > 0) { snprintf(msg, (size_t)cap, "%s", wc::s_audit_msg); wc::s_audit_msg[0] = 0; }
    const unsigned n = wc::s_audit_violations;
    wc::s_audit_violations = 0;
    return (int)n;
}

EMU_API int emu_audit_wasted(void) { return (int)wc::s_audit_wasted; }

EMU_API void emu_audit_images(unsigned char *panel_rgb, unsigned char *fb_rgb)
{
    const int W = wc::Gfx::W, H = wc::Gfx::H;
    const wc::Color *fb = s_engine.gfx().pixels();
    const auto unpack = [](unsigned char *o, wc::Color v) {
        v = wc::Color((v >> 8) | (v << 8));   // the framebuffer is kept in the panel's byte order
        o[0] = (unsigned char)(((v >> 11) & 31) * 255 / 31);
        o[1] = (unsigned char)(((v >> 5) & 63) * 255 / 63);
        o[2] = (unsigned char)((v & 31) * 255 / 31);
    };
    for (int i = 0; i < W * H; i++) {
        unpack(panel_rgb + i * 3, s_frame[i]);
        unpack(fb_rgb + i * 3, fb[i]);
    }
}

EMU_API void emu_end(void)
{
    delete s_game;   // tells the game it is going, and reports whatever it left behind
    s_game = nullptr;
    nvs_write_file();
}
