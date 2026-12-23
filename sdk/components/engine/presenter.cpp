#include "engine/presenter.h"

#include <algorithm>
#include <cstring>

#include "board/board.h"
#include "esp_err.h"
#include "esp_heap_caps.h"
#include "esp_log.h"
#include "esp_task_wdt.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/semphr.h"
#include "freertos/task.h"

namespace wc {

static const char *TAG = "present";

namespace {
enum : uint8_t { FRAME_START = 1, FULL_FRAME = 2 };
struct Item {
    Color *px;
    int16_t x, y, w, h;
    uint8_t flags;
};
constexpr Item *kFrameEnd = nullptr;
int s_pool_size = 0;
}  // namespace

#define FREE_Q (static_cast<QueueHandle_t>(free_q_))
#define WORK_Q (static_cast<QueueHandle_t>(work_q_))

namespace {
// FNV-1a over 32-bit words. A 64-bit sum over a few hundred pixels: a false
// "unchanged" would leave a stale row on the panel until it changed again, so
// the hash has to be wide enough that pixel data never meets by accident.
uint64_t rowHash(const Color *px, int w)
{
    uint64_t h = 1469598103934665603ULL;
    const uint32_t *p = reinterpret_cast<const uint32_t *>(px);
    for (int i = 0; i < w / 2; i++) {
        h ^= p[i];
        h *= 1099511628211ULL;
    }
    if (w & 1) {
        h ^= px[w - 1];
        h *= 1099511628211ULL;
    }
    return h;
}
}  // namespace

void Presenter::invalidate()
{
    // Hash 0 with span 0 is never produced by rowHash() over a real row, so
    // every row compares as changed until it has been sent once.
    for (int y = 0; y < Gfx::H; y++) shadow_[y] = {0, 0, 0, 0};
}

bool Presenter::init(int pool_buffers, int buffer_rows)
{
    shadow_ = static_cast<Shadow *>(heap_caps_malloc(Gfx::H * sizeof(Shadow), MALLOC_CAP_SPIRAM));
    if (!shadow_) return false;
    invalidate();
    buf_pixels_ = Gfx::W * buffer_rows;
    // At most one frame may wait for the wire. present() blocks here until the
    // previous frame starts transmitting, so the game always renders from fresh
    // input instead of piling up stale frames (latency) behind vsync.
    idle_sem_ = xSemaphoreCreateBinary();
    xSemaphoreGive(static_cast<SemaphoreHandle_t>(idle_sem_));
    free_q_ = xQueueCreate(pool_buffers, sizeof(Item *));
    // At most two frames are queued at once (the idle semaphore admits the next while
    // the previous frame's tail is still on the wire), so the pool's worth of items
    // plus a frame-end marker each is the bound; +8 is that with room to spare.
    work_q_ = xQueueCreate(pool_buffers + 8, sizeof(Item *));

    for (int i = 0; i < pool_buffers; i++) {
        auto *it = new Item{};
        it->px = static_cast<Color *>(
            heap_caps_malloc(buf_pixels_ * sizeof(Color), MALLOC_CAP_DMA | MALLOC_CAP_INTERNAL));
        if (!it->px) {
            ESP_LOGW(TAG, "only %d DMA buffers fit", i);
            delete it;
            break;
        }
        xQueueSend(FREE_Q, &it, 0);
        s_pool_size++;
    }
    if (s_pool_size == 0) return false;

    ESP_LOGI(TAG, "%d x %d KB DMA band buffers, internal free %u KB", s_pool_size,
             buf_pixels_ * 2 / 1024, unsigned(heap_caps_get_free_size(MALLOC_CAP_INTERNAL) / 1024));
    xTaskCreatePinnedToCore(taskEntry, "present", 4096, this, configMAX_PRIORITIES - 2, nullptr, 0);
    return true;
}

void Presenter::emitRect(Gfx &gfx, int x0, int x1, int y0, int y1, bool &first)
{
    const int w = x1 - x0;
    // CO5300 needs even-aligned windows in both axes; rect heights are band
    // multiples (even), so keep chunk heights even too.
    const int max_rows = std::max(2, (buf_pixels_ / w) & ~1);
    const Color *fb = gfx.pixels();

    for (int y = y0; y < y1;) {
        const int rows = std::min(max_rows, y1 - y);
        Item *it;
        xQueueReceive(FREE_Q, &it, portMAX_DELAY);   // backpressure when the wire is busy
        // The diff rides on the copy, from internal RAM: a second pass over the
        // PSRAM framebuffer would cost as much as the copy itself.
        int a = rows, b = -1;   // first and last changed row of the chunk
        for (int r = 0; r < rows; r++) {
            Color *dst = it->px + r * w;
            std::memcpy(dst, fb + (y + r) * Gfx::W + x0, w * sizeof(Color));
            Shadow &sh = shadow_[y + r];
            const uint64_t h = rowHash(dst, w);
            // A row is unchanged only if the same span of it was the last thing
            // sent there and the bytes are identical. Any other span counts as
            // changed: the panel may hold a mix of older writes on that row.
            if (sh.hash == h && sh.x0 == x0 && sh.x1 == x1) continue;
            sh = {h, int16_t(x0), int16_t(x1), 0};
            if (r < a) a = r;
            b = r;
        }
        stats_.last_bytes += w * rows * 2;
        if (b < 0) {
            stats_.saved_bytes += w * rows * 2;
            xQueueSend(FREE_Q, &it, 0);
            y += rows;
            continue;
        }
        // Send from the first changed row to the last; the rows between them go
        // along even where they did not change - one transfer beats many. The
        // panel wants even windows in both axes, and the chunk grid keeps that
        // free: chunk tops are even, so a first changed row on an odd line takes
        // the row above with it, and a last changed row with an odd line under it
        // takes that one.
        if (a & 1) a--;
        if (!(b & 1) && b + 1 < rows) b++;
        if (a > 0) std::memmove(it->px, it->px + a * w, size_t(b - a + 1) * w * sizeof(Color));
        it->x = int16_t(x0);
        it->y = int16_t(y + a);
        it->w = int16_t(w);
        it->h = int16_t(b - a + 1);
        it->flags = first ? FRAME_START : 0;
        first = false;
        xQueueSend(WORK_Q, &it, portMAX_DELAY);
        y += rows;
    }
}

void Presenter::present(Gfx &gfx, bool overlay)
{
    const int64_t t0 = esp_timer_get_time();
    bool first = true;
    if (!shadow_fresh_) invalidate();   // a transfer failed since the last frame
    stats_.saved_bytes = 0;

    // A game that streamed a whole frame with presentBands() owns the screen this frame.
    // Anything still dirty in the framebuffer (the black clear on app entry) would land
    // on top of it, and a game that only redraws on change would stay black. A console
    // overlay is the one thing that goes on top of a stream: it is drawn after it, and
    // the engine has dropped the stale marks before drawing it.
    const bool streamed = streamed_;
    streamed_ = false;
    if (streamed && !overlay) gfx.clearDirty();

    bool any = false;
    for (int b = 0; b < Gfx::BANDS && !any; b++) any = gfx.band(b).x0 < gfx.band(b).x1;
    if (!any) {
        // A game that streamed its frame with presentBands() has already sent pixels;
        // keep its byte count so the engine doesn't think the screen was idle.
        if (!streamed) stats_.last_bytes = 0;
        stats_.last_copy_us = 0;
        return;
    }
    stats_.last_bytes = 0;
    xSemaphoreTake(static_cast<SemaphoreHandle_t>(idle_sem_), portMAX_DELAY);
    const int64_t t_slot = esp_timer_get_time();
    stats_.last_wait_us = uint32_t(t_slot - t0);

    // Walk dirty bands top to bottom, clip to the round panel, and merge vertically
    // adjacent bands into one rectangle when that doesn't waste much area.
    int rx0 = 0, rx1 = 0, ry0 = 0, ry1 = 0;
    bool run = false;
    for (int b = 0; b < Gfx::BANDS; b++) {
        const auto &d = gfx.band(b);
        int vx0, vx1;
        Gfx::visibleSpan(b, vx0, vx1);
        int x0 = std::max<int>(d.x0 & ~1, vx0);
        int x1 = std::min<int>((d.x1 + 1) & ~1, vx1);
        const int by0 = b * Gfx::BAND_H, by1 = std::min(Gfx::H, by0 + Gfx::BAND_H);
        if (d.x0 >= d.x1 || x0 >= x1) {
            if (run) emitRect(gfx, rx0, rx1, ry0, ry1, first);
            run = false;
            continue;
        }
        if (run && ry1 == by0) {
            const int ux0 = std::min(rx0, x0), ux1 = std::max(rx1, x1);
            const int separate = (rx1 - rx0) * (ry1 - ry0) + (x1 - x0) * (by1 - by0);
            const int merged = (ux1 - ux0) * (by1 - ry0);
            if (merged * 10 <= separate * 13) {
                rx0 = ux0; rx1 = ux1; ry1 = by1;
                continue;
            }
            emitRect(gfx, rx0, rx1, ry0, ry1, first);
        }
        rx0 = x0; rx1 = x1; ry0 = by0; ry1 = by1;
        run = true;
    }
    if (run) emitRect(gfx, rx0, rx1, ry0, ry1, first);

    if (first) {
        // Everything dirty was outside the round panel; nothing to send.
        xSemaphoreGive(static_cast<SemaphoreHandle_t>(idle_sem_));
    } else {
        Item *end = kFrameEnd;
        xQueueSend(WORK_Q, &end, portMAX_DELAY);
    }
    gfx.clearDirty();
    stats_.last_copy_us = uint32_t(esp_timer_get_time() - t_slot);
}

void Presenter::presentBands(const BandFill &fill)
{
    const int64_t t0 = esp_timer_get_time();
    // Same rule as present(): after a failed transfer the shadow names rows the panel
    // never took, so the next frame must be diffed against "nothing sent" or the gap
    // stays until the pixels happen to change.
    if (!shadow_fresh_) invalidate();
    xSemaphoreTake(static_cast<SemaphoreHandle_t>(idle_sem_), portMAX_DELAY);
    stats_.last_wait_us = uint32_t(esp_timer_get_time() - t0);
    stats_.last_bytes = 0;
    Gfx *snap = snap_;   // a screenshot request covers one whole frame
    snap_ = nullptr;

    // The wire is the bottleneck for a full-screen frame, so send as few bytes as
    // possible: each band is only as wide as the round panel is at that height.
    // (Measured: addressing each band costs far less than the corner pixels it saves.)
    // An even step keeps every chunk top and bottom on even rows, which the diff's
    // trimming relies on (see emitRect).
    const int rows_max = std::max(2, (buf_pixels_ / Gfx::W) & ~2);
    bool first = true;
    // Every chunk is addressed as its own rectangle: the bands are not all one
    // width, and a panel write cursor only walks a rectangle as wide as its window,
    // so a narrow band continued into a full-width window would lay its rows down
    // sheared. `whole` tracks whether every chunk so far covered its full rows,
    // top to bottom - what the frame start below assumes about the scan position.
    bool whole = true;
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

        Item *it;
        xQueueReceive(FREE_Q, &it, portMAX_DELAY);   // waits here while the wire is busy
        fill(y, rows, x0, x1 - x0, it->px);
        if (snap) {
            Color *fb = snap->pixels();
            for (int r = 0; r < rows; r++)
                std::memcpy(fb + (y + r) * Gfx::W + x0, it->px + r * (x1 - x0), (x1 - x0) * sizeof(Color));
        }
        // Same diff as emitRect, on the bytes just generated: a frame that repainted
        // everything but moved one sprite sends the rows the sprite crossed.
        int a = rows, b = -1;
        const int w = x1 - x0;
        for (int r = 0; r < rows; r++) {
            Shadow &sh = shadow_[y + r];
            const uint64_t h = rowHash(it->px + r * w, w);
            if (sh.hash == h && sh.x0 == x0 && sh.x1 == x1) continue;
            sh = {h, int16_t(x0), int16_t(x1), 0};
            if (r < a) a = r;
            b = r;
        }
        if (b < 0) {
            stats_.saved_bytes += w * rows * 2;
            xQueueSend(FREE_Q, &it, 0);
            whole = false;
            continue;
        }
        if (a & 1) a--;
        if (!(b & 1) && b + 1 < rows) b++;
        if (a > 0) whole = false;
        if (b + 1 < rows) whole = false;
        if (a > 0) std::memmove(it->px, it->px + a * w, size_t(b - a + 1) * w * sizeof(Color));
        it->x = int16_t(x0);
        it->y = int16_t(y + a);
        it->w = int16_t(w);
        it->h = int16_t(b - a + 1);
        it->flags = uint8_t((whole ? FULL_FRAME : 0) | (first ? FRAME_START : 0));
        first = false;
        xQueueSend(WORK_Q, &it, portMAX_DELAY);
        stats_.last_bytes += it->w * it->h * 2;
    }
    if (first) {
        xSemaphoreGive(static_cast<SemaphoreHandle_t>(idle_sem_));
    } else {
        Item *end = kFrameEnd;
        xQueueSend(WORK_Q, &end, portMAX_DELAY);
    }
    streamed_ = true;
    stats_.last_copy_us = uint32_t(esp_timer_get_time() - t0) - stats_.last_wait_us;
}

void Presenter::flush()
{
    while (uxQueueMessagesWaiting(WORK_Q) > 0 || int(uxQueueMessagesWaiting(FREE_Q)) < s_pool_size)
        vTaskDelay(1);
}

void Presenter::taskEntry(void *arg) { static_cast<Presenter *>(arg)->taskLoop(); }

void Presenter::taskLoop()
{
    // Under the watchdog so that a transfer that never completes (SPI DMA wedged, the
    // panel gone quiet) turns into a counted crash with a backtrace instead of a silent
    // hang. Registered only after the first frame request: an idle display - the clock
    // between minutes, a paused menu - has nothing to feed it with, and the queue wait
    // below is allowed to take arbitrarily long.
    bool wdt_on = false;
    int64_t frame_t0 = 0;
    for (;;) {
        Item *it;
        if (xQueueReceive(WORK_Q, &it, pdMS_TO_TICKS(5000)) != pdTRUE) {
            // Nothing to show for a while - a nap, a paused menu, a clock between minutes.
            // The watchdog cannot be fed with no work in hand, so step aside until the
            // next frame arrives rather than tripping over a quiet screen.
            if (wdt_on) {
                esp_task_wdt_delete(nullptr);
                wdt_on = false;
            }
            xQueueReceive(WORK_Q, &it, portMAX_DELAY);
        }
        if (!wdt_on) wdt_on = esp_task_wdt_add(nullptr) == ESP_OK;
        if (it == kFrameEnd) {
            stats_.last_xfer_us = uint32_t(esp_timer_get_time() - frame_t0);
            stats_.frames++;
            continue;
        }
        if (it->flags & FRAME_START) {
            if (wdt_on) esp_task_wdt_reset();   // once per frame: the bands after this all
                                                 // belong to a frame worth well under one
                                                 // watchdog period on the wire
            // A full-screen stream is written top to bottom about as fast as the panel
            // scans, so starting a few ms after the blank can't overtake the scan (no
            // tear). Waiting for the *next* blank instead would halve the frame rate.
            const bool just_missed =
                (it->flags & FULL_FRAME) && esp_timer_get_time() - display_last_vsync_us() < 4000;
            if (vsync_ && !just_missed) {
                const int64_t w0 = esp_timer_get_time();
                if (!display_wait_vsync(40)) stats_.vsync_misses++;
                stats_.last_vsync_wait_us = uint32_t(esp_timer_get_time() - w0);
            } else {
                stats_.last_vsync_wait_us = 0;
            }
            frame_t0 = esp_timer_get_time();
            xSemaphoreGive(static_cast<SemaphoreHandle_t>(idle_sem_));   // let the game queue the next one
        }
        const esp_err_t err = display_write(it->x, it->y, it->w, it->h, it->px);
        if (err != ESP_OK)
            // The panel missed a transfer - a flake or the beginning of a wedge. Visible in
            // the monitor and /log, and the count below shows whether it is chronic. The
            // rows of that band are not on the panel, so forget what the shadow says was
            // sent: everything still drawn is sent again on the next present().
        {
            ESP_LOGE(TAG, "display transfer failed: %s (band %d,%d %dx%d, frame #%u)", esp_err_to_name(err),
                     it->x, it->y, it->w, it->h, unsigned(stats_.frames));
            shadow_fresh_ = false;
        } else {
            shadow_fresh_ = true;
        }
        xQueueSend(FREE_Q, &it, portMAX_DELAY);
    }
}

}  // namespace wc
