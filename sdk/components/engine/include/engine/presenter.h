// Frame pipeline: the game core (1) copies dirty regions out of the PSRAM
// framebuffer into a small pool of DMA buffers and queues them; a display task
// on core 0 waits for the panel's vblank and streams them over QSPI. The game
// starts its next frame while the previous one is still on the wire.
#pragma once

#include <cstdint>
#include <functional>
#include "engine/gfx.h"

namespace wc {

struct PresentStats {
    uint32_t frames = 0;
    uint32_t last_bytes = 0;       // pixel bytes queued by the last present()
    uint32_t saved_bytes = 0;      // bytes of it the diff found already on the panel
    uint32_t last_wait_us = 0;     // present() blocked waiting for the previous frame to go out
    uint32_t last_copy_us = 0;     // copying dirty pixels into DMA buffers
    uint32_t last_xfer_us = 0;     // wire time of the most recently completed frame
    uint32_t last_vsync_wait_us = 0;
    uint32_t vsync_misses = 0;     // TE never arrived within timeout
};

class Presenter {
public:
    // Each transfer to the panel has a fixed ~0.4 ms cost, and anything over 32 KB is
    // split in two by the SPI driver, so bands sit just under that: 34 full-width rows.
    bool init(int pool_buffers = 2, int buffer_rows = 34);
    // `overlay`: the frame was streamed (presentBands) and the dirty marks left in `gfx`
    // were all made after that, by a console overlay drawn over the stream - so they are
    // sent instead of being dropped. The caller drops the stale marks itself first.
    void present(Gfx &gfx, bool overlay = false);
    // presentBands() ran since the last present(): what the panel shows is not in the framebuffer.
    bool streamedThisFrame() const { return streamed_; }
    // For games that repaint every pixel every frame: skip the framebuffer and
    // generate the picture straight into the display's transfer buffers, band by
    // band. `fill(y, rows, x0, w, dst)` must write w*rows pixels (row-major) for the
    // screen rectangle starting at (x0, y). Filling and sending overlap across cores.
    using BandFill = std::function<void(int y, int rows, int x0, int w, Color *dst)>;
    void presentBands(const BandFill &fill);
    void setVsync(bool on) { vsync_ = on; }
    bool vsync() const { return vsync_; }
    const PresentStats &stats() const { return stats_; }
    // Block until everything queued has hit the panel.
    void flush();
    // Debug: copy the next presentBands() frame into `gfx` as well, so a screenshot
    // of a game that bypasses the framebuffer can be taken from it.
    void snapshotInto(Gfx *gfx) { snap_ = gfx; }
    // Forget what the panel is showing. Every row is sent again on the next present(),
    // changed or not. Call it after anything that could have altered the panel's memory
    // behind the presenter's back: a sleep/wake cycle of the panel, above all.
    void invalidate();
    // True when a transfer failed since the last present(): rows the game still shows
    // are missing from the panel until it draws them again.
    bool lostFrame() const { return !shadow_fresh_; }

private:
    static void taskEntry(void *arg);
    void taskLoop();
    void emitRect(Gfx &gfx, int x0, int x1, int y0, int y1, bool &first);

    // What the panel shows, row by row: a hash of the bytes last sent to the row and
    // the span they covered. A row whose pixels hash the same over the same span is
    // already on the panel and is not sent again, whatever the dirty flags say.
    struct Shadow {
        uint64_t hash;
        int16_t x0, x1;
        int16_t pad;
    };
    Shadow *shadow_ = nullptr;   // Gfx::H rows, PSRAM: the object itself is internal RAM
    // Written by the display task (false when a transfer fails, true when one lands),
    // read by present()/presentBands() on the game core: no lock, one direction each
    // way, and a missed frame is only sent again.
    volatile bool shadow_fresh_ = false;

    PresentStats stats_;
    bool vsync_ = true;
    bool streamed_ = false;   // presentBands() ran this frame
    Gfx *snap_ = nullptr;
    int buf_pixels_ = 0;
    void *free_q_ = nullptr;   // QueueHandle_t of Item*
    void *work_q_ = nullptr;   // QueueHandle_t of Item*
    void *idle_sem_ = nullptr;
};

}  // namespace wc
